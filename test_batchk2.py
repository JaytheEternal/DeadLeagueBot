import contextlib, io, inspect, queue, sys

try:
    import deadleaguebot
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

fails = []


def check(name, ok):
    if not ok:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


def new_bot(channel):
    b = deadleaguebot.Bot("deadleaguebot", channel)
    b.league_enabled = True
    b._command_worker = lambda name, msg_id=None: b.say("R:" + name)
    return b


def drain(bot):
    texts = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        texts.append(item[0] if isinstance(item, tuple) else item)
    return texts


class FakeSock:
    def __init__(self, chunks, clock=None):
        self.chunks = list(chunks)
        self.sent = []
        self.clock = clock

    def settimeout(self, t):
        pass

    def sendall(self, data):
        self.sent.append((self.clock() if self.clock is not None else 0, data))

    def recv(self, n):
        return self.chunks.pop(0) if self.chunks else b""


US_NONE = b"@badge-info=;badges=subscriber/12;color=;display-name=deadleaguebot;mod=0 :tmi.twitch.tv USERSTATE #a\r\n"
US_MOD = b"@badge-info=;badges=moderator/1;color=;display-name=deadleaguebot;mod=1 :tmi.twitch.tv USERSTATE #a\r\n"
NOTICE = b"@msg-id=msg_duplicate :tmi.twitch.tv NOTICE #a :Your message is identical to the last one.\r\n"
RECON = b":tmi.twitch.tv RECONNECT\r\n"


def t1_parse_userstate():
    p = getattr(deadleaguebot, "parse_userstate", None)
    check("T1 parse_userstate exists", p is not None)
    if p is None:
        return
    check("T1 moderator badge", p(US_MOD.decode().rstrip("\r\n")) == ("a", {"moderator"}))
    check("T1 vip badge", p("@badges=vip/1;mod=0 :tmi.twitch.tv USERSTATE #b") == ("b", {"vip"}))
    check(
        "T1 multiple badges",
        p("@badges=broadcaster/1,subscriber/0 :tmi.twitch.tv USERSTATE #c") == ("c", {"broadcaster", "subscriber"}),
    )
    check("T1 empty badges", p("@badges=;mod=0 :tmi.twitch.tv USERSTATE #d") == ("d", set()))
    check("T1 no tags at all", p(":tmi.twitch.tv USERSTATE #e") == ("e", set()))
    check("T1 PRIVMSG is None", p(":v!v@v.tmi.twitch.tv PRIVMSG #a :hi") is None)
    check("T1 USERSTATE without channel is None", p(":tmi.twitch.tv USERSTATE") is None)


def t2_mod_vip_check():
    bot = new_bot("a")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = deadleaguebot.run_session_multi(FakeSock([US_NONE + US_NONE]), {"a": bot})
    check("T2 not-mod run closed", r == "closed")
    check("T2 one not-mod line for two USERSTATE", out.getvalue().count("Not mod/VIP in #a") == 1)
    check("T2 is_mod_or_vip is False", getattr(bot, "is_mod_or_vip", None) is False)

    out2 = io.StringIO()
    with contextlib.redirect_stdout(out2):
        r2 = deadleaguebot.run_session_multi(FakeSock([US_NONE]), {"a": bot})
    check("T2 second run closed", r2 == "closed")
    check("T2 new connection prints not-mod again", out2.getvalue().count("Not mod/VIP in #a") == 1)

    bot_mod = new_bot("a")
    out3 = io.StringIO()
    with contextlib.redirect_stdout(out3):
        r3 = deadleaguebot.run_session_multi(FakeSock([US_MOD]), {"a": bot_mod})
    text = out3.getvalue()
    check("T2 mod run closed", r3 == "closed")
    check("T2 Mod/VIP check OK only", "Mod/VIP check OK" in text and "Not mod/VIP" not in text)
    check("T2 is_mod_or_vip is True", getattr(bot_mod, "is_mod_or_vip", None) is True)


def t3_notice():
    bot = new_bot("a")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        deadleaguebot.run_session_multi(FakeSock([NOTICE]), {"a": bot})
    text = out.getvalue()
    check("T3 notice msg-id printed", "Twitch notice: msg_duplicate" in text)
    check("T3 notice channel tag", "[#a]" in text)


def t4_reconnect():
    bot = new_bot("a")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = deadleaguebot.run_session_multi(FakeSock([RECON]), {"a": bot})
    check("T4 returns reconnect", r == "reconnect")


