import contextlib, io, json, os, sys, tempfile, threading, time

try:
    import alltime, deadleaguebot, game_watcher, riot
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


def mk(tmp, channel="ch"):
    return deadleaguebot.Bot("deadleaguebot", channel, dry_run=True,
                             alltime_path=os.path.join(tmp, "alltime.json"),
                             session_path=os.path.join(tmp, "session_state_%s.json" % channel))


WIN = {"match_id": "NA1_100", "win": True}
LOSS = {"match_id": "NA1_101", "win": False}
ARAM = {"match_id": "NA1_102", "win": True, "mode": "aram"}


def part1():
    tmp = tempfile.mkdtemp()
    b = mk(tmp)
    with contextlib.redirect_stdout(io.StringIO()):
        b.record_session(WIN)
        b.record_session(LOSS)
        b.record_session(ARAM)
    path = os.path.join(tmp, "session_state_ch.json")
    check("T1 file exists", os.path.isfile(path))
    data = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    check("T1 saved wins", data.get("wins") == 1)
    check("T1 saved losses", data.get("losses") == 1)
    check("T1 saved remakes", data.get("remakes") == 0)
    check("T1 saved counted", "NA1_102" in data.get("counted", []))
    lgt = data.get("last_game_time")
    check("T1 saved last_game_time number",
          isinstance(lgt, (int, float)) and not isinstance(lgt, bool))
    sm = data.get("mode_sessions")
    check("T1 saved aram wins", isinstance(sm, dict)
          and isinstance(sm.get("aram"), dict) and sm.get("aram", {}).get("wins") == 1)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        b2 = mk(tmp)
    text = out.getvalue()
    check("T1 restore wins", getattr(b2, "session_wins", None) == 1)
    check("T1 restore losses", getattr(b2, "session_losses", None) == 1)
    check("T1 restore streak", getattr(b2, "session_streak", None) == getattr(b, "session_streak", None))
    ms2 = getattr(b2, "mode_sessions", None) or {}
    check("T1 restore aram wins", isinstance(ms2, dict)
          and isinstance(ms2.get("aram"), dict) and ms2.get("aram", {}).get("wins") == 1)
    check("T1 restore printed", "Session restored: 1W 1L 0R" in text)
    with contextlib.redirect_stdout(io.StringIO()):
        r = b2.record_session(WIN)
    check("T1 recount returns None", r is None)
    check("T1 no double count", getattr(b2, "session_wins", None) == 1)


def part2():
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "session_state_ch.json"), "w", encoding="utf-8") as f:
        json.dump({"wins": 5, "losses": 2, "remakes": 0, "streak": 3,
                   "mode_sessions": {}, "counted": ["NA1_1"],
                   "last_game_time": time.time() - 4 * 3600}, f)
    with contextlib.redirect_stdout(io.StringIO()):
        b = mk(tmp)
    check("T2 old wins 0", getattr(b, "session_wins", None) == 0)
    check("T2 old losses 0", getattr(b, "session_losses", None) == 0)
    sc = getattr(b, "session_counted", None)
    if sc is None:
        sc = set()
    check("T2 old counted", "NA1_1" not in set(sc))
    tmp2 = tempfile.mkdtemp()
    with open(os.path.join(tmp2, "session_state_ch.json"), "w", encoding="utf-8") as f:
        json.dump({"wins": 5, "losses": 2, "remakes": 0, "streak": 3,
                   "mode_sessions": {}, "counted": ["NA1_1"],
                   "last_game_time": time.time() - 60}, f)
    with contextlib.redirect_stdout(io.StringIO()):
        b2 = mk(tmp2)
    check("T2 fresh wins 5", getattr(b2, "session_wins", None) == 5)
    check("T2 fresh streak 3", getattr(b2, "session_streak", None) == 3)


def part3():
    tmp = tempfile.mkdtemp()
    with open(os.path.join(tmp, "session_state_ch.json"), "w", encoding="utf-8") as f:
        f.write("{not json")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        b = mk(tmp)
    text = out.getvalue()
    check("T3 bad wins 0", getattr(b, "session_wins", None) == 0)
    bad = [ln for ln in text.splitlines() if "Session file unreadable" in ln]
    check("T3 bad exactly one line", len(bad) == 1)
    tmp2 = tempfile.mkdtemp()
    with open(os.path.join(tmp2, "session_state_ch.json"), "w", encoding="utf-8") as f:
        json.dump([1, 2, 3], f)
    with contextlib.redirect_stdout(io.StringIO()):
        b2 = mk(tmp2)
    check("T3 list wins 0", getattr(b2, "session_wins", None) == 0)


def part4():
    tmp = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()):
        b = deadleaguebot.Bot("deadleaguebot", "ch", dry_run=True,
                              alltime_path=os.path.join(tmp, "alltime.json"))
        b.record_session(WIN)
    names = os.listdir(tmp)
    check("T4 no session file", not any(n.startswith("session_state") for n in names))


def part5():
    tmp = tempfile.mkdtemp()
    key = ["NEW1"]
    real_setting = riot._setting
    real_gw = game_watcher.GameWatcher

    class FakeGW:
        poll_seconds = 3
        label = None

        def __init__(self, puuid, platform, api_key):
            self.puuid = puuid
            self.platform = platform
            self.api_key = api_key

    riot._setting = lambda name, default=None: key[0] if name == "RIOT_API_KEY" else default
    game_watcher.GameWatcher = FakeGW
    try:
        b = mk(tmp)
        b.riot_api_key = "OLD"
        f = getattr(b, "_current_riot_key", None)
        check("T5 has _current_riot_key", callable(f))
        if callable(f):
            check("T5 env key wins", f() == "NEW1")
        w, who = b._watcher_for_active(None, None, "puuid-x")
        check("T5 new watcher key", w is not None and w.api_key == "NEW1")
        check("T5 poll seconds 5", w is not None and w.poll_seconds == 5)
        key[0] = "NEW2"
        w2, who2 = b._watcher_for_active(w, who)
        check("T5 same watcher object", w2 is w)
        check("T5 key follows", w2 is not None and w2.api_key == "NEW2")
        key[0] = None
        if callable(f):
            check("T5 fallback to OLD", f() == "OLD")
    finally:
        riot._setting = real_setting
        game_watcher.GameWatcher = real_gw


