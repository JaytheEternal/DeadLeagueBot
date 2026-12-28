import contextlib
import io
import json
import threading


KEY = "k" * 40
URL = "https://page.example"


def mod():
    import ad_breaks
    return ad_breaks


def check(got, want):
    if got != want:
        raise AssertionError(repr(got)[:200] + " vs " + repr(want)[:200])


def brace(word):
    return chr(123) + word + chr(125)


def make_break(bid, channel, age, duration):
    return dict(id=bid, channel=channel, age=age, duration=duration)


def good_answer(connected, breaks):
    return FakeAnswer(200, json.dumps(dict(v=1, connected=connected, breaks=breaks)).encode())


class FakeAnswer:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, n=-1):
        if n is None or n < 0:
            return self.body
        return self.body[:n]


class FakeOpener:
    def __init__(self, answers=None, connected=1, fake_time=None):
        self.answers = list(answers) if answers is not None else []
        self.connected = connected
        self.fake_time = fake_time
        self.calls = []
        self.times = []

    def __call__(self, request, timeout=None, **kwargs):
        if timeout is None and "timeout" in kwargs:
            timeout = kwargs["timeout"]
        self.calls.append((request, timeout))
        if self.fake_time is not None:
            self.times.append(self.fake_time.t)
        if not self.answers:
            return FakeAnswer(200, json.dumps(dict(v=1, connected=self.connected, breaks=[])).encode())
        nxt = self.answers.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


class FakeBot:
    def __init__(self, fake_time=None, fail=False):
        self.fake_time = fake_time
        self.fail = fail
        self.calls = []
        self.times = []

    def post_ad(self, kind, seconds):
        self.calls.append((kind, seconds))
        if self.fake_time is not None:
            self.times.append(self.fake_time.t)
        if self.fail:
            raise RuntimeError("boom")


class FakeTime:
    def __init__(self, stop_at):
        self.t = 1000.0
        self.stop_at = stop_at

    def clock(self):
        return self.t

    def wait(self, seconds):
        self.t = self.t + seconds
        return self.t >= self.stop_at


def expect_value_error(m, opener):
    try:
        m.fetch(URL, KEY, opener=opener)
    except ValueError:
        return
    raise AssertionError("ValueError expected")


def test_a1_length():
    m = mod()
    check(m.length_text(1), "1 second")
    check(m.length_text(30), "30 seconds")
    check(m.length_text(60), "1 minute")
    check(m.length_text(90), "90 seconds")
    check(m.length_text(120), "2 minutes")
    check(m.length_text(150), "150 seconds")
    check(m.length_text(180), "3 minutes")


def test_a2_text():
    m = mod()
    start_text = "Ads are running for " + brace("length") + ", back soon!"
    end_text = "Ads are over, welcome back!"
    check(m.DEFAULT_START, start_text)
    check(m.DEFAULT_END, end_text)
    check(m.text_ok(start_text), start_text)
    check(m.text_ok(end_text), end_text)
    check(m.text_ok(brace("LENGTH")), brace("LENGTH"))
    check(m.text_ok(brace("socials")), brace("socials"))
    check(m.text_ok(brace("size")), None)
    check(m.text_ok("/ban x"), None)
    check(m.text_ok(""), None)
    check(m.text_ok(5), None)
    check(m.text_ok("x" * 450), "x" * 450)
    check(m.text_ok("x" * 451), None)
    long_text = "x" * 439 + " " + brace("length")
    check(len(long_text), 448)
    check(m.text_ok(long_text), None)


def test_a3_check():
    m = mod()
    given = dict(start=dict(on=True, text="Ads  are   running"), end=dict(on=False, text="Done  now"))
    want = dict(start=dict(on=True, text="Ads are running"), end=dict(on=False, text="Done now"))
    check(m.check_ads(given), want)
    check(given, dict(start=dict(on=True, text="Ads  are   running"), end=dict(on=False, text="Done  now")))
    check(m.check_ads(dict(start=dict(on=True, text="Hi"))), None)
    check(m.check_ads(dict(start=dict(on=True, text="Hi"), end=dict(on=True, text="Bye"), other=dict(on=True, text="Yo"))), None)
    check(m.check_ads(dict(start=dict(on=1, text="Hi"), end=dict(on=True, text="Bye"))), None)
    check(m.check_ads(dict(start=dict(on=True, text="Hi"), end=dict(on=False, text="/ban x"))), None)
    check(m.check_ads([]), None)
    check(m.check_ads(None), None)
    check(m.check_ads(dict(start=dict(on=True, text="Hi", extra="x"), end=dict(on=True, text="Bye"))), None)


