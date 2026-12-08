"""Tests for AMENDMENT v1.1 (G1, G2, G3) of spec-DL15.txt. No network ever.

Many checks FAIL until the new Bot code exists; that is expected. This file
runs no other test file (no subprocess, no glob)."""
import contextlib
import copy
import io
import sys
import threading
import time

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


def install_fakes():
    """Patch the three network functions once. They read the module-level
    dict `st` at call time, so reset()/st updates always take effect.
    No network is ever touched."""

    def fake_heroes():
        st["hero_calls"] += 1
        if st["heroes_err"] is not None:
            raise st["heroes_err"]
        return [{"id": 1, "name": "Infernus"}]

    def fake_history(account_id):
        st["hist_calls"] += 1
        if st["hist_err"] is not None:
            raise st["hist_err"]
        return [dict(row) for row in st["rows"]]

    def fake_metadata(match_id):
        if st["meta_err"] is not None:
            raise st["meta_err"]
        base = copy.deepcopy(FAKE_META)
        base["match_info"]["match_id"] = match_id
        return base

    deadlock.get_heroes = fake_heroes
    deadlock.get_match_history = fake_history
    deadlock.get_metadata = fake_metadata


def reset(rows):
    """Fresh fake state; rows may be ints or dicts like {"match_id": 5}."""
    global st
    st = {"rows": [r if isinstance(r, dict) else {"match_id": r} for r in rows],
          "hist_calls": 0,
          "hero_calls": 0,
          "heroes_err": None,
          "hist_err": None,
          "meta_err": None}
    install_fakes()


def new_bot(channel_settings=None):
    bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=False,
                            streamer="examplestreamer", channel_settings=channel_settings)
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    return bot


reset([{"match_id": 5}, {"match_id": 7}])


# ---- G2: setup survives hero-name failures -------------------------------

def c01_setup_heroes_fail():
    reset([{"match_id": 5}, {"match_id": 7}])
    st["heroes_err"] = deadlock.DeadlockError("down")
    bot = new_bot()
    check("1 setup returns True", bot.deadlock_setup(ACCT) is True)
    check("1 heroes empty", bot.deadlock_heroes == {})
    check("1 seen == 7", bot.seen_deadlock_match_id == 7)
    check("1 nothing posted", drain(bot) == [])


def c02_setup_heroes_value_error():
    reset([{"match_id": 5}, {"match_id": 7}])
    st["heroes_err"] = ValueError("x")
    bot = new_bot()
    check("2 setup returns True", bot.deadlock_setup(ACCT) is True)
    check("2 heroes empty", bot.deadlock_heroes == {})


def c03_setup_history_fail():
    reset([{"match_id": 5}, {"match_id": 7}])
    st["hist_err"] = ValueError("x")
    bot = new_bot()
    ok = True
    got = None
    try:
        got = bot.deadlock_setup(ACCT)
    except Exception:
        ok = False
    check("3 setup did not raise", ok)
    check("3 setup returns False", got is False)


# ---- G1: pending match (details not ready) --------------------------------

def c04_pending():
    reset([{"match_id": 5}, {"match_id": 7}])
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 9})
    st["meta_err"] = deadlock.DeadlockError("not ready")
    gap = bot.deadlock_poll_once(ACCT)
    check("4 gap 20", gap == 20)
    check("4 nothing posted", drain(bot) == [])
    check("4 seen still 7", bot.seen_deadlock_match_id == 7)
    check("4 pending 9", bot.deadlock_pending_match_id == 9)
    check("4 pending_since set", bot.deadlock_pending_since is not None)
    # Poll again while the error persists: still pending, still nothing.
    bot.deadlock_poll_once(ACCT)
    check("4 pending still 9", bot.deadlock_pending_match_id == 9)
    check("4 still nothing posted", drain(bot) == [])
    st["meta_err"] = None
    bot.deadlock_poll_once(ACCT)
    msgs = drain(bot)
    check("4 two messages", len(msgs) == 2)
    check("4 win line", bool(msgs) and "WIN as Infernus" in msgs[0])
    check("4 seen 9", bot.seen_deadlock_match_id == 9)
    check("4 pending cleared", bot.deadlock_pending_match_id is None)
    check("4 pending_since cleared", bot.deadlock_pending_since is None)


def c05_print_once():
    reset([{"match_id": 5}, {"match_id": 7}])
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 9})
    st["meta_err"] = deadlock.DeadlockError("not ready")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        for _ in range(3):
            bot.deadlock_poll_once(ACCT)
    text = buf.getvalue()
    check("5 waiting line printed exactly once",
          text.count("waiting for match details") == 1)


