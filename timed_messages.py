"""timed_messages.py - who is live, and the loop that posts timed messages (spec-BT.txt).

Never prints or raises with a token or a client id value.
"""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import twitch_auth

STREAMS_URL = "https://api.twitch.tv/helix/streams"
TICK_SECONDS = 15
ASK_SECONDS = 60
FRESH_SECONDS = 300
CHECK_TOKEN_SECONDS = 600
MAX_ANSWER = 1048576


class LiveError(Exception):
    """Twitch trouble asking who is live; the old answer is kept."""


class LiveAuthError(LiveError):
    """Twitch said the token is not valid (HTTP 401)."""


def fetch_live(logins, token, client_id, opener=None):
    """Return the set of live channel logins, one GET per 100 logins."""
    if opener is None:
        opener = urllib.request.urlopen
    result = set()
    for start in range(0, len(logins), 100):
        pairs = [("user_login", login) for login in logins[start:start + 100]]
        pairs.append(("first", 100))
        url = STREAMS_URL + "?" + urllib.parse.urlencode(pairs)
        headers = dict(Authorization="Bearer " + token)
        headers["Client-Id"] = client_id
        request = urllib.request.Request(url, headers=headers)
        try:
            with opener(request, timeout=10) as resp:
                status = resp.status
                body = resp.read(MAX_ANSWER + 1)
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise LiveAuthError("HTTP 401")
            raise LiveError("HTTP " + str(exc.code))
        except LiveError:
            raise
        except Exception as exc:
            raise LiveError(type(exc).__name__)
        if status != 200:
            raise LiveError("HTTP " + str(status))
        if len(body) > MAX_ANSWER:
            raise LiveError("answer too large")
        try:
            data = json.loads(body.decode("utf-8"))
        except ValueError:
            raise LiveError("bad JSON")
        if not isinstance(data, dict):
            raise LiveError("answer is not an object")
        items = data.get("data")
        if not isinstance(items, list):
            raise LiveError("data is not a list")
        for item in items:
            if isinstance(item, dict) and item.get("type") == "live":
                login = item.get("user_login")
                if isinstance(login, str):
                    result.add(login.lower())
    return result


class LiveCheck:
    """Asks twitch_auth's token owner who is live, at most every ASK_SECONDS."""

    def __init__(self, tm, fetch=None):
        self.tm = tm
        self.fetch = fetch if fetch is not None else fetch_live
        self.last_try = None
        self.last_failed = False
        self.last_auth_check = None
        self.ok_at = None
        self.asked = None
        self.live = set()

    def refresh(self, logins, now):
        """Ask Twitch for the live set if the last try was at least ASK_SECONDS ago."""
        if self.last_try is not None and now - self.last_try < ASK_SECONDS:
            return
        self.last_try = now
        token = twitch_auth.strip_prefix(self.tm.irc_password())
        client_id = self.tm.token_client_id or self.tm.client_id
        if not client_id:
            self._note_failure("no client id", now)
            self._recheck(now)
            return
        try:
            live = self.fetch(list(logins), token, client_id)
        except LiveAuthError as exc:
            self._note_failure(str(exc), now)
            self._recheck(now)
            return
        except LiveError as exc:
            self._note_failure(str(exc), now)
            return
        self.asked = set(login.lower() for login in logins)
        self.live = set(live)
        self.ok_at = now
        if self.last_failed:
            print("Live check works again")
        self.last_failed = False

    def state(self, login, now):
        """True / False / None: whether this login is known live at this time."""
        if self.ok_at is None or now - self.ok_at >= FRESH_SECONDS:
            return None
        key = login.lower()
        if key not in self.asked:
            return None
        return key in self.live

    def _note_failure(self, text, now):
        """Keep the old answer; print the failure only on the first in a row."""
        if not self.last_failed:
            print("Live check failed: " + text)
        self.last_failed = True

    def _recheck(self, now):
        """Call tm.check() at most once per CHECK_TOKEN_SECONDS; never raise."""
        if self.last_auth_check is not None:
            if now - self.last_auth_check < CHECK_TOKEN_SECONDS:
                return
        self.last_auth_check = now
        try:
            self.tm.check()
        except Exception:
            pass


def tick(bots, live, now):
    """Ask live once about every channel with timers, then let each bot post."""
    active = []
    for channel in bots:
        try:
            if bots[channel].has_timers():
                active.append(channel)
        except Exception as exc:
            print("Timed message error: " + type(exc).__name__ + " [#" + channel + "]")
    if not active:
        return
    live.refresh(active, now)
    for channel in active:
        try:
            bots[channel].run_timers(live.state(channel, now), now)
        except Exception as exc:
            print("Timed message error: " + type(exc).__name__ + " [#" + channel + "]")


def run(bots, tm, stop_event, clock=None, wait=None, live=None):
    """Wait TICK_SECONDS, tick, repeat until the wait says stop; print tick errors."""
    if clock is None:
        clock = time.monotonic
    if wait is None:
        wait = stop_event.wait
    if live is None:
        live = LiveCheck(tm)
    while not wait(TICK_SECONDS):
        try:
            tick(bots, live, clock())
        except Exception as exc:
            print("Timed message error: " + type(exc).__name__)


def start(bots, tm, stop_event):
    """Start a daemon thread running run(bots, tm, stop_event); return the Thread."""
    thread = threading.Thread(target=run, args=(bots, tm, stop_event), daemon=True)
    thread.start()
    return thread