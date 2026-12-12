"""All-time win/loss counter (docket #17): counts across every stream, per channel, per game. Stored in a JSON file.

File shape: {"<channel>": {"<game>": {"wins": int, "losses": int, "counted": [match ids, newest LAST]}}}
game is "league" now ("deadlock" later). Remakes are never counted. "counted" stops a match being counted twice.
"""
import json
import os

KEEP_IDS = 200                     # keep only the newest 200 match ids per channel+game
GAME_LABELS = {"league": "League", "deadlock": "Deadlock", "aram": "ARAM", "mayhem": "ARAM: Mayhem", "arena": "Arena", "streetbrawl": "Street Brawl"}


def load_alltime(path):
    """Return the dict stored in the file at path. Missing file, unreadable file, bad JSON or a JSON value that is
    not a dict -> return {} (never raise). Read with encoding="utf-8"."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def save_alltime(path, state):
    """Write state as JSON (encoding="utf-8") safely: write to path + ".tmp" first, then os.replace(path + ".tmp", path)."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def record_game(state, channel, game, match_id, result):
    """Count one finished game in state (changes state in place). result is "win", "loss" or "remake".
    - remake -> return False, change nothing.
    - entry = state.setdefault(channel, {}).setdefault(game, {"wins": 0, "losses": 0, "counted": []})
    - match_id already in entry["counted"] -> return False, change nothing else.
    - else add 1 to entry["wins"] (win) or entry["losses"] (loss), append match_id to entry["counted"],
      trim entry["counted"] to its last KEEP_IDS items, return True."""
    if result == "remake":
        return False
    entry = state.setdefault(channel, {}).setdefault(game, {"wins": 0, "losses": 0, "counted": []})
    if match_id in entry["counted"]:
        return False
    if result == "win":
        entry["wins"] += 1
    else:
        entry["losses"] += 1
    entry["counted"].append(match_id)
    del entry["counted"][:-KEEP_IDS]
    return True


def totals(state, channel, game):
    """Return (wins, losses) for channel+game; (0, 0) when there is no entry."""
    entry = state.get(channel, {}).get(game)
    if entry is None:
        return 0, 0
    return entry["wins"], entry["losses"]


def format_alltime(wins, losses, game):
    """Chat text, exactly: "🏆 All-time (<label>): 👑<wins>W 💀<losses>L" where label = GAME_LABELS.get(game, game).
    Example: format_alltime(12, 9, "league") == "🏆 All-time (League): 👑12W 💀9L" """
    label = GAME_LABELS.get(game, game)
    return f"\U0001F3C6 All-time ({label}): \U0001F451{wins}W \U0001F480{losses}L"
