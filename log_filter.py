"""
log_filter.py - filters Twitch bot game-day logs to show only non-routine lines.
Usage: python log_filter.py <logfile>
"""
import sys
import re

def read_log_lines(path):
    """Read log file and return list of lines with line endings removed."""
    with open(path, 'rb') as f:
        raw = f.read()

    # Detect encoding
    if raw.startswith(b'\xff\xfe') or raw.startswith(b'\xfe\xff'):
        encoding = 'utf-16'
    elif raw.startswith(b'\xef\xbb\xbf'):
        encoding = 'utf-8-sig'
    else:
        encoding = 'utf-8'

    text = raw.decode(encoding, errors='replace')
    lines = text.split('\n')
    return [line.rstrip('\r\n') for line in lines]

def summarize(lines):
    """Summarize log lines and return statistics."""
    result = {
        "total_lines": 0,
        "spectator_checks": 0,
        "http_404": 0,
        "http_429": 0,
        "pct_429": 0.0,
        "sessions": 0,
        "announced_watcher": 0,
        "announced_poller": 0,
        "chat_sent": 0,
        "errors": 0,
        "heartbeats": 0,
        "glued_lines": 0,
        "channels": {},
        "scenario_lines": 0,
        "first_scenario_line": None,
        "non_routine": []
    }

    for line_num, line in enumerate(lines, 1):
        # Skip blank lines
        if not line.strip():
            continue

        # Scenario (fake game) lines are counted apart and skipped
        if "[SCENARIO]" in line:
            result["scenario_lines"] += 1
            if result["first_scenario_line"] is None:
                result["first_scenario_line"] = line_num
            continue

        result["total_lines"] += 1

        # Remove timestamp/date prefix (date, then up to two clock times)
        text = line.strip()
        text = re.sub(r"^(\d{4}-\d{2}-\d{2} )?(\d{2}:\d{2}:\d{2} )?(\d{2}:\d{2}:\d{2} )?", "", text, count=1)

        # Channel tag
        m = re.search(r" \[#([a-z0-9_]{1,25})\]$", text)
        chan = None
        if m:
            chan = m.group(1)
            text = text[:m.start()] + text[m.end():]

        # Glued lines: second log entry on the same line
        is_glued = bool(re.search(r"\S(\d{4}-\d{2}-\d{2} )?\d{2}:\d{2}:\d{2} (HEARTBEAT|Watcher|Spectator|Chat|Poller|Twitch|Deadlock)", text))
        if is_glued:
            result["glued_lines"] += 1

        is_game_line = text.startswith("Watcher: new match announced") or text.startswith("Poller: new match announced")
        is_chat_line = text.startswith("Chat: sent message,")
        is_error_line = (("error" in text.lower() and "no error" not in text.lower()) or
                         "Traceback" in text or
                         " failed" in text.lower())

        # Count categories
        if text == "Spectator check: HTTP 404":
            result["spectator_checks"] += 1
            result["http_404"] += 1
        elif text == "Spectator check: HTTP 429":
            result["spectator_checks"] += 1
            result["http_429"] += 1
        elif text.startswith("Spectator check:"):
            result["spectator_checks"] += 1
        elif text == "Watcher: started":
            result["sessions"] += 1
        elif text.startswith("Watcher: new match announced"):
            result["announced_watcher"] += 1
        elif text.startswith("Poller: new match announced"):
            result["announced_poller"] += 1
        elif is_chat_line:
            result["chat_sent"] += 1
        elif "HEARTBEAT" in text:
            result["heartbeats"] += 1
        elif is_error_line:
            result["errors"] += 1

        # Per-channel counts
        if chan is not None and (is_game_line or is_chat_line or is_error_line):
            entry = result["channels"].setdefault(chan, {"games": 0, "chat": 0, "errors": 0})
            if is_game_line:
                entry["games"] += 1
            if is_chat_line:
                entry["chat"] += 1
            if is_error_line:
                entry["errors"] += 1

        # Check if line is routine
        is_routine = (not is_glued and
                     (text == "Spectator check: HTTP 404" or
                      text == "Spectator check: HTTP 429" or
                      "HEARTBEAT" in text or
                      is_chat_line or
                      text.startswith("Twitch token OK") or
                      text == "Mod/VIP check OK"))
        if not is_routine:
            result["non_routine"].append((line_num, line))

    # Calculate percentage
    if result["spectator_checks"] > 0:
        result["pct_429"] = round((result["http_429"] / result["spectator_checks"]) * 100, 1)
    else:
        result["pct_429"] = 0.0

    return result

def format_report(result):
    """Format summary report as string."""
    lines = []
    if result.get("scenario_lines", 0) > 0:
        lines.append(f"WARNING: {result['scenario_lines']} SCENARIO (fake game) lines found, first at line {result['first_scenario_line']}. This is NOT a pure live log; they are left out of every count below.")
    lines.append(f"Non-blank lines: {result['total_lines']}")
    lines.append(f"Sessions (Watcher started): {result['sessions']}")
    lines.append(f"Games announced: {result['announced_watcher'] + result['announced_poller']} (watcher {result['announced_watcher']}, poller {result['announced_poller']})")
    lines.append(f"Chat messages sent: {result['chat_sent']}")
    lines.append(f"Spectator checks: {result['spectator_checks']} (404: {result['http_404']}, 429: {result['http_429']} = {result['pct_429']}%)")
    lines.append(f"Error lines: {result['errors']}")
    lines.append(f"Heartbeat lines: {result.get('heartbeats', 0)}")
    lines.append(f"Glued lines (two entries on one line): {result.get('glued_lines', 0)}")
    if result["channels"]:
        lines.append("Per channel:")
        for chan in sorted(result["channels"]):
            c = result["channels"][chan]
            lines.append(f"  #{chan}: games {c['games']}, chat {c['chat']}, errors {c['errors']}")
    lines.append("")
    lines.append("Non-routine lines:")
    for line_num, line in result['non_routine']:
        lines.append(f"{line_num}: {line}")
    return '\n'.join(lines)

def main():
    """Main entry point."""
    if len(sys.argv) != 2:
        print("Usage: python log_filter.py <logfile>")
        sys.exit(2)

    path = sys.argv[1]
    lines = read_log_lines(path)
    summary = summarize(lines)

    # Reconfigure stdout to handle replacement characters
    sys.stdout.reconfigure(errors='replace')

    print(format_report(summary))
    if summary["scenario_lines"] > 0:
        sys.exit(3)

if __name__ == "__main__":
    main()