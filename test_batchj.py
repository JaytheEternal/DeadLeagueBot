# test file for spec-BJ (several Riot accounts per channel)
import contextlib, io, json, os, queue, sys, tempfile

try:
    import deadleaguebot, game_watcher, riot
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


P1 = "PU-Player#NA1"
P2 = "PU-Player Two#NA1"
ID1 = "Player#NA1"
ID2 = "Player Two#NA1"
ID3 = "Player#NA2"
P3 = "PU-Player#NA2"


def summary(mid):
    return {"match_id": mid, "win": True, "champion": "Jinx", "kills": 1, "deaths": 1, "assists": 1,
            "duration": 1200, "queue_id": 450, "remake": False, "surrender": False, "cs": 50,
            "cs_per_min": 2.5, "damage": 10000, "kill_participation": 50, "team_kills": 4,
            "vision_score": 5, "penta_kills": 0, "mode": "aram"}


REAL = {}


def install_fakes():
    for name in ("get_puuid", "get_latest_match_id", "get_match_summary", "get_ranked_solo"):
        REAL[name] = getattr(riot, name)


def restore_fakes():
    for name, fn in REAL.items():
        setattr(riot, name, fn)


def install_riot_fakes(latest):
    riot.get_puuid = lambda rid=None: "PU-" + str(rid)
    riot.get_latest_match_id = lambda puuid: latest[puuid]
    riot.get_match_summary = lambda mid, puuid: summary(mid)
    riot.get_ranked_solo = lambda puuid: None


def make_bot(tmp, **kw):
    kw.setdefault("streamer", "Example_Streamer")
    kw.setdefault("riot_id", ID1)
    kw.setdefault("riot_ids", [ID1, ID2])
    kw.setdefault("alltime_state", {})
    kw.setdefault("lp_path", os.path.join(tmp, "lp_state_chan.json"))
    kw.setdefault("rank_wait", 0)
    return deadleaguebot.Bot("deadleaguebot", "chan", **kw)


def drain(bot):
    out = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        out.append(item[0])
    return out


def part_t1():
    tmp = tempfile.mkdtemp()
    b = make_bot(tmp)
    check("t1 ids kept", b.riot_ids == [ID1, ID2])
    check("t1 active", b.riot_id == ID1)
    b2 = make_bot(tmp, riot_id=None)
    check("t1 first when active none", b2.riot_id == ID1)
    b3 = make_bot(tmp, riot_ids=None)
    check("t1 single", b3.riot_ids == [ID1])
    b4 = make_bot(tmp, riot_id=None, riot_ids=None)
    check("t1 empty", b4.riot_ids == [])


def part_t2():
    tmp = tempfile.mkdtemp()
    single = make_bot(tmp, riot_ids=None)
    check("t2 single path", single._lp_file() == os.path.join(tmp, "lp_state_chan.json"))
    two2 = make_bot(tmp, riot_id=ID2)
    check("t2 suffix other", two2._lp_file() == os.path.join(tmp, "lp_state_chan__player_two_na1.json"))
    two1 = make_bot(tmp)
    check("t2 suffix active", two1._lp_file().endswith("__player_na1.json"))


def part_t3():
    tmp = tempfile.mkdtemp()
    single = make_bot(tmp, riot_ids=None)
    check("t3 single mention", single._mention() == "example_streamer")
    multi = make_bot(tmp)
    check("t3 multi mention", multi._mention() == "example_streamer (Player#NA1)")


def part_t4():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1"}
    install_fakes()
    try:
        install_riot_fakes(latest)
        bot = make_bot(tmp)
        bot.initial_setup(False)
        check("t4 seen", bot.seen_match_id == "M1")
        check("t4 by account", bot.seen_by_account == {ID2: "X1"})
        check("t4 quiet", drain(bot) == [])
    finally:
        restore_fakes()


def part_t5():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1"}
    install_fakes()
    try:
        install_riot_fakes(latest)
        bot = make_bot(tmp)
        bot.initial_setup(False)
        check("t5 false", bot.check_other_accounts() is False)
        check("t5 active unchanged", bot.riot_id == ID1)
        check("t5 quiet", drain(bot) == [])
    finally:
        restore_fakes()


