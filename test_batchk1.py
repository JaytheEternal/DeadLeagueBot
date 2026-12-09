import contextlib, io, json, os, sys, tempfile, threading, time

try:
    import botlog
    _IMPORT_ERR = ""
except BaseException as e:
    botlog = None
    _IMPORT_ERR = repr(e)

fails = []

T0 = time.mktime((2026, 12, 8, 14, 30, 0, 0, 0, -1))
DAY = "2026-12-08"
clock = lambda: T0


def check(name, ok):
    if not ok:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


def need_botlog(label):
    if botlog is None:
        check(label + " botlog import failed: " + _IMPORT_ERR, False)
        return False
    return True


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def t1():
    if not need_botlog("T1"):
        return
    tmp = tempfile.mkdtemp()
    console = io.StringIO()
    w = botlog.LogWriter(console, tmp, clock=clock)
    w.write("Poller: new match announced. [#body]\n")
    w.write("Connected to Twitch\n")
    bot_lines = read_lines(os.path.join(tmp, "bot-" + DAY + ".log"))
    check("T1 bot log has 2 lines", len(bot_lines) == 2)
    check("T1 lines have prefix",
          all(l.startswith("2026-12-08 14:30:00 ") for l in bot_lines))
    body_lines = read_lines(os.path.join(tmp, "body-" + DAY + ".log"))
    check("T1 body log has 1 line", len(body_lines) == 1)
    check("T1 body line is the tagged one",
          len(body_lines) == 1 and
          body_lines[0].endswith("Poller: new match announced. [#body]"))
    w.write("part one ")
    w.write("part two\n")
    bot_lines = read_lines(os.path.join(tmp, "bot-" + DAY + ".log"))
    check("T1 partial writes give one line",
          len(bot_lines) == 3 and bot_lines[2].endswith("part one part two"))


def t2():
    if not need_botlog("T2"):
        return
    tmp = tempfile.mkdtemp()
    console = io.StringIO()
    w = botlog.LogWriter(console, tmp, clock=clock)
    w.write("\U0001F3C6 Body won\n")
    bot_path = os.path.join(tmp, "bot-" + DAY + ".log")
    with open(bot_path, "rb") as f:
        before = f.read()
    check("T2 no null bytes", b"\x00" not in before)
    check("T2 trophy round-trips", "\U0001F3C6" in before.decode("utf-8"))
    w.write("\n")
    with open(bot_path, "rb") as f:
        after = f.read()
    check("T2 empty line adds nothing", before == after)


def t3():
    if not need_botlog("T3"):
        return
    tmp = tempfile.mkdtemp()
    console = io.StringIO()
    w = botlog.LogWriter(console, tmp, clock=clock)
    w.write("plain line\n")
    w.write("Poller: new match announced. [#body]\n")
    check("T3 console gets exact text",
          console.getvalue() == "plain line\nPoller: new match announced. [#body]\n")


def t4():
    if not need_botlog("T4"):
        return
    tmp = tempfile.mkdtemp()
    for name in ("bot-2026-11-18.log", "bot-2026-12-05.log", "HEALTH-2026-11-01.txt",
                 "notes.txt", "weird.log"):
        with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
            f.write("x\n")
    deleted = botlog.prune_old_logs(tmp, now=T0)
    check("T4 deleted set",
          set(deleted) == {"bot-2026-11-18.log", "HEALTH-2026-11-01.txt"})
    for name in ("bot-2026-12-05.log", "notes.txt", "weird.log"):
        check("T4 keeps " + name, os.path.exists(os.path.join(tmp, name)))


def t5():
    if not need_botlog("T5"):
        return
    tmp = tempfile.mkdtemp()
    h = botlog.Health()
    h.observe("Poller: new match announced. [#body]")
    h.observe("Poller: new match announced. [#body]")
    h.observe("Watcher: new match announced. [#body]")
    check("T5 games counted", h.games == {"body": 3})
    h.observe("Chat: sent message, 36 [#body]")
    check("T5 sent counted", h.sent["body"] == 1)
    h.observe("Spectator check: HTTP 429 [#body]")
    check("T5 riot_429 counted", h.riot_429 == 1)
    h.observe("HTTP 403 from Riot: x")
    check("T5 riot_key counted", h.riot_key == 1)
    h.observe("Disconnected (closed). Reconnecting")
    check("T5 reconnects counted", h.reconnects == 1)
    h.observe("Twitch notice: msg_duplicate x")
    check("T5 notices counted", h.notices == 1)
    h.observe("Spectator watcher error: boom [#body]")
    check("T5 errors counted", h.errors >= 1)
    check("T5 last_errors has boom",
          len(h.last_errors) == 1 and "boom" in h.last_errors[-1])
    path = h.write(tmp, now=T0)
    check("T5 health file name", os.path.basename(path) == "HEALTH-" + DAY + ".txt")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    check("T5 health games line", "games #body: 3" in text)
    check("T5 health riot_429 line", "riot_429: 1" in text)
    check("T5 health has boom", "boom" in text)
    for i in range(12):
        h.observe("error line %d" % i)
    check("T5 last_errors capped at 10", len(h.last_errors) == 10)
    h.observe("Error: " + "x" * 493)
    check("T5 long error cut to 200", len(h.last_errors[-1]) == 200)
    h.reset()
    check("T5 reset", h.games == {} and h.errors == 0)


