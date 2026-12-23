"""Riot API helpers for DeadLeagueBot.

Standard library only. Nothing runs when this file is imported.
Settings (RIOT_API_KEY, RIOT_ID, RIOT_REGION) are read from the .env
file next to this script first, then from environment variables.

Fetching:
    get_puuid()                        -> str
    get_latest_match_id(puuid)         -> str or None
    get_match_summary(match_id, puuid) -> dict
    get_ranked_solo(puuid)             -> dict or None

Formatting (chat-ready text):
    format_post_game(summary, rank=None) -> str
    format_post_game_with_length_rule(streamer_line, text, max_length, streamer) -> str
    format_stat(summary, name)           -> str   (damage, cs, kp, vision, kda, stats)
    format_rank(rank)                    -> str
    format_session_record(wins, losses, remakes) -> str

Run `python riot.py` to test everything against your own account.
"""

import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import lp_tracker

USER_AGENT = "DeadLeagueBot/0.1 (personal Twitch bot)"

# Regional routing for Account-V1 and Match-V5.
REGIONAL_ROUTING = {
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "na2": "americas",
    "oc1": "americas",
    "ru": "americas",
    "tr1": "americas",
    "eun1": "europe",
    "euw1": "europe",
    "kr": "asia",
    "jp1": "asia",
}

RANKED_SOLO_QUEUE_ID = 420
ARAM_QUEUE_IDS = (450, 65, 100, 720)
MAYHEM_QUEUE_IDS = (2400,)
ARENA_QUEUE_IDS = (1700, 1710, 1750)
MODE_LABELS = {"aram": "ARAM", "mayhem": "ARAM: Mayhem", "arena": "Arena"}
SESSION_NAMES = {"aram": "ARAM", "mayhem": "ARAM: Mayhem", "arena": "Arena", "deadlock": "Deadlock", "streetbrawl": "Street Brawl"}
CHANNEL = "CHANNEL"


def game_mode(queue_id):
    """Map a queue id to a mode name. Never raises; unknown (or None) -> "league"."""
    if queue_id in ARAM_QUEUE_IDS:
        return "aram"
    if queue_id in MAYHEM_QUEUE_IDS:
        return "mayhem"
    if queue_id in ARENA_QUEUE_IDS:
        return "arena"
    return "league"


class RiotError(Exception):
    """Raised when a Riot API call or setting fails."""


# --------------------------------------------------------------------------
# Settings and HTTP
# --------------------------------------------------------------------------

def _load_env():
    env = {}
    path = Path(__file__).parent.resolve() / ".env"
    if not path.exists():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip()
    return env


def _setting(name, default=None):
    """Read a setting from .env first, then from environment variables."""
    return _load_env().get(name) or os.getenv(name) or default


def _region():
    region = _setting("RIOT_REGION", "na1").lower()
    if region not in REGIONAL_ROUTING:
        raise RiotError("Unsupported RIOT_REGION: " + region)
    return region


def _regional_host():
    return "https://%s.api.riotgames.com" % REGIONAL_ROUTING[_region()]


def _platform_host():
    return "https://%s.api.riotgames.com" % _region()


def strip_at(s):
    """Strip a leading '@' from a streamer name (also lowercases)."""
    if s and s[0] == "@":
        return s[1:].lower()
    return s.lower()


def lowercase(s):
    """Lowercase a streamer name (strips leading '@' first)."""
    return strip_at(s).lower()


def validate_streamer(s, channel):
    """Validate and normalize a streamer name.
    
    Strip leading '@', lowercase, must match ^[a-z0-9_]{1,25}$ else fall back to channel.
    """
    if not s:
        return channel
    name = strip_at(s).lower()
    import re
    if re.fullmatch(r"[a-z0-9_]{1,25}", name):
        return name
    return channel


def format_post_game_with_length_rule(streamer_line, text, max_length, streamer):
    """Format post-game with length rule.
    
    If the full message would exceed max_length, use just "@streamer" instead of the line.
    Stats are never cut.
    """
    full_message = streamer_line + " · " + text
    if len(full_message) > max_length:
        return "@" + streamer  # Use just the streamer name
    return streamer_line


