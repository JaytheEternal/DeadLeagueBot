"""Tests for spec-BF items C5, C6 and C9 (the Bot class in deadleaguebot.py). No network ever."""
import contextlib
import copy
import io
import os
import sys
import tempfile

fails = []
passes = []

try:
    import deadlock
    import deadleaguebot
    import personality
    import riot
    import alltime
except Exception:
    print("FAIL import")
    sys.exit(1)


def check(name, ok):
    if ok:
        passes.append(name)
    else:
        fails.append(name)
        print("FAIL", name)


def run_part(fn, label):
    try:
        fn()
    except Exception as e:
        check(label + " crashed: " + repr(e), False)


FAKE_META = {"match_info": {"match_id": 123, "winning_team": 1, "duration_s": 1994,
                            "match_mode": 4, "game_mode": 1, "not_scored": False,
                            "players": [{"account_id": 100675737, "team": 1, "hero_id": 1, "kills": 12,
                                         "deaths": 3, "assists": 9, "net_worth": 31250,
                                         "abandon_match_time_s": 0},
                                        {"account_id": 555, "team": 0, "hero_id": 999, "kills": 1,
                                         "deaths": 8, "assists": 2, "net_worth": 9000,
                                         "abandon_match_time_s": 600}]}}

ACCT = 100675737


def drain(bot):
    """Every item currently in bot.out_queue, as text."""
    out = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except Exception:
            break
        out.append(item[0] if isinstance(item, (tuple, list)) else item)
    return out


def install_fakes(hist, meta_map=None, raise_exc=None):
    """Patch the three network functions BEFORE each part. No network is ever touched."""
    hist["rows"] = list(hist.get("rows") or [])
    hist["calls"] = 0

    deadlock.get_heroes = lambda: [{"id": 1, "name": "Infernus"}]

    def fake_history(account_id):
        hist["calls"] += 1
        if raise_exc is not None:
            raise raise_exc
        return [dict(row) for row in hist["rows"]]

    deadlock.get_match_history = fake_history

    def fake_metadata(match_id):
        base = copy.deepcopy(FAKE_META)
        base["match_info"]["match_id"] = match_id
        if meta_map:
            base["match_info"].update(meta_map.get(match_id, {}))
        return base

    deadlock.get_metadata = fake_metadata
    return hist


def new_bot(hist, channel_settings=None, alltime_path=None):
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=False,
                            streamer="examplestreamer", channel_settings=channel_settings,
                            alltime_path=alltime_path)
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    return bot


# ---- league fakes ----

def lol_match(match_id):
    return {"metadata": {"matchId": match_id},
            "info": {"gameDuration": 1500, "queueId": 400, "participants": [
                {"puuid": "me", "teamId": 100, "win": True, "championName": "Ahri", "kills": 5,
                 "deaths": 2, "assists": 7, "totalMinionsKilled": 150, "neutralMinionsKilled": 10,
                 "gameEndedInSurrender": False, "gameEndedInEarlySurrender": False}]}}


def install_league(state):
    riot.get_puuid = lambda: "me"
    riot.get_latest_match_id = lambda puuid: state["id"]
    riot.get_match_summary = lambda match_id, puuid: riot.summarize_match(lol_match(match_id), "me")


def lol_bot(alltime_path=None):
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=False,
                            streamer="examplestreamer", alltime_path=alltime_path)
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    bot.seen_match_id = "NA1_1"
    return bot


