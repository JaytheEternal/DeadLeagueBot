import contextlib
import copy
import io
import json
import threading
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer

try:
    import web_settings
except Exception:
    print("FAIL: import")
    raise SystemExit(1)

KEY = "k" * 40
START_LINE = "Settings page off: check SETTINGS_URL and SETTINGS_SYNC_KEY"


def check(got, want):
    if got != want:
        raise AssertionError(str(got) + " vs " + str(want))


def check_true(cond, got, want):
    if not cond:
        raise AssertionError(str(got) + " vs " + str(want))


def good_url(name, value):
    return isinstance(value, str) and value.startswith("https://")


class FakeBot:
    def __init__(self, report, apply_map):
        self.report = report
        self.apply_map = apply_map
        self.calls = []

    def web_report(self):
        return self.report

    def apply_web_edit(self, field, value):
        self.calls.append((field, value))
        if field in self.apply_map:
            result = self.apply_map[field]
        else:
            result = (True, None)
        if result == "raise":
            raise RuntimeError("boom")
        return result


class FakeAnswer:
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload
        self.pos = 0

    def read(self, n):
        chunk = self.payload[self.pos:self.pos + n]
        self.pos = self.pos + len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeOpener:
    def __init__(self, status, payload, error=None):
        self.status = status
        self.payload = payload
        self.error = error
        self.requests = []
        self.timeouts = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        self.timeouts.append(timeout)
        if self.error is not None:
            raise self.error
        return FakeAnswer(self.status, self.payload)


def make_opener_for(body):
    return FakeOpener(200, json.dumps(body).encode("utf-8"))


def expect_value_error(opener):
    try:
        web_settings.exchange("https://page.example", KEY, dict(), list(), opener=opener)
    except ValueError as exc:
        check_true(KEY not in str(exc), str(exc), "no key in error")
        return str(exc)
    raise AssertionError("no ValueError vs ValueError")


def test_w1_link():
    entry = dict(links=dict(opgg="https://old.example", deeplol="https://dl.example"), riot_id="Aaa#NA1", other=7)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, ["Aaa#NA1"], "Aaa#NA1", "link.opgg", "https://good.example", good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["links"]["opgg"], "https://good.example")
    check(new_entry["links"]["deeplol"], "https://dl.example")
    check(new_entry["other"], 7)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, ["Aaa#NA1"], "Aaa#NA1", "link.discord", "https://good.example", good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["links"]["discord"], "https://good.example")
    check(new_entry["links"]["opgg"], "https://old.example")
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, ["Aaa#NA1"], "Aaa#NA1", "link.opgg", None, good_url)
    check((ok, reason, restart), (True, None, False))
    check_true("opgg" not in new_entry["links"], new_entry["links"], "no opgg")
    check(new_entry["links"]["deeplol"], "https://dl.example")
    entry2 = dict(links=dict(deeplol="https://dl.example"))
    ok, reason, new_entry, restart = web_settings.plan_edit(entry2, [], None, "link.opgg", None, good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["links"], dict(deeplol="https://dl.example"))
    check(web_settings.plan_edit(entry, [], None, "link.opgg", "http://bad.example", good_url), (False, "bad_link", None, False))
    check(web_settings.plan_edit(entry, [], None, "link.opgg", 5, good_url), (False, "bad_link", None, False))
    entry3 = dict(other=1)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry3, [], None, "link.opgg", "https://good.example", good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["links"], dict(opgg="https://good.example"))
    entry4 = dict(links="junk")
    ok, reason, new_entry, restart = web_settings.plan_edit(entry4, [], None, "link.opgg", "https://good.example", good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["links"], dict(opgg="https://good.example"))


def test_w1_switch():
    entry = dict(switches=dict(session=False, lolrecaps=True), other=3)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, [], None, "switch.lolrecaps", False, good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["switches"], dict(session=False, lolrecaps=False))
    check(new_entry["other"], 3)
    entry2 = dict(switches=dict(lolrecaps=False, session=False))
    ok, reason, new_entry, restart = web_settings.plan_edit(entry2, [], None, "switch.lolrecaps", True, good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["switches"], dict(session=False))
    entry3 = dict(switches=dict(lolrecaps=False))
    ok, reason, new_entry, restart = web_settings.plan_edit(entry3, [], None, "switch.lolrecaps", True, good_url)
    check((ok, reason, restart), (True, None, False))
    check_true("switches" not in new_entry, new_entry, "no switches key")
    check(web_settings.plan_edit(entry, [], None, "switch.lolrecaps", "false", good_url), (False, "bad_switch", None, False))
    check(web_settings.plan_edit(entry, [], None, "switch.lolrecaps", 0, good_url), (False, "bad_switch", None, False))
    check(web_settings.plan_edit(entry, [], None, "switch.lolrecaps", None, good_url), (False, "bad_switch", None, False))
    check(web_settings.plan_edit(entry, [], None, "switch.nope", True, good_url), (False, "unknown_field", None, False))
    entry4 = dict(switches="junk")
    ok, reason, new_entry, restart = web_settings.plan_edit(entry4, [], None, "switch.session", False, good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry["switches"], dict(session=False))