def part6():
    tmp = tempfile.mkdtemp()
    key = ["K"]
    real_setting = riot._setting
    real_gw = game_watcher.GameWatcher

    class FakeGW2:
        poll_seconds = 3
        label = None

        def __init__(self, puuid, platform, api_key):
            self.puuid = puuid
            self.platform = platform
            self.api_key = api_key

        def is_in_game(self):
            return False

    class FakeStop:
        waits = []

        def is_set(self):
            return False

        def wait(self, s):
            self.waits.append(s)
            return True

    riot._setting = lambda name, default=None: key[0] if name == "RIOT_API_KEY" else default
    game_watcher.GameWatcher = FakeGW2
    try:
        b = mk(tmp)
        b.riot_api_key = None
        b.league_enabled = True
        b._puuid = lambda: "puuid-x"
        b.stop_event = FakeStop()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            b.watch_live_game()
        text = out.getvalue()
        check("T6 no key-missing line", "No RIOT_API_KEY" not in text)
        waits = getattr(b.stop_event, "waits", [])
        check("T6 idle wait 30", len(waits) > 0 and waits[0] == 30)
        check("T6 SPECTATOR_IDLE_SECONDS", getattr(deadleaguebot, "SPECTATOR_IDLE_SECONDS", None) == 30)
        check("T6 SPECTATOR_INGAME_SECONDS", getattr(deadleaguebot, "SPECTATOR_INGAME_SECONDS", None) == 5)
        check("T6 SESSION_GAP_SECONDS", getattr(deadleaguebot, "SESSION_GAP_SECONDS", None) == 10800)
    finally:
        riot._setting = real_setting
        game_watcher.GameWatcher = real_gw


def part7():
    tmp = tempfile.mkdtemp()
    cf = os.path.join(tmp, "channels.json")
    with open(cf, "w", encoding="utf-8") as f:
        json.dump({"home": {}, "beta": {"riot_id": "Beta#NA1"}}, f)
    with open(os.path.join(tmp, "alltime_state.json"), "w", encoding="utf-8") as f:
        json.dump({}, f)
    with contextlib.redirect_stdout(io.StringIO()):
        bots = deadleaguebot.make_bots("deadleaguebot", ["home", "beta"], dry_run=True,
                                       riot_api_key="k", riot_region="na1",
                                       home_streamer="H", channels_file=cf,
                                       data_dir=tmp, stop_event=threading.Event())

    def same(p, q):
        return os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(q))

    check("T7 beta session_path",
          same(getattr(bots["beta"], "session_path", ""),
               os.path.join(tmp, "session_state_beta.json")))
    check("T7 home session_path",
          same(getattr(bots["home"], "session_path", ""),
               os.path.join(tmp, "session_state_home.json")))
    with contextlib.redirect_stdout(io.StringIO()):
        bots["beta"].record_session(WIN)
    names = set(n for n in os.listdir(tmp) if n.startswith("session_state"))
    check("T7 only beta session file, no .tmp", names == {"session_state_beta.json"})


def part8():
    base = {"wins": 4, "losses": 1, "remakes": 0, "streak": 3, "mode_sessions": {},
            "counted": ["NA1_1"], "last_game_time": time.time() - 60}
    cases = [
        ("T8 dict in counted", {"counted": ["NA1_1", {"x": 1}]}),
        ("T8 int in counted", {"counted": ["NA1_1", 7]}),
        ("T8 bad mode value", {"mode_sessions": {"aram": 5}}),
        ("T8 bad mode field", {"mode_sessions": {"aram": {"wins": "two", "losses": 0,
                                                          "remakes": 0, "streak": 0}}}),
    ]
    for label, patch in cases:
        try:
            tmp = tempfile.mkdtemp()
            data = dict(base)
            data.update(patch)
            with open(os.path.join(tmp, "session_state_ch.json"), "w") as f:
                json.dump(data, f)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                b = mk(tmp)
            counted = getattr(b, "session_counted", None)
            check(label, getattr(b, "session_wins", None) == 0)
            check(label, counted is not None and counted == set())
            check(label, sum(1 for line in buf.getvalue().splitlines()
                             if "Session file unreadable" in line) == 1)
        except BaseException:
            check(label, False)
    try:
        tmp = tempfile.mkdtemp()
        b = mk(tmp)
        b.session_counted = {"NA1_1", 7}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = b.record_session(WIN)
        check("T8 save never raises", r is not None)
    except BaseException:
        check("T8 save never raises", False)
    try:
        tmp2 = tempfile.mkdtemp()
        b2 = mk(tmp2)
        b2.record_session(ARAM)
        b2.record_session({"match_id": "NA1_103", "win": False, "mode": "aram"})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            b3 = mk(tmp2)
        check("T8 aram restored", b3.mode_sessions.get("aram", {}).get("losses") == 1)
    except BaseException:
        check("T8 aram restored", False)


PARTS = [
    ("T1", part1),
    ("T2", part2),
    ("T3", part3),
    ("T4", part4),
    ("T5", part5),
    ("T6", part6),
    ("T7", part7),
    ("T8", part8),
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