def test_a4_default():
    m = mod()
    default = dict(start=dict(on=True, text="Ads are running for " + brace("length") + ", back soon!"), end=dict(on=True, text="Ads are over, welcome back!"))
    check(m.ads_of(dict()), default)
    check(m.ads_of(None), default)
    check(m.ads_of("text"), default)
    check(m.ads_of(dict(ads="bad")), default)
    check(m.ads_of(dict(ads=[])), default)
    good = dict(start=dict(on=True, text="Hi there"), end=dict(on=False, text="Bye"))
    check(m.ads_of(dict(ads=good)), good)
    first = m.ads_of(dict())
    first["start"]["text"] = "Changed"
    first["start"]["on"] = False
    first["end"]["text"] = "Changed too"
    check(m.ads_of(dict()), default)
    check(m.check_ads(m.ads_of(None)), default)


def test_a5_fill():
    m = mod()
    given = brace("length") + " / " + brace("LENGTH") + " / " + brace("rank")
    want = "2 minutes / 2 minutes / " + brace("rank")
    check(m.with_length(given, 120), want)
    check(m.with_length(brace("Length"), 60), "1 minute")


def test_b1_known():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 1000.0)
    check(tracker.due(1000.0), [("alice", "start", 90)])
    tracker.note([make_break("b1", "alice", 1, 90)], 1001.0)
    check(tracker.due(1001.0), [])
    tracker.note([make_break("b1", "alice", 0, 90)], 8199.0)
    check(tracker.due(8199.0), [])


def test_b1_replace():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 1000.0)
    check(tracker.due(1000.0), [("alice", "start", 90)])
    tracker.note([make_break("b2", "alice", 0, 90)], 1010.0)
    tracker.note([make_break("b3", "bob", 0, 90)], 1010.0)
    check(tracker.due(1010.0), [("alice", "start", 90), ("bob", "start", 90)])
    tracker.note([make_break("b4", "alice", 20, 90)], 1020.0)
    check(tracker.due(1020.0), [])
    check(tracker.due(1090.0), [])
    check(tracker.due(1100.0), [("alice", "end", 90), ("bob", "end", 90)])


def test_b2_start():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 3, 90)], 1000.0)
    check(tracker.due(1000.0), [("alice", "start", 90)])
    check(tracker.due(1000.0), [])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 30, 90)], 1000.0)
    check(tracker.due(1000.0), [("alice", "start", 90)])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 31, 90)], 1000.0)
    check(tracker.due(1000.0), [])
    check(tracker.due(1030.0), [])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 25, 20)], 1000.0)
    check(tracker.due(1000.0), [("alice", "end", 20)])


def test_b2_end():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 100.0)
    check(tracker.due(100.0), [("alice", "start", 90)])
    check(tracker.due(189.0), [])
    check(tracker.due(190.0), [("alice", "end", 90)])
    check(tracker.due(190.0), [])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 100.0)
    check(tracker.due(220.0), [("alice", "end", 90)])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 100.0)
    check(tracker.due(221.0), [])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 40, 90)], 100.0)
    check(tracker.due(100.0), [])
    check(tracker.due(150.0), [("alice", "end", 90)])


def test_b2_whole():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 2.5, 90)], 1000.25)
    check(repr(tracker.due(1000.25)), "[('alice', 'start', 90)]")
    check(repr(tracker.due(1087.75)), "[('alice', 'end', 90)]")


def test_b2_over():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 100, 90)], 1000.0)
    check(tracker.due(1000.0), [("alice", "end", 90)])
    check(tracker.due(1001.0), [])
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 121, 90)], 1000.0)
    check(tracker.due(1000.0), [])


