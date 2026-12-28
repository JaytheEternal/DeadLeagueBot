import contextlib
import io
import json
import threading
import urllib.error
import urllib.request


def mod():
    import timed_messages
    return timed_messages


def check(got, want):
    if got != want:
        raise AssertionError(repr(got)[:200] + " vs " + repr(want)[:200])


def json_body(value):
    return json.dumps(value).encode("utf-8")


class FakeAnswer:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, n=-1):
        if n is None or n < 0:
            return self.body
        return self.body[:n]


class FakeOpener:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, request, timeout=None):
        self.calls.append((request, timeout))
        item = self.answers.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeTM:
    def __init__(self, token_client_id=None, client_id="cid123", password="oauth:sekrettoken"):
        self.token_client_id = token_client_id
        self.client_id = client_id
        self.password_value = password
        self.check_calls = 0
        self.raise_check = False

    def irc_password(self):
        return self.password_value

    def check(self):
        self.check_calls += 1
        if self.raise_check:
            raise RuntimeError("check boom")


class FakeBot:
    def __init__(self, timers=False, raise_on_run=False):
        self.timers = timers
        self.raise_on_run = raise_on_run
        self.calls = []

    def has_timers(self):
        return self.timers

    def run_timers(self, live_state, now):
        self.calls.append((live_state, now))
        if self.raise_on_run:
            raise RuntimeError("bot boom")


class FakeLive:
    def __init__(self, states=None):
        self.refresh_calls = []
        self.states = states or {}
        self.fail_next = False

    def refresh(self, logins, now):
        self.refresh_calls.append((list(logins), now))
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("refresh boom")

    def state(self, login, now):
        return self.states.get(login)


def test_t2_request():
    m = mod()
    opener = FakeOpener([FakeAnswer(200, json_body(dict(data=list())))])
    got = m.fetch_live(["alice", "bob"], "sekrettoken", "cid123", opener=opener)
    check(got, set())
    check(len(opener.calls), 1)
    request, timeout = opener.calls[0]
    check(request.full_url, "https://api.twitch.tv/helix/streams?user_login=alice&user_login=bob&first=100")
    check(request.get_header("Authorization"), "Bearer sekrettoken")
    check(request.get_header("Client-id"), "cid123")
    check(timeout, 10)
    opener2 = FakeOpener([])
    check(m.fetch_live([], "sekrettoken", "cid123", opener=opener2), set())
    check(len(opener2.calls), 0)
    logins = []
    for i in range(101):
        logins.append("user" + str(i))
    opener3 = FakeOpener([FakeAnswer(200, json_body(dict(data=list()))), FakeAnswer(200, json_body(dict(data=list())))])
    check(m.fetch_live(logins, "sekrettoken", "cid123", opener=opener3), set())
    check(len(opener3.calls), 2)
    check(opener3.calls[0][0].full_url.count("user_login="), 100)
    check(opener3.calls[1][0].full_url.count("user_login="), 1)


def test_t2_answer():
    m = mod()
    items = []
    items.append(dict(type="live", user_login="BoB"))
    items.append(dict(type="", user_login="alice"))
    items.append(dict(type="live"))
    items.append(dict(type="live", user_login="carol"))
    items.append("junk")
    items.append(dict(type="live", user_login=42))
    opener = FakeOpener([FakeAnswer(200, json_body(dict(data=items)))])
    check(m.fetch_live(["bob", "alice", "carol"], "sekrettoken", "cid123", opener=opener), set(["bob", "carol"]))


def test_t2_errors():
    m = mod()

    def grab(opener):
        try:
            m.fetch_live(["alice"], "sekrettoken", "cid123", opener=opener)
        except Exception as exc:
            return exc
        raise AssertionError("no error raised")

    exc = grab(FakeOpener([urllib.error.HTTPError("https://x", 401, "no", None, None)]))
    check(isinstance(exc, m.LiveAuthError), True)
    check(str(exc), "HTTP 401")
    check("sekrettoken" in str(exc), False)
    check("cid123" in str(exc), False)
    exc = grab(FakeOpener([urllib.error.HTTPError("https://x", 500, "no", None, None)]))
    check(isinstance(exc, m.LiveError), True)
    check(isinstance(exc, m.LiveAuthError), False)
    check(str(exc), "HTTP 500")
    check("sekrettoken" in str(exc), False)
    check("cid123" in str(exc), False)
    cases = []
    cases.append(FakeOpener([urllib.error.URLError("boom")]))
    cases.append(FakeOpener([OSError("boom")]))
    cases.append(FakeOpener([FakeAnswer(204, b"")]))
    cases.append(FakeOpener([FakeAnswer(204, json_body(dict(data=list())))]))
    cases.append(FakeOpener([FakeAnswer(200, b"not json")]))
    cases.append(FakeOpener([FakeAnswer(200, json_body(list()))]))
    cases.append(FakeOpener([FakeAnswer(200, json_body(dict(data="x")))]))
    cases.append(FakeOpener([FakeAnswer(200, b"x" * (m.MAX_ANSWER + 1))]))
    cases.append(FakeOpener([FakeAnswer(200, json_body(dict(data=list())) + b" " * m.MAX_ANSWER)]))
    for opener in cases:
        exc = grab(opener)
        check(isinstance(exc, m.LiveError), True)
        check(isinstance(exc, m.LiveAuthError), False)
        check("sekrettoken" in str(exc), False)
        check("cid123" in str(exc), False)


