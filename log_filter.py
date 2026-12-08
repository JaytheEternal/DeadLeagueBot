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

        # Remove timestamp if present (HH:MM:SS )
        text = line.strip()
        if len(text) >= 9 and text[8] == ' ' and text[2] == ':' and text[5] == ':':
            try:
                int(text[0:2])
                int(text[3:5])
                int(text[6:8])
                text = text[9:]
            except ValueError:
                pass

        text = re.sub(r" \[#[a-z0-9_]{1,25}\]$", "", text)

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
        elif text == "Watcher: new match announced.":
            result["announced_watcher"] += 1
        elif text == "Poller: new match announced.":
            result["announced_poller"] += 1
        elif text.startswith("Chat: sent message,"):
            result["chat_sent"] += 1
        elif "HEARTBEAT" in text:
            result["heartbeats"] += 1
        elif ("error" in text.lower() and "no error" not in text.lower()) or "Traceback" in text:
            result["errors"] += 1

        # Check if line is routine
        is_routine = (text == "Spectator check: HTTP 404" or
                     text == "Spectator check: HTTP 429" or
                     "HEARTBEAT" in text)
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