def part_t6():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1"}
    install_fakes()
    try:
        install_riot_fakes(latest)
        bot = make_bot(tmp)
        bot.initial_setup(False)
        latest[P2] = "X2"
        check("t6 found", bot.check_other_accounts() is True)
        check("t6 active", bot.riot_id == ID2)
        check("t6 seen", bot.seen_match_id == "X2")
        check("t6 old remembered", bot.seen_by_account.get(ID1) == "M1")
        check("t6 mention in post", any("@example_streamer (Player Two#NA1)" in t for t in drain(bot)))
        check("t6 no double", bot.check_for_new_match() is False and drain(bot) == [])
    finally:
        restore_fakes()


def part_t7():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1"}
    install_fakes()
    try:
        install_riot_fakes(latest)
        bot = make_bot(tmp)
        check("t7 first false", bot.check_other_accounts() is False)
        check("t7 recorded", bot.seen_by_account.get(ID2) == "X1")
        check("t7 quiet", drain(bot) == [])
    finally:
        restore_fakes()


def part_t8():
    tmp = tempfile.mkdtemp()
    install_fakes()
    try:
        install_riot_fakes({})
        def latest_match(puuid):
            if puuid == P2:
                raise RuntimeError("down")
            return "M1"

        riot.get_latest_match_id = latest_match
        riot.get_match_summary = lambda mid, puuid: summary(mid)
        bot = make_bot(tmp)
        bot.seen_by_account = {ID2: "X1"}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = bot.check_other_accounts()
        check("t8 false", r is False)
        check("t8 printed", "Other account check failed for Player Two#NA1" in out.getvalue())
    finally:
        restore_fakes()


def part_t9():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1"}
    calls = []
    install_fakes()
    try:
        install_riot_fakes(latest)
        def count_latest(puuid):
            calls.append(puuid)
            return latest.get(puuid, "M1")

        riot.get_latest_match_id = count_latest
        riot.get_match_summary = lambda mid, puuid: summary(mid)
        bot = make_bot(tmp, riot_ids=None)
        check("t9 false", bot.check_other_accounts() is False)
        check("t9 no calls", len(calls) == 0)
        bot.announce(summary("M5"), wait_for_rank=False)
        posts = drain(bot)
        check("t9 one post", len(posts) == 1)
        if posts:
            check("t9 mention", "@example_streamer" in posts[0])
            check("t9 no paren", "@example_streamer (" not in posts[0])
    finally:
        restore_fakes()


def part_t10():
    tmp = tempfile.mkdtemp()
    bot = make_bot(tmp)
    state = {"n": 0}

    def counter():
        state["n"] += 1
        return False

    bot.check_other_accounts = counter
    bot._maybe_check_other_accounts(now=1000)
    bot._maybe_check_other_accounts(now=1100)
    bot._maybe_check_other_accounts(now=1300)
    check("t10 two calls", state["n"] == 2)
    before = state["n"]
    bot2 = make_bot(tmp, riot_ids=None)
    bot2.check_other_accounts = counter
    for now in (1000, 1100, 1300, 1400):
        bot2._maybe_check_other_accounts(now=now)
    check("t10 single never", state["n"] == before)


def part_t11():
    class FakeWatcher:
        def __init__(self, puuid, region, key):
            self.puuid = puuid

    real_watcher = game_watcher.GameWatcher
    tmp = tempfile.mkdtemp()
    install_fakes()
    try:
        install_riot_fakes({})
        game_watcher.GameWatcher = FakeWatcher
        bot = make_bot(tmp)
        w, watched = bot._watcher_for_active(None, None)
        check("t11 fake type", isinstance(w, FakeWatcher))
        check("t11 watched", watched == ID1)
        check("t11 label", w.label == "chan")
        check("t11 puuid", w.puuid == P1)
        check("t11 same object", bot._watcher_for_active(w, watched)[0] is w)
        bot.riot_id = ID2
        w2 = bot._watcher_for_active(w, watched)[0]
        check("t11 new object", w2 is not w)
        check("t11 new puuid", w2.puuid == "PU-Player Two#NA1")
        gcalls = []
        riot.get_puuid = lambda rid=None: (gcalls.append(rid), "PU-x")[1]
        w3 = bot._watcher_for_active(None, None, "given")[0]
        check("t11 given puuid", w3.puuid == "given")
        check("t11 no get_puuid", len(gcalls) == 0)
    finally:
        game_watcher.GameWatcher = real_watcher
        restore_fakes()


