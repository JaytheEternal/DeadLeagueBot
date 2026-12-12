import json
import os
import queue
import shutil
import sys
import tempfile
import time

try:
    import deadleaguebot
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

import alltime
import deadlock
import lp_tracker
import personality
import riot

fails = []

HERE = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(HERE, "_t_mc")


def check(name, ok):
    if not ok:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


def replies(bot):
    texts = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        texts.append(item[0] if isinstance(item, tuple) else item)
    return texts


def make_bot(name):
    d = os.path.join(TDIR, name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "channels.json")
    entry = dict(riot_id="Body#NA1", links=dict())
    data = dict(chan=entry)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    bot = deadleaguebot.Bot(
        "deadleaguebot",
        "chan",
        dry_run=False,
        channel_settings=deadleaguebot.load_channel_settings(path, "chan"),
        riot_id="Body#NA1",
        channels_path=path,
        lp_path=os.path.join(d, "lp_state.json"),
        alltime_path=os.path.join(d, "alltime.json"),
    )
    return bot, d


def mk_summary(match_id, **kw):
    s = dict(
        match_id=match_id,
        win=True,
        hero="Haze",
        kills=12,
        deaths=3,
        assists=9,
        souls=25000,
        duration=1800,
        match_mode=1,
        game_mode=1,
        not_scored=False,
        left=False,
        penta_kills=0,
    )
    s.update(kw)
    return s


def part_label():
    line4 = deadlock.format_deadlock_post_game(mk_summary("M_L4", game_mode=4))
    check("brawl line has Street Brawl", "Street Brawl" in line4)
    check("brawl line no Special mode", "Special mode" not in line4)
    line2 = deadlock.format_deadlock_post_game(mk_summary("M_L2", game_mode=2))
    check("gm2 line has Special mode", "Special mode" in line2)
    check("gm2 line no Street Brawl", "Street Brawl" not in line2)


def part_tally():
    bot, d = make_bot("tally")
    bot.record_session(mk_summary("M_T1", game_mode=4), game="deadlock")
    bot.record_session(mk_summary("M_T2", win=False, game_mode=1), game="deadlock")
    ms = getattr(bot, "mode_sessions", {})
    check("tally streetbrawl wins", ms.get("streetbrawl", {}).get("wins") == 1)
    check("tally deadlock losses", ms.get("deadlock", {}).get("losses") == 1)
    mo = None
    for mod in (riot, alltime, deadlock, personality, deadleaguebot):
        mo = getattr(mod, "MODE_ORDER", None)
        if mo is not None:
            break
    check(
        "MODE_ORDER",
        mo is not None and tuple(mo) == ("aram", "mayhem", "arena", "deadlock", "streetbrawl"),
    )
    check(
        "riot SESSION_NAMES streetbrawl",
        getattr(riot, "SESSION_NAMES", {}).get("streetbrawl") == "Street Brawl",
    )
    check(
        "alltime GAME_LABELS streetbrawl",
        getattr(alltime, "GAME_LABELS", {}).get("streetbrawl") == "Street Brawl",
    )
    bot.handle_chat("viewer", "!session")
    texts = "\n".join(replies(bot))
    check("!session reply has Street Brawl", "Street Brawl" in texts)


def part_pools():
    with open(os.path.join(HERE, "lines-DL-approved.json"), encoding="utf-8") as f:
        data = json.load(f)
    check("DL_WIN exact json", getattr(personality, "DL_WIN", None) == data["DL_WIN"])
    check("DL_LOSS exact json", getattr(personality, "DL_LOSS", None) == data["DL_LOSS"])
    pools = getattr(personality, "POOLS", {})
    check("DL_WIN in POOLS", "DL_WIN" in pools)
    check("DL_LOSS in POOLS", "DL_LOSS" in pools)


def part_announce():
    bot, d = make_bot("ann")
    s_win = mk_summary("M_AW")
    s_loss = mk_summary("M_AL", win=False)
    got_pools = []

    def rec(pool, *a, **k):
        got_pools.append(pool)
        return "X"

    had_pick = hasattr(bot.picker, "pick")
    had_rare = hasattr(bot.picker, "rare")
    orig_pick = getattr(bot.picker, "pick", None)
    orig_rare = getattr(bot.picker, "rare", None)
    orig_egg = personality.egg_pool
    try:
        bot.picker.pick = rec
        bot.picker.rare = lambda: False
        personality.egg_pool = lambda s, *a, **k: None
        got_pools.clear()
        bot.announce_deadlock(s_win)
        check("announce win -> DL_WIN", "DL_WIN" in got_pools)
        got_pools.clear()
        bot.announce_deadlock(s_loss)
        check("announce loss -> DL_LOSS", "DL_LOSS" in got_pools)
        got_pools.clear()
        personality.egg_pool = lambda s, *a, **k: "PENTAKILL"
        bot.announce_deadlock(s_win)
        check("egg pool wins first", "PENTAKILL" in got_pools and "DL_WIN" not in got_pools)
    finally:
        if had_pick:
            bot.picker.pick = orig_pick
        if had_rare:
            bot.picker.rare = orig_rare
        personality.egg_pool = orig_egg
    replies(bot)


def part_gain():
    bot, d = make_bot("gain")
    state = os.path.join(d, "lp_state.json")
    old = dict(tier="GOLD", division="II", lp=40, wins=10, losses=10)
    new_two = dict(tier="GOLD", division="II", lp=90, wins=12, losses=10)
    bot._record_gain(old, new_two, True)
    check("gain 2 games not recorded", lp_tracker.average_gain(state) is None)
    new_one = dict(tier="GOLD", division="II", lp=68, wins=11, losses=10)
    bot._record_gain(old, new_one, True)
    check("gain 28 recorded", lp_tracker.average_gain(state) == 28)
    bot2, d2 = make_bot("gain2")
    state2 = os.path.join(d2, "lp_state.json")
    oldn = dict(tier="GOLD", division="II", lp=40)
    newn = dict(tier="GOLD", division="II", lp=70)
    bot2._record_gain(oldn, newn, True)
    check("no wl still records", lp_tracker.average_gain(state2) == 30)


def main():
    run_part(part_label, "part_label")
    run_part(part_tally, "part_tally")
    run_part(part_pools, "part_pools")
    run_part(part_announce, "part_announce")
    run_part(part_gain, "part_gain")
    shutil.rmtree(TDIR, ignore_errors=True)
    if fails:
        print("FAILS: " + str(len(fails)))
    else:
        print("ALL TESTS PASSED")
    if fails:
        raise SystemExit(1)


main()
