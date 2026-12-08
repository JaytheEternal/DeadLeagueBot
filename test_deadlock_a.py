"""Fixed test for spec-DL15 item 1 (pure helpers a to e). Do NOT edit. No network."""
import sys

fails = []
passes = []

try:
    import deadlock
except Exception:
    print("FAIL import deadlock")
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


def part_a():
    check("a steamid64", deadlock.to_account_id("76561197960278073") == 12345)
    check("a passthrough int", deadlock.to_account_id(100675737) == 100675737)
    check("a padded str", deadlock.to_account_id(" 100675737 ") == 100675737)
    check("a abc raises", raises(lambda: deadlock.to_account_id("abc")))
    check("a empty raises", raises(lambda: deadlock.to_account_id("")))
    check("a zero raises", raises(lambda: deadlock.to_account_id(0)))


def part_b():
    heroes = [{"id": 1, "name": "Infernus"}, {"id": 2, "name": "Seven"},
              {"id": "x", "name": "Bad"}, {"id": 3}]
    check("b hero_names", deadlock.hero_names(heroes) == {1: "Infernus", 2: "Seven"})


def part_c():
    check("c newest", deadlock.newest_match_id([{"match_id": 5}, {"match_id": 9}, {"match_id": 7}]) == 9)
    check("c empty", deadlock.newest_match_id([]) is None)
    check("c none", deadlock.newest_match_id(None) is None)


FAKE_META = {"match_info": {"match_id": 123, "winning_team": 1, "duration_s": 1994,
                            "match_mode": 4, "game_mode": 1, "not_scored": False,
                            "players": [{"account_id": 100675737, "team": 1, "hero_id": 1, "kills": 12,
                                         "deaths": 3, "assists": 9, "net_worth": 31250,
                                         "abandon_match_time_s": 0},
                                        {"account_id": 555, "team": 0, "hero_id": 999, "kills": 1,
                                         "deaths": 8, "assists": 2, "net_worth": 9000,
                                         "abandon_match_time_s": 600}]}}
HERO_MAP = {1: "Infernus"}


def part_d():
    s = deadlock.summarize_metadata(FAKE_META, 100675737, HERO_MAP)
    check("d win summary dict", s == {"match_id": "DL_123", "win": True, "hero": "Infernus",
                                      "kills": 12, "deaths": 3, "assists": 9, "souls": 31250,
                                      "duration": 1994, "match_mode": 4, "game_mode": 1,
                                      "not_scored": False, "left": False, "penta_kills": 0})
    t = deadlock.summarize_metadata(FAKE_META, 555, HERO_MAP)
    check("d loss win", t["win"] is False)
    check("d loss hero", t["hero"] == "Hero 999")
    check("d loss left", t["left"] is True)
    check("d missing player raises", raises(lambda: deadlock.summarize_metadata(FAKE_META, 42, HERO_MAP)))


def part_e():
    win = deadlock.summarize_metadata(FAKE_META, 100675737, HERO_MAP)
    text = deadlock.format_deadlock_post_game(win)
    check("e WIN as Infernus", "WIN as Infernus" in text)
    check("e kda", "12/3/9" in text)
    check("e souls", "31,250 souls" in text)
    check("e duration", "33m 14s" in text)
    check("e Ranked", "Ranked" in text)
    check("e no Special mode", "Special mode" not in text)
    loss = deadlock.summarize_metadata(FAKE_META, 555, HERO_MAP)
    check("e LOSS as Hero 999", "LOSS as Hero 999" in deadlock.format_deadlock_post_game(loss))
    special = dict(win)
    special["game_mode"] = 5
    check("e Special mode", "Special mode" in deadlock.format_deadlock_post_game(special))
    remake = dict(win)
    remake["not_scored"] = True
    check("e NOT SCORED prefix", deadlock.format_deadlock_post_game(remake).startswith(
        "\U0001F504 NOT SCORED as Infernus"))


run_part(part_a, "a")
run_part(part_b, "b")
run_part(part_c, "c")
run_part(part_d, "d")
run_part(part_e, "e")

if fails:
    print("FAILS: %d" % len(fails))
    sys.exit(1)
print("ALL TESTS PASSED")
sys.exit(0)