def part_t12():
    tmp = tempfile.mkdtemp()
    cf = os.path.join(tmp, "channels.json")
    with open(cf, "w", encoding="utf-8") as f:
        json.dump({"home": {},
                   "multi": {"riot_ids": ["Player#NA1", "bad", "Player Two#NA1"],
                            "streamer": "Example_Streamer"}}, f)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            bots = deadleaguebot.make_bots("deadleaguebot", ["home", "multi"], dry_run=True,
                                           channels_file=cf, data_dir=tmp)
        b = bots["multi"]
        h = bots["home"]
        check("t12 body ids", b.riot_ids == ["Player#NA1", "Player Two#NA1"])
        check("t12 body active", b.riot_id == "Player#NA1")
        check("t12 body league", b.league_enabled is True)
        check("t12 home off", h.riot_ids == [] and h.riot_id is None)
        cf2 = os.path.join(tmp, "channels2.json")
        with open(cf2, "w", encoding="utf-8") as f:
            json.dump({"home": {}, "one": {"riot_id": "A#1"}}, f)
        with contextlib.redirect_stdout(out):
            bots2 = deadleaguebot.make_bots("deadleaguebot", ["home", "one"], dry_run=True,
                                            channels_file=cf2, data_dir=tmp)
        check("t12 single id", bots2["one"].riot_ids == ["A#1"])
    finally:
        pass


def part_t13():
    tmp = tempfile.mkdtemp()
    latest = {P1: "M1", P2: "X1", P3: "Y1"}
    install_fakes()
    try:
        install_riot_fakes(latest)
        bot = make_bot(tmp, riot_ids=[ID1, ID2, ID3])
        bot.initial_setup(False)
        check("t13 setup", bot.seen_by_account == {ID2: "X1", ID3: "Y1"})
        latest[P3] = "Y2"
        check("t13 found", bot.check_other_accounts() is True)
        check("t13 active", bot.riot_id == ID3)
        check("t13 seen", bot.seen_match_id == "Y2")
        check("t13 others", bot.seen_by_account == {ID1: "M1", ID2: "X1"})
        check("t13 mention", any("@example_streamer (Player#NA2)" in t for t in drain(bot)))
        check("t13 lp", bot._lp_file().endswith("__player_na2.json"))
        latest[P2] = "X2"
        check("t13 second switch", bot.check_other_accounts() is True and bot.riot_id == ID2)
        check("t13 others 2", bot.seen_by_account == {ID1: "M1", ID3: "Y2"})
        posts = drain(bot)
        check("t13 second post", any("@example_streamer (Player Two#NA1)" in t for t in posts))
        check("t13 quiet", bot.check_other_accounts() is False and drain(bot) == [])
    finally:
        restore_fakes()


def part_t14():
    tmp = tempfile.mkdtemp()
    install_fakes()
    try:
        # case A: the OTHER account has no history at startup
        latest = {P1: "M1", P2: None}
        install_riot_fakes(latest)
        bot = make_bot(tmp)
        bot.initial_setup(False)
        check("t14 empty recorded", bot.seen_by_account == {ID2: ""})
        latest[P2] = "X1"
        check("t14 first game found", bot.check_other_accounts() is True)
        check("t14 switched", bot.riot_id == ID2)
        check("t14 first game posted", any("@example_streamer (Player Two#NA1)" in t for t in drain(bot)))
        # case B: the ACTIVE account has no history at startup, then we switch away and back
        latest2 = {P1: None, P2: "X1"}
        install_riot_fakes(latest2)
        bot2 = make_bot(tmp)
        bot2.initial_setup(False)
        check("t14 b setup", bot2.seen_match_id is None and bot2.seen_by_account == {ID2: "X1"})
        latest2[P2] = "X2"
        check("t14 b switch away", bot2.check_other_accounts() is True and bot2.riot_id == ID2)
        check("t14 b old stored empty", bot2.seen_by_account.get(ID1) == "")
        drain(bot2)
        latest2[P1] = "M1"
        check("t14 b back", bot2.check_other_accounts() is True and bot2.riot_id == ID1)
        check("t14 b posted", any("@example_streamer (Player#NA1)" in t for t in drain(bot2)))
    finally:
        restore_fakes()


PARTS = [("t1_init", part_t1),
         ("t2_lp_file", part_t2),
         ("t3_mention", part_t3),
         ("t4_initial_setup", part_t4),
         ("t5_no_new_game", part_t5),
         ("t6_account_switch", part_t6),
         ("t7_first_look", part_t7),
         ("t8_check_fails", part_t8),
         ("t9_single_account", part_t9),
         ("t10_timing", part_t10),
         ("t11_watcher", part_t11),
         ("t12_make_bots", part_t12),
         ("t13_three_accounts", part_t13),
         ("t14_no_history", part_t14)]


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
