# botlog.py - logs, health file, Discord alerts, one-copy lock (Batch K1).

import atexit
import json
import os
import queue
import re
import socket
import sys
import threading
import time
import traceback
import urllib.request
from datetime import date

LOG_KEEP_DAYS = 14
HEALTH_WRITE_SECONDS = 900
ALERT_REPEAT_SECONDS = 3600
CRASH_LOOP_STARTS = 3
CRASH_LOOP_WINDOW_SECONDS = 1800
LOCK_PORT = 47390

_TAG_RE = re.compile(r"\[#([a-z0-9_]+)\]")
_DATE_RE = re.compile(r"-(\d{4})-(\d{2})-(\d{2})\.(?:log|txt)$")
_ERROR_WORDS = ("error", "Error", "Traceback", "failed")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _date_of(epoch):
    return date.fromtimestamp(epoch)


def _default_post(url, data):
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json",
        "User-Agent": "DeadLeagueBot",
    })
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.status


def _is_riot_key_line(line):
    return ("HTTP 401" in line or "HTTP 403" in line) and ("Riot" in line or "Spectator" in line)


def _append_line(log_dir, filename, text):
    with open(os.path.join(log_dir, filename), "a", encoding="utf-8", newline="\n") as f:
        f.write(text + "\n")


# ---------------------------------------------------------------------------
# LogWriter
# ---------------------------------------------------------------------------

class LogWriter:
    def __init__(self, console, log_dir, health=None, alerts=None, clock=time.time):
        self.console = console
        self.log_dir = log_dir
        self.health = health
        self.alerts = alerts
        self.clock = clock
        self.encoding = "utf-8"
        self._buffers = {}  # thread ident -> partial line; one buffer per thread
        self._lock = threading.Lock()

    def isatty(self):
        return False

    def flush(self):
        try:
            self.console.flush()
        except Exception:
            pass

    def write(self, text):
        with self._lock:
            try:
                self.console.write(text)
            except Exception:
                pass
            try:
                key = threading.get_ident()
                buf = self._buffers.get(key, "") + text
                parts = buf.split("\n")
                tail = parts.pop()  # incomplete tail stays buffered for this thread
                if tail:
                    self._buffers[key] = tail
                else:
                    self._buffers.pop(key, None)
                for line in parts:
                    if not line.strip():
                        continue
                    self._log_line(line)
            except Exception:
                pass
            return len(text)

    def _log_line(self, line):
        try:
            t = time.localtime(self.clock())
            stamp = time.strftime("%Y-%m-%d %H:%M:%S ", t)
            day = time.strftime("%Y-%m-%d", t)
            full = stamp + line
            _append_line(self.log_dir, "bot-%s.log" % day, full)
            m = _TAG_RE.search(line)
            if m:
                _append_line(self.log_dir, "%s-%s.log" % (m.group(1), day), full)
        except Exception:
            pass
        try:
            if self.health is not None:
                self.health.observe(line)
        except Exception:
            pass
        try:
            if self.alerts is not None:
                self.alerts.observe(line)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# prune_old_logs
# ---------------------------------------------------------------------------

def prune_old_logs(log_dir, now=None):
    if now is None:
        now = time.time()
    today = _date_of(now)
    deleted = []
    try:
        names = os.listdir(log_dir)
    except Exception:
        return deleted
    for name in names:
        if not (name.endswith(".log") or name.startswith("HEALTH-")):
            continue
        m = _DATE_RE.search(name)
        if not m:
            continue
        try:
            old = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        age = (today - old).days
        if age > LOG_KEEP_DAYS:
            try:
                os.remove(os.path.join(log_dir, name))
                deleted.append(name)
            except Exception:
                pass
    return deleted


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