def test_w1_accounts():
    ok, reason, new_entry, restart = web_settings.plan_edit(dict(), [], None, "accounts", ["Some Test Name#NA1"], good_url)
    check((ok, reason, restart), (True, None, True))
    check(new_entry["riot_ids"], ["Some Test Name#NA1"])
    check(new_entry["riot_id"], "Some Test Name#NA1")
    value = ["Some Test Name#NA1", "Other#EU1"]
    ok, reason, new_entry, restart = web_settings.plan_edit(dict(), ["Old#NA1"], "some test name#na1", "accounts", value, good_url)
    check((ok, reason, restart), (True, None, True))
    check(new_entry["riot_id"], "Some Test Name#NA1")
    ok, reason, new_entry, restart = web_settings.plan_edit(dict(), ["Old#NA1"], "Missing#NA1", "accounts", value, good_url)
    check(new_entry["riot_id"], "Some Test Name#NA1")
    check(web_settings.plan_edit(dict(), [], None, "accounts", [], good_url), (False, "bad_accounts", None, False))
    six = ["Aaa#NA1", "Bbb#NA1", "Ccc#NA1", "Ddd#NA1", "Eee#NA1", "Fff#NA1"]
    check(web_settings.plan_edit(dict(), [], None, "accounts", six, good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", ["Aaa#NA1", "aaa#na1"], good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", ["aaa#na1", "Aaa#NA1"], good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", ["NoHash"], good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", ["A  B#NA1"], good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", ["Aaa#NA1" + chr(10)], good_url), (False, "bad_accounts", None, False))
    check(web_settings.plan_edit(dict(), [], None, "accounts", "Aaa#NA1", good_url), (False, "bad_accounts", None, False))
    entry = dict(riot_ids=["Aaa#NA1", "Bbb#EU1"], riot_id="Aaa#NA1", other=9)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, ["Aaa#NA1", "Bbb#EU1"], "Aaa#NA1", "accounts", ["Aaa#NA1", "Bbb#EU1"], good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry, entry)
    single = dict(riot_id="Aaa#NA1", other=9)
    ok, reason, new_entry, restart = web_settings.plan_edit(single, ["Aaa#NA1"], "Aaa#NA1", "accounts", ["Aaa#NA1"], good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry, single)


def test_w1_steam():
    ok, reason, new_entry, restart = web_settings.plan_edit(dict(), [], None, "steam", "76561197960278073", good_url)
    check((ok, reason, restart), (True, None, True))
    check(new_entry["deadlock"], dict(steam_id="12345"))
    entry = dict(deadlock=dict(steam_id="76561197960278073"))
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, [], None, "steam", "76561197960278073", good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry, entry)
    ok, reason, new_entry, restart = web_settings.plan_edit(entry, [], None, "steam", None, good_url)
    check((ok, reason, restart), (True, None, True))
    check_true("deadlock" not in new_entry, new_entry, "no deadlock")
    ok, reason, new_entry, restart = web_settings.plan_edit(dict(other=1), [], None, "steam", None, good_url)
    check((ok, reason, restart), (True, None, False))
    check(new_entry, dict(other=1))
    check(web_settings.plan_edit(dict(), [], None, "steam", "abc", good_url), (False, "bad_steam", None, False))
    check(web_settings.plan_edit(dict(), [], None, "steam", 5, good_url), (False, "bad_steam", None, False))


def test_w1_unknown():
    fields = ["riot_id", "", None, 5, "link", "link.x", "link.opgg.x"]
    for field in fields:
        check(web_settings.plan_edit(dict(), [], None, field, "x", good_url), (False, "unknown_field", None, False))


