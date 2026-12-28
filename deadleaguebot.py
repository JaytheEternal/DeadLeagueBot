"""DeadLeagueBot: Twitch chat bot that announces League games and answers stat commands.

Run:
    python deadleaguebot.py                    normal use
    python deadleaguebot.py --dry-run          print messages instead of sending them to chat
    python deadleaguebot.py --announce-latest  announce your most recent game once at startup

Needs riot.py in the same folder, and a .env file with:
    BOT_TOKEN, BOT_NAME, CHANNEL, RIOT_API_KEY, RIOT_ID, RIOT_REGION

Optional: EXTRA_CHANNELS (comma list of more chats); per-channel riot_id / streamer / links / deadlock in channels.json;
SETTINGS_URL / SETTINGS_SYNC_KEY (settings page)

Standard library only.
"""

__version__ = "1.1"

import argparse
import json
import os
import queue
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse
from pathlib import Path

import riot
import personality
import alltime
import lp_tracker
import game_watcher
import deadlock
import twitch_auth
import botlog
import web_settings
import custom_chat
import timed_messages
import ad_breaks

# ---------------------------------------------------------------------------
# Settings you may want to change
# ---------------------------------------------------------------------------
SERVER = "irc.chat.twitch.tv"
PORT = 6697                 # SSL port
POLL_SECONDS = 60           # how often to check Riot for a finished game
DEADLOCK_POLL_SECONDS = 20  # how often to check Deadlock for a finished match
DEADLOCK_PENDING_GIVE_UP_SECONDS = 1800  # skip a pending match if details never load
RANK_WAIT_SECONDS = 30      # wait before reading rank after a ranked game
COMMAND_COOLDOWN = 10       # seconds: same command per channel, greetings per viewer
INFO_RANK_SECONDS = 120     # seconds a fetched rank text is remembered
SESSION_GAP_SECONDS = 3 * 3600  # no game for 3 h = a new session
SPECTATOR_IDLE_SECONDS = 30  # wait between Spectator calls when not in a game
SPECTATOR_INGAME_SECONDS = 5  # Spectator poll interval while in a game
SESSION_KEEP_IDS = 200     # remembered counted match ids
SEND_GAP_SECONDS = 1.1      # Twitch limit is per bot account: at most one message per 1.1 s
GREETINGS = ("hello", "hi", "gm", "gn", "lurk", "unlurk")   # cooled down per viewer
COOLDOWN_PRUNE_KEYS = 500   # prune cooldown dicts past this many keys
_last_send = None    # monotonic time of the last PRIVMSG (all channels)
SOCKET_TIMEOUT = 1.0        # lets the chat loop wake up to send queued messages
SEND_TIMEOUT = 15.0         # one send may take this long before it counts as failed
MAX_CHAT_LENGTH = 450       # Twitch's limit is 500 characters
POST_MAX_TRIES = 3          # failed posts are retried this many times before giving up
AUTH_FAILED = "auth_failed"  # returned by connect_and_authenticate when Twitch rejects the login
WATCHER_PUUID_RETRY_SECONDS = 60  # how long the spectator watcher waits before retrying get_puuid
HEARTBEAT_SECONDS = 900     # print one HEARTBEAT line every 15 min
OTHER_ACCOUNTS_POLL_SECONDS = 300  # how often the non-active accounts are checked for a new match
MODE_ORDER = ("aram", "mayhem", "arena", "deadlock", "streetbrawl")

COMMANDS = ("hello", "hi", "gm", "gn", "lurk", "unlurk", "record", "opgg", "deeplol",
            "discord", "socials", "help", "commands", "rank", "session") + tuple(riot.STAT_COMMANDS)
LP_FILE = Path(__file__).parent.resolve() / "lp_state.json"   # remembers your last rank
ALLTIME_FILE = Path(__file__).parent.resolve() / "alltime_state.json"   # all-time W/L per channel and game
TOKEN_FILE = Path(__file__).parent.resolve() / "twitch_token.json"      # Twitch OAuth token file
CHANNELS_FILE = Path(__file__).parent.resolve() / "channels.json"       # per-channel settings (links)
ALLTIME_LOCK = threading.Lock()   # one lock for the shared all-time file, used by every channel's Bot
DLB_COOLDOWN_SECONDS = 3      # one !dlb per channel per 3 seconds
RESTART_AFTER_SAVE_SECONDS = 5  # let the restart reply be sent before exit(4)
CHANNELS_LOCK = threading.Lock()   # read-modify-write of channels.json, shared by every channel's Bot
SETTINGS_LOCK = threading.RLock()
DLB_LINK_HOSTS = {"opgg": ("op.gg",), "deeplol": ("deeplol.gg",), "discord": ("discord.gg", "discord.com")}
SWITCH_NAMES = ("lolrecaps", "lolrank", "lolkda", "lolstats", "dlrecaps", "dlstats", "session", "greetings", "help")
DLB_PRESETS = { "louis": ("lolrank", "lolkda", "help") }   # what LouisGameDev's bot already answers
LOL_SWITCH = { "rank": "lolrank", "kda": "lolkda", "stats": "lolstats", "cs": "lolstats",
               "kp": "lolstats", "damage": "lolstats", "vision": "lolstats" }
DLB_USAGE = ("Usage: !dlb show | !dlb on|off <switch> | !dlb preset louis | "
             "!dlb link opgg|deeplol|discord <url>|off | !dlb account add|remove Name#TAG | "
             "!dlb steam <SteamID64 or profile link>|off")
DLB_SWITCHES = "Switches: " + ", ".join(SWITCH_NAMES) + ". Use !dlb on|off <switch>"
DLB_RIOT_ID_RE = re.compile(r"^[^#\s]{3,16}#[A-Za-z0-9]{2,5}$")


