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

import deadlock
import riot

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


def replies(bot):
    texts = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            break
        texts.append(item[0] if isinstance(item, tuple) else item)
    return texts


SUMMARY = {
    "match_id": "DL_1",
    "win": True,
    "hero": "Haze",
    "kills": 12,
    "deaths": 3,
    "assists": 9,
    "souls": 25000,
    "duration": 1800,
    "match_mode": 1,
    "game_mode": 1,
    "not_scored": False,
    "left": False,
    "penta_kills": 0,
}

STAT_NAMES = ("damage", "cs", "kp", "vision", "kda", "stats")

UNTRACKED = {
    "damage": "damage isn't tracked for Deadlock.",
    "cs": "CS isn't tracked for Deadlock.",
    "kp": "kill participation isn't tracked for Deadlock.",
    "vision": "vision isn't tracked for Deadlock.",
}


def base_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t_mb")


def make_bot(name, league_enabled, riot_id=None, with_deadlock=True):
    d = os.path.join(base_dir(), name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "channels.json")
    chan = {"links": {}}
    if with_deadlock:
        chan["deadlock"] = {"steam_id": "109306856"}
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"chan": chan}, f, indent=2, ensure_ascii=False)
    kwargs = {}
    if riot_id is not None:
        kwargs["riot_id"] = riot_id
    return deadleaguebot.Bot(
        "deadleaguebot",
        "chan",
        dry_run=False,
        channel_settings=deadleaguebot.load_channel_settings(path, "chan"),
        channels_path=path,
        league_enabled=league_enabled,
        **kwargs,
    )


def set_deadlock(bot, s=SUMMARY):
    with bot.lock:
        bot.last_deadlock_summary = s
        bot.last_game_kind = "deadlock"


def kda_expected():
    return "Last Deadlock game (Haze): 12/3/9 · " + riot.kda_ratio_text(12, 3, 9)


def expected_stat(name):
    if name == "kda":
        return kda_expected()
    if name == "stats":
        return deadlock.format_deadlock_post_game(SUMMARY)
    return "Last Deadlock game (Haze): " + UNTRACKED[name]


def stat_command(bot, name, now=None):
    bot.handle_chat("viewer", "!" + name, now=now)
    return replies(bot)
def part_a():
    bot = make_bot("a_dl", False)
    check("a init last_game_kind None", bot.last_game_kind is None)
    check("a use_dl dl-only True", bot._use_deadlock() == True)
    set_deadlock(bot)
    check("a poller form kind", bot.last_game_kind == "deadlock")
    season = {"start": 1000, "sub_rank_xp": [1000, 1000, 1000, 1000, 1000, 1500]}
    rank_data = {"rank": 9, "subrank": 1, "last_match": {"player_rank_final_flat_progress": 52400}}
    history = [
        {"match_mode": 4, "player_match_outcome": 1, "ranked_delta": 350, "start_time": 2000},
        {"match_mode": 4, "player_match_outcome": 2, "ranked_delta": -40, "start_time": 2500},
        {"match_mode": 4, "player_match_outcome": 1, "ranked_delta": 360, "start_time": 3000},
    ]
    orig_r = deadlock.get_rank
    orig_h = deadlock.get_match_history
    orig_s = deadlock.get_current_season
    deadlock.get_rank = lambda acc: rank_data
    deadlock.get_match_history = lambda acc: history
    deadlock.get_current_season = lambda now=None: season
    try:
        bot.handle_chat("viewer", "!rank")
        texts = replies(bot)
        check("a !rank answered", bool(texts) and texts[0])
        check(
            "a !rank content",
            texts == ["Deadlock: Phantom 1 | 2 wins to Phantom 2 (+355/win) | 2W/1L (67% WR)"],
        )
    finally:
        deadlock.get_rank = orig_r
        deadlock.get_match_history = orig_h
        deadlock.get_current_season = orig_s
    bot.handle_chat("viewer", "!help")
    joined = "\n".join(t for t in replies(bot) if isinstance(t, str))
    check("a !help lists rank", "rank" in joined)
    check("a !help lists kda", "kda" in joined)
    both = make_bot("a_both", True, riot_id="Body#NA1")
    check("a both use_dl kind None False", both._use_deadlock() == False)
    orig_f = riot.format_stat
    orig_t = deadleaguebot.personality.stat_tail_pool
    riot.format_stat = lambda s, n: "LEAGUE " + n
    deadleaguebot.personality.stat_tail_pool = lambda s, n: None
    try:
        both.remember({})
        check("a remember kind league", both.last_game_kind == "league")
        check("a both use_dl kind league False", both._use_deadlock() == False)
        set_deadlock(both)
        check("a both use_dl kind deadlock True", both._use_deadlock() == True)
    finally:
        riot.format_stat = orig_f
        deadleaguebot.personality.stat_tail_pool = orig_t
    solo = make_bot("a_solo", True, riot_id="Body#NA1", with_deadlock=False)
    check("a league-only use_dl False", solo._use_deadlock() == False)