def test_w1_inputs_untouched():
    entry = dict(links=dict(opgg="https://old.example"), switches=dict(session=False), deadlock=dict(steam_id="12345"), riot_ids=["Aaa#NA1"], riot_id="Aaa#NA1", other=2)
    snapshot = copy.deepcopy(entry)
    riot_ids = ["Aaa#NA1"]
    riot_copy = list(riot_ids)
    check(web_settings.plan_edit(entry, riot_ids, "Aaa#NA1", "link.opgg", "https://good.example", good_url)[0], True)
    check(web_settings.plan_edit(entry, riot_ids, "Aaa#NA1", "switch.lolrecaps", False, good_url)[0], True)
    check(web_settings.plan_edit(entry, riot_ids, "Aaa#NA1", "accounts", ["Bbb#EU1"], good_url)[0], True)
    check(web_settings.plan_edit(entry, riot_ids, "Aaa#NA1", "steam", "76561197960278073", good_url)[0], True)
    check(entry, snapshot)
    check(riot_ids, riot_copy)


def test_w2_report():
    entry = dict(riot_ids=["Aaa#NA1"], riot_id="Aaa#NA1", links=dict(opgg="https://o", deeplol="https://d", discord="https://c", extra="x"), switches=dict(lolrecaps=False, lolrank=True, session=0), deadlock=dict(steam_id="76561197960278073"), streamer="x", unknown="y")
    report = web_settings.report(entry, ["Aaa#NA1"], "Aaa#NA1")
    check(sorted(report.keys()), sorted(["accounts", "links", "steam", "switches", "socials", "discordall", "timers", "commands", "ads"]))
    check(report["accounts"], ["Aaa#NA1"])
    check(report["links"], dict(opgg="https://o", deeplol="https://d", discord="https://c"))
    check(report["steam"], "12345")
    check(report["switches"], dict(lolrecaps=False, lolrank=True, lolkda=True, lolstats=True, dlrecaps=True, dlstats=True, session=True, greetings=True, help=True))
    check(web_settings.report(dict(), [], None), dict(accounts=[], links=dict(opgg=None, deeplol=None, discord=None), steam=None, switches=dict(lolrecaps=True, lolrank=True, lolkda=True, lolstats=True, dlrecaps=True, dlstats=True, session=True, greetings=True, help=True), socials=[], discordall=False, timers=[], commands=[], ads=dict(start=dict(on=True, text="Ads are running for {length}, back soon!"), end=dict(on=True, text="Ads are over, welcome back!"))))
    damaged = dict(riot_ids=[], riot_id="Solo#NA1", links=["x"], switches=["x"], deadlock=["x"])
    report2 = web_settings.report(damaged, [], "Solo#NA1")
    check(report2["accounts"], ["Solo#NA1"])
    check(report2["links"], dict(opgg=None, deeplol=None, discord=None))
    check(report2["steam"], None)
    check(report2["switches"], dict(lolrecaps=True, lolrank=True, lolkda=True, lolstats=True, dlrecaps=True, dlstats=True, session=True, greetings=True, help=True))
    check(web_settings.report(dict(riot_ids=[], riot_id=""), [], "")["accounts"], [])
    check(web_settings.report(dict(links=dict(opgg="", deeplol=5, discord="https://c")), [], None)["links"], dict(opgg=None, deeplol=None, discord="https://c"))


def test_w3_valid_url():
    check(web_settings.valid_url("https://example.com"), True)
    check(web_settings.valid_url("https://example.com/path"), True)
    check(web_settings.valid_url("http://example.com"), False)
    check(web_settings.valid_url("https://"), False)
    check(web_settings.valid_url("https:///path"), False)
    check(web_settings.valid_url("https://user:pass@example.com"), False)
    check(web_settings.valid_url("https://user@example.com"), False)
    check(web_settings.valid_url("https://example.com?x=1"), False)
    check(web_settings.valid_url("https://example.com#frag"), False)
    check(web_settings.valid_url(None), False)
    check(web_settings.valid_url(5), False)


def test_w4_request():
    channels = dict(c1=dict(accounts=["Aaa#NA1"]))
    results = [dict(channel="c1", field="link.opgg", id="1", ok=True, reason=None)]
    opener = make_opener_for(dict(v=1, edits=[]))
    got = web_settings.exchange("https://page.example/", KEY, channels, results, opener=opener)
    check(got, [])
    check(len(opener.requests), 1)
    request = opener.requests[0]
    check(request.full_url, "https://page.example/bot/sync")
    check(request.get_method(), "POST")
    check(request.get_header("Authorization"), "Bearer " + KEY)
    check(request.get_header("Content-type"), "application/json")
    check(request.get_header("User-agent"), "DeadLeagueBot")
    check(opener.timeouts, [10])
    check(json.loads(request.data.decode("utf-8")), dict(v=1, channels=channels, results=results))
    opener2 = make_opener_for(dict(v=1, edits=[]))
    web_settings.exchange("https://page.example", KEY, channels, results, opener=opener2)
    check(opener2.requests[0].full_url, "https://page.example/bot/sync")
    pad = "x" * (web_settings.MAX_ANSWER - 100)
    check(len(pad), 1048476)
    check(web_settings.exchange("https://page.example", KEY, channels, results, opener=make_opener_for(dict(v=1, edits=[], pad=pad))), [])


