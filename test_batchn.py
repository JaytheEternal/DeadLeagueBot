# test_batchn.py - proof for SPEC BN (parts N1, N2, N3). Offline: no network.
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

try:
    import alltime
    import botlog
    import deadleaguebot
    import game_watcher
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

NL = chr(10)
W1 = dict(match_id="M1", win=True, mode="league")
W2 = dict(match_id="M2", win=True, mode="league")
L1 = dict(match_id="L1", win=False, mode="league")
ARAM = dict(match_id="A1", win=True, mode="aram")


def tmpdir():
    return tempfile.mkdtemp(prefix="bn_")


def mkbot(tmp, session_path=None, riot_id=None):
    return deadleaguebot.Bot("deadleaguebot", "ch", dry_run=True,
                             alltime_path=os.path.join(tmp, "alltime.json"),
                             session_path=session_path,
                             riot_id=riot_id)


def got_want(what, got, want):
    if got != want:
        raise AssertionError(what + ": got " + repr(got) + " vs want " + repr(want))


def call_capturing(fn):
    """Run fn with stdout captured; returns (return_value, captured_text)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = fn()
    return r, out.getvalue()


# ------------------------------------------------------------------
# N1: session reset after 3 h with no game
# ------------------------------------------------------------------

def test_n1a_init_none():
    tmp = tmpdir()
    b = mkbot(tmp)
    got_want("has session_last_game", hasattr(b, "session_last_game"), True)
    if hasattr(b, "session_last_game"):
        got_want("session_last_game value", b.session_last_game, None)


def test_n1b_none():
    tmp = tmpdir()
    b = mkbot(tmp)
    b.session_wins = 2
    b.session_losses = 1
    b.session_remakes = 0
    b.session_streak = 2
    r, _ = call_capturing(lambda: b._expire_session(12345.0))
    got_want("None last -> False", r, False)
    got_want("tallies unchanged", (b.session_wins, b.session_losses, b.session_remakes, b.session_streak), (2, 1, 0, 2))


def test_n1b_edges():
    tmp = tmpdir()
    base = 1000.0
    for gap, want in ((10799.0, False), (10800.0, True), (10801.0, True), (-5.0, False)):
        b = mkbot(tmp)
        b.session_last_game = base
        b.session_wins = 3
        r, _ = call_capturing(lambda: b._expire_session(base + gap))
        got_want("gap " + repr(gap) + " -> " + repr(want), r, want)
        if not want:
            got_want("tallies kept at gap " + repr(gap), b.session_wins, 3)


def test_n1b_keeps_counted():
    tmp = tmpdir()
    b = mkbot(tmp)
    b.session_last_game = 0.0
    b.session_counted = set(["M1", "M2"])
    b.mode_sessions = dict(league=dict(wins=1, losses=0, remakes=0, streak=1))
    r, _ = call_capturing(lambda: b._expire_session(20000.0))
    got_want("reset happened", r, True)
    got_want("session_counted kept", b.session_counted, set(["M1", "M2"]))
    got_want("mode_sessions reset", b.mode_sessions, dict())
    got_want("session_last_game untouched", b.session_last_game, 0.0)


def test_n1b_prints():
    tmp = tmpdir()
    b = mkbot(tmp)
    b.session_last_game = 0.0
    _, out = call_capturing(lambda: b._expire_session(20000.0))
    if "Session reset: no game for 3+ hours" not in out:
        raise AssertionError("Session reset line: got " + repr(out) + " vs want 'Session reset: no game for 3+ hours' in stdout")


def test_n1c_same_session():
    tmp = tmpdir()
    b = mkbot(tmp)
    silent(lambda: b.record_session(W1, now=0))
    silent(lambda: b.record_session(W2, now=10799))
    got_want("league wins", b.session_wins, 2)
    got_want("league losses", b.session_losses, 0)
    got_want("streak", b.session_streak, 2)


def silent(fn):
    with contextlib.redirect_stdout(io.StringIO()):
        fn()
    return None


def test_n1c_new_session():
    tmp = tmpdir()
    b = mkbot(tmp)
    silent(lambda: b.record_session(W1, now=0))
    silent(lambda: b.record_session(W2, now=10799))
    silent(lambda: b.record_session(L1, now=21599))
    got_want("league wins after reset", b.session_wins, 0)
    got_want("league losses after reset", b.session_losses, 1)
    got_want("streak after loss", b.session_streak, -1)


def test_n1c_mode_reset():
    tmp = tmpdir()
    b = mkbot(tmp)
    silent(lambda: b.record_session(ARAM, now=0))
    got_want("aram win counted", b.mode_sessions.get("aram", dict()).get("wins"), 1)
    silent(lambda: b.record_session(L1, now=20000))
    got_want("mode_sessions empty after gap", b.mode_sessions, dict())
    got_want("league wins", b.session_wins, 0)
    got_want("league losses", b.session_losses, 1)


def test_n1c_duplicate_no_reset():
    tmp = tmpdir()
    b = mkbot(tmp)
    r1, _ = call_capturing(lambda: b.record_session(W1, now=0))
    if r1 is None:
        raise AssertionError("first M1: got None vs want a record line")
    r2, _ = call_capturing(lambda: b.record_session(W1, now=20000))
    got_want("duplicate returns None", r2, None)
    got_want("wins still 1", b.session_wins, 1)
    got_want("losses still 0", b.session_losses, 0)


def test_n1c_sets_last():
    tmp = tmpdir()
    b = mkbot(tmp)
    silent(lambda: b.record_session(W1, now=500))
    got_want("session_last_game set", getattr(b, "session_last_game", None), 500)


def _write_session(path, last_game_time):
    data = dict(wins=1, losses=0, remakes=0, streak=1,
                mode_sessions=dict(), counted=["X1"], last_game_time=last_game_time)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def test_n1d_restore_sets_last():
    tmp = tmpdir()
    path = os.path.join(tmp, "session_state_ch.json")
    now = time.time()
    lgt = now - 60
    _write_session(path, lgt)
    b = mkbot(tmp, session_path=path)
    got_want("wins restored", b.session_wins, 1)
    got_want("session_last_game set from file", getattr(b, "session_last_game", None), lgt)


def test_n1d_old_file():
    tmp = tmpdir()
    path = os.path.join(tmp, "session_state_ch.json")
    now = time.time()
    lgt = now - (deadleaguebot.SESSION_GAP_SECONDS + 10)
    _write_session(path, lgt)
    b = mkbot(tmp, session_path=path)
    got_want("old file not restored", b.session_wins, 0)
    got_want("session_last_game None", getattr(b, "session_last_game", None), None)


# ------------------------------------------------------------------
# N2: glued log lines (one buffer per thread)
# ------------------------------------------------------------------

def _read_log(tmp):
    day = time.strftime("%Y-%m-%d", time.localtime())
    path = os.path.join(tmp, "bot-%s.log" % day)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [ln for ln in f.read().splitlines() if ln.strip()]


def test_n2_interleaved():
    tmp = tmpdir()
    writer = botlog.LogWriter(console=io.StringIO(), log_dir=tmp)
    a1 = threading.Event()
    b1 = threading.Event()
    a2 = threading.Event()
    b2 = threading.Event()
    a3 = threading.Event()

    def thread_a():
        writer.write("12:00:00 ")
        a1.set()
        if not b1.wait(10):
            raise AssertionError("N2 interleaved: thread B never started")
        writer.write("X [#a]")
        a2.set()
        if not b2.wait(10):
            raise AssertionError("N2 interleaved: thread B second piece missing")
        writer.write(NL)
        a3.set()

    def thread_b():
        if not a1.wait(10):
            raise AssertionError("N2 interleaved: thread A never started")
        writer.write("12:00:00 ")
        b1.set()
        if not a2.wait(10):
            raise AssertionError("N2 interleaved: thread A second piece missing")
        writer.write("Y [#b]")
        b2.set()
        if not a3.wait(10):
            raise AssertionError("N2 interleaved: thread A newline missing")
        writer.write(NL)

    ta = threading.Thread(target=thread_a)
    tb = threading.Thread(target=thread_b)
    ta.start()
    tb.start()
    ta.join(15)
    tb.join(15)
    lines = _read_log(tmp)
    joined = " | ".join(lines)
    got_want("two clean lines", len(lines), 2)
    if ("X [#a]" not in joined) or ("Y [#b]" not in joined):
        raise AssertionError("N2 interleaved lines: got " + repr(lines) + " vs want one line with X [#a] and one with Y [#b]")
    for ln in lines:
        if ("X [#a]" in ln) and ("Y [#b]" in ln):
            raise AssertionError("N2 glued line: got " + repr(ln) + " vs want no line with both tags")
        if "12:00:00 12:00:00" in ln:
            raise AssertionError("N2 glued timestamp: got " + repr(ln) + " vs want no doubled timestamp")


def test_n2_one_thread_join():
    tmp = tmpdir()
    writer = botlog.LogWriter(console=io.StringIO(), log_dir=tmp)
    writer.write("abc")
    writer.write("def" + NL)
    lines = _read_log(tmp)
    got_want("one line", len(lines), 1)
    got_want("pieces joined", lines[0].endswith("abcdef"), True)


def test_n2_blank():
    tmp = tmpdir()
    writer = botlog.LogWriter(console=io.StringIO(), log_dir=tmp)
    writer.write(NL)
    lines = _read_log(tmp)
    got_want("blank logs nothing", lines, [])


# ------------------------------------------------------------------
# N3: watcher diagnostic lines
# ------------------------------------------------------------------

class FakeResp:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body


def _set_urlopen(impl):
    orig = urllib.request.urlopen
    urllib.request.urlopen = impl
    return orig


def test_n3a_queue():
    orig = _set_urlopen(lambda req, timeout=None: FakeResp(json.dumps(dict(gameQueueConfigId=2400)).encode("utf-8")))
    try:
        w = game_watcher.GameWatcher("p", "na1", "k")
        r = w.is_in_game()
    finally:
        urllib.request.urlopen = orig
    got_want("in game", r, True)
    got_want("has last_queue_id", hasattr(w, "last_queue_id"), True)
    got_want("queue id from body", getattr(w, "last_queue_id", None), 2400)


def test_n3a_bad_body():
    orig = _set_urlopen(lambda req, timeout=None: FakeResp(b"not json"))
    try:
        w = game_watcher.GameWatcher("p", "na1", "k")
        r = w.is_in_game()
    finally:
        urllib.request.urlopen = orig
    got_want("in game", r, True)
    got_want("has last_queue_id", hasattr(w, "last_queue_id"), True)
    got_want("bad body -> None", getattr(w, "last_queue_id", None), None)


def test_n3a_404():
    def boom(req, timeout=None):
        raise urllib.error.HTTPError(getattr(req, "full_url", "?"), 404, "Not Found", dict(), None)

    orig = _set_urlopen(boom)
    try:
        w = game_watcher.GameWatcher("p", "na1", "k")
        r = w.is_in_game()
    finally:
        urllib.request.urlopen = orig
    got_want("404 -> False", r, False)


class FakeWatcher:
    def __init__(self, puuid, platform, api_key, poll_seconds=3, retries=5, retry_delay=1.0):
        self.puuid = puuid
        self.platform = platform
        self.api_key = api_key
        self.poll_seconds = poll_seconds
        self.label = None
        self.last_queue_id = 2400

    def is_in_game(self):
        return True

    def wait_for_game_end(self, timeout_seconds=7200):
        return dict(detected="not_in_game", attempts=1)


def test_n3b_line():
    tmp = tmpdir()
    b = mkbot(tmp)
    orig_cls = deadleaguebot.game_watcher.GameWatcher
    deadleaguebot.game_watcher.GameWatcher = FakeWatcher
    b._puuid = lambda: "p"
    b._current_riot_key = lambda: "key"

    def stop_and_miss():
        b.stop_event.set()
        return False

    b.check_for_new_match = stop_and_miss
    try:
        _, out = call_capturing(b.watch_live_game)
    finally:
        deadleaguebot.game_watcher.GameWatcher = orig_cls
    if "Watcher: game detected (queue 2400)" not in out:
        raise AssertionError("N3b line: got " + repr(out) + " vs want 'Watcher: game detected (queue 2400)' in stdout")


def test_n3c_now_watching():
    tmp = tmpdir()
    b = mkbot(tmp, riot_id="Owner#123")
    b._current_riot_key = lambda: "key"
    _, out = call_capturing(lambda: b._watcher_for_active(None, None, puuid="p"))
    if "Watcher: now watching Owner#123" not in out:
        raise AssertionError("N3c new watcher: got " + repr(out) + " vs want 'Watcher: now watching Owner#123'")
    watcher = game_watcher.GameWatcher("p", "na1", "k")
    _, out2 = call_capturing(lambda: b._watcher_for_active(watcher, "Owner#123"))
    if "now watching" in out2:
        raise AssertionError("N3c reuse branch: got " + repr(out2) + " vs want no 'now watching' print")


TESTS = [
    ("test_n1a_init_none", test_n1a_init_none),
    ("test_n1b_none", test_n1b_none),
    ("test_n1b_edges", test_n1b_edges),
    ("test_n1b_keeps_counted", test_n1b_keeps_counted),
    ("test_n1b_prints", test_n1b_prints),
    ("test_n1c_same_session", test_n1c_same_session),
    ("test_n1c_new_session", test_n1c_new_session),
    ("test_n1c_mode_reset", test_n1c_mode_reset),
    ("test_n1c_duplicate_no_reset", test_n1c_duplicate_no_reset),
    ("test_n1c_sets_last", test_n1c_sets_last),
    ("test_n1d_restore_sets_last", test_n1d_restore_sets_last),
    ("test_n1d_old_file", test_n1d_old_file),
    ("test_n2_interleaved", test_n2_interleaved),
    ("test_n2_one_thread_join", test_n2_one_thread_join),
    ("test_n2_blank", test_n2_blank),
    ("test_n3a_queue", test_n3a_queue),
    ("test_n3a_bad_body", test_n3a_bad_body),
    ("test_n3a_404", test_n3a_404),
    ("test_n3b_line", test_n3b_line),
    ("test_n3c_now_watching", test_n3c_now_watching),
]


def main():
    failures = 0
    for name, fn in TESTS:
        try:
            fn()
        except BaseException as e:
            failures += 1
            print("FAIL: %s %s" % (name, e))
    if failures == 0:
        print("BATCH N OK")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