def part_b():
    bot = make_bot("b_dl", False)
    set_deadlock(bot)
    for name in STAT_NAMES:
        try:
            exp = expected_stat(name)
        except BaseException:
            check("b !" + name, False)
            continue
        check("b !" + name, stat_command(bot, name) == [exp])
    fresh = make_bot("b_fresh", False)
    check("b no dl game yet", stat_command(fresh, "kda") == ["No Deadlock game yet this session."])
    both = make_bot("b_both", True, riot_id="Body#NA1")
    orig_f = riot.format_stat
    orig_t = deadleaguebot.personality.stat_tail_pool
    riot.format_stat = lambda s, n: "LEAGUE " + n
    deadleaguebot.personality.stat_tail_pool = lambda s, n: None
    try:
        both.remember({})
        check("b both league path", stat_command(both, "kda", now=1000.0) == ["LEAGUE kda"])
        set_deadlock(both)
        check("b both dl path", stat_command(both, "kda", now=2000.0) == [kda_expected()])
    finally:
        riot.format_stat = orig_f
        deadleaguebot.personality.stat_tail_pool = orig_t


def part_c():
    season = {"start": 1000, "sub_rank_xp": [1000, 1000, 1000, 1000, 1000, 1500]}
    data = {"rank": 9, "subrank": 1, "last_match": {"player_rank_final_flat_progress": 52400}}
    history = [
        {"match_mode": 4, "player_match_outcome": 1, "ranked_delta": 350, "start_time": 2000},
        {"match_mode": 4, "player_match_outcome": 2, "ranked_delta": -40, "start_time": 2500},
        {"match_mode": 4, "player_match_outcome": 1, "ranked_delta": 360, "start_time": 3000},
    ]
    check(
        "c ex1",
        deadlock.format_deadlock_rank(data, history, season)
        == "Deadlock: Phantom 1 | 2 wins to Phantom 2 (+355/win) | 2W/1L (67% WR)",
    )
    check(
        "c ex2",
        deadlock.format_deadlock_rank(data, None, season) == "Deadlock: Phantom 1 | 600 RP to Phantom 2",
    )
    d3 = {"rank": 10, "subrank": 6, "last_match": {"player_rank_final_flat_progress": 64000}}
    check("c ex3", deadlock.format_deadlock_rank(d3, [], season) == "Deadlock: Ascendant 6 | 1000 RP to Eternus 1")
    d4 = {"rank": 11, "subrank": 3, "last_match": {"player_rank_final_flat_progress": 0}}
    check("c ex4", deadlock.format_deadlock_rank(d4, None, None) == "Deadlock: Eternus 3")
    check(
        "c ex5",
        deadlock.format_deadlock_rank({"rank": 0, "subrank": 0, "last_match": None}, None, None)
        == "Deadlock: unranked (no recent ranked match)",
    )
    hi = {"rank": 9, "subrank": 1, "last_match": {"player_rank_final_flat_progress": 53000}}
    lo = {"rank": 9, "subrank": 1, "last_match": {"player_rank_final_flat_progress": 51999}}
    check("c no piece2 inside>=xp", deadlock.format_deadlock_rank(hi, None, None) == "Deadlock: Phantom 1")
    check("c no piece2 inside<0", deadlock.format_deadlock_rank(lo, None, None) == "Deadlock: Phantom 1")
    place = {
        "rank": 9,
        "subrank": 1,
        "last_match": {
            "player_rank_final_flat_progress": 52400,
            "player_rank_initial_calibration_games": 10,
        },
    }
    check("c placements", deadlock.format_deadlock_rank(place, None, None) == "Deadlock: Phantom 1 (placements: 9 left)")
