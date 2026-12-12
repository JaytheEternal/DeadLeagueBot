"""Deadlock API helpers: pure formatting plus thin urllib network wrappers."""
import json
import math
import re
import threading
import time
import urllib.error
import urllib.request

import riot

BASE_URL = "https://api.deadlock-api.com"
STEAM64_BASE = 76561197960265728

DEADLOCK_TIERS = {1: "Initiate", 2: "Seeker", 3: "Alchemist", 4: "Arcanist", 5: "Ritualist",
                  6: "Emissary", 7: "Archon", 8: "Oracle", 9: "Phantom", 10: "Ascendant",
                  11: "Eternus"}
DEFAULT_SUB_RANK_XP = [1000, 1000, 1000, 1000, 1000, 1500]
SEASON_CACHE_SECONDS = 21600
_SEASON_CACHE = {}
_SEASON_LOCK = threading.Lock()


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


MAX_ACCOUNT_ID = 4294967295


def parse_steam_input(text):
    """32-bit account id from text (SteamID64, [U:1:N]/U:1:N, plain id or profile link); else None."""
    try:
        t = str(text).strip()
        if not t:
            return None

        def from_id64(sid):
            if len(sid) == 17 and sid.startswith("7656119"):
                acc = to_account_id(sid)
                return acc if 1 <= acc <= MAX_ACCOUNT_ID else None
            return None

        got = from_id64(t)
        if got is not None:
            return got
        m = re.fullmatch(r"(?:\[[Uu]:1:(\d{1,10})\]|[Uu]:1:(\d{1,10}))", t)
        if m:
            number = int(m.group(1) if m.group(1) is not None else m.group(2))
            return number if 1 <= number <= MAX_ACCOUNT_ID else None
        if re.fullmatch(r"\d{1,10}", t):
            number = int(t)
            return number if 1 <= number <= MAX_ACCOUNT_ID else None
        m = re.fullmatch(r"https://steamcommunity\.com/profiles/(\d{17})(/)?", t)
        if m:
            return from_id64(m.group(1))
        return None
    except Exception:
        return None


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
    if summary.get("game_mode") == 4:
        parts.append("Street Brawl")
    elif summary.get("game_mode") != 1:
        parts.append("Special mode")
    return " · ".join(parts)


def format_deadlock_stat(summary, name):
    """Reply for stat commands on the Deadlock path."""
    prefix = "Last Deadlock game (%s)" % summary.get("hero")
    if name == "stats":
        return format_deadlock_post_game(summary)
    if name == "kda":
        return "%s: %d/%d/%d · %s" % (prefix, summary.get("kills", 0), summary.get("deaths", 0),
                                      summary.get("assists", 0), riot.kda_ratio_text(
                                          summary.get("kills", 0), summary.get("deaths", 0),
                                          summary.get("assists", 0)))
    if name == "damage":
        return prefix + ": damage isn't tracked for Deadlock."
    if name == "cs":
        return prefix + ": CS isn't tracked for Deadlock."
    if name == "kp":
        return prefix + ": kill participation isn't tracked for Deadlock."
    if name == "vision":
        return prefix + ": vision isn't tracked for Deadlock."
    return prefix + ": not a Deadlock stat."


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


def get_rank(account_id):
    """Raw rank dict for a 32-bit account id."""
    data = _get_json("/v1/players/%d/rank" % account_id)
    if not isinstance(data, dict):
        raise DeadlockError("bad rank data")
    return data