def c06_give_up():
    reset([{"match_id": 5}, {"match_id": 7}])
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 11})
    st["meta_err"] = deadlock.DeadlockError("not ready")
    bot.deadlock_poll_once(ACCT)
    check("6 pending 11", bot.deadlock_pending_match_id == 11)
    # Force the give-up window to have passed (1800 s).
    bot.deadlock_pending_since = time.time() - 1801
    bot.deadlock_poll_once(ACCT)
    check("6 seen 11", bot.seen_deadlock_match_id == 11)
    check("6 pending cleared", bot.deadlock_pending_match_id is None)
    check("6 nothing posted on skip", drain(bot) == [])
    # Match 11 is now known, so even with metadata working it is never posted.
    st["meta_err"] = None
    bot.deadlock_poll_once(ACCT)
    check("6 match 11 never posted", drain(bot) == [])


def c07_lazy_heroes():
    reset([{"match_id": 5}, {"match_id": 7}])
    st["heroes_err"] = deadlock.DeadlockError("down")
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    check("7 heroes empty", bot.deadlock_heroes == {})
    st["heroes_err"] = None
    st["hero_calls"] = 0
    # Poll with NO new match: get_heroes must NOT be called.
    bot.deadlock_poll_once(ACCT)
    check("7 no hero call without new match", st["hero_calls"] == 0)
    st["rows"].append({"match_id": 9})
    bot.deadlock_poll_once(ACCT)
    msgs = drain(bot)
    check("7 win line", bool(msgs) and "WIN as Infernus" in msgs[0])
    check("7 one hero call", st["hero_calls"] == 1)


def c08_heroes_still_down():
    reset([{"match_id": 5}, {"match_id": 7}])
    st["heroes_err"] = deadlock.DeadlockError("down")  # stays down
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 9})
    bot.deadlock_poll_once(ACCT)
    msgs = drain(bot)
    check("8 hero 1 fallback line",
          bool(msgs) and "WIN as Hero 1" in msgs[0])


def c09_rate_limit_meta():
    reset([{"match_id": 5}, {"match_id": 7}])
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 9})
    st["meta_err"] = deadlock.DeadlockRateLimited(30)
    gap = bot.deadlock_poll_once(ACCT)
    check("9 gap 40", gap == 40)
    check("9 seen 7", bot.seen_deadlock_match_id == 7)
    check("9 pending 9", bot.deadlock_pending_match_id == 9)
    check("9 nothing posted", drain(bot) == [])
    st["meta_err"] = None
    gap = bot.deadlock_poll_once(ACCT)
    check("9 gap back to 20", gap == 20)
    check("9 two messages after clean poll", len(drain(bot)) == 2)


def c10_newer_while_pending():
    reset([{"match_id": 5}, {"match_id": 7}])
    bot = new_bot()
    bot.deadlock_setup(ACCT)
    drain(bot)
    st["rows"].append({"match_id": 9})
    st["meta_err"] = deadlock.DeadlockError("not ready")
    bot.deadlock_poll_once(ACCT)
    check("10 pending 9", bot.deadlock_pending_match_id == 9)
    st["rows"].append({"match_id": 13})
    bot.deadlock_poll_once(ACCT)
    check("10 pending dropped for 13", bot.deadlock_pending_match_id == 13)
    st["meta_err"] = None
    bot.deadlock_poll_once(ACCT)
    msgs = drain(bot)
    check("10 two messages", len(msgs) == 2)
    check("10 seen 13", bot.seen_deadlock_match_id == 13)
    check("10 summary is DL_13",
          bot.last_deadlock_summary is not None
          and bot.last_deadlock_summary.get("match_id") == "DL_13")


# ---- G3: bad settings kill the loop, no network ---------------------------

BAD_SETTINGS = ({"deadlock": "abc"},
                {"deadlock": {"steam_id": ""}},
                {"deadlock": None},
                {"deadlock": {"steam_id": "abc"}})


def c11_bad_settings():
    reset([{"match_id": 5}, {"match_id": 7}])
    for cs in BAD_SETTINGS:
        bot = new_bot(channel_settings=cs)
        th = threading.Thread(target=bot.deadlock_poll_loop, daemon=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            th.start()
            th.join(timeout=3)
        check("11 loop stopped " + repr(cs), not th.is_alive())
        check("11 off line printed " + repr(cs), buf.getvalue().count("Deadlock poller off") == 1)
    check("11 no history calls", st["hist_calls"] == 0)


PARTS = [
    (c01_setup_heroes_fail, "1 setup_heroes_fail"),
    (c02_setup_heroes_value_error, "2 setup_heroes_value_error"),
    (c03_setup_history_fail, "3 setup_history_fail"),
    (c04_pending, "4 pending"),
    (c05_print_once, "5 print_once"),
    (c06_give_up, "6 give_up"),
    (c07_lazy_heroes, "7 lazy_heroes"),
    (c08_heroes_still_down, "8 heroes_still_down"),
    (c09_rate_limit_meta, "9 rate_limit_meta"),
    (c10_newer_while_pending, "10 newer_while_pending"),
    (c11_bad_settings, "11 bad_settings"),
]


def main():
    for fn, label in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()