def part_c_gain():
    h = []
    for i in range(12):
        h.append({"match_mode": 4, "player_match_outcome": 1, "ranked_delta": 2 * i, "start_time": 1000 + i * 10})
    h.append({"match_mode": 1, "player_match_outcome": 1, "ranked_delta": 999, "start_time": 9000})
    h.append({"match_mode": 4, "player_match_outcome": 2, "ranked_delta": 999, "start_time": 9001})
    h.append({"match_mode": 4, "player_match_outcome": 1, "ranked_delta": -3, "start_time": 9002})
    h.append("garbage")
    check("c avg gain 12 wins = mean of 10 newest", deadlock.ranked_avg_gain(h) == 13)
    check("c avg gain none", deadlock.ranked_avg_gain([]) is None)
    h2 = [
        {"match_mode": 4, "player_match_outcome": 1, "start_time": 1500},
        {"match_mode": 4, "player_match_outcome": 2, "start_time": 1600},
        {"match_mode": 4, "player_match_outcome": 3, "start_time": 1700},
        {"match_mode": 4, "player_match_outcome": 1, "start_time": 500},
        {"match_mode": 1, "player_match_outcome": 1, "start_time": 1800},
    ]
    check("c season_record", deadlock.season_record(h2, 1000) == (1, 1))


def part_c_season():
    orig = deadlock._get_json
    seasons = [
        {"intervals": [{"start_timestamp": 500, "end_timestamp": 1000}], "rank_info": [{"sub_rank_xp": [10, 20, 30, 40, 50, 60]}]},
        {"intervals": [{"start_timestamp": 1000, "end_timestamp": 2000}], "rank_info": [{"sub_rank_xp": [1, 2, 3, 4, 5, 6]}]},
    ]
    deadlock._get_json = lambda url: seasons
    try:

        def clear_cache():
            getattr(deadlock, "_SEASON_CACHE", {}).clear()

        clear_cache()
        check(
            "c season picks s1",
            deadlock.get_current_season(now=900) == {"start": 500, "sub_rank_xp": [10, 20, 30, 40, 50, 60]},
        )
        clear_cache()
        check(
            "c season boundary start",
            deadlock.get_current_season(now=1000) == {"start": 1000, "sub_rank_xp": [1, 2, 3, 4, 5, 6]},
        )
        clear_cache()
        check(
            "c season picks s2",
            deadlock.get_current_season(now=1500) == {"start": 1000, "sub_rank_xp": [1, 2, 3, 4, 5, 6]},
        )
        clear_cache()
        check("c season none after end", deadlock.get_current_season(now=2500) is None)
    finally:
        deadlock._get_json = orig


def part_c_fail():
    bot = make_bot("c_fail", False)

    def boom(acc):
        raise deadlock.DeadlockError("boom")

    orig_r = deadlock.get_rank
    orig_h = deadlock.get_match_history
    orig_s = deadlock.get_current_season
    deadlock.get_rank = boom
    deadlock.get_match_history = lambda acc: None
    deadlock.get_current_season = lambda now=None: None
    try:
        bot.handle_chat("viewer", "!rank")
        check("c !rank fail msg", replies(bot) == ["Couldn't fetch that right now."])
    finally:
        deadlock.get_rank = orig_r
        deadlock.get_match_history = orig_h
        deadlock.get_current_season = orig_s


def main():
    for fn, label in (
        (part_a, "partA"),
        (part_b, "partB"),
        (part_c, "partC-examples"),
        (part_c_gain, "partC-gain"),
        (part_c_season, "partC-season"),
        (part_c_fail, "partC-fail"),
    ):
        run_part(fn, label)
    shutil.rmtree(base_dir(), ignore_errors=True)
    print("FAILS: %d" % len(fails))
    if not fails:
        print("ALL TESTS PASSED")
    if fails:
        raise SystemExit(1)


main()