class Health:
    def __init__(self):
        self.games = {}
        self.sent = {}
        self.riot_429 = 0
        self.riot_key = 0
        self.reconnects = 0
        self.notices = 0
        self.errors = 0
        self.starts = 0
        self.last_errors = []
        self.last_line_time = None

    def observe(self, line):
        if "new match announced" in line:
            m = _TAG_RE.search(line)
            channel = m.group(1) if m else "?"
            self.games[channel] = self.games.get(channel, 0) + 1
        if "Chat: sent message" in line:
            m = _TAG_RE.search(line)
            channel = m.group(1) if m else "?"
            self.sent[channel] = self.sent.get(channel, 0) + 1
        if "HTTP 429" in line:
            self.riot_429 += 1
        if _is_riot_key_line(line):
            self.riot_key += 1
        if "Disconnected (" in line:
            self.reconnects += 1
        if "Twitch notice:" in line:
            self.notices += 1
        if any(w in line for w in _ERROR_WORDS):
            self.errors += 1
            self.last_errors.append(line[:200])
            if len(self.last_errors) > 10:
                self.last_errors = self.last_errors[-10:]
        self.last_line_time = time.time()

    def write(self, log_dir, now=None):
        if now is None:
            now = time.time()
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        path = os.path.join(log_dir, "HEALTH-%s.txt" % day)
        lines = []
        for channel, value in sorted(self.games.items()):
            lines.append("games #%s: %d" % (channel, value))
        for channel, value in sorted(self.sent.items()):
            lines.append("sent #%s: %d" % (channel, value))
        lines.append("riot_429: %d" % self.riot_429)
        lines.append("riot_key: %d" % self.riot_key)
        lines.append("reconnects: %d" % self.reconnects)
        lines.append("notices: %d" % self.notices)
        lines.append("errors: %d" % self.errors)
        lines.append("starts: %d" % self.starts)
        if self.last_errors:
            lines.append("last errors:")
            lines.extend(self.last_errors)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        return path

    def load(self, log_dir, now=None):
        if now is None:
            now = time.time()
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        path = os.path.join(log_dir, "HEALTH-%s.txt" % day)
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except Exception:
            return
        in_errors = False
        for line in lines:
            try:
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped == "last errors:":
                    in_errors = True
                    continue
                if in_errors:
                    self.last_errors.append(stripped)
                    continue
                if stripped.startswith("games #"):
                    rest = stripped[len("games #"):]
                    channel, _, value = rest.partition(":")
                    self.games[channel.strip()] = int(value)
                elif stripped.startswith("sent #"):
                    rest = stripped[len("sent #"):]
                    channel, _, value = rest.partition(":")
                    self.sent[channel.strip()] = int(value)
                else:
                    name, _, value = stripped.partition(":")
                    if name in ("riot_429", "riot_key", "reconnects", "notices", "errors", "starts"):
                        setattr(self, name, int(value))
            except Exception:
                continue
        if len(self.last_errors) > 10:
            self.last_errors = self.last_errors[-10:]

    def reset(self):
        self.games = {}
        self.sent = {}
        self.riot_429 = 0
        self.riot_key = 0
        self.reconnects = 0
        self.notices = 0
        self.errors = 0
        self.starts = 0
        self.last_errors = []


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------

class Alerts:
    def __init__(self, url, clock=time.monotonic, post=None, sync=False):
        self.url = url
        self.clock = clock
        self.post = post or _default_post
        self.sync = sync
        self._last = {}
        self._queue = None
        self._thread = None
        self._lock = threading.Lock()

    def _deliver(self, kind, text):
        payload = json.dumps({"content": "DeadLeagueBot: " + text}).encode("utf-8")
        try:
            status = self.post(self.url, payload)
            if status >= 300:
                print("Discord alert failed: HTTP %s" % status)
                with self._lock:
                    self._last.pop(kind, None)
        except Exception as exc:
            print("Discord alert failed: HTTP %s" % type(exc).__name__)
            with self._lock:
                self._last.pop(kind, None)

    def send(self, kind, text):
        if not self.url:
            return False
        now = self.clock()
        with self._lock:
            last = self._last.get(kind)
            if last is not None and now - last < ALERT_REPEAT_SECONDS:
                return False
            self._last[kind] = now
        if self.sync:
            self._deliver(kind, text)
        else:
            with self._lock:
                if self._thread is None:
                    self._queue = queue.Queue()
                    self._thread = threading.Thread(target=self._worker, daemon=True)
                    self._thread.start()
            self._queue.put((kind, text))
        return True

    def _worker(self):
        while True:
            item = self._queue.get()
            try:
                kind, text = item
                self._deliver(kind, text)
            except Exception:
                pass
            finally:
                self._queue.task_done()

    def flush(self, timeout=10):
        if self._queue is None:
            return
        deadline = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.05)

    def observe(self, line):
        if _is_riot_key_line(line):
            self.send("riot_key", "Riot rejected the API key. Paste a fresh key into .env (no restart needed).")
        elif "Twitch token is not usable" in line:
            self.send("twitch_login", "Twitch login failed; the bot stopped.")
        elif "Not mod/VIP in #" in line:
            self.send("not_mod", "Not mod/VIP in #%s: posts may be dropped." % line.split("#", 1)[-1].split()[0].strip())
        elif "Traceback" in line:
            self.send("crash", "Error trace in the log (thread crash?)")


