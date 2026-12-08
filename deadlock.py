"""Deadlock API helpers: pure formatting plus thin urllib network wrappers."""
import json
import urllib.error
import urllib.request

import riot

BASE_URL = "https://api.deadlock-api.com"
STEAM64_BASE = 76561197960265728


class DeadlockError(Exception):
    """Any Deadlock lookup or formatting failure."""


class DeadlockRateLimited(DeadlockError):
    def __init__(self, retry_after):
        DeadlockError.__init__(self, "rate limited; retry in %s s" % retry_after)
        self.retry_after = int(retry_after)


def to_account_id(value):
    """32-bit Steam account id from an int or (stripped) digit string."""
    if isinstance(value, bool) or value is None:
        raise DeadlockError("bad account id: %r" % (value,))
    if isinstance(value, int):
        number = value
    else:
        text = str(value).strip()
        if not text.isdigit():
            raise DeadlockError("bad account id: %r" % (value,))
        number = int(text)
    if number <= 0:
        raise DeadlockError("bad account id: %r" % (value,))
    return number - STEAM64_BASE if number >= STEAM64_BASE else number


def hero_names(heroes_list):
    """{hero id (int): hero name (str)}; entries of the wrong shape are skipped."""
    names = {}
    if not isinstance(heroes_list, list):
        return names
    for hero in heroes_list:
        if not isinstance(hero, dict):
            continue
        hero_id = hero.get("id")
        name = hero.get("name")
        if isinstance(hero_id, int) and not isinstance(hero_id, bool) and isinstance(name, str):
            names[hero_id] = name
    return names


def newest_match_id(history_list):
    """Largest match_id in a match-history list, or None."""
    if not isinstance(history_list, list):
        return None
    newest = None
    for entry in history_list:
        if not isinstance(entry, dict):
            continue
        match_id = entry.get("match_id")
        if not isinstance(match_id, int) or isinstance(match_id, bool):
            continue
        if newest is None or match_id > newest:
            newest = match_id
    return newest


def summarize_metadata(metadata, account_id, hero_map):
    """One summary dict for our player in a match, or DeadlockError."""
    if not isinstance(metadata, dict):
        raise DeadlockError("match metadata is not a JSON object")
    match_info = metadata.get("match_info")
    if not isinstance(match_info, dict):
        raise DeadlockError("match metadata has no match_info")

    me = None
    for player in match_info.get("players") or []:
        if not isinstance(player, dict):
            continue
        if player.get("account_id") == account_id:
            me = player
            break
    if me is None:
        raise DeadlockError("Player not found in match data")

    hero_id = me.get("hero_id")
    hero_map = hero_map or {}
    return {
        "match_id": "DL_" + str(match_info.get("match_id")),
        "win": me.get("team") == match_info.get("winning_team"),
        "hero": hero_map.get(hero_id, "Hero " + str(hero_id)),
        "kills": me.get("kills", 0),
        "deaths": me.get("deaths", 0),
        "assists": me.get("assists", 0),
        "souls": me.get("net_worth", 0),
        "duration": match_info.get("duration_s", 0),
        "match_mode": int(match_info.get("match_mode") or 0),
        "game_mode": int(match_info.get("game_mode") or 0),
        "not_scored": bool(match_info.get("not_scored")),
        "left": (me.get("abandon_match_time_s") or 0) > 0,
        "penta_kills": 0,
    }


def format_deadlock_post_game(summary):
    """One post-game line, parts joined with " \\u00b7 " like riot.format_post_game."""
    if summary.get("not_scored"):
        return "\U0001F504 NOT SCORED as %s · %s · nothing counts" % (
            summary.get("hero"), riot._duration_text(summary.get("duration", 0)))

    parts = ["%s as %s" % (riot._result_word(summary), summary.get("hero")),
             "%d/%d/%d" % (summary.get("kills", 0), summary.get("deaths", 0), summary.get("assists", 0)),
             "%s souls" % "{:,}".format(summary.get("souls", 0)),
             riot._duration_text(summary.get("duration", 0))]
    if summary.get("match_mode") == 4:
        parts.append("Ranked")
    if summary.get("game_mode") != 1:
        parts.append("Special mode")
    return " · ".join(parts)


# --------------------------------------------------------------------------
# Network (never touched at import time)
# --------------------------------------------------------------------------

def _get_json(path):
    """GET BASE_URL + path and return the parsed JSON."""
    request = urllib.request.Request(BASE_URL + path, headers={"User-Agent": "deadleaguebot"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in (429, 503):
            try:
                retry_after = int(error.headers.get("Retry-After") or 30)
            except (TypeError, ValueError):
                retry_after = 30
            raise DeadlockRateLimited(retry_after)
        raise DeadlockError(str(error))
    except Exception as error:
        raise DeadlockError(str(error))


def get_match_history(account_id):
    """Raw match-history list for a 32-bit account id."""
    data = _get_json("/v1/players/%d/match-history" % account_id)
    if not isinstance(data, list):
        raise DeadlockError("match history is not a list")
    return data


def get_metadata(match_id):
    """Raw metadata object for a match id."""
    data = _get_json("/v1/matches/%d/metadata" % match_id)
    if not isinstance(data, dict):
        raise DeadlockError("match metadata is not an object")
    return data


def get_heroes():
    """Raw hero asset list."""
    data = _get_json("/v1/assets/heroes")
    if not isinstance(data, list):
        raise DeadlockError("hero list is not a list")
    return data