def t5_send_gap():
    setattr(deadleaguebot, "_last_send", None)
    try:
        now = [100.0]
        sleeps = []
        clock = lambda: now[0]

        def sleep(s):
            sleeps.append(s)
            now[0] += s

        bot = new_bot("a")
        bot.say("m1")
        bot.say("m2")
        bot.say("m3")
        sock = FakeSock([b"PING :tmi.twitch.tv\r\n"], clock=clock)
        r = None
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                r = deadleaguebot.run_session_multi(sock, {"a": bot}, clock=clock, sleep=sleep)
            except TypeError as e:
                check("T5 run_session_multi(sock, bots, clock, sleep): " + repr(e), False)
        priv = [(t, d) for t, d in sock.sent if d.startswith(b"PRIVMSG")]
        pong = [(t, d) for t, d in sock.sent if d.startswith(b"PONG")]
        check("T5 three PRIVMSG sent", len(priv) == 3)
        check("T5 gap 1", len(priv) > 1 and priv[1][0] - priv[0][0] >= 1.1 - 1e-9)
        check("T5 gap 2", len(priv) > 2 and priv[2][0] - priv[1][0] >= 1.1 - 1e-9)
        check("T5 exactly two bounded sleeps", len(sleeps) == 2 and all(0 < s <= 1.1 + 1e-9 for s in sleeps))
        check("T5 one immediate PONG", len(pong) == 1 and len(priv) > 2 and pong[0][0] == priv[2][0])
        check("T5 closed", r == "closed")
    finally:
        setattr(deadleaguebot, "_last_send", None)


def t6_cooldown():
    cases = [
        ("viewer1", "!stats", 100, ["R:stats"]),
        ("viewer2", "!lurk", 102, "one"),
        ("viewer3", "!stats", 102, []),
        ("viewer3", "!kda", 103, ["R:kda"]),
        ("viewer2", "!lurk", 105, []),
        ("viewer2", "!hi", 106, []),
        ("viewer4", "!hello", 106, "one"),
        ("viewer1", "!stats", 110, ["R:stats"]),
        ("viewer2", "!lurk", 112.5, "one"),
        ("viewer5", "!help", 200, "one"),
        ("viewer6", "!commands", 201, []),
    ]
    bot = new_bot("a")
    for i, (user, text, now, expect) in enumerate(cases):
        with contextlib.redirect_stdout(io.StringIO()):
            bot.handle_chat(user, text, now=now)
        got = drain(bot)
        ok = (len(got) == 1) if expect == "one" else (got == expect)
        check("T6 %d %s %s now=%s" % (i, user, text, now), ok)

    fresh = new_bot("a")
    fresh.last_greeting_by_user = dict(("u%d" % i, 0.0) for i in range(501))
    with contextlib.redirect_stdout(io.StringIO()):
        fresh.handle_chat("new", "!hi", now=100.0)
    got = drain(fresh)
    check("T6 prune: new viewer answered", len(got) == 1)
    check("T6 prune: new viewer tracked", "new" in fresh.last_greeting_by_user)
    check("T6 prune: dict small", len(fresh.last_greeting_by_user) < 10)


def t7_cap_line():
    fn = getattr(deadleaguebot, "connect_and_authenticate", None)
    check("T7 connect_and_authenticate exists", fn is not None)
    if fn is None:
        return
    src = inspect.getsource(fn)
    check("T7 CAP REQ has both capabilities", "CAP REQ :twitch.tv/tags twitch.tv/commands" in src)


def t8_spoof():
    bot = new_bot("a")
    got = []
    bot.handle_chat = lambda user, text, now=None, msg_id=None: got.append((user, text))
    chunk = (b":v!v@v.tmi.twitch.tv PRIVMSG #a :RECONNECT\r\n"
             b":w!w@w.tmi.twitch.tv PRIVMSG #a :look USERSTATE #a now\r\n"
             b"@badges=moderator/1 :x!x@x.tmi.twitch.tv PRIVMSG #a :fake NOTICE #a :hi\r\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = deadleaguebot.run_session_multi(FakeSock([chunk]), {"a": bot})
    text = out.getvalue()
    check("T8 chat RECONNECT does not disconnect", r == "closed")
    check("T8 all three chat lines reach handle_chat", len(got) == 3)
    check("T8 no fake notice", "Twitch notice" not in text)
    check("T8 no fake mod check", "Not mod/VIP" not in text and "Mod/VIP check OK" not in text)
    check("T8 is_mod_or_vip untouched", getattr(bot, "is_mod_or_vip", None) is None)
    check("T8 parse_userstate ignores chat", deadleaguebot.parse_userstate(
          ":w!w@w.tmi.twitch.tv PRIVMSG #a :look USERSTATE #a now") is None)
    bot2 = new_bot("a")
    out2 = io.StringIO()
    with contextlib.redirect_stdout(out2):
        deadleaguebot.run_session_multi(FakeSock([NOTICE]), {"a": bot2})
    check("T8 notice text clean", "Twitch notice: msg_duplicate Your message is identical to the last one. [#a]" in out2.getvalue())
    check("T8 notice has no prefix", "tmi.twitch.tv NOTICE" not in out2.getvalue())


PARTS = [
    ("T1", t1_parse_userstate),
    ("T2", t2_mod_vip_check),
    ("T3", t3_notice),
    ("T4", t4_reconnect),
    ("T5", t5_send_gap),
    ("T6", t6_cooldown),
    ("T7", t7_cap_line),
    ("T8", t8_spoof),
]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