def test_t3_states():
    m = mod()
    calls = []

    def fake_fetch(logins, token, client_id):
        calls.append((list(logins), token, client_id))
        return set(["alice"])

    lc = m.LiveCheck(FakeTM(), fetch=fake_fetch)
    check(lc.state("alice", 0), None)
    check(lc.state("bob", 0), None)
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice", "bob"], 0)
    check(len(calls), 1)
    check(lc.state("alice", 0), True)
    check(lc.state("bob", 0), False)
    check(lc.state("carol", 0), None)
    check(lc.state("ALICE", 0), True)
    check(lc.state("alice", 299), True)
    check(lc.state("bob", 299), False)
    check(lc.state("alice", 300), None)
    check(lc.state("bob", 300), None)


def test_t3_pace():
    m = mod()
    calls = []
    failing = [False]

    def fake_fetch(logins, token, client_id):
        calls.append((list(logins), token, client_id))
        if failing[0]:
            raise m.LiveError("boom")
        return set(["alice"])

    lc = m.LiveCheck(FakeTM(), fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice"], 0)
        lc.refresh(["alice"], 59)
        check(len(calls), 1)
        lc.refresh(["alice"], 60)
        check(len(calls), 2)
        failing[0] = True
        lc.refresh(["alice"], 120)
        check(len(calls), 3)
        lc.refresh(["alice"], 179)
        check(len(calls), 3)
        lc.refresh(["alice"], 180)
        check(len(calls), 4)


def test_t3_failure():
    m = mod()
    calls = []
    failing = [False]

    def fake_fetch(logins, token, client_id):
        calls.append((list(logins), token, client_id))
        if failing[0]:
            raise m.LiveError("boom")
        return set(["alice"])

    lc = m.LiveCheck(FakeTM(), fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice", "bob"], 0)
    check(lc.state("alice", 0), True)
    failing[0] = True
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        lc.refresh(["alice", "bob"], 60)
        lc.refresh(["alice", "bob"], 120)
        lc.refresh(["alice", "bob"], 180)
    check(out.getvalue().count("Live check failed: "), 1)
    check(lc.state("alice", 200), True)
    check(lc.state("bob", 200), False)
    check(lc.state("alice", 300), None)
    failing[0] = False
    out2 = io.StringIO()
    with contextlib.redirect_stdout(out2):
        lc.refresh(["alice", "bob"], 240)
    check(out2.getvalue().count("Live check works again"), 1)
    check(lc.state("alice", 240), True)


def test_t3_auth():
    m = mod()
    tm = FakeTM()
    calls = []

    def fake_fetch(logins, token, client_id):
        calls.append((list(logins), token, client_id))
        raise m.LiveAuthError("HTTP 401")

    lc = m.LiveCheck(tm, fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice"], 0)
        check(tm.check_calls, 1)
        lc.refresh(["alice"], 60)
        check(tm.check_calls, 1)
        lc.refresh(["alice"], 600)
        check(tm.check_calls, 2)
    tm.raise_check = True
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice"], 1200)
    check(tm.check_calls, 3)


def test_t3_client_id():
    m = mod()
    calls = []

    def fake_fetch(logins, token, client_id):
        calls.append((list(logins), token, client_id))
        return set()

    tm = FakeTM(token_client_id="tokid", client_id="other")
    lc = m.LiveCheck(tm, fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc.refresh(["alice"], 0)
    check(len(calls), 1)
    check(calls[0][1], "sekrettoken")
    check(calls[0][2], "tokid")
    calls.clear()
    tm2 = FakeTM(token_client_id=None, client_id="plainid")
    lc2 = m.LiveCheck(tm2, fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc2.refresh(["alice"], 0)
    check(len(calls), 1)
    check(calls[0][1], "sekrettoken")
    check(calls[0][2], "plainid")
    calls.clear()
    tm3 = FakeTM(token_client_id=None, client_id="")
    lc3 = m.LiveCheck(tm3, fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc3.refresh(["alice"], 0)
    check(len(calls), 0)
    check(tm3.check_calls, 1)
    tm4 = FakeTM(token_client_id=None, client_id=None)
    lc4 = m.LiveCheck(tm4, fetch=fake_fetch)
    with contextlib.redirect_stdout(io.StringIO()):
        lc4.refresh(["alice"], 0)
    check(len(calls), 0)
    check(tm4.check_calls, 1)


def test_t4_tick():
    m = mod()
    live = FakeLive()
    bots = dict(a=FakeBot(timers=False), b=FakeBot(timers=False))
    with contextlib.redirect_stdout(io.StringIO()):
        m.tick(bots, live, 42)
    check(live.refresh_calls, [])
    live2 = FakeLive(states=dict(a=True, c=False))
    bot_a = FakeBot(timers=True)
    bot_b = FakeBot(timers=False)
    bot_c = FakeBot(timers=True)
    bots2 = dict(a=bot_a, b=bot_b, c=bot_c)
    with contextlib.redirect_stdout(io.StringIO()):
        m.tick(bots2, live2, 42)
    check(live2.refresh_calls, [(["a", "c"], 42)])
    check(bot_a.calls, [(True, 42)])
    check(bot_b.calls, [])
    check(bot_c.calls, [(False, 42)])
    live3 = FakeLive(states=dict(a=True, c=False))
    bad = FakeBot(timers=True, raise_on_run=True)
    good = FakeBot(timers=True)
    bots3 = dict(a=bad, c=good)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.tick(bots3, live3, 7)
    check("Timed message error: RuntimeError [#a]" in out.getvalue(), True)
    check(good.calls, [(False, 7)])


def test_t5_run():
    m = mod()
    waits = []
    results = [False, False, True]

    def fake_wait(seconds):
        waits.append(seconds)
        return results.pop(0)

    live = FakeLive(states=dict(a=True))
    bot = FakeBot(timers=True)
    bots = dict(a=bot)
    m.run(bots, FakeTM(), object(), clock=lambda: 7, wait=fake_wait, live=live)
    check(len(waits), 3)
    check(waits[0], m.TICK_SECONDS)
    check(waits, [m.TICK_SECONDS, m.TICK_SECONDS, m.TICK_SECONDS])
    check(len(live.refresh_calls), 2)
    check(len(bot.calls), 2)
    waits2 = []
    results2 = [False, False, True]

    def fake_wait2(seconds):
        waits2.append(seconds)
        return results2.pop(0)

    live2 = FakeLive(states=dict(a=True))
    live2.fail_next = True
    bot2 = FakeBot(timers=True)
    bots2 = dict(a=bot2)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.run(bots2, FakeTM(), object(), clock=lambda: 9, wait=fake_wait2, live=live2)
    check("Timed message error: RuntimeError" in out.getvalue(), True)
    check(len(waits2), 3)
    check(len(bot2.calls), 1)


def test_t6_start():
    m = mod()
    stop_event = threading.Event()
    thread = m.start(dict(), FakeTM(), stop_event)
    check(isinstance(thread, threading.Thread), True)
    check(thread.daemon, True)
    stop_event.set()
    thread.join(5)
    check(thread.is_alive(), False)


def test_t7_client_id():
    import twitch_auth
    original = twitch_auth.validate
    try:
        def fake_validate(*args, **kwargs):
            return dict(login="someone", client_id="abc", user_id="42", expires_in=3600, scope="")

        twitch_auth.validate = fake_validate
        manager = twitch_auth.TokenManager("oauth:x")
        check(manager.token_client_id, None)
        manager.check()
        check(manager.token_client_id, "abc")

        def fake_validate_missing(*args, **kwargs):
            return dict(login="someone", user_id="42", expires_in=3600, scope="")

        twitch_auth.validate = fake_validate_missing
        manager2 = twitch_auth.TokenManager("oauth:x")
        check(manager2.token_client_id, None)
        manager2.check()
        check(manager2.token_client_id, None)
    finally:
        twitch_auth.validate = original


if __name__ == "__main__":
    tests = []
    tests.append(test_t2_request)
    tests.append(test_t2_answer)
    tests.append(test_t2_errors)
    tests.append(test_t3_states)
    tests.append(test_t3_pace)
    tests.append(test_t3_failure)
    tests.append(test_t3_auth)
    tests.append(test_t3_client_id)
    tests.append(test_t4_tick)
    tests.append(test_t5_run)
    tests.append(test_t6_start)
    tests.append(test_t7_client_id)
    failures = 0
    for test in tests:
        try:
            test()
        except Exception as exc:
            failures += 1
            print("FAIL: " + test.__name__ + " " + str(exc))
    if failures:
        raise SystemExit(1)
    print("TIMEDMSG OK")
