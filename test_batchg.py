import contextlib, io, json, os, sys, tempfile, threading, time

try:
    import alltime, deadleaguebot, riot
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


B = deadleaguebot.Bot


def make_bot(channel, **kwargs):
    return B("deadleaguebot", channel, **kwargs)


def part1_riot_get_puuid():
    old_setting = riot._setting
    old_get_json = riot._get_json
    cache_copy = dict(riot._puuid_cache)
    try:
        riot._puuid_cache.clear()

        def fake_setting(name, default=None):
            return {"RIOT_ID": "Env#Tag", "RIOT_REGION": "na1"}.get(name, default)

        urls = []

        def fake(url):
            urls.append(url)
            return {"puuid": "P-%d" % len(urls)}

        riot._setting = fake_setting
        riot._get_json = fake

        check("given id", riot.get_puuid("Alpha#NA1") == "P-1")
        check("given id url", "/by-riot-id/Alpha/NA1" in urls[0])
        check("no arg uses setting", riot.get_puuid() == "P-2")
        check("setting url", "/by-riot-id/Env/Tag" in urls[1])
        check("cache", riot.get_puuid("Alpha#NA1") == "P-1" and len(urls) == 2)
        check("empty uses setting", riot.get_puuid("") == "P-2" and len(urls) == 2)
        try:
            riot.get_puuid("nohash")
            check("bad id raises", False)
        except riot.RiotError:
            check("bad id raises", True)
    finally:
        riot._setting = old_setting
        riot._get_json = old_get_json
        riot._puuid_cache.clear()
        riot._puuid_cache.update(cache_copy)


def part2_bot_puuid():
    old_get_puuid = riot.get_puuid
    try:
        calls = []

        def fake(*args):
            calls.append(args)
            return "P"

        riot.get_puuid = fake

        bot = make_bot("home")
        check("home no arg", bot._puuid() == "P" and calls == [()])
        bot = make_bot("beta", riot_id="Beta#NA1")
        check("riot_id passed", bot._puuid() == "P" and calls[-1] == ("Beta#NA1",))
    finally:
        riot.get_puuid = old_get_puuid