def load_channel_settings(path, channel):
    """Settings for one channel from channels.json, or {} if missing/bad. Never raises."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    entry = data.get(channel)
    return entry if isinstance(entry, dict) else {}


def privmsg_badges(line):
    """Set of badge names from the "badges" tag of a PRIVMSG line; set() for anything else. Never raises."""
    try:
        if _irc_command(line) != "PRIVMSG":
            return set()
        tags = _parse_tags(line)
        badges = set()
        for item in tags.get("badges", "").split(","):
            if item:
                badges.add(item.split("/", 1)[0])
        return badges
    except Exception:
        return set()


def save_channel_settings(path, channel, entry):
    """Replace only this channel's entry in channels.json (read-modify-write under CHANNELS_LOCK).
    Refuses a damaged/unreadable file instead of overwriting it. True on success, False on any failure. Never raises."""
    with CHANNELS_LOCK:
        try:
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
            except FileNotFoundError:
                data = {}
            except (OSError, ValueError):
                print("Not overwriting settings file: unreadable or damaged [#%s]" % channel)
                return False
            if not isinstance(data, dict):
                print("Not overwriting settings file: not a JSON object [#%s]" % channel)
                return False
            data[channel] = entry
            tmp = str(path) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
            return True
        except Exception as error:
            print("Could not save settings file: %s [#%s]" % (error, channel))
            return False


def channel_list(home, extra_text):
    """Home channel (first) plus the valid names from extra_text, lowercased, no duplicates."""
    channels = [home.strip().lstrip("#").lower()]
    if extra_text:
        for part in extra_text.split(","):
            name = part.strip().lstrip("#").lower()
            if not name:
                continue
            if not re.match(r"^[a-z0-9_]{1,25}$", name):
                print("Ignoring bad channel name in EXTRA_CHANNELS: %r" % part)
                continue
            if name not in channels:
                channels.append(name)
    return channels


# ---------------------------------------------------------------------------
# Settings from .env
# ---------------------------------------------------------------------------
def load_env(path):
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def load_auth_settings(env):
    """Twitch OAuth settings from .env first, then environment. Token file never None."""
    return {
        "client_id": env.get("TWITCH_CLIENT_ID") or os.getenv("TWITCH_CLIENT_ID") or None,
        "client_secret": env.get("TWITCH_CLIENT_SECRET") or os.getenv("TWITCH_CLIENT_SECRET") or None,
        "refresh_token": env.get("TWITCH_REFRESH_TOKEN") or os.getenv("TWITCH_REFRESH_TOKEN") or None,
        "token_file": env.get("TWITCH_TOKEN_FILE") or os.getenv("TWITCH_TOKEN_FILE") or TOKEN_FILE,
    }


def load_settings():
    env = load_env(Path(__file__).parent.resolve() / ".env")
    settings = {}
    for name in ("BOT_NAME", "CHANNEL"):
        value = env.get(name) or os.getenv(name)
        if not value:
            print("Error: %s is not set in .env or the environment." % name)
            sys.exit(1)
        settings[name] = value
    auth = load_auth_settings(env)
    token = env.get("BOT_TOKEN") or os.getenv("BOT_TOKEN")
    if token:
        if not token.lower().startswith("oauth:"):
            token = "oauth:" + token
    elif twitch_auth.load_token_file(auth["token_file"]):
        token = ""
    else:
        print("Error: BOT_TOKEN is not set in .env or the environment.")
        sys.exit(1)
    return token, settings["BOT_NAME"].lower(), settings["CHANNEL"].lower()


# ---------------------------------------------------------------------------
# The bot's brain: state, commands, and the match checker
# ---------------------------------------------------------------------------
class Bot:
    def __init__(self, bot_name, channel, dry_run=False,
                 poll_seconds=POLL_SECONDS, rank_wait=RANK_WAIT_SECONDS,
                 riot_api_key=None, riot_region="na1", streamer=None,
                 alltime_path=None, channel_settings=None,
                 deadlock_poll_seconds=DEADLOCK_POLL_SECONDS,
                 riot_id=None, league_enabled=True, lp_path=None,
                 alltime_state=None, stop_event=None, riot_ids=None, session_path=None,
                 channels_path=None):
        self.bot_name = bot_name
        self.channels_path = channels_path
        self.restart_pending = False
        self.last_dlb_at = None
        self.channel = channel
        self.dry_run = dry_run
        self.poll_seconds = poll_seconds
        self.rank_wait = rank_wait
        self.out_queue = queue.Queue()      # messages waiting to be sent to chat
        self.riot_id = riot_id
        if riot_ids and isinstance(riot_ids, list):
            self.riot_ids = list(riot_ids)
            if self.riot_id is None:
                self.riot_id = self.riot_ids[0]
        elif riot_id:
            self.riot_ids = [riot_id]
        else:
            self.riot_ids = []
        self.seen_by_account = {}   # riot id -> newest match id already known for a NON-active account
        self.last_other_check = None
        self.league_enabled = league_enabled
        self.lp_path = lp_path
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.lock = threading.Lock()
        self.last_badges = set()
        self.match_lock = threading.Lock()  # stops the watcher and the poller announcing the same match twice
        self.last_summary = None            # most recent game, for commands
        self.seen_match_id = None           # newest game we already know about
        self.last_command_at = None
        self.chat_lines = custom_chat.ChatLines()
        self.timer_state = custom_chat.TimerState()
        self.last_custom_at = {}
        self.info_rank = None
        self.riot_api_key = riot_api_key
        self.riot_region = riot_region
        self.streamer = riot.validate_streamer(streamer, channel)
        self.session_wins = 0                # Session Record: in memory only, a restart starts a new session
        self.session_losses = 0
        self.session_remakes = 0
        self.session_counted = set()         # match ids already counted, so a game is never counted twice
        self.session_last_game = None        # time.time() of the last counted game; None before any game
        self.pending_message = None          # a chat message that failed to send; it is retried first
        self.post_failures = {}              # (game, match_id) -> failed post try count
        self.picker = personality.LinePicker()  # picks the chat flavour lines
        self.session_streak = 0              # +n = n wins in a row, -n = n losses in a row
        self.mode_sessions = {}   # "aram"/"mayhem"/"arena"/"deadlock" -> {"wins": 0, "losses": 0, "remakes": 0, "streak": 0}
        self.last_heartbeat = time.time()    # track time since last HEARTBEAT line
        self.last_spectator_kind = None
        self.last_match_poll = None
        self.alltime_path = alltime_path
        if alltime_state is not None:
            self.alltime = alltime_state
        elif alltime_path is None:
            self.alltime = {}
        else:
            self.alltime = alltime.load_alltime(alltime_path)
        self.channel_settings = channel_settings if channel_settings is not None else {}
        # Deadlock
        self.deadlock_poll_seconds = deadlock_poll_seconds
        self.deadlock_gap = deadlock_poll_seconds
        self.seen_deadlock_match_id = None
        self.last_deadlock_summary = None
        self.last_game_kind = None
        self.deadlock_enabled = False
        try:
            settings = self.channel_settings if isinstance(self.channel_settings, dict) else {}
            dl = settings.get("deadlock")
            if isinstance(dl, dict):
                deadlock.to_account_id(dl.get("steam_id"))
                self.deadlock_enabled = True
        except Exception:
            self.deadlock_enabled = False
        self.deadlock_heroes = {}
        self.deadlock_lock = threading.Lock()
        self.last_deadlock_poll = None
        self.deadlock_pending_match_id = None
        self.deadlock_pending_since = None
        self.session_path = session_path
        if session_path is not None:
            self._load_session()

    def _puuid(self):
        """PUUID of this channel's League player."""
        riot_id = getattr(self, "riot_id", None)
        return riot.get_puuid(riot_id) if riot_id else riot.get_puuid()

    def _multi(self):
        """True when this channel has more than one Riot account."""
        return len(getattr(self, "riot_ids", None) or []) > 1

    def _mention(self):
        """The name used in the post's streamer tag, WITHOUT the "@"."""
        streamer = getattr(self, "streamer", "")
        if not self._multi():
            return streamer
        return "%s (%s)" % (streamer, getattr(self, "riot_id", None))

    def _lp_file(self):
        """Path of this channel's last-rank file."""
        lp_path = getattr(self, "lp_path", None)
        path = lp_path if lp_path is not None else str(LP_FILE)
        if not self._multi():
            return path
        account = re.sub(r"[^a-z0-9]+", "_", self.riot_id.lower()).strip("_")
        base = path[:-5] if path.endswith(".json") else path
        return base + "__" + account + ".json"

    def _tag(self):
        """Log-line suffix naming this Bot's channel, or "" when there is no channel."""
        channel = getattr(self, "channel", None)
        return " [#%s]" % channel if channel else ""

    # -- output -------------------------------------------------------------
    def say(self, text, reply_to=None):
        """The only way the bot talks. Chat messages go through the queue."""
        text = " ".join(str(text).split())[:MAX_CHAT_LENGTH]
        if not text:
            return
        if self.dry_run:
            shown = ("@reply-parent-msg-id=" + reply_to + " " + text) if reply_to else text
            prefix = "DRY-RUN (reply): " if reply_to else "DRY-RUN: "
            print((prefix + shown).encode("ascii", "backslashreplace").decode("ascii"))
        else:
            self.out_queue.put((text, reply_to))

    # -- remembered game ----------------------------------------------------
    def remember(self, summary):
        with self.lock:
            self.last_summary = summary
            self.last_game_kind = "league"

    def switch_on(self, name):
        """True unless channel_settings['switches'][name] is the boolean False; never raises."""
        settings = getattr(self, "channel_settings", None) or {}
        switches = settings.get("switches")
        if not isinstance(switches, dict):
            return True
        return switches.get(name) is not False

    def _say_if(self, switch, text, reply_to=None):
        if self.switch_on(switch):
            self.say(text, reply_to=reply_to)

    def _use_deadlock(self, name="rank"):
        if not self.deadlock_enabled:
            return False
        if not self.league_enabled:
            return True
        with self.lock:
            if self.last_game_kind == "deadlock":
                return True
            if self.last_game_kind is None and self.switch_on("dlstats") \
                    and not self.switch_on(LOL_SWITCH.get(name, name)):
                return True
            return False

    def get_last_summary(self):
        with self.lock:
            summary = self.last_summary
        if summary is not None:
            return summary
        puuid = self._puuid()
        match_id = riot.get_latest_match_id(puuid)
        if not match_id:
            raise riot.RiotError("No recent matches found")
        summary = riot.get_match_summary(match_id, puuid)
        self.remember(summary)
        return summary

    def _links(self):
        """channel_settings['links'] as a dict; a damaged/non-dict value becomes {}."""
        settings = getattr(self, "channel_settings", None) or {}
        links = settings.get("links")
        return links if isinstance(links, dict) else {}

    def _socials(self):
        """Stored socials with the home Discord address, or [] when nothing is saved."""
        settings = getattr(self, "channel_settings", None) or {}
        if "socials" in settings:
            return custom_chat.socials_of(settings)
        return []

    def _custom_command(self, user, name, now, msg_id, badges):
        """A saved command named name: (handled, worker); worker is the Thread when the lookup runs in one."""
        settings = getattr(self, "channel_settings", None) or {}
        items = custom_chat.check_commands(settings.get("commands")) or []
        item = None
        for saved in items:
            if saved["name"] == name:
                item = saved
                break
        if item is None:
            return False, None
        if user in custom_chat.OTHER_BOTS:
            return True, None               # two bots must not answer each other for ever
        if now is None:
            now = time.monotonic()
        if badges is None:
            badges = getattr(self, "last_badges", None) or set()
        if not custom_chat.may_use(item["who"], badges):
            return True, None               # silent, and no cooldown starts
        last_custom_at = getattr(self, "last_custom_at", None)
        if last_custom_at is None:
            last_custom_at = {}
            self.last_custom_at = last_custom_at
        last = last_custom_at.get(name)
        if last is not None and now - last < item["cooldown"]:
            return True, None               # cooling down: ignore silently
        last_custom_at[name] = now
        reply = item["reply"]
        needs = custom_chat.needs(reply)
        if "rank" in needs or "lastgame" in needs:
            worker = threading.Thread(target=self._answer_custom, args=(reply, msg_id), daemon=True)
            worker.start()
            return True, worker
        self._answer_custom(reply, msg_id)
        return True, None

    def _answer_custom(self, reply, msg_id):
        """Fill the saved reply and say it; a word that failed to fetch is an error line."""
        text = custom_chat.fill(reply, self._chat_info(custom_chat.needs(reply)))
        if text is None:
            text = "Couldn't fetch that right now."
        self.say(text, reply_to=msg_id)

    def _chat_info(self, words):
        """word -> text or None, only for the words asked for; an error is None for that word."""
        values = {}
        for word in words:
            try:
                values[word] = self._info_word(word)
            except Exception as exc:
                print("Info {" + word + "} failed: " + type(exc).__name__ + self._tag())
                values[word] = None
        return values

    def _info_word(self, word):
        if word == "socials":
            return self._info_socials()
        if word == "session":
            return self._info_session()
        if word == "rank":
            return self._info_rank()
        if word == "lastgame":
            return self._info_lastgame()
        return None

    def _info_socials(self):
        settings = getattr(self, "channel_settings", None) or {}
        return custom_chat.socials_line(custom_chat.socials_of(settings))

    def _info_session(self):
        with self.lock:
            self._expire_session(time.time())
            wins = self.session_wins
            losses = self.session_losses
            for mode in self.mode_sessions.values():
                if isinstance(mode, dict):
                    if isinstance(mode.get("wins"), int):
                        wins += mode["wins"]
                    if isinstance(mode.get("losses"), int):
                        losses += mode["losses"]
        return custom_chat.session_text(wins, losses)

    def _info_rank(self):
        if self._use_deadlock("rank"):
            source = "deadlock"
        elif self.league_enabled:
            source = "league"
        else:
            return None
        now = time.monotonic()
        cached = getattr(self, "info_rank", None)
        if isinstance(cached, tuple) and len(cached) == 3 and cached[0] == source \
                and now - cached[1] < INFO_RANK_SECONDS:
            return cached[2]
        if source == "deadlock":
            account = deadlock.to_account_id(self.channel_settings["deadlock"]["steam_id"])
            text = custom_chat.deadlock_rank_text(deadlock.get_rank(account), deadlock.DEADLOCK_TIERS)
        else:
            text = custom_chat.rank_text(riot.get_ranked_solo(self._puuid()))
        if text:
            self.info_rank = (source, now, text)  # failures are not remembered
        return text

    def _info_lastgame(self):
        if self._use_deadlock("rank"):
            with self.lock:
                summary = self.last_deadlock_summary
            return custom_chat.lastgame_text(summary)
        if self.league_enabled:
            return custom_chat.lastgame_text(self.get_last_summary())
        return None

    def has_timers(self):
        """True when a saved timer is on."""
        settings = getattr(self, "channel_settings", None) or {}
        timers = custom_chat.check_timers(settings.get("timers"))
        if not timers:
            return False
        return any(timer.get("on") is True for timer in timers)

    def run_timers(self, live, now):
        """Post the one timed message that is due, if any; no reply id, then stop."""
        settings = getattr(self, "channel_settings", None) or {}
        timers = custom_chat.check_timers(settings.get("timers")) or []
        chat_lines = getattr(self, "chat_lines", None)
        lines = chat_lines.count(now) if chat_lines is not None else 0
        timer = self.timer_state.due(timers, live, now, lines)
        if timer is None:
            return None
        for index, text in self.timer_state.texts(timer):
            filled = custom_chat.fill(text, self._chat_info(custom_chat.needs(text)))
            if filled is None:
                continue
            self.say(filled)
            self.timer_state.posted(timer, index, now)
            print("Timed message posted: " + timer["name"] + self._tag())
            return None
        self.timer_state.skipped(timer, now)
        return None

    def post_ad(self, kind, seconds):
        """Post the ad break message of kind, if it is on; another kind or off says nothing."""
        if kind not in ("start", "end"):
            return
        settings = getattr(self, "channel_settings", None) or {}
        item = ad_breaks.ads_of(settings)[kind]
        if item["on"] is False:
            return
        line = ad_breaks.with_length(item["text"], seconds)
        text = custom_chat.fill(line, self._chat_info(custom_chat.needs(line)))
        if text is None:
            print("Ad break message skipped: info missing" + self._tag())
            return
        self.say(text)
        print("Ad break message posted: " + kind + self._tag())

    # -- chat commands ------------------------------------------------------
    def handle_chat(self, user, text, now=None, msg_id=None, badges=None):
        """Called for every chat message. Returns the worker thread, if one started."""
        if user == self.bot_name:
            return None
        chat_lines = getattr(self, "chat_lines", None)
        if chat_lines is not None and user not in custom_chat.OTHER_BOTS:
            chat_lines.add(now if now is not None else time.monotonic())
        parts = text.strip().split()
        if not parts or not parts[0].startswith("!"):
            return None
        name = parts[0][1:].lower()
        if name == "dlb":
            now = time.monotonic() if now is None else now
            if badges is None:
                badges = getattr(self, "last_badges", None) or set()
            with SETTINGS_LOCK:
                self._handle_dlb(parts[1:], badges, now, msg_id)
            return None
        handled, worker = self._custom_command(user, name, now, msg_id, badges)
        if handled:
            return worker
        if name not in COMMANDS:
            return None
        if not self.league_enabled and not self.deadlock_enabled and (name == "rank" or name in riot.STAT_COMMANDS):
            return None
        if name in ("hello", "hi", "gm", "gn", "lurk", "unlurk") and not self.switch_on("greetings"):
            return None
        if name in ("session", "record") and not self.switch_on("session"):
            return None
        if name in ("help", "commands") and not self.switch_on("help"):
            return None
        if name == "rank" or name in riot.STAT_COMMANDS:
            if self._use_deadlock(name):
                if not self.switch_on("dlstats"):
                    return None
            elif not self.switch_on(LOL_SWITCH.get(name, name)):
                return None
        if name == "socials":
            if not self._socials():
                return None
        elif name in ("opgg", "deeplol", "discord"):
            whole_line = name == "discord" \
                and (getattr(self, "channel_settings", None) or {}).get("discordall") is True \
                and self._socials()
            if not whole_line and not self._links().get(name):
                return None
        now = time.monotonic() if now is None else now
        if name in GREETINGS:
            table = getattr(self, "last_greeting_by_user", None)
            if table is None:
                table = {}
                self.last_greeting_by_user = table
            key = user
        else:
            table = getattr(self, "last_command_by_name", None)
            if table is None:
                table = {}
                self.last_command_by_name = table
            key = "help" if name == "commands" else name
        last = table.get(key)
        if last is not None and now - last < COMMAND_COOLDOWN:
            return None                      # cooling down: ignore silently
        table[key] = now
        self.last_command_at = now
        if len(table) > COOLDOWN_PRUNE_KEYS:
            for k in [k for k, v in table.items() if v < now - 60]:
                del table[k]
        if name == "hello":
            self.say(self.picker.pick("HELLO", personality.HELLO), reply_to=msg_id)
            return None
        POOL = {"hi": "HI", "gm": "GM", "gn": "GN", "lurk": "LURK", "unlurk": "UNLURK"}
        if name in POOL:
            self.say(self.picker.pick(POOL[name], getattr(personality, POOL[name])), reply_to=msg_id)
            return None
        if name == "socials":
            self.say(custom_chat.socials_line(self._socials()), reply_to=msg_id)
            return None
        if name == "discord" \
                and (getattr(self, "channel_settings", None) or {}).get("discordall") is True \
                and self._socials():
            self.say(custom_chat.socials_line(self._socials()), reply_to=msg_id)
            return None
        if name in ("opgg", "deeplol", "discord"):
            self.say(self._links()[name], reply_to=msg_id)
            return None
        if name in ("help", "commands"):
            visible = ["hello", "hi", "gm", "gn", "lurk", "unlurk"] if self.switch_on("greetings") else []
            rank_ok = (self.league_enabled and self.switch_on("lolrank")) or (self.deadlock_enabled and self.switch_on("dlstats"))
            if rank_ok:
                visible.append("rank")
            if self.switch_on("session"):
                visible += ["session", "record"]
            for cmd in riot.STAT_COMMANDS:
                if (self.league_enabled and self.switch_on(LOL_SWITCH.get(cmd, cmd))) or \
                        (self.deadlock_enabled and self.switch_on("dlstats")):
                    visible.append(cmd)
            links = self._links()
            socials = self._socials()
            discordall = (getattr(self, "channel_settings", None) or {}).get("discordall") is True
            for name2 in ("opgg", "deeplol", "discord"):
                if links.get(name2) or (name2 == "discord" and discordall and socials):
                    visible.append(name2)
            if socials:
                visible.append("socials")
            saved = custom_chat.check_commands((getattr(self, "channel_settings", None) or {}).get("commands")) or []
            for item in saved:
                if item["who"] == "everyone" and item["name"] not in visible:
                    if len("Commands: " + " ".join("!" + c for c in visible) + " !" + item["name"]) > MAX_CHAT_LENGTH:
                        break
                    visible.append(item["name"])
            self.say("Commands: " + " ".join("!" + c for c in visible), reply_to=msg_id)
            return None
        worker = threading.Thread(target=self._command_worker, args=(name, msg_id), daemon=True)
        worker.start()
        worker.join()  # wait for the worker to complete so the message is queued
        return worker

    # -- !dlb streamer settings ---------------------------------------------
    def request_restart(self):
        """Schedule ONE restart: a daemon thread waits RESTART_AFTER_SAVE_SECONDS, prints, then exit(4)."""
        if self.restart_pending:
            return
        self.restart_pending = True

        def _run():
            time.sleep(RESTART_AFTER_SAVE_SECONDS)
            print("Restarting to apply new settings [#%s]" % self.channel)
            os._exit(4)

        threading.Thread(target=_run, daemon=True).start()

    # -- settings page -------------------------------------------------------
    def web_report(self):
        """Four-key report of this bot's settings for the settings page, under SETTINGS_LOCK."""
        with SETTINGS_LOCK:
            return web_settings.report(self.channel_settings, self.riot_ids, self.riot_id)

    def apply_web_edit(self, field, value):
        """Apply one edit from the settings page. Returns (ok, reason); nothing is said in chat."""
        with SETTINGS_LOCK:
            if self.channels_path is None:
                return (False, "not_saved")
            ok, reason, new_entry, restart = web_settings.plan_edit(
                self.channel_settings, self.riot_ids, self.riot_id, field, value, self._dlb_url_ok)
            if not ok:
                return (False, reason)
            if new_entry == self.channel_settings:
                return (True, None)
            if not save_channel_settings(self.channels_path, self.channel, new_entry):
                return (False, "not_saved")
            self.channel_settings = new_entry
            if field == "accounts":
                self.riot_ids = list(new_entry["riot_ids"])
                self.riot_id = new_entry["riot_id"]
            print("Settings changed on the page: %s [#%s]" % (field, self.channel))
            if restart:
                self.request_restart()
            return (True, None)

    def _dlb_help(self, msg_id):
        self.say(DLB_USAGE, reply_to=msg_id)

    @staticmethod
    def _dlb_url_ok(name, url):
        if not url.startswith("https://") or len(url) > 200 or any(c.isspace() for c in url):
            return False
        try:
            host = urllib.parse.urlsplit(url).hostname
        except ValueError:
            return False
        if not host:
            return False
        host = host.lower()
        return any(host == h or host.endswith("." + h) for h in DLB_LINK_HOSTS.get(name, ()))

    def _dlb_switch(self, sub, args, msg_id):
        if len(args) < 2:
            self.say(DLB_SWITCHES, reply_to=msg_id)
            return
        name = args[1].lower()
        if name not in SWITCH_NAMES:
            self.say(DLB_SWITCHES, reply_to=msg_id)
            return
        entry = dict(self.channel_settings)
        switches = entry.get("switches")
        switches = dict(switches) if isinstance(switches, dict) else {}
        if sub == "off":
            switches[name] = False
            entry["switches"] = switches
        else:
            switches.pop(name, None)
            if switches:
                entry["switches"] = switches
            else:
                entry.pop("switches", None)
        if not save_channel_settings(self.channels_path, self.channel, entry):
            self.say("Not saved: settings file is damaged", reply_to=msg_id)
            return
        if switches:
            self.channel_settings["switches"] = switches
        else:
            self.channel_settings.pop("switches", None)
        word = "off" if sub == "off" else "on"
        print("Settings changed by %s: %s %s [#%s]" % (self.channel, name, word, self.channel))
        self.say("Saved: %s is now %s." % (name, word), reply_to=msg_id)

    def _dlb_preset(self, args, msg_id):
        if not args:
            self._dlb_help(msg_id)
            return
        preset = DLB_PRESETS.get(args[0].lower())
        if not preset:
            self._dlb_help(msg_id)
            return
        entry = dict(self.channel_settings)
        switches = entry.get("switches")
        switches = dict(switches) if isinstance(switches, dict) else {}
        for name in preset:
            switches[name] = False
        entry["switches"] = switches
        if not save_channel_settings(self.channels_path, self.channel, entry):
            self.say("Not saved: settings file is damaged", reply_to=msg_id)
            return
        self.channel_settings["switches"] = switches
        print("Settings changed by %s: preset %s off [#%s]" % (self.channel, args[0].lower(), self.channel))
        self.say("Saved: %s preset turned off %s." % (args[0].lower(), ", ".join(preset)), reply_to=msg_id)

    def _handle_dlb(self, args, badges, now, msg_id):
        """!dlb subcommands. Broadcaster only; one use per channel per DLB_COOLDOWN_SECONDS."""
        if "broadcaster" not in badges:
            return                                    # not the streamer: ignore silently
        if self.last_dlb_at is not None and now - self.last_dlb_at < DLB_COOLDOWN_SECONDS:
            return                                    # cooling down: ignore silently
        self.last_dlb_at = now
        if self.channels_path is None:
            self.say("Settings can't be changed here.", reply_to=msg_id)
            return
        if not args:
            self._dlb_help(msg_id)
            return
        sub = args[0].lower()
        if sub == "show":
            ids = self.riot_ids if self.riot_ids else []
            if not ids:
                riot_id = self.channel_settings.get("riot_id")
                ids = [riot_id] if isinstance(riot_id, str) and riot_id else []
            accounts = ", ".join(ids) if ids else "-"
            links = self._links()
            def shown(key):
                value = links.get(key)
                return value if isinstance(value, str) and value else "-"
            dl = self.channel_settings.get("deadlock")
            deadlock_id = "-"
            if isinstance(dl, dict):
                try:
                    deadlock_id = str(deadlock.to_account_id(dl.get("steam_id")))
                except Exception:
                    deadlock_id = "-"
            text = ("Settings: accounts: %s | opgg: %s | deeplol: %s | discord: %s | deadlock: %s"
                    % (accounts, shown("opgg"), shown("deeplol"), shown("discord"), deadlock_id))
            off = [n for n in SWITCH_NAMES if not self.switch_on(n)]
            if off:
                text += " | off: " + ", ".join(off)
            self.say(text, reply_to=msg_id)
            return
        if sub == "on" or sub == "off":
            self._dlb_switch(sub, args, msg_id)
            return
        if sub == "preset":
            self._dlb_preset(args[1:], msg_id)
            return
        if sub == "link":
            self._dlb_link(args[1:], msg_id)
            return
        if sub == "account":
            self._dlb_account(args[1:], msg_id)
            return
        if sub == "steam":
            self._dlb_steam(args[1:], msg_id)
            return
        self._dlb_help(msg_id)

    def _dlb_link(self, args, msg_id):
        if len(args) < 2 or args[0].lower() not in DLB_LINK_HOSTS:
            self._dlb_help(msg_id)
            return
        name = args[0].lower()
        value = " ".join(args[1:])
        links = dict(self._links())
        entry = dict(self.channel_settings)
        if value.lower() == "off":
            if name not in links:
                self.say("Removed !%s." % name, reply_to=msg_id)   # nothing to remove, still confirm
                return
            links.pop(name, None)
            entry["links"] = links
            if not save_channel_settings(self.channels_path, self.channel, entry):
                self.say("Not saved: settings file is damaged", reply_to=msg_id)
                return
            self.channel_settings["links"] = links
            print("Settings changed by %s: removed link !%s [#%s]" % (self.channel, name, self.channel))
            self.say("Removed !%s." % name, reply_to=msg_id)
            return
        if not self._dlb_url_ok(name, value):
            self.say("Not saved: only https links to op.gg, deeplol.gg or discord are allowed", reply_to=msg_id)
            return
        links[name] = value
        entry["links"] = links
        if not save_channel_settings(self.channels_path, self.channel, entry):
            self.say("Not saved: settings file is damaged", reply_to=msg_id)
            return
        self.channel_settings["links"] = links
        print("Settings changed by %s: link !%s = %s [#%s]" % (self.channel, name, value, self.channel))
        self.say("Saved: !%s now links %s" % (name, value), reply_to=msg_id)

    def _dlb_account(self, args, msg_id):
        if len(args) < 2 or args[0].lower() not in ("add", "remove"):
            self._dlb_help(msg_id)
            return
        action = args[0].lower()
        value = " ".join(args[1:])
        if not DLB_RIOT_ID_RE.match(value):
            self.say("Not saved: Riot ID must look like Name#TAG", reply_to=msg_id)
            return
        ids = list(self.riot_ids) if self.riot_ids else []
        low = {i.lower(): i for i in ids}
        if action == "add":
            if value.lower() in low:
                self.say("Not saved: already in the account list.", reply_to=msg_id)
                return
            if len(ids) >= 5:
                self.say("Not saved: at most 5 accounts.", reply_to=msg_id)
                return
            new_ids = ids + [value]
        else:
            if value.lower() not in low:
                self.say("Not saved: not in the account list.", reply_to=msg_id)
                return
            if len(ids) <= 1:
                self.say("Can't remove the last account.", reply_to=msg_id)
                return
            new_ids = [i for i in ids if i.lower() != value.lower()]
        entry = dict(self.channel_settings)
        entry["riot_ids"] = list(new_ids)
        new_riot_id = self.riot_id
        if self.riot_id is not None and value.lower() == self.riot_id.lower() and action == "remove" and new_ids:
            new_riot_id = new_ids[0]
        entry["riot_id"] = new_riot_id
        if not save_channel_settings(self.channels_path, self.channel, entry):
            self.say("Not saved: settings file is damaged", reply_to=msg_id)
            return
        self.riot_ids = list(new_ids)
        self.riot_id = new_riot_id
        self.channel_settings["riot_ids"] = list(new_ids)
        self.channel_settings["riot_id"] = new_riot_id
        print("Settings changed by %s: account %s %s [#%s]"
              % (self.channel, action, value, self.channel))
        self.say("Saved. Restarting in a few seconds to track the new account list.", reply_to=msg_id)
        self.request_restart()

    def _dlb_steam(self, args, msg_id):
        if not args:
            self._dlb_help(msg_id)
            return
        if args[0].lower() == "off":
            entry = dict(self.channel_settings)
            if "deadlock" not in entry:
                self.say("Removed Deadlock account.", reply_to=msg_id)   # nothing to remove, no restart
                return
            entry.pop("deadlock", None)
            if not save_channel_settings(self.channels_path, self.channel, entry):
                self.say("Not saved: settings file is damaged", reply_to=msg_id)
                return
            self.channel_settings.pop("deadlock", None)
            self.say("Removed Deadlock account. Restarting in a few seconds.", reply_to=msg_id)
            self.request_restart()
            return
        value = " ".join(args)
        acc = deadlock.parse_steam_input(value)
        if acc is None:
            self.say("Not saved: use your SteamID64 or a steamcommunity.com/profiles/... link", reply_to=msg_id)
            return
        entry = dict(self.channel_settings)
        entry["deadlock"] = {"steam_id": str(acc)}
        if not save_channel_settings(self.channels_path, self.channel, entry):
            self.say("Not saved: settings file is damaged", reply_to=msg_id)
            return
        self.channel_settings["deadlock"] = {"steam_id": str(acc)}
        print("Settings changed by %s: deadlock account %s [#%s]" % (self.channel, acc, self.channel))
        self.say("Saved. Restarting in a few seconds to track Deadlock.", reply_to=msg_id)
        self.request_restart()

    def _command_worker(self, name, msg_id=None):
        try:
            if name == "rank":
                if self._use_deadlock(name):
                    acc = deadlock.to_account_id(self.channel_settings["deadlock"]["steam_id"])
                    data = deadlock.get_rank(acc)
                    try:
                        history = deadlock.get_match_history(acc)
                    except Exception:
                        history = None
                    try:
                        season = deadlock.get_current_season()
                    except Exception:
                        season = None
                    self.say(deadlock.format_deadlock_rank(data, history, season), reply_to=msg_id)
                else:
                    rank = riot.get_ranked_solo(self._puuid())
                    cutoffs = {}
                    pos = None
                    if rank and rank.get("tier") in ("MASTER", "GRANDMASTER", "CHALLENGER"):
                        try:
                            ladder = riot.get_apex_ladder()
                            cutoffs = ladder
                            me = self._puuid()
                            pos = next((i + 1 for i, e in enumerate(ladder.get("entries") or []) if e[1] == me), None)
                        except Exception:
                            cutoffs, pos = {}, None
                    target = riot.next_target(rank, cutoffs) if rank else None
                    gain = lp_tracker.average_gain(self._lp_file())
                    self.say(riot.format_full_rank(rank, target, gain, pos), reply_to=msg_id)
            elif name == "record":
                wins, losses = alltime.totals(self.alltime, self.channel, "league")
                parts = [alltime.format_alltime(wins, losses, "league")]
                for g in MODE_ORDER:
                    wins, losses = alltime.totals(self.alltime, self.channel, g)
                    if wins or losses:
                        parts.append(alltime.format_alltime(wins, losses, g))
                self.say(" · ".join(parts), reply_to=msg_id)
            elif name == "session":
                with self.lock:
                    self._expire_session(time.time())
                lines = []
                if self.session_wins or self.session_losses or self.session_remakes:
                    lines.append(riot.format_session_record(self.session_wins, self.session_losses, self.session_remakes))
                for m in MODE_ORDER:
                    t = self.mode_sessions.get(m)
                    if t and (t["wins"] or t["losses"] or t["remakes"]):
                        lines.append(riot.format_session_record(t["wins"], t["losses"], t["remakes"], m))
                if not lines:
                    lines = ["🐲 Session Record: 👑%dW 💀%dL · no games yet" % (self.session_wins, self.session_losses)]
                wins, losses = alltime.totals(self.alltime, self.channel, "league")
                text = " · ".join(lines) + " · " + alltime.format_alltime(wins, losses, "league")
                self.say(text, reply_to=msg_id)
            else:
                if self._use_deadlock(name):
                    with self.lock:
                        summary = self.last_deadlock_summary
                    if summary is None:
                        self.say("No Deadlock game yet this session.", reply_to=msg_id)
                    else:
                        self.say(deadlock.format_deadlock_stat(summary, name), reply_to=msg_id)
                    return
                summary = self.get_last_summary()
                text = riot.format_stat(summary, name)
                tail = personality.stat_tail_pool(summary, name)
                if tail:
                    text += " \u00b7 " + self.picker.pick(tail, personality.POOLS[tail])
                self.say(text, reply_to=msg_id)
        except Exception as error:
            print("Command !%s failed: %s" % (name, error) + self._tag())
            self.say("Couldn't fetch that right now.", reply_to=msg_id)

    def _record_gain(self, old_rank, new_rank, win):
        """Record the LP gain of a ranked solo win (1..60 LP) for !rank averaging."""
        try:
            if not win or not isinstance(old_rank, dict) or not isinstance(new_rank, dict):
                return
            old_w = old_rank.get("wins")
            new_w = new_rank.get("wins")
            old_l = old_rank.get("losses")
            new_l = new_rank.get("losses")
            if (isinstance(old_w, int) and isinstance(new_w, int)
                    and isinstance(old_l, int) and isinstance(new_l, int)
                    and (new_w + new_l) - (old_w + old_l) != 1):
                return
            gain = lp_tracker.rank_points(new_rank) - lp_tracker.rank_points(old_rank)
            if 1 <= gain <= 60:
                lp_tracker.record_gain(self._lp_file(), gain)
        except Exception as error:
            print("Could not record gain: %s" % error + self._tag())

    # -- announcing finished games -----------------------------------------
    def announce(self, summary, wait_for_rank, msg_id=None):
        if summary["remake"]:
            self._say_if("lolrecaps", riot.format_remake(summary, tail=self.picker.pick("REMAKE", personality.REMAKE)), reply_to=msg_id)
            return
        rank = None
        change_text = ""
        rank_kind = None
        if summary["queue_id"] == riot.RANKED_SOLO_QUEUE_ID:
            old_rank = lp_tracker.load_last_rank(self._lp_file())
            try:
                if wait_for_rank:
                    rank = self._read_rank_after_game(old_rank)
                else:
                    rank = riot.get_ranked_solo(self._puuid())
                if rank and wait_for_rank:
                    self._record_gain(old_rank, rank, summary.get("win"))
                    change_text = lp_tracker.describe_change(old_rank, rank)
                    rank_kind = lp_tracker.rank_change_kind(old_rank, rank)
                    lp_tracker.save_last_rank(self._lp_file(), rank)
            except Exception as error:
                print("Could not read rank: %s" % error + self._tag())
        text = riot.format_post_game(summary, rank)
        if change_text:
            text += " \u00b7 " + change_text
        if rank_kind:
            text += " \u00b7 " + self.picker.pick(rank_kind, personality.POOLS[rank_kind])
        pool_name = personality.egg_pool(summary) or personality.reaction_pool(summary)
        text += " \u00b7 " + self.picker.pick(pool_name, personality.POOLS[pool_name])
        if self.picker.rare():
            text += " \u00b7 " + self.picker.pick("RARE_EGG", personality.RARE_EGG)
        pool = "STREAMER_WIN" if summary["win"] else "STREAMER_LOSS"
        line = self.picker.pick(pool, personality.POOLS[pool]).replace("{s}", "@" + self._mention())
        line = riot.format_post_game_with_length_rule(line, text, MAX_CHAT_LENGTH, self._mention())
        text = line + " \u00b7 " + text
        self._say_if("lolrecaps", text, reply_to=msg_id)

    def announce_deadlock(self, summary, msg_id=None):
        if summary.get("not_scored"):
            self._say_if("dlrecaps", deadlock.format_deadlock_post_game(summary), reply_to=msg_id)
            return
        text = deadlock.format_deadlock_post_game(summary)
        pool_name = personality.egg_pool(summary) or ("DL_WIN" if summary["win"] else "DL_LOSS")
        text += " \u00b7 " + self.picker.pick(pool_name, personality.POOLS[pool_name])
        if self.picker.rare():
            text += " \u00b7 " + self.picker.pick("RARE_EGG", personality.RARE_EGG)
        pool = "STREAMER_WIN" if summary["win"] else "STREAMER_LOSS"
        line = self.picker.pick(pool, personality.POOLS[pool]).replace("{s}", "@" + self.streamer)
        line = riot.format_post_game_with_length_rule(line, text, MAX_CHAT_LENGTH, self.streamer)
        text = line + " \u00b7 " + text
        self._say_if("dlrecaps", text, reply_to=msg_id)

    def _expire_session(self, now):
        """Reset the tallies when no counted game happened for SESSION_GAP_SECONDS. Caller holds self.lock."""
        if self.session_last_game is None:
            return False
        if now - self.session_last_game < SESSION_GAP_SECONDS:
            return False
        self.session_wins = 0
        self.session_losses = 0
        self.session_remakes = 0
        self.session_streak = 0
        self.mode_sessions = {}
        print("Session reset: no game for 3+ hours" + self._tag())
        return True

    def record_session(self, summary, msg_id=None, game="league", now=None):
        """Count one live-announced game in the Session Record. Returns the record line, or None if this match was already counted."""
        if now is None:
            now = time.time()
        with self.lock:
            if summary["match_id"] in self.session_counted:
                return None
            self._expire_session(now)
            self.session_last_game = now
            self.session_counted.add(summary["match_id"])
            self._last_counted_id = summary["match_id"]
            if game == "deadlock":
                mode = "streetbrawl" if summary.get("game_mode") == 4 else "deadlock"
            else:
                mode = summary.get("mode", "league")
            if summary.get("remake") or summary.get("not_scored"):
                result = "remake"
            elif summary["win"]:
                result = "win"
            else:
                result = "loss"
            if mode == "league":
                old_streak = self.session_streak
                if result == "remake":
                    self.session_remakes += 1
                elif result == "win":
                    self.session_wins += 1
                else:
                    self.session_losses += 1
                self.session_streak = personality.streak_after(old_streak, result)
                tally_w, tally_l, tally_r = self.session_wins, self.session_losses, self.session_remakes
                new_streak = self.session_streak
            else:
                tally = self.mode_sessions.setdefault(mode, {"wins": 0, "losses": 0, "remakes": 0, "streak": 0})
                old_streak = tally["streak"]
                if result == "remake":
                    tally["remakes"] += 1
                elif result == "win":
                    tally["wins"] += 1
                else:
                    tally["losses"] += 1
                tally["streak"] = personality.streak_after(old_streak, result)
                tally_w, tally_l, tally_r = tally["wins"], tally["losses"], tally["remakes"]
                new_streak = tally["streak"]
            with ALLTIME_LOCK:
                if alltime.record_game(self.alltime, self.channel, mode, summary["match_id"], result):
                    if self.alltime_path is not None:
                        try:
                            alltime.save_alltime(self.alltime_path, self.alltime)
                        except OSError as error:
                            print("All-time save error: %s" % error + self._tag())
            text = riot.format_session_record(tally_w, tally_l, tally_r, mode)
            streak = personality.streak_pool(old_streak, new_streak)
            if streak and not (summary.get("remake") or summary.get("not_scored")):
                name, n = streak
                text += " \u00b7 " + self.picker.pick(name, personality.POOLS[name]).replace("{n}", str(n))
            self._save_session()
            return text

    def _session_data(self):
        """The session record as a JSON-ready dict, including the counted ids."""
        ids = set(self.session_counted)
        last = getattr(self, "_last_counted_id", None)
        if last is None:
            counted = sorted(ids, key=str)[-SESSION_KEEP_IDS:]
        else:
            counted = sorted(ids - {last}, key=str)[-(SESSION_KEEP_IDS - 1):] + [last]
        return {
            "wins": self.session_wins,
            "losses": self.session_losses,
            "remakes": self.session_remakes,
            "streak": self.session_streak,
            "mode_sessions": self.mode_sessions,
            "counted": counted,
            "last_game_time": time.time(),
        }

    def _save_session(self):
        """Write the session record atomically. Never raises."""
        if getattr(self, "session_path", None) is None:
            return
        tmp = self.session_path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._session_data(), f)
            os.replace(tmp, self.session_path)
        except Exception as error:
            print("Session save error: %s" % error + self._tag())

    def _load_session(self, now=None):
        """Restore the session record if the file is valid and fresh. Never raises."""
        if now is None:
            now = time.time()
        path = getattr(self, "session_path", None)
        if path is None or not os.path.isfile(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            print("Session file unreadable, starting a fresh session" + self._tag())
            return
        try:
            ok = isinstance(data, dict)
            counts = {}
            for key in ("wins", "losses", "remakes", "streak"):
                value = data.get(key) if ok else None
                counts[key] = value
                ok = ok and isinstance(value, int) and not isinstance(value, bool)
            mode_sessions = None
            counted = None
            if ok:
                mode_sessions = data.get("mode_sessions", {})
                ok = isinstance(mode_sessions, dict)
                if ok:
                    for mode, stats in mode_sessions.items():
                        if not isinstance(stats, dict):
                            ok = False
                            break
                        for field in ("wins", "losses", "remakes", "streak"):
                            field_value = stats.get(field)
                            if not isinstance(field_value, int) or isinstance(field_value, bool):
                                ok = False
                                break
                        if not ok:
                            break
            if ok:
                counted = data.get("counted", [])
                ok = isinstance(counted, list) and all(isinstance(i, str) for i in counted)
            lgt = data.get("last_game_time")
            ok = ok and isinstance(lgt, (int, float)) and not isinstance(lgt, bool)
            if not ok:
                raise ValueError("bad session file")
            if now - lgt >= SESSION_GAP_SECONDS:
                return
            self.session_wins = counts["wins"]
            self.session_losses = counts["losses"]
            self.session_remakes = counts["remakes"]
            self.session_streak = counts["streak"]
            self.mode_sessions = dict(mode_sessions)
            self.session_counted = set(counted)
            self.session_last_game = lgt
            print("Session restored: %dW %dL %dR" % (self.session_wins, self.session_losses,
                                                     self.session_remakes) + self._tag())
        except Exception:
            print("Session file unreadable, starting a fresh session" + self._tag())

    # -- Deadlock ------------------------------------------------------------
    def deadlock_setup(self, account_id):
        """Load hero names and remember the newest match WITHOUT posting. True on success, False on error."""
        try:
            self.deadlock_heroes = deadlock.hero_names(deadlock.get_heroes())
        except Exception:
            self.deadlock_heroes = {}  # hero names are best effort; "Hero N" fallback works
        try:
            newest = deadlock.newest_match_id(deadlock.get_match_history(account_id))
            self.seen_deadlock_match_id = newest
            return True
        except Exception as error:
            print("Deadlock setup error: %s" % error + self._tag())
            return False

    def deadlock_poll_once(self, account_id):
        """One Deadlock poll. Posts a new finished match. Returns seconds until the next poll. Never raises."""
        try:
            self.last_deadlock_poll = time.strftime("%H:%M:%S")
            newest = deadlock.newest_match_id(deadlock.get_match_history(account_id))
            self.deadlock_gap = self.deadlock_poll_seconds
            with self.deadlock_lock:
                if newest is None or newest == self.seen_deadlock_match_id:
                    return self.deadlock_gap
                if self.seen_deadlock_match_id is None:
                    self.seen_deadlock_match_id = newest  # setup failed earlier: just remember
                    return self.deadlock_gap
                if newest != self.deadlock_pending_match_id:
                    self.deadlock_pending_match_id = newest
                    self.deadlock_pending_since = time.time()
                    print("Deadlock match %s finished; waiting for match details" % newest + self._tag())
                if not self.deadlock_heroes:
                    try:
                        self.deadlock_heroes = deadlock.hero_names(deadlock.get_heroes())
                    except Exception:
                        pass  # keep {} and use "Hero N" names
                try:
                    meta = deadlock.get_metadata(newest)
                    summary = deadlock.summarize_metadata(meta, account_id, self.deadlock_heroes)
                except deadlock.DeadlockRateLimited:
                    raise  # outer rate-limit branch doubles the gap
                except Exception:
                    if time.time() - self.deadlock_pending_since >= DEADLOCK_PENDING_GIVE_UP_SECONDS:
                        print("Deadlock match %s details never loaded; skipping" % newest + self._tag())
                        self.seen_deadlock_match_id = newest
                        self.deadlock_pending_match_id = None
                        self.deadlock_pending_since = None
                    return self.deadlock_gap
                previous = self.seen_deadlock_match_id
                self.seen_deadlock_match_id = newest
                self.deadlock_pending_match_id = None
                self.deadlock_pending_since = None
            with self.lock:
                self.last_deadlock_summary = summary
                self.last_game_kind = "deadlock"
            if not self.dry_run:
                try:
                    record = self.record_session(summary, game="deadlock")
                except Exception as error:
                    print("Session record error: %s" % error + self._tag())
                    record = None
            else:
                record = None
            try:
                self.announce_deadlock(summary)
                if record and self.switch_on("dlrecaps") and self.switch_on("session"):
                    self.say(record)
            except Exception as error:
                key = ("deadlock", newest)
                n = self.post_failures.get(key, 0) + 1
                self.post_failures[key] = n
                if n < POST_MAX_TRIES:
                    print("Post failed for Deadlock match %s: %s; will retry (try %d of %d)" % (newest, error, n, POST_MAX_TRIES) + self._tag())
                    with self.deadlock_lock:
                        if self.seen_deadlock_match_id == newest:
                            self.seen_deadlock_match_id = previous
                else:
                    print("Giving up on posting Deadlock match %s after %d tries" % (newest, n) + self._tag())
                return self.deadlock_gap
            self.post_failures.pop(("deadlock", newest), None)
            return self.deadlock_gap
        except deadlock.DeadlockRateLimited as limited:
            self.deadlock_gap = min(self.deadlock_gap * 2, 120)
            return max(limited.retry_after, self.deadlock_gap)
        except Exception as error:
            print("Deadlock poll error: %s" % error + self._tag())
            return self.deadlock_gap

    def deadlock_poll_loop(self):
        """Runs in a background thread. Never lets an error stop it."""
        settings = self.channel_settings.get("deadlock")
        if not isinstance(settings, dict):
            print("Deadlock poller off: no steam_id in channels.json" + self._tag())
            return
        try:
            account_id = deadlock.to_account_id(settings.get("steam_id"))
        except Exception:
            print("Deadlock poller off: no steam_id in channels.json" + self._tag())
            return
        gap = self.deadlock_poll_seconds
        while not self.stop_event.is_set():
            if not self.deadlock_setup(account_id):
                print("Deadlock setup failed; retrying in 60 s" + self._tag())
                if self.stop_event.wait(60):
                    return
                continue
            while not self.stop_event.wait(gap):
                gap = self.deadlock_poll_once(account_id)

    def _read_rank_after_game(self, old_rank, step=2.0):
        """Poll rank every `step` seconds until it changes, or rank_wait runs out.

        Replaces the old fixed 30 second sleep. On a normal game Riot updates
        LP within a few seconds, so the bot can post almost immediately.
        """
        rank = riot.get_ranked_solo(self._puuid())
        if old_rank is None:
            return rank
        deadline = time.monotonic() + self.rank_wait
        while lp_tracker.same_rank(rank, old_rank) and time.monotonic() < deadline:
            if self.stop_event.wait(step):
                break
            rank = riot.get_ranked_solo(self._puuid())
        return rank

    def _remember_other_accounts(self):
        """Record the newest match of every NON-active account without announcing it."""
        for acct in getattr(self, "riot_ids", None) or []:
            if acct == getattr(self, "riot_id", None):
                continue
            try:
                seen = getattr(self, "seen_by_account", None)
                if seen is None:
                    seen = self.seen_by_account = {}
                seen[acct] = riot.get_latest_match_id(riot.get_puuid(acct)) or ""
            except Exception as error:
                print("Other account check failed for %s: %s" % (acct, error) + self._tag())

    def initial_setup(self, announce_latest):
        """Remember the newest game WITHOUT announcing it (unless asked to)."""
        puuid = self._puuid()
        match_id = riot.get_latest_match_id(puuid)
        if not match_id:
            self._remember_other_accounts()
            print("No recent matches found yet." + self._tag())
            return
        summary = riot.get_match_summary(match_id, puuid)
        self.seen_match_id = match_id
        self.remember(summary)
        try:
            baseline = riot.get_ranked_solo(puuid)
            if baseline:
                lp_tracker.save_last_rank(self._lp_file(), baseline)
        except Exception as error:
            print("Could not save starting rank: %s" % error + self._tag())
        if announce_latest:
            self.announce(summary, wait_for_rank=False)
        self._remember_other_accounts()

    def check_other_accounts(self):
        """Slow check of the non-active accounts. Returns True if a game was found and announced."""
        if not self._multi():
            return False
        with self.match_lock:
            for acct in list(getattr(self, "riot_ids", None) or []):
                if acct == self.riot_id:
                    continue
                try:
                    latest = riot.get_latest_match_id(riot.get_puuid(acct))
                except Exception as error:
                    print("Other account check failed for %s: %s" % (acct, error) + self._tag())
                    continue
                if not latest:
                    continue
                known = self.seen_by_account.get(acct)
                if known is None:
                    self.seen_by_account[acct] = latest
                    continue
                if latest == known:
                    continue
                print(time.strftime("%H:%M:%S"), "Account switch: %s -> %s%s" % (self.riot_id, acct, self._tag()))
                self.seen_by_account[self.riot_id] = self.seen_match_id or ""
                self.seen_by_account.pop(acct, None)
                self.riot_id = acct
                self.seen_match_id = known
                return self._check_for_new_match_unlocked()
            return False

    def _maybe_check_other_accounts(self, now=None):
        """Run check_other_accounts() at most once every OTHER_ACCOUNTS_POLL_SECONDS."""
        if not self._multi():
            return False
        now = time.monotonic() if now is None else now
        last = getattr(self, "last_other_check", None)
        if last is not None and now - last < OTHER_ACCOUNTS_POLL_SECONDS:
            return False
        self.last_other_check = now
        try:
            found = self.check_other_accounts()
        except Exception as error:
            print("Other account check failed: %s" % error + self._tag())
            return False
        if found:
            print(time.strftime("%H:%M:%S"), "Poller: new match announced (other account)." + self._tag())
        return found

    def check_for_new_match(self):
        """Returns True if a new game was found and announced. Safe to call from two threads."""
        with self.match_lock:
            return self._check_for_new_match_unlocked()

    def _check_for_new_match_unlocked(self):
        """Returns True if a new game was found and announced."""
        puuid = self._puuid()
        match_id = riot.get_latest_match_id(puuid)
        if not match_id or match_id == self.seen_match_id:
            return False
        summary = riot.get_match_summary(match_id, puuid)
        previous = self.seen_match_id
        self.seen_match_id = match_id
        self.remember(summary)
        record = None
        if not self.dry_run:
            try:
                record = self.record_session(summary)
            except Exception as error:
                print("Session record error: %s" % error + self._tag())
                record = None
        try:
            self.announce(summary, wait_for_rank=True)
            if record and self.switch_on("lolrecaps") and self.switch_on("session"):
                self.say(record)
        except Exception as error:
            key = ("lol", match_id)
            n = self.post_failures.get(key, 0) + 1
            self.post_failures[key] = n
            if n < POST_MAX_TRIES:
                print("Post failed for match %s: %s; will retry (try %d of %d)" % (match_id, error, n, POST_MAX_TRIES) + self._tag())
                self.seen_match_id = previous
            else:
                print("Giving up on posting match %s after %d tries" % (match_id, n) + self._tag())
            return False
        self.post_failures.pop(("lol", match_id), None)
        return True

    def _current_riot_key(self):
        """Prefer the current .env RIOT_API_KEY over the startup key."""
        return riot._setting("RIOT_API_KEY") or self.riot_api_key

    def _watcher_for_active(self, watcher, watched, puuid=None):
        """Reuse the current watcher when it belongs to the active account; otherwise build a new one."""
        if watcher is not None and watched == self.riot_id:
            watcher.api_key = self._current_riot_key()
            watcher.poll_seconds = SPECTATOR_INGAME_SECONDS
            return (watcher, watched)
        if puuid is None:
            puuid = self._puuid()
        watcher = game_watcher.GameWatcher(puuid, self.riot_region, self.riot_api_key)
        watcher.label = self.channel
        watcher.api_key = self._current_riot_key()
        watcher.poll_seconds = SPECTATOR_INGAME_SECONDS
        print("Watcher: now watching %s" % self.riot_id + self._tag())
        return (watcher, self.riot_id)

    def watch_live_game(self):
        """Poll Spectator V5 to detect the instant a game ends, then check for it.

        Two phases per game:
          1. Wait until the player is in a game (Spectator returns 200).
          2. Wait until the game ends (Spectator returns 404), then immediately
             call check_for_new_match() so post-game stats are posted fast.
        Falls back silently if the API key is missing. Never crashes the bot.
        The 60-second poll_loop still runs in parallel as a safety net.
        """
        if not self.league_enabled:
            print("Spectator watcher off for #%s: League is off" % self.channel)
            return
        if not self._current_riot_key():
            print("No RIOT_API_KEY: spectator watcher disabled, using 60s polling only." + self._tag())
            return
        while True:
            try:
                puuid = self._puuid()
                break
            except Exception as error:
                print("Spectator watcher could not get puuid: %s; retrying in 60 s" % error + self._tag())
                if self.stop_event.wait(WATCHER_PUUID_RETRY_SECONDS):
                    return
        watcher, watched = self._watcher_for_active(None, None, puuid)
        print(time.strftime("%H:%M:%S"), "Watcher: started" + self._tag())
        while not self.stop_event.is_set():
            try:
                watcher, watched = self._watcher_for_active(watcher, watched)
                in_game = watcher.is_in_game()
                self.last_spectator_kind = "in game" if in_game else getattr(watcher, "_last_spectator_kind", None)
                if not in_game:
                    if self.stop_event.wait(SPECTATOR_IDLE_SECONDS):
                        return
                    continue
                print("Watcher: in game, waiting for it to end..." + self._tag())
                qid = getattr(watcher, "last_queue_id", None)
                detail = " (queue %d)" % qid if isinstance(qid, int) else ""
                print(time.strftime("%H:%M:%S"), "Watcher: game detected" + detail + self._tag())
                result = watcher.wait_for_game_end(timeout_seconds=4 * 3600)
                print(time.strftime("%H:%M:%S"), "Watcher: game end result: %s%s" % (result, self._tag()))
                if result.get("detected") == "not_in_game":
                    print("Watcher: game ended, polling Match-V5 for new match..." + self._tag())
                    announced = False
                    deadline = time.monotonic() + 45
                    while time.monotonic() < deadline:
                        try:
                            found_match = self.check_for_new_match()
                        except Exception as poll_error:
                            print("Watcher: Match-V5 poll error: %s" % poll_error + self._tag())
                            found_match = False
                        if found_match:
                            print(time.strftime("%H:%M:%S"), "Watcher: new match announced." + self._tag())
                            announced = True
                            break
                        if self.stop_event.wait(3):
                            return
                    if not announced:
                        print("Watcher: no new match in 45s; 60s poller will pick it up." + self._tag())
                    if self.stop_event.wait(5):
                        return
            except Exception as error:
                print("Spectator watcher error: %s" % error + self._tag())
                if self.stop_event.wait(10):
                    return

    def poll_loop(self, announce_latest=False):
        """Runs in a background thread. Never lets an error stop it."""
        if self.league_enabled:
            while not self.stop_event.is_set():
                try:
                    self.initial_setup(announce_latest)
                    break
                except Exception as error:
                    print("Startup match check failed: %s" % error + self._tag())
                    if self.stop_event.wait(self.poll_seconds):
                        return
        while not self.stop_event.wait(self.poll_seconds):
            if self.league_enabled:
                self.last_match_poll = time.strftime("%H:%M:%S")
                try:
                    if self.check_for_new_match():
                        print(time.strftime("%H:%M:%S"), "Poller: new match announced." + self._tag())
                except Exception as error:
                    print("Match check failed: %s" % error + self._tag())
                self._maybe_check_other_accounts()
            # HEARTBEAT: print one line every 15 min
            if time.time() - self.last_heartbeat >= HEARTBEAT_SECONDS:
                self.last_heartbeat = time.time()
                spectator_check = self.last_spectator_kind or "none"
                poll_time = self.last_match_poll or "none"
                deadlock_poll_time = self.last_deadlock_poll or "none"
                print(time.strftime("%H:%M:%S"), "HEARTBEAT watcher alive · last spectator check: %s · last match poll: %s · last deadlock poll: %s · session %dW %dL %dR · channel #%s" % (spectator_check, poll_time, deadlock_poll_time, self.session_wins, self.session_losses, self.session_remakes, self.channel))


# ---------------------------------------------------------------------------
# Talking to Twitch
# ---------------------------------------------------------------------------
def parse_tags(line):
    """Return dict of IRC tag block if line starts with '@', else None."""
    if not line.startswith("@"):
        return None
    # Find first space before colon (prefix) or before PRIVMSG
    first_space_before_colon = line.find(" :")
    if first_space_before_colon != -1:
        end = first_space_before_colon
    else:
        end = line.find(" PRIVMSG ")
        if end == -1:
            return None
    tags_block = line[1:end]  # skip the leading '@'
    # Parse key=value pairs
    result = {}
    for item in tags_block.split(";"):
        if "=" in item:
            key, value = item.split("=", 1)
            result[key] = value
    # Validate id if present
    if "id" in result:
        id_val = result["id"]
        import re
        if not re.match(r"^[0-9a-fA-F-]{1,64}$", id_val):
            return None
    return result


def parse_privmsg(line):
    """Return (username, message, msg_id) for a chat line, or None for anything else."""
    if " PRIVMSG " not in line:
        return None
    # Extract msg_id from tags if present (before PRIVMSG keyword)
    msg_id = None
    prefix_end = line.find(" PRIVMSG ")
    if prefix_end != -1:
        prefix = line[:prefix_end]
        # Extract msg_id using parse_tags
        tags = parse_tags(line)
        if tags and "id" in tags:
            msg_id = tags["id"]
    prefix, _, rest = line.partition(" PRIVMSG ")
    # Skip IRC tags if present, but preserve msg_id
    if prefix.startswith("@"):
        # Remove everything before the user part (including tag space)
        tag_end = prefix.find(" ")
        if tag_end != -1:
            prefix = prefix[tag_end + 1:]
    user = prefix.lstrip(":").split("!", 1)[0].lower()
    _, separator, text = rest.partition(" :")
    if not separator:
        return None
    return user, text, msg_id


def privmsg_channel(line):
    """Channel name of a chat line, lowercased, without "#", or None for anything else."""
    if " PRIVMSG " not in line:
        return None
    _, rest = line.split(" PRIVMSG ", 1)
    target = rest.split(" ", 1)[0]
    if not target.startswith("#") or target == "#":
        return None
    return target[1:].lower()


def connect_and_authenticate(token, bot_name):
    """Open a secure connection and log in. Returns the socket, or None."""
    context = ssl.create_default_context()
    try:
        raw = socket.create_connection((SERVER, PORT), timeout=15)
        sock = context.wrap_socket(raw, server_hostname=SERVER)
    except Exception as error:
        print("Could not connect to %s:%s - %s" % (SERVER, PORT, error))
        return None
    try:
        sock.sendall(("PASS %s\r\n" % token).encode("utf-8"))
        sock.sendall(("NICK %s\r\n" % bot_name).encode("utf-8"))
        sock.sendall(("CAP REQ :twitch.tv/tags twitch.tv/commands\r\n").encode("utf-8"))
    except Exception as error:
        print("Error sending login: %s" % error)
        sock.close()
        return None

    buffer = ""
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            data = sock.recv(4096).decode("utf-8", errors="ignore")
        except Exception as error:
            print("Error reading login response: %s" % error)
            sock.close()
            return None
        if not data:
            break
        buffer += data
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.rstrip("\r")
            if "authentication failed" in line.lower() or "improperly formatted auth" in line.lower():
                print("Login failed: " + line)
                sock.close()
                return AUTH_FAILED
            if "NOTICE * :" in line:
                print("Login failed: " + line)
                sock.close()
                return None
            if " 001 " in line:
                sock.settimeout(SOCKET_TIMEOUT)
                return sock
    print("Login timed out.")
    sock.close()
    return None


def connect_with_auth(tm, bot_name):
    """One login attempt using the token manager. Returns (sock, wait):
    a socket -> (sock, 0); None -> (None, wait seconds); wait None -> stop."""
    result = connect_and_authenticate(tm.irc_password(), bot_name)
    if isinstance(result, str) and result == AUTH_FAILED:
        status = tm.refresh_now()
        if status == "refreshed":
            print("Twitch token refreshed; logging in again in 5 seconds...")
            return None, 5
        if status == "error":
            print("Twitch token refresh failed; retrying in 60 seconds...")
            return None, 60
        print("Twitch login failed and the token cannot be refreshed. Stopping.")
        return None, None
    if result:
        return result, 0
    print("Retrying in 5 seconds...")
    return None, 5


def send_with_timeout(sock, data):
    """Send all of data, allowing SEND_TIMEOUT seconds, then restore the read timeout."""
    sock.settimeout(SEND_TIMEOUT)
    sock.sendall(data)
    sock.settimeout(SOCKET_TIMEOUT)


def _irc_command(line):
    """The IRC command word: skip "@tags " and ":prefix ", return the next word ("" if none)."""
    s = line
    if s.startswith("@"):
        s = s.partition(" ")[2]
    if s.startswith(":"):
        s = s.partition(" ")[2]
    return s.split(" ", 1)[0] if s else ""


def _parse_tags(line):
    """Tags dict from the "@k=v;..." prefix, or {}."""
    if not line.startswith("@"):
        return {}
    head, _, _ = line[1:].partition(" ")
    tags = {}
    for part in head.split(";"):
        if "=" in part:
            k, _, v = part.partition("=")
            tags[k] = v
    return tags


def parse_userstate(line):
    """Parse a USERSTATE line -> (channel, badges set), or None for other lines."""
    if _irc_command(line) != "USERSTATE" or " USERSTATE #" not in line:
        return None
    tags = _parse_tags(line)
    badges = set()
    for item in tags.get("badges", "").split(","):
        if item:
            badges.add(item.split("/", 1)[0])
    channel = line.split(" USERSTATE #", 1)[1].partition(" ")[0].strip().lower()
    return channel, badges


def run_session_multi(sock, bots, clock=None, sleep=None):
    """Read chat and send queued messages for every bot until the connection drops."""
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    global _last_send
    announced = set()      # channels whose first USERSTATE was already printed on THIS connection
    buffer = ""
    while True:
        # 1. Send anything waiting in each bot's queue.
        for channel, bot in bots.items():
            while True:
                try:
                    message = bot.pending_message if bot.pending_message is not None else bot.out_queue.get_nowait()
                except queue.Empty:
                    break
                try:
                    # items are (text, reply_to) pairs; a bare string means no reply
                    if isinstance(message, tuple):
                        text, reply_to = message
                    else:
                        text, reply_to = message, None
                    if reply_to:
                        data = ("@reply-parent-msg-id=%s PRIVMSG #%s :%s\r\n" % (reply_to, channel, text)).encode("utf-8")
                    else:
                        data = ("PRIVMSG #%s :%s\r\n" % (channel, text)).encode("utf-8")
                    if _last_send is not None:
                        wait = SEND_GAP_SECONDS - (clock() - _last_send)
                        if wait > 0:
                            sleep(wait)
                    send_with_timeout(sock, data)
                    _last_send = clock()
                except Exception as error:
                    print("Error sending message: %s" % error)
                    bot.pending_message = message      # retried first after reconnecting
                    return "send-error"
                if bot.pending_message is not None:
                    bot.pending_message = None
                print(time.strftime("%H:%M:%S"), "Chat: sent message, %d [#%s]" % (len(text), channel))

        # 2. Read from chat (wakes up every second so the queue gets checked).
        try:
            data = sock.recv(4096).decode("utf-8", errors="ignore")
        except socket.timeout:
            continue
        except Exception as error:
            print("Connection error: %s" % error)
            return "error"
        if not data:
            return "closed"

        buffer += data
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.rstrip("\r")
            if line.startswith("PING"):
                try:
                    send_with_timeout(sock, b"PONG :tmi.twitch.tv\r\n")
                except Exception as error:
                    print("Error sending PONG: %s" % error)
                    return "send-error"
                continue
            cmd = _irc_command(line)
            parsed_us = parse_userstate(line)
            if parsed_us is not None:
                channel, badges = parsed_us
                bot = bots.get(channel)
                if bot is not None:
                    bot.is_mod_or_vip = bool(badges & {"moderator", "vip", "broadcaster"})
                if channel not in announced:
                    announced.add(channel)
                    if bot is not None and bot.is_mod_or_vip:
                        print(time.strftime("%H:%M:%S"), "Mod/VIP check OK [#%s]" % channel)
                    else:
                        print(time.strftime("%H:%M:%S"),
                              "Not mod/VIP in #%s: Twitch may drop or delay posts. Make deadleaguebot a mod or VIP. [#%s]" % (channel, channel))
                continue
            if cmd == "NOTICE" and " NOTICE #" in line:
                msg_id = _parse_tags(line).get("msg-id", "?")
                rest = line.split(" NOTICE #", 1)[1]
                channel, _, text = rest.partition(" :")
                channel = channel.strip()
                print(time.strftime("%H:%M:%S"), "Twitch notice: %s %s [#%s]" % (msg_id, text, channel))
                continue
            if cmd == "RECONNECT":
                print("Twitch asked us to reconnect.")
                return "reconnect"
            parsed = parse_privmsg(line)
            if parsed:
                target = privmsg_channel(line)
                bot = bots.get(target) if target else None
                if bot is None and len(bots) == 1:
                    bot = next(iter(bots.values()))
                if bot is not None:
                    try:
                        bot.last_badges = privmsg_badges(line)
                        bot.handle_chat(parsed[0], parsed[1], msg_id=parsed[2])
                    except Exception as error:
                        print("Chat command error: %s" % error + bot._tag())


def run_session(sock, bot, channel):
    """Read chat and send queued messages until the connection drops.

    Returns a short word saying why it stopped.
    """
    return run_session_multi(sock, {channel: bot})


def make_bots(bot_name, channels, dry_run=False, riot_api_key=None, riot_region="na1",
              home_streamer=None, channels_file=None, data_dir=None, stop_event=None):
    """One Bot per channel (the first is home), sharing one loaded all-time stats file."""
    if channels_file is None:
        channels_file = str(CHANNELS_FILE)
    if data_dir is None:
        data_dir = Path(__file__).parent.resolve()
    alltime_path = str(Path(data_dir) / "alltime_state.json")
    shared = alltime.load_alltime(alltime_path)
    bots = {}
    for index, channel in enumerate(channels):
        settings = load_channel_settings(channels_file, channel)
        riot_id = settings.get("riot_id")
        if riot_id is not None and not (isinstance(riot_id, str) and "#" in riot_id):
            print("Ignoring bad riot_id for #%s in channels.json" % channel)
            riot_id = None
        riot_id = riot_id if isinstance(riot_id, str) and "#" in riot_id else None
        raw = settings.get("riot_ids")
        riot_ids = [r for r in raw if isinstance(r, str) and "#" in r] if isinstance(raw, list) else []
        if riot_ids and riot_id is None:
            riot_id = riot_ids[0]
        if riot_ids and riot_id not in riot_ids:
            riot_ids = [riot_id] + riot_ids
        home = (index == 0)
        league = home or riot_id is not None
        if not league:
            print("League off for #%s: no riot_id in channels.json" % channel)
        if home:
            streamer = home_streamer
        else:
            streamer = settings.get("streamer") if isinstance(settings.get("streamer"), str) else None
        if home:
            lp_path = str(Path(data_dir) / "lp_state.json")
        else:
            lp_path = str(Path(data_dir) / ("lp_state_%s.json" % channel))
        bot = Bot(bot_name, channel, dry_run=dry_run, riot_api_key=riot_api_key, riot_region=riot_region,
                  streamer=streamer, alltime_path=alltime_path, channel_settings=settings,
                  riot_id=riot_id, league_enabled=league, lp_path=lp_path, alltime_state=shared,
                  stop_event=stop_event, riot_ids=riot_ids,
                  channels_path=channels_file,
                  session_path=str(Path(data_dir) / ("session_state_%s.json" % channel)))
        bots[channel] = bot
    return bots


def main():
    parser = argparse.ArgumentParser(description="DeadLeagueBot")
    parser.add_argument("--dry-run", action="store_true",
                        help="print messages instead of sending them to chat")
    parser.add_argument("--announce-latest", action="store_true",
                        help="announce your most recent game once at startup")
    args = parser.parse_args()
    lock = botlog.acquire_single_instance()
    if lock is None:
        sys.exit(3)

    token, bot_name, channel = load_settings()
    env = load_env(Path(__file__).parent.resolve() / ".env")
    log_dir = env.get("LOG_DIR") or os.getenv("LOG_DIR") or str(Path(__file__).parent.resolve() / "logs")
    webhook = env.get("DISCORD_WEBHOOK_URL") or os.getenv("DISCORD_WEBHOOK_URL")
    daily = (env.get("DISCORD_DAILY") or os.getenv("DISCORD_DAILY") or "on").lower() != "off"
    botlog.setup(log_dir, url=webhook, daily=daily)
    auth = load_auth_settings(env)
    tm = twitch_auth.TokenManager(token, auth["refresh_token"], auth["client_id"],
                                  auth["client_secret"], auth["token_file"])
    if tm.check() == "invalid":
        print("Twitch token is not usable. Stopping.")
        sys.exit(1)
    riot_api_key = env.get("RIOT_API_KEY") or os.getenv("RIOT_API_KEY")
    riot_region = env.get("RIOT_REGION") or os.getenv("RIOT_REGION") or "na1"
    streamer = env.get("STREAMER") or os.getenv("STREAMER")
    extra = env.get("EXTRA_CHANNELS") or os.getenv("EXTRA_CHANNELS")
    channels = channel_list(channel, extra)
    stop_event = threading.Event()
    bots = make_bots(bot_name, channels, dry_run=args.dry_run, riot_api_key=riot_api_key,
                     riot_region=riot_region, home_streamer=streamer, stop_event=stop_event)

    for bot in bots.values():
        poller = threading.Thread(target=bot.poll_loop, args=(args.announce_latest,), daemon=True)
        poller.start()
        deadlock_thread = threading.Thread(target=bot.deadlock_poll_loop, daemon=True)
        deadlock_thread.start()
        watcher_thread = threading.Thread(target=bot.watch_live_game, daemon=True)
        watcher_thread.start()
    validate_thread = threading.Thread(target=tm.validate_loop, args=(stop_event,), daemon=True)
    validate_thread.start()
    settings_url = env.get("SETTINGS_URL") or os.getenv("SETTINGS_URL")
    settings_key = env.get("SETTINGS_SYNC_KEY") or os.getenv("SETTINGS_SYNC_KEY")
    web_settings.start(bots, settings_url, settings_key, stop_event)
    ad_breaks.start(bots, settings_url, settings_key, stop_event)
    timed_messages.start(bots, tm, stop_event)

    try:
        while True:
            sock, wait = connect_with_auth(tm, bot_name)
            if wait is None:
                stop_event.set()
                sys.exit(1)
            if sock is None:
                time.sleep(wait)
                continue
            try:
                for ch in channels:
                    sock.sendall(("JOIN #%s\r\n" % ch).encode("utf-8"))
            except Exception as error:
                print("Error sending JOIN: %s" % error)
                sock.close()
                time.sleep(5)
                continue
            print("Connected to Twitch chat for channel %s as %s"
                  % (", ".join("#" + c for c in channels), bot_name))
            reason = run_session_multi(sock, bots)
            sock.close()
            print("Disconnected (%s). Reconnecting in 5 seconds..." % reason)
            time.sleep(5)
    except KeyboardInterrupt:
        stop_event.set()
        print("Stopped.")


if __name__ == "__main__":
    main()