def cap(fn):
    """Run fn(), capturing everything it prints. Returns (printed_text, result)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn()
    return buf.getvalue(), result


def fail_n(real, n, text):
    """Wrapper that raises RuntimeError(text) on its first n calls, real() after.
    Read every call from wrapper.calls."""
    calls = []

    def wrapper(*args, **kwargs):
        calls.append((args, kwargs))
        if len(calls) <= n:
            raise RuntimeError(text)
        return real(*args, **kwargs)

    wrapper.calls = calls
    return wrapper


# ---- parts ----

def part_constant():
    check("c9 constant POST_MAX_TRIES == 3", deadleaguebot.POST_MAX_TRIES == 3)
    bot = lol_bot()
    check("c9 fresh bot post_failures empty", bot.post_failures == {})


def part_c5_league_save_fails():
    d = tempfile.mkdtemp()
    bot = lol_bot(os.path.join(d, "nofolder", "alltime.json"))
    state = {"id": "NA1_2"}
    install_league(state)
    out, r = cap(bot.check_for_new_match)
    check("c5 league save r is True", r is True)
    check("c5 league save error printed", "All-time save error: " in out)
    msgs = drain(bot)
    check("c5 league save 2 messages", len(msgs) == 2)
    check("c5 league save second is session line", len(msgs) == 2 and "Session Record" in msgs[1])
    check("c5 league save counted once", bot.session_wins == 1)
    totals = alltime.totals(bot.alltime, "examplestreamer", "league")
    check("c5 league save totals (1, 0)", totals == (1, 0))
    state["id"] = "NA1_3"
    out2, r2 = cap(bot.check_for_new_match)
    check("c5 league recovery r2 True", r2 is True)
    msgs2 = drain(bot)
    check("c5 league recovery 2 messages", len(msgs2) == 2)
    check("c5 league recovery counted twice", bot.session_wins == 2)


def part_c5_deadlock_save_fails():
    d = tempfile.mkdtemp()
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist, alltime_path=os.path.join(d, "nofolder", "alltime.json"))
    bot.deadlock_setup(ACCT)
    drain(bot)
    hist["rows"].append({"match_id": 9})
    out, _gap = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c5 deadlock save error printed", "All-time save error: " in out)
    msgs = drain(bot)
    check("c5 deadlock save 2 messages", len(msgs) == 2)
    check("c5 deadlock save seen id 9", bot.seen_deadlock_match_id == 9)
    totals = alltime.totals(bot.alltime, "examplestreamer", "deadlock")
    check("c5 deadlock save totals (1, 0)", totals == (1, 0))


def part_c6_league_record_raises():
    bot = lol_bot()
    state = {"id": "NA1_2"}
    install_league(state)
    bot.record_session = fail_n(bot.record_session, 1, "boom")
    out, r = cap(bot.check_for_new_match)
    check("c6 league record r is True", r is True)
    check("c6 league record error printed", "Session record error: boom" in out)
    msgs = drain(bot)
    check("c6 league record 1 message", len(msgs) == 1)
    check("c6 league record still announced", len(msgs) == 1 and "WIN as Ahri" in msgs[0])
    check("c6 league record seen id set", bot.seen_match_id == "NA1_2")
    state["id"] = "NA1_3"
    out2, r2 = cap(bot.check_for_new_match)
    check("c6 league recovery r2 True", r2 is True)
    msgs2 = drain(bot)
    check("c6 league recovery 2 messages", len(msgs2) == 2)


def part_c6_deadlock_record_raises():
    d = tempfile.mkdtemp()
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist, alltime_path=None)
    bot.deadlock_setup(ACCT)
    drain(bot)
    bot.record_session = fail_n(bot.record_session, 1, "boom")
    hist["rows"].append({"match_id": 9})
    out, _gap = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c6 deadlock record error printed", "Session record error: boom" in out)
    msgs = drain(bot)
    check("c6 deadlock record 1 message", len(msgs) == 1)
    check("c6 deadlock record still announced", len(msgs) == 1 and "WIN as Infernus" in msgs[0])
    check("c6 deadlock record seen id 9", bot.seen_deadlock_match_id == 9)
    hist["rows"].append({"match_id": 11})
    out2, _gap2 = cap(lambda: bot.deadlock_poll_once(ACCT))
    msgs2 = drain(bot)
    check("c6 deadlock recovery 2 messages", len(msgs2) == 2)


def part_c9_league_post_fails_once():
    bot = lol_bot()
    state = {"id": "NA1_2"}
    install_league(state)
    bot.announce = fail_n(bot.announce, 1, "post boom")
    out, r = cap(bot.check_for_new_match)
    check("c9 league fail r is False", r is False)
    check("c9 league fail message", "Post failed for match NA1_2: post boom; will retry (try 1 of 3)" in out)
    check("c9 league fail seen rolled back", bot.seen_match_id == "NA1_1")
    check("c9 league fail nothing posted", drain(bot) == [])
    check("c9 league fail counted once", bot.session_wins == 1)
    out2, r2 = cap(bot.check_for_new_match)
    check("c9 league retry r2 is True", r2 is True)
    msgs = drain(bot)
    check("c9 league retry 1 message", len(msgs) == 1)
    check("c9 league retry announced", len(msgs) == 1 and "WIN as Ahri" in msgs[0])
    check("c9 league retry seen set", bot.seen_match_id == "NA1_2")
    check("c9 league retry counted once", bot.session_wins == 1)
    check("c9 league retry failure key cleared", ("lol", "NA1_2") not in bot.post_failures)
    check("c9 league announce called twice", len(bot.announce.calls) == 2)


def part_c9_league_gives_up():
    bot = lol_bot()
    state = {"id": "NA1_2"}
    install_league(state)
    bot.announce = fail_n(bot.announce, 99, "post boom")
    out1, r1 = cap(bot.check_for_new_match)
    check("c9 league giveup call1 False", r1 is False)
    check("c9 league giveup call1 seen rolled back", bot.seen_match_id == "NA1_1")
    out2, r2 = cap(bot.check_for_new_match)
    check("c9 league giveup call2 False", r2 is False)
    check("c9 league giveup call2 seen rolled back", bot.seen_match_id == "NA1_1")
    out3, r3 = cap(bot.check_for_new_match)
    check("c9 league giveup message", "Giving up on posting match NA1_2 after 3 tries" in out3)
    check("c9 league giveup call3 seen kept", bot.seen_match_id == "NA1_2")
    out4, r4 = cap(bot.check_for_new_match)
    check("c9 league giveup call4 False", r4 is False)
    check("c9 league giveup announce 3 calls total", len(bot.announce.calls) == 3)
    check("c9 league giveup counted once", bot.session_wins == 1)


def part_c9_deadlock_post_fails_once():
    d = tempfile.mkdtemp()
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist, alltime_path=None)
    bot.deadlock_setup(ACCT)
    drain(bot)
    bot.announce_deadlock = fail_n(bot.announce_deadlock, 1, "post boom")
    hist["rows"].append({"match_id": 9})
    out, gap = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c9 deadlock fail gap", gap == bot.deadlock_poll_seconds)
    check("c9 deadlock fail message", "Post failed for Deadlock match 9: post boom; will retry (try 1 of 3)" in out)
    check("c9 deadlock fail seen rolled back", bot.seen_deadlock_match_id == 7)
    check("c9 deadlock fail nothing posted", drain(bot) == [])
    out2, gap2 = cap(lambda: bot.deadlock_poll_once(ACCT))
    msgs = drain(bot)
    check("c9 deadlock retry 1 message", len(msgs) == 1)
    check("c9 deadlock retry announced", len(msgs) == 1 and "WIN as Infernus" in msgs[0])
    check("c9 deadlock retry seen set", bot.seen_deadlock_match_id == 9)
    totals = alltime.totals(bot.alltime, "examplestreamer", "deadlock")
    check("c9 deadlock retry totals (1, 0)", totals == (1, 0))


def part_c9_deadlock_gives_up():
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist, alltime_path=None)
    bot.deadlock_setup(ACCT)
    drain(bot)
    bot.announce_deadlock = fail_n(bot.announce_deadlock, 99, "post boom")
    hist["rows"].append({"match_id": 9})
    _o1, _g1 = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c9 deadlock giveup poll1 seen rolled back", bot.seen_deadlock_match_id == 7)
    _o2, _g2 = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c9 deadlock giveup poll2 seen rolled back", bot.seen_deadlock_match_id == 7)
    out3, _g3 = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c9 deadlock giveup message", "Giving up on posting Deadlock match 9 after 3 tries" in out3)
    check("c9 deadlock giveup poll3 seen kept", bot.seen_deadlock_match_id == 9)
    _o4, _g4 = cap(lambda: bot.deadlock_poll_once(ACCT))
    check("c9 deadlock giveup announce 3 calls total", len(bot.announce_deadlock.calls) == 3)


def part_normal_path():
    bot = lol_bot()
    state = {"id": "NA1_2"}
    install_league(state)
    out, r = cap(bot.check_for_new_match)
    check("normal league r True", r is True)
    check("normal league 2 messages", len(drain(bot)) == 2)
    check("normal league no failures", bot.post_failures == {})
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    dbot = new_bot(hist, alltime_path=None)
    dbot.deadlock_setup(ACCT)
    drain(dbot)
    hist["rows"].append({"match_id": 9})
    out2, _gap = cap(lambda: dbot.deadlock_poll_once(ACCT))
    check("normal deadlock 2 messages", len(drain(dbot)) == 2)
    check("normal deadlock no failures", dbot.post_failures == {})


PARTS = [
    ("constant", part_constant),
    ("c5 league save", part_c5_league_save_fails),
    ("c5 deadlock save", part_c5_deadlock_save_fails),
    ("c6 league record", part_c6_league_record_raises),
    ("c6 deadlock record", part_c6_deadlock_record_raises),
    ("c9 league fail once", part_c9_league_post_fails_once),
    ("c9 league giveup", part_c9_league_gives_up),
    ("c9 deadlock fail once", part_c9_deadlock_post_fails_once),
    ("c9 deadlock giveup", part_c9_deadlock_gives_up),
    ("normal path", part_normal_path),
]


def main():
    for name, fn in PARTS:
        run_part(fn, name)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