def part3_league_off():
    old_get_puuid = riot.get_puuid
    old_heartbeat = deadleaguebot.HEARTBEAT_SECONDS
    try:
        bot = make_bot("beta", league_enabled=False)
        r = bot.handle_chat("viewer", "!rank", now=100.0)
        check("rank ignored", r is None and bot.out_queue.empty())
        check("no cooldown", bot.last_command_at is None)
        bot.handle_chat("viewer", "!kda", now=100.0)
        check("kda ignored", bot.out_queue.empty())
        bot.handle_chat("viewer", "!help", now=100.0)
        text = bot.out_queue.get_nowait()[0]
        check("help hides rank", "!rank" not in text)
        check("help hides kda", "!kda" not in text)
        check("help shows session", "!session" in text)

        bot2 = make_bot("home")
        bot2.handle_chat("viewer", "!help", now=100.0)
        text2 = bot2.out_queue.get_nowait()[0]
        check("home help shows rank", "!rank" in text2 and "!kda" in text2)

        calls = []

        def fake(*args):
            calls.append(args)
            return "P"

        riot.get_puuid = fake

        bot3 = make_bot("beta", riot_api_key="k", league_enabled=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            t = threading.Thread(target=bot3.watch_live_game, daemon=True)
            t.start()
            t.join(2)
        check("watcher returns", not t.is_alive())
        check("watcher no puuid", calls == [])
        check("watcher message", "Spectator watcher off for #beta" in out.getvalue())

        deadleaguebot.HEARTBEAT_SECONDS = 0
        calls = []
        bot4 = make_bot("beta", poll_seconds=0.05, league_enabled=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            t = threading.Thread(target=bot4.poll_loop, daemon=True)
            t.start()
            time.sleep(0.3)
            bot4.stop_event.set()
            t.join(2)
        check("poll stops", not t.is_alive())
        check("poll no puuid", calls == [])
        check("poll no match poll", bot4.last_match_poll is None)
        check("heartbeat channel",
              any("HEARTBEAT" in line and "channel #beta" in line for line in out.getvalue().splitlines()))
    finally:
        riot.get_puuid = old_get_puuid
        deadleaguebot.HEARTBEAT_SECONDS = old_heartbeat


def part4_lp_path():
    old_get_puuid = riot.get_puuid
    old_latest = riot.get_latest_match_id
    old_summary = riot.get_match_summary
    old_solo = riot.get_ranked_solo
    old_lp_file = deadleaguebot.LP_FILE
    try:
        d = tempfile.mkdtemp()
        p = os.path.join(d, "lp_beta.json")
        home_lp = os.path.join(d, "lp_home.json")
        deadleaguebot.LP_FILE = home_lp

        bot = make_bot("beta", lp_path=p)
        check("lp_path used", bot._lp_file() == p)
        bot = make_bot("home")
        check("default LP_FILE", bot._lp_file() == str(deadleaguebot.LP_FILE))

        riot.get_puuid = lambda *a: "P"
        riot.get_latest_match_id = lambda puuid: "M1"
        riot.get_match_summary = lambda match_id, puuid: {"match_id": "M1", "win": True, "remake": False}
        riot.get_ranked_solo = lambda puuid: {"tier": "GOLD", "rank": "II", "lp": 50}

        bot = make_bot("beta", lp_path=p)
        bot.initial_setup(False)
        check("lp file written",
              os.path.exists(p) and json.load(open(p, encoding="utf-8")) == {"tier": "GOLD", "rank": "II", "lp": 50})
        check("home lp untouched", not os.path.exists(home_lp))
    finally:
        riot.get_puuid = old_get_puuid
        riot.get_latest_match_id = old_latest
        riot.get_match_summary = old_summary
        riot.get_ranked_solo = old_solo
        deadleaguebot.LP_FILE = old_lp_file


def part5_shared_alltime_and_stop():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "alltime_state.json")
    shared = {}

    a = make_bot("a", alltime_path=path, alltime_state=shared)
    b = make_bot("b", alltime_path=path, alltime_state=shared)
    check("shared object", a.alltime is shared and b.alltime is shared)

    a.record_session({"match_id": "M1", "win": True, "remake": False})
    b.record_session({"match_id": "M2", "win": False, "remake": False})
    data = json.load(open(path, encoding="utf-8"))
    check("file has a", data["a"]["league"]["wins"] == 1)
    check("file has b", data["b"]["league"]["losses"] == 1)

    c = make_bot("c", alltime_path=path)
    check("loads file", c.alltime["a"]["league"]["wins"] == 1 and c.alltime is not shared)
    check("lock exists", hasattr(deadleaguebot, "ALLTIME_LOCK") and hasattr(deadleaguebot.ALLTIME_LOCK, "acquire"))

    ev = threading.Event()
    bot = make_bot("a", stop_event=ev)
    check("stop_event given", bot.stop_event is ev)
    bot = make_bot("a")
    check("stop_event default", isinstance(bot.stop_event, threading.Event))


def part6_privmsg_channel():
    g = deadleaguebot.privmsg_channel
    check("tags line", g("@id=1 :v!v@v.tmi.twitch.tv PRIVMSG #Beta :hi") == "beta")
    check("plain line", g(":v!v@v.tmi.twitch.tv PRIVMSG #examplestreamer :!rank") == "examplestreamer")
    check("ping", g("PING :tmi.twitch.tv") is None)
    check("no hash", g(":v!v@v.tmi.twitch.tv PRIVMSG deadleaguebot :hi") is None)
    check("bare hash", g(":v!v@v.tmi.twitch.tv PRIVMSG # :hi") is None)


def part7_channel_list():
    c = deadleaguebot.channel_list
    check("home only", c("ExampleStreamer", None) == ["examplestreamer"])
    check("empty extra", c("#Home", "") == ["home"])
    check("extras cleaned", c("home", " #Beta , beta, ,HOME,other_1") == ["home", "beta", "other_1"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = c("home", "bad name!," + "x" * 26 + ",ok")
    check("bad names skipped", r == ["home", "ok"])
    check("bad names printed", out.getvalue().count("Ignoring bad channel name") == 2)


def part8_run_session_multi():
    class FakeSock:
        def __init__(self, chunks, fail_on=None):
            self.chunks = list(chunks)
            self.sent = []
            self.fail_on = fail_on

        def settimeout(self, t):
            pass

        def sendall(self, data):
            if self.fail_on is not None and self.fail_on in data:
                raise OSError("boom")
            self.sent.append(data)

        def recv(self, n):
            return self.chunks.pop(0) if self.chunks else b""

    a = B("deadleaguebot", "a")
    b = B("deadleaguebot", "b")
    a.say("A1")
    b.say("B1")
    sock = FakeSock([])
    with contextlib.redirect_stdout(io.StringIO()):
        r = deadleaguebot.run_session_multi(sock, {"a": a, "b": b})
    check("closed", r == "closed")
    check("each to own chat", sock.sent == [b"PRIVMSG #a :A1\r\n", b"PRIVMSG #b :B1\r\n"])

    a.say("A2")
    b.say("B2")
    sock = FakeSock([], fail_on=b"#b")
    with contextlib.redirect_stdout(io.StringIO()):
        r = deadleaguebot.run_session_multi(sock, {"a": a, "b": b})
    check("send-error", r == "send-error")
    check("a sent", sock.sent == [b"PRIVMSG #a :A2\r\n"])
    check("b pending", b.pending_message == ("B2", None))
    sock2 = FakeSock([])
    with contextlib.redirect_stdout(io.StringIO()):
        r = deadleaguebot.run_session_multi(sock2, {"a": a, "b": b})
    check("retry sent", sock2.sent == [b"PRIVMSG #b :B2\r\n"] and r == "closed")
    check("pending cleared", b.pending_message is None)

    got = []
    a.handle_chat = lambda user, text, now=None, msg_id=None: got.append(("a", user, text, msg_id))
    b.handle_chat = lambda user, text, now=None, msg_id=None: got.append(("b", user, text, msg_id))
    data = b":v!v@v.tmi.twitch.tv PRIVMSG #b :!hello\r\n:w!w@w.tmi.twitch.tv PRIVMSG #zzz :hey\r\n"
    with contextlib.redirect_stdout(io.StringIO()):
        deadleaguebot.run_session_multi(FakeSock([data]), {"a": a, "b": b})
    check("routed to b", got == [("b", "v", "!hello", None)])
    got.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        deadleaguebot.run_session_multi(FakeSock([data]), {"a": a})
    check("single bot gets all", got == [("a", "v", "!hello", None), ("a", "w", "hey", None)])

    c = B("deadleaguebot", "c")
    c.say("C1")
    sock = FakeSock([])
    with contextlib.redirect_stdout(io.StringIO()):
        r = deadleaguebot.run_session(sock, c, "c")
    check("old run_session", r == "closed" and sock.sent == [b"PRIVMSG #c :C1\r\n"])


def part9_make_bots():
    d = tempfile.mkdtemp()
    cf = os.path.join(d, "channels.json")
    with open(cf, "w", encoding="utf-8") as f:
        json.dump({"home": {"links": {"discord": "https://d"}},
                   "beta": {"riot_id": "Beta#NA1", "streamer": "@BetaStreamer",
                            "deadlock": {"steam_id": "1"}},
                   "nolol": {}, "badid": {"riot_id": "nohash"}}, f)
    with open(os.path.join(d, "alltime_state.json"), "w", encoding="utf-8") as f:
        json.dump({"home": {"league": {"wins": 3, "losses": 1, "counted": []}}}, f)

    def same(p, q):
        return os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(q))

    ev = threading.Event()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bots = deadleaguebot.make_bots("deadleaguebot", ["home", "beta", "nolol", "badid"], dry_run=True,
                                       riot_api_key="k", riot_region="na1", home_streamer="HomeStreamer",
                                       channels_file=cf, data_dir=d, stop_event=ev)
    text = out.getvalue()
    h = bots["home"]
    be = bots["beta"]
    n = bots["nolol"]
    bad = bots["badid"]
    check("order", list(bots) == ["home", "beta", "nolol", "badid"])
    check("all Bots", all(isinstance(x, deadleaguebot.Bot) for x in bots.values()))
    check("home riot_id", h.riot_id is None and h.league_enabled is True)
    check("home lp", same(h.lp_path, os.path.join(d, "lp_state.json")))
    check("home streamer", h.streamer == "homestreamer")
    check("home links", h.channel_settings["links"]["discord"] == "https://d")
    check("alltime path", same(h.alltime_path, os.path.join(d, "alltime_state.json")))
    check("alltime loaded", h.alltime["home"]["league"]["wins"] == 3)
    check("beta riot_id", be.riot_id == "Beta#NA1" and be.league_enabled is True)
    check("beta lp", same(be.lp_path, os.path.join(d, "lp_state_beta.json")))
    check("beta streamer", be.streamer == "betastreamer")
    check("beta deadlock", be.channel_settings["deadlock"]["steam_id"] == "1")
    check("nolol off", n.riot_id is None and n.league_enabled is False and n.streamer == "nolol")
    check("badid off", bad.riot_id is None and bad.league_enabled is False)
    check("shared alltime", all(x.alltime is h.alltime for x in bots.values()))
    check("shared stop", all(x.stop_event is ev for x in bots.values()))
    check("dry run", all(x.dry_run is True for x in bots.values()))
    check("prints off", "League off for #nolol" in text and "League off for #badid" in text)
    check("prints bad id", "Ignoring bad riot_id for #badid" in text)
    check("no false off", "League off for #home" not in text and "League off for #beta" not in text)


PARTS = [("riot_get_puuid", part1_riot_get_puuid),
         ("bot_puuid", part2_bot_puuid),
         ("league_off", part3_league_off),
         ("lp_path", part4_lp_path),
         ("shared_alltime_and_stop", part5_shared_alltime_and_stop),
         ("privmsg_channel", part6_privmsg_channel),
         ("channel_list", part7_channel_list),
         ("run_session_multi", part8_run_session_multi),
         ("make_bots", part9_make_bots)]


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
