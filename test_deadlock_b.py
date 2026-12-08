"""Test for spec-DL15 items 2 and 3 (c0, b, d) - the Bot side. No network ever."""
import copy
import glob
import os
import subprocess
import sys
import threading

fails = []
passes = []

try:
    import deadlock
    import deadleaguebot
    import personality
except Exception:
    print("FAIL import")
    sys.exit(1)


def check(name, ok):
    if ok:
        passes.append(name)
    else:
        fails.append(name)
        print("FAIL", name)


def raises(fn):
    try:
        fn()
    except deadlock.DeadlockError:
        return True
    except Exception:
        return False
    return False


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


def new_bot(hist, channel_settings=None):
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=False,
                            streamer="examplestreamer", channel_settings=channel_settings)
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    return bot


def part_setup():
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist)
    check("c0 setup True", bot.deadlock_setup(ACCT) is True)
    check("c0 seen newest", bot.seen_deadlock_match_id == 7)
    check("c0 hero map", bot.deadlock_heroes == {1: "Infernus"})
    check("c0 nothing posted at startup", drain(bot) == [])


def part_new_match():
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    hist["rows"].append({"match_id": 9})
    gap = bot.deadlock_poll_once(ACCT)
    check("d new match returns poll seconds", gap == bot.deadlock_poll_seconds)
    msgs = drain(bot)
    check("d two messages posted", len(msgs) == 2)
    check("d win line", len(msgs) > 0 and "WIN as Infernus" in msgs[0])
    check("d kda line", len(msgs) > 0 and "12/3/9" in msgs[0])
    check("d session record line", len(msgs) > 1 and "Session Record" in msgs[1])
    check("d seen updated", bot.seen_deadlock_match_id == 9)
    check("d last summary DL_9", bot.last_deadlock_summary is not None
          and bot.last_deadlock_summary["match_id"] == "DL_9")


def part_no_new():
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    gap = bot.deadlock_poll_once(ACCT)
    check("b same rows no post", drain(bot) == [])
    check("b same rows gap", gap == bot.deadlock_poll_seconds)


def part_record():
    import alltime
    hist = install_fakes({"rows": [{"match_id": 5}, {"match_id": 7}]})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    hist["rows"].append({"match_id": 9})
    bot.deadlock_poll_once(ACCT)
    totals = alltime.totals(bot.alltime, "examplestreamer", "deadlock")
    check("b deadlock record 1 win", totals == (1, 0))
    check("b league untouched", alltime.totals(bot.alltime, "examplestreamer", "league") == (0, 0))


def part_rate_limit():
    hist = install_fakes({"rows": [{"match_id": 5}]})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    state = {"lim": deadlock.DeadlockRateLimited(30)}

    def flaky_history(account_id):
        hist["calls"] += 1
        if state["lim"] is not None:
            raise state["lim"]
        return [dict(row) for row in hist["rows"]]

    deadlock.get_match_history = flaky_history
    hist["rows"].append({"match_id": 9})
    g1 = bot.deadlock_poll_once(ACCT)
    check("rate 30", g1 == 40)
    g2 = bot.deadlock_poll_once(ACCT)
    check("rate doubles to 80", g2 == 80)
    g3 = bot.deadlock_poll_once(ACCT)
    check("rate doubles to 120", g3 == 120)
    g4 = bot.deadlock_poll_once(ACCT)
    check("rate caps at 120", g4 == 120)
    hist["rows"].append({"match_id": 11})
    state["lim"] = None
    g5 = bot.deadlock_poll_once(ACCT)
    check("rate resets after clean poll", g5 == 20)
    check("rate no crash", True)


def part_other_error():
    hist = install_fakes({"rows": [{"match_id": 5}]})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    boom = ValueError("boom")

    def broken_history(account_id):
        hist["calls"] += 1
        raise boom

    deadlock.get_match_history = broken_history
    g = bot.deadlock_poll_once(ACCT)
    check("other error returns gap", g == bot.deadlock_gap)
    check("other error does not raise", True)


def part_not_scored():
    hist = install_fakes({"rows": [{"match_id": 5}]},
                         meta_map={11: {"not_scored": True}})
    bot = new_bot(hist)
    bot.deadlock_setup(ACCT)
    drain(bot)
    hist["rows"].append({"match_id": 11})
    bot.deadlock_poll_once(ACCT)
    msgs = drain(bot)
    check("not scored one message", len(msgs) == 2)
    check("not scored prefix", len(msgs) > 0 and msgs[0].startswith("\U0001F504 NOT SCORED"))
    check("not scored session line", len(msgs) > 1 and "Session Record" in msgs[1])
    check("not scored remakes 1", bot.mode_sessions.get("deadlock", {}).get("remakes") == 1)
    check("not scored main untouched", bot.session_remakes == 0)


def part_no_steam_id():
    calls = {"n": 0}

    def fake_history(account_id):
        calls["n"] += 1
        return []

    deadlock.get_match_history = fake_history
    bot2 = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=False,
                             streamer="examplestreamer", channel_settings={})
    bot2.picker = personality.LinePicker(choose=lambda xs: xs[0])
    t = threading.Thread(target=bot2.deadlock_poll_loop)
    t.daemon = True
    t.start()
    t.join(timeout=3)
    check("no steam id loop returns", not t.is_alive())
    check("no steam id no network", calls["n"] == 0)


def part_old_test_line():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_batche_b.py")
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    check("old test line fixed", any('data[CHAN]["links"] == SETTINGS["links"]' in line
                                     for line in lines[98:112]))


run_part(part_setup, "setup")
run_part(part_new_match, "new match")
run_part(part_no_new, "no new")
run_part(part_record, "record")
run_part(part_rate_limit, "rate limit")
run_part(part_other_error, "other error")
run_part(part_not_scored, "not scored")
run_part(part_no_steam_id, "no steam id")
run_part(part_old_test_line, "old test line")
# old suites: run test_batche_a.py, which runs every test_*.py including this one.

if fails:
    print("FAILS: %d" % len(fails))
    sys.exit(1)
print("ALL TESTS PASSED")
sys.exit(0)