"""custom_chat.py - streamers' own socials, timed messages and commands: rules only."""

import re
import threading
import urllib.parse

INFO = ("socials", "rank", "session", "lastgame")
MAX_TEXT = 450
MAX_SOCIALS_LINE = 400
LINES_WINDOW = 300
GAP_SECONDS = 60
RETRY_SECONDS = 300
OTHER_BOTS = ("streamelements", "nightbot", "streamlabs", "moobot", "fossabot", "wizebot", "sery_bot", "louisgamedev",
  "spotchbot", "playwithviewersbot", "restreambot")
SEP = " " + chr(183) + " "

BRACE_WORDS = re.compile(r"\{([A-Za-z]+)\}")
NO_DIVISION_TIERS = ("master", "grandmaster", "challenger")
NEEDS_PATTERN = re.compile(r"\{([A-Za-z]+)\}", re.IGNORECASE)
COMMAND_NAME = re.compile(r"[a-z0-9_]{1,25}")


def _whole(value):
    """True for an int that is not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def clean_text(value, limit):
    """Collapse runs of white space (ord below 32 and 127 count as space) into one space."""
    if not isinstance(value, str):
        return None
    chars = []
    for ch in value:
        code = ord(ch)
        chars.append(" " if code < 32 or code == 127 else ch)
    text = " ".join("".join(chars).split())
    if not text or len(text) > limit:
        return None
    return text


def message_ok(value):
    """Clean a chat line; refuse commands and curly-bracket words outside INFO."""
    text = clean_text(value, MAX_TEXT)
    if text is None or text[0] in ("/", ".", "!"):
        return None
    for match in BRACE_WORDS.finditer(text):
        if match.group(1).lower() not in INFO:
            return None
    return text


def link_ok(url):
    """True for a plain https link with a dotted hostname and no credentials."""
    if not isinstance(url, str) or not url.startswith("https://") or len(url) > 200:
        return False
    for ch in url:
        code = ord(ch)
        if code < 33 or code == 127 or ch.isspace():
            return False
    if chr(123) in url or chr(125) in url:
        return False
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    hostname = parts.hostname
    if hostname is None or "." not in hostname:
        return False
    if parts.username or parts.password:
        return False
    return True


def is_discord(url):
    """True for links on a discord.gg or discord.com host."""
    if not link_ok(url):
        return False
    host = urllib.parse.urlsplit(url).hostname or ""
    return host in ("discord.gg", "discord.com") or host.endswith(".discord.gg") or host.endswith(".discord.com")


def check_socials(value):
    """Validate a list of 0 to 8 socials; return cleaned dicts or None for a bad list."""
    if not isinstance(value, list) or len(value) > 8:
        return None
    items = []
    seen = set()
    discord_count = 0
    for entry in value:
        if not isinstance(entry, dict):
            return None
        name = clean_text(entry.get("name"), 20)
        if name is None or name[0] in ("/", ".", "!") or chr(123) in name or chr(125) in name:
            return None
        url = entry.get("url")
        if not link_ok(url):
            return None
        key = name.casefold()
        if key in seen:
            return None
        seen.add(key)
        if is_discord(url):
            discord_count += 1
            if discord_count > 1:
                return None
        items.append(dict(name=name, url=url))
    if len(socials_line(items)) > MAX_SOCIALS_LINE:
        return None
    return items


def socials_line(items):
    """Join socials as 'Name: url' separated by SEP; no items gives ''."""
    return SEP.join(item["name"] + ": " + item["url"] for item in items)


def socials_of(entry):
    """Stored socials with the home Discord address filled in, entry untouched."""
    if not isinstance(entry, dict):
        return []
    stored = check_socials(entry.get("socials")) or []
    links = entry.get("links")
    address = links.get("discord") if isinstance(links, dict) else None
    if not isinstance(address, str) or not address:
        address = None
    result = []
    had_discord = False
    for item in stored:
        if is_discord(item["url"]):
            had_discord = True
            if address is not None:
                result.append(dict(name=item["name"], url=address))
            continue
        result.append(dict(name=item["name"], url=item["url"]))
    if address is not None and not had_discord:
        result.append(dict(name="Discord", url=address))
    return result


def check_timers(value):
    """Validate a list of 0 to 5 timers; return cleaned dicts or None for a bad list."""
    if not isinstance(value, list) or len(value) > 5:
        return None
    items = []
    seen = set()
    for timer in value:
        if not isinstance(timer, dict):
            return None
        name = clean_text(timer.get("name"), 30)
        if name is None:
            return None
        key = name.casefold()
        if key in seen:
            return None
        seen.add(key)
        on = timer.get("on")
        if not isinstance(on, bool):
            return None
        messages = timer.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 3:
            return None
        clean_messages = []
        for message in messages:
            text = message_ok(message)
            if text is None:
                return None
            clean_messages.append(text)
        every = timer.get("every")
        if not _whole(every) or not 5 <= every <= 240:
            return None
        offline = timer.get("offline")
        if offline is not None and (not _whole(offline) or not 15 <= offline <= 1440):
            return None
        lines = timer.get("lines")
        if not _whole(lines) or not 1 <= lines <= 100:
            return None
        items.append(dict(name=name, on=on, messages=clean_messages, every=every, offline=offline, lines=lines))
    return items


def check_commands(value):
    """Validate a list of 0 to 20 chat commands; return cleaned dicts or None for a bad list."""
    if not isinstance(value, list) or len(value) > 20:
        return None
    items = []
    seen = set()
    for command in value:
        if not isinstance(command, dict):
            return None
        name = command.get("name")
        if not isinstance(name, str):
            return None
        name = name.strip()
        if name.startswith("!"):
            name = name[1:]
        name = name.lower()
        if name == "dlb" or not COMMAND_NAME.fullmatch(name):
            return None
        if name in seen:
            return None
        seen.add(name)
        reply = message_ok(command.get("reply"))
        if reply is None:
            return None
        cooldown = command.get("cooldown")
        if not _whole(cooldown) or not 5 <= cooldown <= 3600:
            return None
        who = command.get("who")
        if who not in ("everyone", "subs", "mods"):
            return None
        items.append(dict(name=name, reply=reply, cooldown=cooldown, who=who))
    return items


def needs(text):
    """The INFO words written in curly brackets in text, in lower case, as a set."""
    if not isinstance(text, str):
        return set()
    found = set()
    for match in NEEDS_PATTERN.finditer(text):
        word = match.group(1).lower()
        if word in INFO:
            found.add(word)
    return found


def fill(text, values):
    """Replace each needed curly-bracket word by its value, or None if one is missing."""
    if not isinstance(text, str):
        return None
    spots = []
    for match in NEEDS_PATTERN.finditer(text):
        word = match.group(1).lower()
        if word in INFO:
            spots.append((match.start(0), match.end(0), word))
    for _, _, word in spots:
        value = values.get(word) if isinstance(values, dict) else None
        if value is None or value == "":
            return None
    pieces = []
    previous = 0
    for start, end, word in spots:
        value = values[word]
        pieces.append(text[previous:start])
        pieces.append(value if isinstance(value, str) else str(value))
        previous = end
    pieces.append(text[previous:])
    result = " ".join("".join(pieces).split())
    if len(result) > MAX_TEXT:
        index = result[:MAX_TEXT + 1].rfind(" ")
        result = result[:index] if index >= 0 else result[:MAX_TEXT]
    return result


def may_use(who, badges):
    """Whether the badge set is allowed to use a command whose who is given."""
    if not isinstance(badges, (set, frozenset)):
        badges = set()
    if "broadcaster" in badges:
        return True
    if who == "everyone":
        return True
    if who == "subs":
        return any(w in badges for w in ("subscriber", "founder", "vip", "moderator", "lead_moderator"))
    if who == "mods":
        return any(w in badges for w in ("moderator", "lead_moderator"))
    return False


def rank_text(rank):
    """League rank as 'Gold IV 56 LP', or 'unranked'."""
    if not isinstance(rank, dict) or not rank:
        return "unranked"
    tier = rank.get("tier")
    if not isinstance(tier, str) or not tier:
        return "unranked"
    line = tier.lower().capitalize()
    division = rank.get("division")
    if isinstance(division, str) and division and tier.lower() not in NO_DIVISION_TIERS:
        line = line + " " + division
    lp = rank.get("lp")
    return line + " " + str(lp if lp is not None else 0) + " LP"


def deadlock_rank_text(data, tiers):
    """Deadlock rank as 'Phantom 3', or 'unranked' when the rank is unknown."""
    if not isinstance(data, dict) or not isinstance(tiers, dict):
        return "unranked"
    rank = data.get("rank")
    if not _whole(rank) or rank not in tiers:
        return "unranked"
    name = str(tiers[rank])
    subrank = data.get("subrank")
    if _whole(subrank) and subrank != 0:
        return name + " " + str(subrank)
    return name


def session_text(wins, losses):
    """Session record as '7W 1L', or 'no games yet' when both are zero."""
    wins = wins if _whole(wins) else 0
    losses = losses if _whole(losses) else 0
    if wins == 0 and losses == 0:
        return "no games yet"
    return str(wins) + "W " + str(losses) + "L"


def lastgame_text(summary):
    """One-line last-game summary, or None when it cannot be shown."""
    if not isinstance(summary, dict):
        return None
    if summary.get("not_scored"):
        return None
    name = summary.get("champion") or summary.get("hero")
    if not isinstance(name, str) or not name:
        return None
    if summary.get("remake"):
        return "remake as " + name
    result = "win" if summary.get("win") else "loss"
    return result + " as " + name + " (" + str(summary.get("kills", 0)) + "/" + \
        str(summary.get("deaths", 0)) + "/" + str(summary.get("assists", 0)) + ")"


class ChatLines:
    """Counts chat line times within LINES_WINDOW seconds, thread safe, at most 1000."""

    def __init__(self):
        self._lock = threading.Lock()
        self._times = []

    def add(self, now):
        """Remember one chat line time."""
        with self._lock:
            self._times.append(now)
            if len(self._times) > 1000:
                del self._times[:len(self._times) - 1000]

    def count(self, now):
        """How many remembered times are less than LINES_WINDOW seconds old."""
        with self._lock:
            return sum(1 for time in self._times if now - time < LINES_WINDOW)


class TimerState:
    """Tracks when a channel's timed messages may be sent."""

    def __init__(self):
        self._since = None
        self._live = None
        self._timers = {}
        self._last_post = None

    def due(self, timers, live, now, lines):
        """The one timer whose turn it is right now, or None; due itself is not a post."""
        if live is None:
            return None
        if self._live is None or live != self._live:
            self._since = now
        self._live = live
        known = set()
        for timer in timers:
            if not isinstance(timer, dict) or not isinstance(timer.get("name"), str):
                continue
            known.add(timer["name"])
            if timer.get("on") is False:
                self._timers.pop(timer["name"], None)
                continue
            if timer["name"] not in self._timers:
                self._timers[timer["name"]] = dict(first=now, last=None, turn=0, skipped=None)
        for name in list(self._timers):
            if name not in known:
                del self._timers[name]
        best = None
        best_score = None
        for timer in timers:
            if not isinstance(timer, dict) or timer.get("on") is False:
                continue
            record = self._timers.get(timer.get("name"))
            if record is None:
                continue
            interval = timer.get("every") if live else timer.get("offline")
            if not _whole(interval):
                continue
            start = self._since if self._since is not None else now
            if record["first"] > start:
                start = record["first"]
            if record["last"] is not None and record["last"] > start:
                start = record["last"]
            if now - start < interval * 60:
                continue
            if not isinstance(lines, int) or lines < timer.get("lines", 0):
                continue
            if record["skipped"] is not None and now - record["skipped"] < RETRY_SECONDS:
                continue
            if self._last_post is not None and now - self._last_post < GAP_SECONDS:
                continue
            score = now - start - interval * 60
            if best is None or score > best_score:
                best = timer
                best_score = score
        return best

    def texts(self, timer):
        """All messages of a timer as (index, text), starting at the one whose turn it is."""
        messages = timer.get("messages") if isinstance(timer, dict) else None
        if not isinstance(messages, list):
            return []
        record = self._timers.get(timer.get("name")) if isinstance(timer, dict) else None
        turn = record["turn"] if record else 0
        count = len(messages)
        return [((turn + index) % count, messages[(turn + index) % count]) for index in range(count)]

    def posted(self, timer, index, now):
        """Record a post: last post time now, and the turn moves to index + 1."""
        name = timer.get("name") if isinstance(timer, dict) else None
        record = self._timers.get(name)
        if record is None:
            record = dict(first=now, last=None, turn=0, skipped=None)
            self._timers[name] = record
        record["last"] = now
        record["turn"] = index + 1
        self._last_post = now

    def skipped(self, timer, now):
        """Remember that a due message could not be filled in, for RETRY_SECONDS."""
        record = self._timers.get(timer.get("name")) if isinstance(timer, dict) else None
        if record is not None:
            record["skipped"] = now