def test_w4_bad_answers():
    expect_value_error(FakeOpener(500, json.dumps(dict(v=1, edits=[])).encode("utf-8")))
    expect_value_error(FakeOpener(200, b"x" * 65537))
    expect_value_error(FakeOpener(200, json.dumps(dict(v=1, edits=[], pad="x" * 1048576)).encode("utf-8")))
    expect_value_error(FakeOpener(200, b"not json"))
    expect_value_error(FakeOpener(200, json.dumps(["x"]).encode("utf-8")))
    expect_value_error(FakeOpener(200, json.dumps(dict(v=2, edits=[])).encode("utf-8")))
    expect_value_error(FakeOpener(200, json.dumps(dict(v=1, edits="x")).encode("utf-8")))
    try:
        web_settings.exchange("https://page.example", KEY, dict(), list(), opener=FakeOpener(200, b"", error=OSError("down")))
    except OSError:
        return
    raise AssertionError("no OSError vs OSError")


def test_w4_filters():
    edits = [
        dict(channel="c1", field="link.opgg", id="1", value="https://x"),
        dict(channel="c1", field="link.opgg", id="2", value=None),
        dict(channel="c1", field="link.opgg", id="3"),
        dict(channel=5, field="link.opgg", id="4", value="x"),
        dict(channel="c1", field=5, id="5", value="x"),
        dict(channel="c1", field="link.opgg", id=6, value="x"),
        "junk",
        dict(channel="c2", field="switch.session", id="7", value=False),
    ]
    got = web_settings.exchange("https://page.example", KEY, dict(), list(), opener=make_opener_for(dict(v=1, edits=edits)))
    check(got, [edits[0], edits[1], edits[7]])
    many = []
    for i in range(250):
        many.append(dict(channel="c1", field="link.opgg", id=str(i), value="x"))
    got2 = web_settings.exchange("https://page.example", KEY, dict(), list(), opener=make_opener_for(dict(v=1, edits=many)))
    check(len(got2), 200)
    check(got2[0], many[0])
    check(got2[199], many[199])