# ---------------------------------------------------------------------------
# crash loop
# ---------------------------------------------------------------------------

def record_start(log_dir, now=None, alerts=None):
    if now is None:
        now = time.time()
    path = os.path.join(log_dir, "starts.json")
    try:
        with open(path, encoding="utf-8") as f:
            starts = json.load(f)
        if not isinstance(starts, list):
            starts = []
        starts = [float(s) for s in starts]
    except Exception:
        starts = []
    starts.append(now)
    starts = starts[-10:]
    try:
        os.makedirs(log_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(starts, f)
    except Exception:
        pass
    recent = [s for s in starts if now - s <= CRASH_LOOP_WINDOW_SECONDS]
    loop = len(recent) >= CRASH_LOOP_STARTS
    if loop and alerts is not None:
        try:
            alerts.send("crash_loop", "Bot started 3 times in 30 min (crash loop?)")
        except Exception:
            pass
    return loop


# ---------------------------------------------------------------------------
# hooks / lock / setup
# ---------------------------------------------------------------------------

def install_hooks():
    old_sys = sys.excepthook

    def sys_hook(etype, value, tb):
        try:
            traceback.print_exception(etype, value, tb, file=sys.stderr)
        except Exception:
            pass
        try:
            old_sys(etype, value, tb)
        except Exception:
            pass

    old_thread = threading.excepthook

    def thread_hook(args):
        try:
            traceback.print_exception(args.exc_type, args.exc_value, args.exc_traceback, file=sys.stderr)
        except Exception:
            pass
        try:
            old_thread(args)
        except Exception:
            pass

    sys.excepthook = sys_hook
    threading.excepthook = thread_hook


def acquire_single_instance(port=LOCK_PORT):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return s
    except OSError:
        s.close()
        print("Another DeadLeagueBot is already running. Stopping.")
        return None


def _health_loop(log_dir, health, alerts, daily):
    last_ts = time.time()
    while True:
        time.sleep(HEALTH_WRITE_SECONDS)
        try:
            now = time.time()
            if time.localtime(now).tm_yday != time.localtime(last_ts).tm_yday:
                health.write(log_dir, now=last_ts)
                if daily and alerts is not None:
                    alerts.send("daily", "Yesterday: %d games, %d messages, %d errors, %d restarts" % (
                        sum(health.games.values()), sum(health.sent.values()),
                        health.errors, health.starts))
                prune_old_logs(log_dir)
                health.reset()
            else:
                health.write(log_dir, now=now)
            last_ts = now
        except Exception:
            pass


def setup(log_dir, url=None, daily=True):
    health = Health()
    alerts = Alerts(url)
    atexit.register(alerts.flush)
    if not url:
        print("Discord alerts off: no DISCORD_WEBHOOK_URL")
    w = LogWriter(sys.stdout, log_dir, health, alerts)
    e = LogWriter(sys.stderr, log_dir, health, alerts)
    sys.stdout = w
    sys.stderr = e
    install_hooks()
    prune_old_logs(log_dir)
    try:
        health.load(log_dir)
    except Exception:
        pass
    health.starts += 1
    record_start(log_dir, alerts=alerts)
    try:
        health.write(log_dir)
    except Exception:
        pass
    threading.Thread(target=_health_loop, args=(log_dir, health, alerts, daily), daemon=True).start()
    return health, alerts