def test_b3_wait():
    m = mod()
    tracker = m.AdTracker()
    check(tracker.next_wait(1000.0, 5), 5)
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 1000.0)
    check(tracker.next_wait(1088.0, 5), 2)
    check(tracker.next_wait(1090.0, 5), 0.5)
    check(tracker.next_wait(1095.0, 5), 0.5)
    check(tracker.due(1090.0), [("alice", "end", 90)])
    check(tracker.next_wait(1090.0, 5), 5)


def test_b3_late():
    m = mod()
    tracker = m.AdTracker()
    tracker.note([make_break("b1", "alice", 0, 90)], 1000.0)
    check(tracker.due(1121.0), [])
    check(tracker.next_wait(1121.0, 5), 5)


def test_c_fetch():
    m = mod()
    opener = FakeOpener([good_answer(2, [make_break("b1", "alice", 0, 90)])])
    check(m.fetch(URL, KEY, opener=opener), (2, [make_break("b1", "alice", 0, 90)]))
    check(len(opener.calls), 1)
    request, timeout = opener.calls[0]
    check(request.full_url, "https://page.example/bot/ads")
    check(request.get_method(), "GET")
    check(request.get_header("Authorization"), "Bearer " + KEY)
    check(request.get_header("User-agent"), "DeadLeagueBot")
    check(timeout, 10)
    opener = FakeOpener([good_answer(1, [])])
    check(m.fetch(URL + "/", KEY, opener=opener), (1, []))
    check(opener.calls[0][0].full_url, "https://page.example/bot/ads")


def test_c_bad():
    m = mod()
    expect_value_error(m, FakeOpener([FakeAnswer(404, json.dumps(dict(v=1, connected=1, breaks=[])).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, ("x" * 65537).encode())]))
    padded = json.dumps(dict(v=1, connected=1, breaks=[])).encode() + b" " * 65537
    expect_value_error(m, FakeOpener([FakeAnswer(200, padded)]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, b"not json")]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps([1, 2]).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(v=2, connected=1, breaks=[])).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(connected=1, breaks=[])).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(v=1, connected=True, breaks=[])).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(v=1, connected=1.5, breaks=[])).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(v=1, connected=1, breaks=dict())).encode())]))
    expect_value_error(m, FakeOpener([FakeAnswer(200, json.dumps(dict(v=1, connected=1)).encode())]))
    try:
        m.fetch(URL, KEY, opener=FakeOpener([FakeAnswer(500, json.dumps(dict(v=1, connected=1, breaks=[])).encode())]))
    except ValueError as exc:
        check(KEY in str(exc), False)
    else:
        raise AssertionError("ValueError expected")
    good = make_break("good", "alice", 0, 90)
    bad_items = []
    bad_items.append(dict(id=5, channel="alice", age=0, duration=90))
    bad_items.append(dict(id="x1", channel=5, age=0, duration=90))
    bad_items.append(dict(id="x2", channel="alice", age=True, duration=90))
    bad_items.append(dict(id="x3", channel="alice", age=-1, duration=90))
    bad_items.append(dict(id="x4", channel="alice", age=7201, duration=90))
    bad_items.append(dict(id="x5", channel="alice", age="0", duration=90))
    bad_items.append(dict(id="x6", channel="alice", age=0, duration=True))
    bad_items.append(dict(id="x7", channel="alice", age=0, duration=0))
    bad_items.append(dict(id="x8", channel="alice", age=0, duration=3601))
    bad_items.append(dict(id="x9", channel="alice", age=0, duration=90.5))
    bad_items.append("oops")
    bad_items.append(5)
    opener = FakeOpener([good_answer(1, bad_items + [good])])
    check(m.fetch(URL, KEY, opener=opener), (1, [good]))
    items = []
    for i in range(101):
        items.append(dict(id="b" + str(i), channel="alice", age=0, duration=90))
    opener = FakeOpener([good_answer(1, items)])
    result = m.fetch(URL, KEY, opener=opener)
    check(result[0], 1)
    check(len(result[1]), 100)
    check(result[1][0], dict(id="b0", channel="alice", age=0, duration=90))