def get_current_season(now=None):
    """{"start", "sub_rank_xp"} for the current ranked season, or None; cached."""
    if now is None:
        now = time.time()
    with _SEASON_LOCK:
        if "value" in _SEASON_CACHE and time.time() - _SEASON_CACHE["at"] < SEASON_CACHE_SECONDS:
            return _SEASON_CACHE["value"]
    data = _get_json("/v1/assets/ranked-seasons")
    season = None
    if isinstance(data, list):
        for entry in data:
            if not isinstance(entry, dict):
                continue
            intervals = entry.get("intervals")
            if not isinstance(intervals, list):
                continue
            found = False
            for interval in intervals:
                if not isinstance(interval, dict):
                    continue
                start = interval.get("start_timestamp")
                end = interval.get("end_timestamp")
                if not isinstance(start, int) or isinstance(start, bool):
                    continue
                if not isinstance(end, int) or isinstance(end, bool):
                    continue
                if start <= now < end:
                    found = True
                    break
            if not found:
                continue
            sub_rank_xp = DEFAULT_SUB_RANK_XP
            rank_info = entry.get("rank_info")
            if isinstance(rank_info, list):
                for info in rank_info:
                    if not isinstance(info, dict):
                        continue
                    xp = info.get("sub_rank_xp")
                    if isinstance(xp, list):
                        sub_rank_xp = xp
                        break
            season = {"start": start, "sub_rank_xp": sub_rank_xp}
            break
    if season is not None:
        with _SEASON_LOCK:
            _SEASON_CACHE["value"] = season
            _SEASON_CACHE["at"] = time.time()
    return season


def ranked_avg_gain(history):
    """Mean ranked_delta of the 10 newest ranked wins, or None."""
    if not isinstance(history, list):
        return None
    wins = []
    for entry in history:
        if not isinstance(entry, dict):
            continue
        if entry.get("match_mode") != 4 or entry.get("player_match_outcome") != 1:
            continue
        delta = entry.get("ranked_delta")
        if not isinstance(delta, int) or isinstance(delta, bool) or delta <= 0:
            continue
        wins.append(entry)
    if not wins:
        return None
    wins.sort(key=lambda e: e.get("start_time") or 0, reverse=True)
    wins = wins[:10]
    return int(round(sum(e["ranked_delta"] for e in wins) / float(len(wins))))


def season_record(history, start):
    """(wins, losses) for ranked matches in the history at or after start."""
    wins = 0
    losses = 0
    if not isinstance(history, list):
        return (wins, losses)
    for entry in history:
        if not isinstance(entry, dict):
            continue
        if entry.get("match_mode") != 4:
            continue
        t = entry.get("start_time")
        if not isinstance(t, int) or isinstance(t, bool) or t < start:
            continue
        outcome = entry.get("player_match_outcome")
        if outcome == 1:
            wins += 1
        elif outcome == 2:
            losses += 1
    return (wins, losses)


def format_deadlock_rank(data, history, season):
    """One " | "-joined line for the !rank command."""
    tier = data.get("rank")
    sub = data.get("subrank")
    if not isinstance(tier, int) or isinstance(tier, bool):
        tier = 0
    if not isinstance(sub, int) or isinstance(sub, bool):
        sub = 0
    if tier not in DEADLOCK_TIERS:
        return "Deadlock: unranked (no recent ranked match)"
    name = DEADLOCK_TIERS[tier]
    head = "Deadlock: %s %d" % (name, sub) if sub else "Deadlock: %s" % name
    last = data.get("last_match")
    if isinstance(last, dict):
        n = last.get("player_rank_initial_calibration_games")
        if isinstance(n, int) and not isinstance(n, bool) and n > 1:
            head += " (placements: %d left)" % (n - 1)
    pieces = [head]
    if tier != 11 and season is not None and isinstance(last, dict) and 1 <= sub <= 6:
        xp = season.get("sub_rank_xp") or DEFAULT_SUB_RANK_XP
        flat = last.get("player_rank_final_flat_progress")
        if isinstance(flat, int) and not isinstance(flat, bool) and flat >= 1:
            start = (tier - 1) * sum(xp) + sum(xp[:sub - 1])
            inside = flat - start
            if 0 <= inside < xp[sub - 1]:
                need = xp[sub - 1] - inside
                nxt = "%s %d" % (name, sub + 1) if sub < 6 else "%s 1" % DEADLOCK_TIERS.get(tier + 1, "1")
                avg = ranked_avg_gain(history) if isinstance(history, list) else None
                if avg:
                    pieces.append("%d wins to %s (+%d/win)" % (math.ceil(need / float(avg)), nxt, avg))
                else:
                    pieces.append("%d RP to %s" % (need, nxt))
    if isinstance(history, list) and season is not None:
        w, l = season_record(history, season["start"])
        if w + l > 0:
            pieces.append("%dW/%dL (%d%% WR)" % (w, l, round(100 * w / float(w + l))))
    return " | ".join(pieces)