def t6():
    if not need_botlog("T6"):
        return
    now = [1000.0]
    calls = []
    post = lambda url, data: calls.append((url, data)) or 204
    a = botlog.Alerts("https://example.invalid/hook",
                      clock=lambda: now[0], post=post, sync=True)
    check("T6 first send accepted", a.send("riot_key", "x") is True)
    check("T6 same kind skipped", a.send("riot_key", "x") is False)
    check("T6 one call", len(calls) == 1)
    content = json.loads(calls[0][1].decode("utf-8"))["content"]
    check("T6 content prefix", content.startswith("DeadLeagueBot: "))
    now[0] = 1000 + 3601
    check("T6 resend after 3601", a.send("riot_key", "x") is True)
    check("T6 two calls", len(calls) == 2)
    check("T6 different kind accepted", a.send("twitch_login", "y") is True)
    n = len(calls)
    b = botlog.Alerts(None, sync=True, post=post)
    check("T6 no url returns False", b.send("x", "y") is False)
    check("T6 no url no post", len(calls) == n)
    def bad_post(url, data):
        raise OSError("network down")
    c = botlog.Alerts("https://example.invalid/hook",
                      clock=lambda: now[0], post=bad_post, sync=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        c.send("crash", "boom")
    out = buf.getvalue()
    check("T6 failure printed", "Discord alert failed" in out)
    check("T6 url not printed", "example.invalid" not in out)
    calls2 = []
    post2 = lambda url, data: calls2.append((url, data)) or 204
    d = botlog.Alerts("https://example.invalid/hook",
                      clock=lambda: now[0], post=post2, sync=True)
    d.observe("HTTP 401 from Riot: bad key")
    check("T6 observe one call", len(calls2) == 1)
    ok = False
    if calls2:
        content2 = json.loads(calls2[0][1].decode("utf-8"))["content"]
        ok = "Riot" in content2
    check("T6 observe mentions Riot", ok)


def t7():
    if not need_botlog("T7"):
        return
    tmp = tempfile.mkdtemp()
    calls = []
    post = lambda url, data: calls.append((url, data)) or 204
    a = botlog.Alerts("https://example.invalid/hook",
                      clock=time.time, post=post, sync=True)
    r1 = botlog.record_start(tmp, now=T0, alerts=a)
    r2 = botlog.record_start(tmp, now=T0 + 600, alerts=a)
    r3 = botlog.record_start(tmp, now=T0 + 1200, alerts=a)
    check("T7 first two False", r1 is False and r2 is False)
    check("T7 third True", r3 is True)
    check("T7 exactly one alert", len(calls) == 1)
    fresh = os.path.join(tmp, "fresh")
    os.mkdir(fresh)
    calls2 = []
    post2 = lambda url, data: calls2.append((url, data)) or 204
    b = botlog.Alerts("https://example.invalid/hook",
                      clock=time.time, post=post2, sync=True)
    s1 = botlog.record_start(fresh, now=T0, alerts=b)
    s2 = botlog.record_start(fresh, now=T0 + 3600, alerts=b)
    s3 = botlog.record_start(fresh, now=T0 + 7200, alerts=b)
    check("T7 spread all False", s1 is False and s2 is False and s3 is False)
    check("T7 spread no alert", len(calls2) == 0)


def t8():
    if not need_botlog("T8"):
        return
    with contextlib.redirect_stdout(io.StringIO()):
        s = botlog.acquire_single_instance(port=47391)
    check("T8 first acquire is socket", s is not None)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        s2 = botlog.acquire_single_instance(port=47391)
    check("T8 second acquire None", s2 is None)
    check("T8 already running printed", "already running" in buf.getvalue())
    s.close()
    with contextlib.redirect_stdout(io.StringIO()):
        s3 = botlog.acquire_single_instance(port=47391)
    check("T8 third acquire works", s3 is not None)
    if s3 is not None:
        s3.close()


def t9():
    if not need_botlog("T9"):
        return
    tmp = tempfile.mkdtemp()
    console = io.StringIO()
    w = botlog.LogWriter(console, tmp, clock=clock)
    old_stderr = sys.stderr
    old_excepthook = sys.excepthook
    old_thread_hook = threading.excepthook
    sys.stderr = w
    try:
        botlog.install_hooks()
        def boom():
            raise ValueError("k1-boom")
        t = threading.Thread(target=boom)
        t.start()
        t.join()
    finally:
        sys.stderr = old_stderr
        sys.excepthook = old_excepthook
        threading.excepthook = old_thread_hook
    with open(os.path.join(tmp, "bot-" + DAY + ".log"), encoding="utf-8") as f:
        text = f.read()
    check("T9 k1-boom in log", "k1-boom" in text)
    check("T9 Traceback in log", "Traceback" in text)


def t10():
    if not need_botlog("T10"):
        return
    calls = []
    post = lambda url, data: calls.append((url, data)) or 204
    url = "https://example.invalid/hook"
    a = botlog.Alerts(url, sync=True, post=post)
    a.observe("Discord alert failed: HTTP 403")
    check("T10 discord failure no post", len(calls) == 0)
    calls[:] = []
    a = botlog.Alerts(url, sync=True, post=post)
    a.observe("Twitch validate: HTTP 401")
    check("T10 twitch failure no post", len(calls) == 0)
    calls[:] = []
    a = botlog.Alerts(url, sync=True, post=post)
    a.observe("HTTP 403 from Riot: x")
    check("T10 riot 403 posts", len(calls) == 1)
    calls[:] = []
    a = botlog.Alerts(url, sync=True, post=post)
    a.observe("Spectator check: HTTP 401 [#body]")
    check("T10 spectator 401 posts", len(calls) == 1)
    h1 = botlog.Health()
    h1.observe("Discord alert failed: HTTP 403")
    check("T10 health ignores discord failure", h1.riot_key == 0)
    h2 = botlog.Health()
    h2.observe("HTTP 403 from Riot: x")
    check("T10 health counts riot failure", h2.riot_key == 1)


def t11():
    if not need_botlog("T11"):
        return
    state = {"fail": True}
    calls = []

    def post(url, data):
        if state["fail"]:
            raise OSError("down")
        calls.append((url, data))
        return 204

    a = botlog.Alerts("https://example.invalid/hook",
                      clock=lambda: 1000.0, post=post, sync=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r1 = a.send("riot_key", "x")
    check("T11 failed send accepted", r1 is True)
    state["fail"] = False
    with contextlib.redirect_stdout(buf):
        r2 = a.send("riot_key", "x")
    check("T11 retry after failure accepted", r2 is True)
    check("T11 exactly one recorded post", len(calls) == 1)
    r3 = a.send("riot_key", "x")
    check("T11 third send in window skipped", r3 is False)
    check("T11 still one recorded post", len(calls) == 1)


def t12():
    if not need_botlog("T12"):
        return
    tmp = tempfile.mkdtemp()
    h1 = botlog.Health()
    h1.observe("Poller: new match announced. [#body]")
    h1.observe("Poller: new match announced. [#body]")
    h1.observe("Poller: new match announced. [#body]")
    h1.observe("Spectator check: HTTP 429 [#body]")
    h1.observe("Spectator watcher error: boom [#body]")
    h1.starts = 1
    h1.write(tmp, now=T0)
    h2 = botlog.Health()
    h2.load(tmp, now=T0)
    check("T12 games loaded", h2.games == {"body": 3})
    check("T12 riot_429 loaded", h2.riot_429 == 1)
    check("T12 errors loaded", h2.errors == 1)
    check("T12 starts loaded", h2.starts == 1)
    check("T12 last_errors has boom",
          any("boom" in e for e in h2.last_errors))
    tmp2 = tempfile.mkdtemp()
    h3 = botlog.Health()
    h3.load(tmp2, now=T0)
    check("T12 empty folder load", h3.games == {})
    h2.reset()
    check("T12 reset clears starts", h2.starts == 0)


def t13():
    if not need_botlog("T13"):
        return
    calls = []

    def post(url, data):
        time.sleep(0.2)
        calls.append((url, data))
        return 204

    a = botlog.Alerts("https://example.invalid/hook", post=post)
    check("T13 first send accepted", a.send("k1", "a") is True)
    check("T13 second send accepted", a.send("k2", "b") is True)
    a.flush(timeout=5)
    check("T13 two posts after flush", len(calls) == 2)
    b = botlog.Alerts("https://example.invalid/hook", post=post)
    started = time.monotonic()
    b.flush(timeout=5)
    check("T13 empty flush fast", time.monotonic() - started < 1.0)


def t14():
    if not need_botlog("T14"):
        return
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "HEALTH-2026-12-08.txt"),
              "w", encoding="utf-8") as f:
        f.write("games #body: 3\n")
        f.write("riot_429: x7\n")
        f.write("games #broken\n")
        f.write("errors: 2\n")
        f.write("starts: \n")
        f.write("last errors:\n")
        f.write("boom\n")
    h = botlog.Health()
    try:
        h.load(tmp, now=T0)
        ok = True
    except Exception:
        ok = False
    check("T14 load does not raise", ok)
    check("T14 good games line still loads", h.games.get("body") == 3)
    check("T14 errors still loads", h.errors == 2)


PARTS = [
    ("T1", t1),
    ("T2", t2),
    ("T3", t3),
    ("T4", t4),
    ("T5", t5),
    ("T6", t6),
    ("T7", t7),
    ("T8", t8),
    ("T9", t9),
    ("T10", t10),
    ("T11", t11),
    ("T12", t12),
    ("T13", t13),
    ("T14", t14),
]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    else:
        print("ALL TESTS PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
