"""Tests for riot.champion_display_name (spec-BF.txt PART D). No network ever."""
import sys

fails = []
passes = []

try:
    import riot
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


def part_dict_names():
    pairs = [
        ("MonkeyKing", "Wukong"),
        ("JarvanIV", "Jarvan IV"),
        ("DrMundo", "Dr. Mundo"),
        ("Nunu", "Nunu & Willump"),
        ("KSante", "K'Sante"),
        ("Chogath", "Cho'Gath"),
        ("Kaisa", "Kai'Sa"),
        ("Khazix", "Kha'Zix"),
        ("Velkoz", "Vel'Koz"),
        ("Belveth", "Bel'Veth"),
        ("KogMaw", "Kog'Maw"),
        ("RekSai", "Rek'Sai"),
        ("Leblanc", "LeBlanc"),
        ("FiddleSticks", "Fiddlesticks"),
        ("Renata", "Renata Glasc"),
    ]
    for cid, display in pairs:
        check("1 " + cid, riot.champion_display_name(cid) == display)


def part_split_rule():
    pairs = [
        ("AurelionSol", "Aurelion Sol"),
        ("MissFortune", "Miss Fortune"),
        ("TwistedFate", "Twisted Fate"),
        ("LeeSin", "Lee Sin"),
        ("XinZhao", "Xin Zhao"),
        ("MasterYi", "Master Yi"),
        ("TahmKench", "Tahm Kench"),
        ("Ahri", "Ahri"),
        ("Mel", "Mel"),
        ("Yone", "Yone"),
    ]
    for cid, display in pairs:
        check("2 " + cid, riot.champion_display_name(cid) == display)


def part_empty():
    check("3 None", riot.champion_display_name(None) is None)
    check("3 empty", riot.champion_display_name("") == "")


def match(name):
    return {
        "metadata": {"matchId": "NA1_1"},
        "info": {
            "gameDuration": 945,
            "queueId": 400,
            "participants": [{
                "puuid": "me",
                "teamId": 100,
                "win": True,
                "championName": name,
                "kills": 5,
                "deaths": 2,
                "assists": 1,
                "gameEndedInSurrender": False,
                "gameEndedInEarlySurrender": False,
            }],
        },
    }


def part_summary_uses():
    check("4 MonkeyKing", riot.summarize_match(match("MonkeyKing"), "me")["champion"] == "Wukong")
    check("4 AurelionSol", riot.summarize_match(match("AurelionSol"), "me")["champion"] == "Aurelion Sol")
    check("4 Ahri", riot.summarize_match(match("Ahri"), "me")["champion"] == "Ahri")


def part_post_line_uses():
    s = riot.summarize_match(match("AurelionSol"), "me")
    text = riot.format_post_game(s)
    check("5 display in text", "Aurelion Sol" in text)
    check("5 raw not in text", "AurelionSol" not in text)


def part_casing():
    cases = [
        ("LeBlanc", "LeBlanc"),
        ("ChoGath", "Cho'Gath"),
        ("BelVeth", "Bel'Veth"),
        ("KhaZix", "Kha'Zix"),
        ("Fiddlesticks", "Fiddlesticks"),
        ("monkeyking", "Wukong"),
        ("JARVANIV", "Jarvan IV"),
        ("renata", "Renata Glasc"),
    ]
    for name, expected in cases:
        check("6 " + name, riot.champion_display_name(name) == expected)


PARTS = [
    (part_dict_names, "part 1 dict names"),
    (part_split_rule, "part 2 split rule"),
    (part_empty, "part 3 empty"),
    (part_summary_uses, "part 4 summary uses it"),
    (part_post_line_uses, "part 5 post line uses it"),
    (part_casing, "part 6 casing"),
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