def test_d_post():
    m = mod()
    ft = FakeTime(1110.0)
    bot = FakeBot(fake_time=ft)
    opener = FakeOpener([good_answer(1, [make_break("b1", "alice", 0, 90), make_break("b2", "mallory", 0, 90)])], fake_time=ft)
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        m.run(dict(alice=bot), URL, KEY, threading.Event(), opener=opener, clock=ft.clock, wait=ft.wait)
    check(bot.calls, [("start", 90), ("end", 90)])
    check(bot.times, [1015.0, 1105.0])
    check(stream.getvalue(), "")


def test_d_rhythm():
    m = mod()
    ft = FakeTime(1076.0)
    opener = FakeOpener([], connected=0, fake_time=ft)
    m.run(dict(), URL, KEY, threading.Event(), opener=opener, clock=ft.clock, wait=ft.wait)
    check(opener.times, [1015.0, 1075.0])
    ft = FakeTime(1026.0)
    opener = FakeOpener([], connected=1, fake_time=ft)
    m.run(dict(), URL, KEY, threading.Event(), opener=opener, clock=ft.clock, wait=ft.wait)
    check(opener.times, [1015.0, 1020.0, 1025.0])


def test_d_failure():
    m = mod()
    ft = FakeTime(3126.0)
    bot = FakeBot(fake_time=ft)
    answers = [good_answer(1, [make_break("b1", "alice", 0, 90)])]
    for i in range(6):
        answers.append(RuntimeError("down"))
    answers.append(good_answer(1, []))
    opener = FakeOpener(answers, fake_time=ft)
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        m.run(dict(alice=bot), URL, KEY, threading.Event(), opener=opener, clock=ft.clock, wait=ft.wait)
    check(opener.times, [1015.0, 1020.0, 1080.0, 1200.0, 1440.0, 1920.0, 2520.0, 3120.0, 3125.0])
    check(bot.calls, [("start", 90), ("end", 90)])
    check(bot.times, [1015.0, 1105.0])
    check(stream.getvalue().splitlines(), ["Ad break check failed: RuntimeError", "Ad break check works again"])


def test_d_botfail():
    m = mod()
    ft = FakeTime(1016.0)
    alice = FakeBot(fake_time=ft, fail=True)
    bob = FakeBot(fake_time=ft)
    opener = FakeOpener([good_answer(1, [make_break("b1", "alice", 0, 90), make_break("b2", "bob", 0, 90)])], fake_time=ft)
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        m.run(dict(alice=alice, bob=bob), URL, KEY, threading.Event(), opener=opener, clock=ft.clock, wait=ft.wait)
    check(bob.calls, [("start", 90)])
    check(bob.times, [1015.0])
    check(alice.calls, [("start", 90)])
    check(stream.getvalue().splitlines(), ["Ad break message error: RuntimeError [#alice]"])


def test_d_start():
    m = mod()
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        check(m.start(dict(), "bad", KEY, threading.Event()), None)
    check(stream.getvalue(), "")
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        check(m.start(dict(), URL, "short", threading.Event()), None)
    check(stream.getvalue(), "")
    event = threading.Event()
    event.set()
    thread = m.start(dict(), URL, KEY, event)
    check(isinstance(thread, threading.Thread), True)
    check(thread.daemon, True)
    thread.join()
    check(thread.is_alive(), False)


TESTS = [test_a1_length, test_a2_text, test_a3_check, test_a4_default, test_a5_fill, test_b1_known, test_b1_replace, test_b2_start, test_b2_end, test_b2_whole, test_b2_over, test_b3_wait, test_b3_late, test_c_fetch, test_c_bad, test_d_post, test_d_rhythm, test_d_failure, test_d_botfail, test_d_start]


if __name__ == "__main__":
    failures = []
    for test in TESTS:
        try:
            test()
        except Exception as exc:
            failures.append(test)
            print("FAIL: " + test.__name__ + " " + str(exc))
    if failures:
        raise SystemExit(1)
    print("ADBREAKS OK")