def _get_json(url):
    """GET a URL and return parsed JSON. Never prints or logs the key."""
    api_key = _setting("RIOT_API_KEY")
    if not api_key:
        raise RiotError("RIOT_API_KEY is not set in .env or the environment")
    request = urllib.request.Request(
        url,
        headers={
            "X-Riot-Token": api_key,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RiotError("HTTP %s from Riot: %s (%s)" % (error.code, body, url))
    except urllib.error.URLError as error:
        raise RiotError("Could not reach Riot: %s" % error.reason)


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------

_puuid_cache = {}


def get_puuid(riot_id=None):
    """Look up the PUUID for riot_id (Name#Tagline), or RIOT_ID from the settings when riot_id is empty."""
    riot_id = riot_id if riot_id else _setting("RIOT_ID")
    if not riot_id or "#" not in riot_id:
        raise RiotError("RIOT_ID must look like Name#Tagline")
    if riot_id in _puuid_cache:
        return _puuid_cache[riot_id]
    name, tagline = riot_id.split("#", 1)
    url = "%s/riot/account/v1/accounts/by-riot-id/%s/%s" % (
        _regional_host(),
        urllib.parse.quote(name.strip()),
        urllib.parse.quote(tagline.strip()),
    )
    puuid = _get_json(url).get("puuid")
    if not puuid:
        raise RiotError("No PUUID found for " + riot_id)
    _puuid_cache[riot_id] = puuid
    return puuid


def get_latest_match_id(puuid):
    """Return the most recent match ID, or None if there are no matches."""
    url = "%s/lol/match/v5/matches/by-puuid/%s/ids?count=1" % (
        _regional_host(),
        puuid,
    )
    ids = _get_json(url)
    return ids[0] if ids else None


CHAMPION_NAMES = {
    "MonkeyKing": "Wukong",
    "JarvanIV": "Jarvan IV",
    "DrMundo": "Dr. Mundo",
    "Nunu": "Nunu & Willump",
    "KSante": "K'Sante",
    "Chogath": "Cho'Gath",
    "Kaisa": "Kai'Sa",
    "Khazix": "Kha'Zix",
    "Velkoz": "Vel'Koz",
    "Belveth": "Bel'Veth",
    "KogMaw": "Kog'Maw",
    "RekSai": "Rek'Sai",
    "Leblanc": "LeBlanc",
    "FiddleSticks": "Fiddlesticks",
    "Renata": "Renata Glasc",
}

_CHAMPION_NAMES_FOLDED = {k.casefold(): v for k, v in CHAMPION_NAMES.items()}


def champion_display_name(champion_id):
    """Return the display name for a Riot internal champion id."""
    if not champion_id:
        return champion_id
    folded = champion_id.casefold()
    if folded in _CHAMPION_NAMES_FOLDED:
        return _CHAMPION_NAMES_FOLDED[folded]
    parts = []
    for i, ch in enumerate(champion_id):
        if i > 0 and ch.isupper() and champion_id[i - 1].islower():
            parts.append(" ")
        parts.append(ch)
    return "".join(parts)


def summarize_match(match, puuid):
    """Turn raw Match-V5 data into a small dict about one player.

    This does no network calls, so it can be tested with fake data.
    """
    info = match.get("info", {})
    participants = info.get("participants", [])
    player = None
    for participant in participants:
        if participant.get("puuid") == puuid:
            player = participant
            break
    if player is None:
        raise RiotError("Player not found in match data")

    duration = info.get("gameDuration", 0) or 0  # seconds
    minutes = duration / 60.0

    kills = player.get("kills", 0)
    deaths = player.get("deaths", 0)
    assists = player.get("assists", 0)

    # CS = lane minions + jungle monsters.
    cs = player.get("totalMinionsKilled", 0) + player.get("neutralMinionsKilled", 0)
    cs_per_min = round(cs / minutes, 1) if minutes > 0 else 0.0

    # Kill participation = (kills + assists) / team's total kills.
    # Arena: the "team" is the player's duo or trio (same playerSubteamId). Otherwise: same teamId.
    mode = game_mode(info.get("queueId"))
    team_id = player.get("teamId")
    if mode == "arena":
        subteam_id = player.get("playerSubteamId")
        team_kills = sum(
            p.get("kills", 0) for p in participants
            if p.get("playerSubteamId") == subteam_id
        )
    else:
        team_kills = sum(
            p.get("kills", 0) for p in participants if p.get("teamId") == team_id
        )
    kill_participation = (
        int(round(100.0 * (kills + assists) / team_kills)) if team_kills > 0 else 0
    )

    return {
        "match_id": match.get("metadata", {}).get("matchId"),
        "mode": mode,
        "placement": int(player.get("placement") or 0),
        "win": bool(player.get("win")),
        "champion": champion_display_name(player.get("championName")),
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "duration": duration,
        "queue_id": info.get("queueId"),  # 420 = ranked solo/duo
        "remake": bool(player.get("gameEndedInEarlySurrender")),
        "surrender": bool(player.get("gameEndedInSurrender")),
        "cs": cs,
        "cs_per_min": cs_per_min,
        "damage": player.get("totalDamageDealtToChampions", 0),
        "kill_participation": kill_participation,
        "team_kills": team_kills,
        "vision_score": player.get("visionScore", 0),
        "penta_kills": player.get("pentaKills", 0),
    }


def get_match_summary(match_id, puuid):
    """Fetch one match from Riot and summarize it for puuid."""
    url = "%s/lol/match/v5/matches/%s" % (_regional_host(), match_id)
    summary = summarize_match(_get_json(url), puuid)
    summary["match_id"] = match_id
    return summary


def get_ranked_solo(puuid):
    """Return {'tier', 'division', 'lp'} for ranked solo/duo, or None."""
    url = "%s/lol/league/v4/entries/by-puuid/%s" % (_platform_host(), puuid)
    for entry in _get_json(url):
        if entry.get("queueType") == "RANKED_SOLO_5x5":
            return {
                "tier": entry.get("tier"),
                "division": entry.get("rank"),
                "lp": entry.get("leaguePoints"),
                "wins": entry.get("wins"),
                "losses": entry.get("losses"),
            }
    return None


# --------------------------------------------------------------------------
# Chat formatting (pure functions, no network)
# --------------------------------------------------------------------------

def _duration_text(seconds):
    return "%dm %ds" % (seconds // 60, seconds % 60)


def _result_word(summary):
    return "\U0001F3C6 WIN" if summary["win"] else "\U0001F480 LOSS"


def _placement_head(placement):
    """Arena medal head for a placement 1-8, else None."""
    if placement == 1:
        return "\U0001F947 1st place"
    if placement == 2:
        return "\U0001F948 2nd place"
    if placement == 3:
        return "\U0001F949 3rd place"
    if placement == 4:
        return "\U0001F3C5 4th place"
    if placement in (5, 6, 7, 8):
        return "\U0001F480 %dth place" % placement
    return None


def _ff_tag(summary):
    """Early-surrender tag for the post-game line: only before 25:00, else ''."""
    if not summary.get("surrender") or summary["duration"] >= 1500:
        return ""
    if summary["win"]:
        return " \u00b7 \U0001F3F3\uFE0F they FF'd at %dm" % (summary["duration"] // 60)
    return " \u00b7 \U0001F3F3\uFE0F FF at %dm" % (summary["duration"] // 60)



def format_rank(rank):
    """'Ranked Solo: Gold IV (56 LP)' or a friendly fallback."""
    if not rank:
        return "No ranked solo rank found."
    tier = str(rank["tier"]).capitalize()
    division = rank.get("division")
    if rank["tier"] in ("MASTER", "GRANDMASTER", "CHALLENGER") or not division:
        return "Ranked Solo: %s (%s LP)" % (tier, rank["lp"])
    return "Ranked Solo: %s %s (%s LP)" % (tier, division, rank["lp"])


APEX_CACHE_SECONDS = 900
_APEX_CACHE = {}
_APEX_LOCK = threading.Lock()


def get_apex_ladder():
    """Return {"GRANDMASTER": cut, "CHALLENGER": cut, "entries": [(lp, puuid)...]} cached for 900 s."""
    with _APEX_LOCK:
        cached = _APEX_CACHE.get("value")
        at = _APEX_CACHE.get("at")
        if cached is not None and at is not None and time.monotonic() - at < APEX_CACHE_SECONDS:
            return cached
        base = _platform_host()
        entries = []
        cutoffs = {}
        for path, key in (
            ("challengerleagues", "CHALLENGER"),
            ("grandmasterleagues", "GRANDMASTER"),
            ("masterleagues", None),
        ):
            data = _get_json("%s/lol/league/v4/%s/by-queue/RANKED_SOLO_5x5" % (base, path))
            ladder_entries = (data or {}).get("entries") or []
            for e in ladder_entries:
                entries.append((e.get("leaguePoints"), e.get("puuid")))
            if ladder_entries:
                cutoffs[key] = min(e["leaguePoints"] for e in ladder_entries) if key else None
        entries.sort(key=lambda item: item[0], reverse=True)
        value = {
            "GRANDMASTER": cutoffs.get("GRANDMASTER"),
            "CHALLENGER": cutoffs.get("CHALLENGER"),
            "entries": entries,
        }
        _APEX_CACHE["value"] = value
        _APEX_CACHE["at"] = time.monotonic()
        return value


def next_target(rank, cutoffs):
    """Return (name, lp_needed) toward the next rank, or None."""
    if not rank:
        return None
    tier = rank["tier"]
    if tier == "CHALLENGER":
        return None
    if tier in ("MASTER", "GRANDMASTER"):
        cut_key = "GRANDMASTER" if tier == "MASTER" else "CHALLENGER"
        cut = (cutoffs or {}).get(cut_key)
        if cut is None:
            return None
        need = cut - rank["lp"] + 1
        if need <= 0:
            return None
        name = "Grandmaster (%dLP)" % cut if cut_key == "GRANDMASTER" else "Challenger (%dLP)" % cut
        return (name, need)
    division = rank.get("division")
    if division == "I":
        index = lp_tracker.TIER_ORDER.index(tier)
        next_tier = lp_tracker.TIER_ORDER[index + 1]
        if next_tier == "MASTER":
            return ("Master", max(1, 100 - rank["lp"]))
        name = next_tier.capitalize() + " IV"
    else:
        index = lp_tracker.DIVISION_ORDER.index(division)
        name = tier.capitalize() + " " + lp_tracker.DIVISION_ORDER[index + 1]
    return (name, max(1, 100 - rank["lp"]))


def format_full_rank(rank, target, avg_gain, ladder_pos):
    """Full '!' rank line; pieces joined with ' | '. target/avg_gain/ladder_pos may be None."""
    if not rank:
        return "No ranked solo rank found."
    tier = rank["tier"]
    division = rank.get("division")
    if tier in lp_tracker.APEX_TIERS or not division:
        piece1 = "%s %dLP" % (tier.capitalize(), rank["lp"])
    else:
        piece1 = "%s %s %dLP" % (tier.capitalize(), division, rank["lp"])
    if tier in lp_tracker.APEX_TIERS and ladder_pos:
        piece1 += " (Rank#%d)" % ladder_pos
    pieces = [piece1]
    if target:
        name, need = target
        if avg_gain and avg_gain > 0:
            pieces.append("%d wins to %s (+%d/game)" % (math.ceil(need / avg_gain), name, avg_gain))
        else:
            pieces.append("%d LP to %s" % (need, name))
    wins = rank.get("wins") or 0
    losses = rank.get("losses") or 0
    if wins + losses > 0:
        pieces.append("%dW/%dL (%d%% WR)" % (wins, losses, round(100 * wins / (wins + losses))))
    return " | ".join(pieces)


def format_remake(summary, tail=None):
    """Message for a remake: never WIN/LOSS, because nothing counts."""
    if tail is None:
        tail = "nobody's fault, nothing counts"
    mode = summary.get("mode", "league")
    if mode == "league":
        return "\U0001F504 REMAKE as %s \u00b7 %s \u00b7 %s" % (summary["champion"], _duration_text(summary["duration"]), tail)
    return "\U0001F504 REMAKE \u00b7 %s as %s \u00b7 %s \u00b7 %s" % (MODE_LABELS[mode], summary["champion"], _duration_text(summary["duration"]), tail)



def format_session_record(wins, losses, remakes, mode="league"):
    """Second chat line after each live game. The emoji follows the record: ahead, even, or behind."""
    if wins > losses:
        mood = chr(0x1F409)
    elif wins == losses:
        mood = chr(0x1F432)
    else:
        mood = chr(0x1FAA6)
    if mode not in SESSION_NAMES:
        text = "%s Session Record: 👑%dW 💀%dL" % (mood, wins, losses)
        if remakes:
            text += " 🔄%dR" % remakes
        return text
    text = "%s %s Session Record: \U0001F451%dW \U0001F480%dL" % (mood, SESSION_NAMES[mode], wins, losses)
    if remakes:
        text += " \U0001F504%dR" % remakes
    return text




def format_post_game(summary, rank=None):
    """The full message posted automatically after a game."""
    mode = summary.get("mode", "league")
    if mode == "arena":
        head = _placement_head(summary.get("placement", 0))
        if head is None:
            head = _result_word(summary)
        text = "%s \u00b7 Arena as %s \u00b7 %d/%d/%d \u00b7 %s \u00b7 %s dmg" % (
            head,
            summary["champion"],
            summary["kills"],
            summary["deaths"],
            summary["assists"],
            _duration_text(summary["duration"]),
            format(summary["damage"], ","),
        )
        if rank:
            text += " \u00b7 " + format_rank(rank)
        return text
    if mode == "aram" or mode == "mayhem":
        head = "%s \u00b7 %s" % (_result_word(summary), MODE_LABELS[mode])
    else:
        head = _result_word(summary)
    text = "%s as %s \u00b7 %d/%d/%d \u00b7 KP %d%% \u00b7 %s \u00b7 %d CS (%.1f/min) \u00b7 %s dmg" % (
        head,
        summary["champion"] + _ff_tag(summary),
        summary["kills"],
        summary["deaths"],
        summary["assists"],
        summary["kill_participation"],
        _duration_text(summary["duration"]),
        summary["cs"],
        summary["cs_per_min"],
        format(summary["damage"], ","),
    )
    if rank:
        text += " \u00b7 " + format_rank(rank)
    return text


def kda_ratio_text(kills, deaths, assists):
    """Return 'KDA X.XX' or 'Perfect KDA' for kills/deaths/assists."""
    if deaths == 0:
        return "Perfect KDA"
    ratio = (kills + assists) / deaths
    return "KDA %.2f" % ratio


def format_stat(summary, name):
    """Answer for a single-stat command: damage, cs, kp, vision, kda, stats."""
    champ = summary["champion"]
    mode = summary.get("mode", "league")
    prefix = "Last game (%s)" % champ
    if mode != "league":
        prefix = "Last %s game (%s)" % (MODE_LABELS[mode], champ)
    if name == "damage":
        return "%s: %s damage to champions." % (prefix, format(summary["damage"], ","))
    if name == "cs":
        if mode == "arena":
            return "%s: CS isn't tracked in Arena." % prefix
        return "%s: %d CS (%.1f per min)." % (prefix, summary["cs"], summary["cs_per_min"])
    if name == "kp":
        if mode == "arena":
            return "%s: kill participation isn't tracked in Arena." % prefix
        return "%s: %d%% kill participation (%d of my team's %d kills)." % (
            prefix,
            summary["kill_participation"],
            summary["kills"] + summary["assists"],
            summary["team_kills"],
        )
    if name == "vision":
        return "%s: vision score %d." % (prefix, summary["vision_score"])
    if name == "kda":
        kills = summary["kills"]
        deaths = summary["deaths"]
        assists = summary["assists"]
        return "%s: %d/%d/%d %s %s" % (
            prefix,
            kills,
            deaths,
            assists,
            chr(0xB7),
            kda_ratio_text(kills, deaths, assists),
        )
    if name == "stats":
        if summary.get("remake"):
            return format_remake(summary)
        return format_post_game(summary)
    raise ValueError("Unknown stat: " + str(name))


STAT_COMMANDS = ("damage", "cs", "kp", "vision", "kda", "stats")


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    try:
        my_puuid = get_puuid()
        latest = get_latest_match_id(my_puuid)
        rank = get_ranked_solo(my_puuid)
        if latest:
            summary = get_match_summary(latest, my_puuid)
            print(format_post_game(summary, rank if summary["queue_id"] == RANKED_SOLO_QUEUE_ID else None))
            for stat in STAT_COMMANDS:
                print("!%s -> %s" % (stat, format_stat(summary, stat)))
        else:
            print("No recent matches found.")
        print(format_rank(rank))
    except RiotError as error:
        print("Error: " + str(error))