def test_w4_no_redirect():
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            paths.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/second")
            self.end_headers()

        def do_GET(self):
            paths.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/second")
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:" + str(server.server_address[1]) + "/"
        raised = False
        try:
            web_settings.exchange(url, KEY, dict(), list(), opener=None)
        except Exception:
            raised = True
        check(raised, True)
        check(paths, ["/bot/sync"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def test_w5_sync_once():
    bot1 = FakeBot(dict(accounts=["Aaa#NA1"]), dict([("link.opgg", (True, None)), ("switch.lolrecaps", (False, "bad_switch"))]))
    bot2 = FakeBot(dict(accounts=["Bbb#EU1"]), dict([("steam", "raise")]))
    edits = [
        dict(channel="c1", field="link.opgg", id="1", value="https://x"),
        dict(channel="ghost", field="switch.session", id="2", value=True),
        dict(channel="c1", field="switch.lolrecaps", id="3", value="no"),
        dict(channel="c2", field="steam", id="4", value="76561197960278073"),
    ]
    opener = make_opener_for(dict(v=1, edits=edits))
    got = web_settings.sync_once(dict(c1=bot1, c2=bot2), "https://page.example", KEY, list(), opener=opener)
    check(got, [
        dict(channel="c1", field="link.opgg", id="1", ok=True, reason=None),
        dict(channel="c1", field="switch.lolrecaps", id="3", ok=False, reason="bad_switch"),
        dict(channel="c2", field="steam", id="4", ok=False, reason="not_saved"),
    ])
    check(bot1.calls, [("link.opgg", "https://x"), ("switch.lolrecaps", "no")])
    check(bot2.calls, [("steam", "76561197960278073")])
    body = json.loads(opener.requests[0].data.decode("utf-8"))
    check(body["channels"], dict(c1=dict(accounts=["Aaa#NA1"]), c2=dict(accounts=["Bbb#EU1"])))
    check(body["results"], [])


def run_loop(returns, max_waits):
    waits = []
    calls = []
    state = dict(index=0)

    def fake_wait(seconds):
        waits.append(seconds)
        return len(waits) >= max_waits

    def fake_sync(*args, **kwargs):
        if len(args) >= 4:
            sent = list(args[3])
        else:
            sent = list(kwargs.get("results", []))
        calls.append(sent)
        index = state["index"]
        state["index"] = index + 1
        if index < len(returns):
            outcome = returns[index]
        else:
            outcome = []
        if outcome == "raise":
            raise RuntimeError("down")
        return outcome

    original = web_settings.sync_once
    web_settings.sync_once = fake_sync
    try:
        web_settings.sync_loop(dict(), "https://page.example", KEY, None, wait=fake_wait)
    finally:
        web_settings.sync_once = original
    return waits, calls


def test_w6_loop_ok():
    waits, calls = run_loop([[], []], 2)
    check(waits, [10, 30])
    check(calls, [[]])
    first_result = dict(channel="c1", field="link.opgg", id="1", ok=True, reason=None)
    waits, calls = run_loop([[first_result], []], 3)
    check(waits, [10, 1, 30])
    check(calls, [[], [first_result]])
    waits, calls = run_loop([[first_result], [first_result], [first_result], [first_result], [first_result]], 5)
    check(waits, [10, 1, 30, 1, 30])
    check(calls, [[], [first_result], [first_result], [first_result]])


def test_w6_loop_fail():
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        waits, calls = run_loop(["raise", "raise", "raise", "raise", "raise", "raise", []], 8)
    check(waits, [10, 60, 120, 240, 480, 600, 600, 30])
    text = stream.getvalue()
    check(text.count("Settings page sync failed: RuntimeError"), 1)
    check(text.count("Settings page sync works again"), 1)
    check_true("Settings page sync failed: RuntimeError" in text, text, "failed line")
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        waits, calls = run_loop(["raise", "raise", [], "raise", []], 6)
    check(waits, [10, 60, 120, 30, 60, 30])
    check(stream.getvalue().count("Settings page sync failed: RuntimeError"), 2)
    pending = dict(channel="c1", field="link.opgg", id="9", ok=True, reason=None)
    waits, calls = run_loop([[pending], "raise", []], 4)
    check(waits, [10, 1, 60, 30])
    check(calls, [[], [pending], [pending]])


def test_w7_start():
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        check(web_settings.start(dict(), None, None, threading.Event()), None)
        check(web_settings.start(dict(), "", "", threading.Event()), None)
    check(stream.getvalue(), "")
    cases = [
        ("https://example.com", None),
        ("https://example.com", "short"),
        ("http://example.com", KEY),
        ("https://example.com", 5),
    ]
    for url, key in cases:
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            check(web_settings.start(dict(), url, key, threading.Event()), None)
        check(stream.getvalue(), START_LINE + chr(10))
    recorded = []
    done = threading.Event()

    def recorder(bots, url, key, stop_event):
        recorded.append((bots, url, key, stop_event))
        done.set()
        return None

    original = web_settings.sync_loop
    web_settings.sync_loop = recorder
    try:
        stop_event = threading.Event()
        thread = web_settings.start(dict(), "https://example.com", KEY, stop_event)
        check_true(thread is not None, thread, "thread")
        check(thread.daemon, True)
        check(done.wait(5), True)
        check(len(recorded), 1)
        check(recorded[0][1], "https://example.com")
        check(recorded[0][2], KEY)
        check(recorded[0][3], stop_event)
        thread.join(5)
    finally:
        web_settings.sync_loop = original


ALL_TESTS = [
    test_w1_link,
    test_w1_switch,
    test_w1_accounts,
    test_w1_steam,
    test_w1_unknown,
    test_w1_inputs_untouched,
    test_w2_report,
    test_w3_valid_url,
    test_w4_request,
    test_w4_bad_answers,
    test_w4_filters,
    test_w4_no_redirect,
    test_w5_sync_once,
    test_w6_loop_ok,
    test_w6_loop_fail,
    test_w7_start,
]


def main():
    failures = 0
    for test in ALL_TESTS:
        try:
            test()
        except Exception as exc:
            failures = failures + 1
            message = str(exc)
            if " vs " not in message:
                message = message + " vs want"
            print("FAIL: " + test.__name__ + " " + message)
    if failures:
        raise SystemExit(1)
    print("WEBSET OK")


main()
