import json
import os
import shutil
import sys

try:
    import deadleaguebot
except BaseException as e:
    print("FAIL import")
    print(repr(e))
    sys.exit(1)

import deadlock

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

def parse_try(text):
    try:
        return deadlock.parse_steam_input(text)
    except BaseException:
        return "ERR"

def part_parse():
    ok_cases = [
        ("76561198069572584", 109306856),
        ("[U:1:109306856]", 109306856),
        ("u:1:5", 5),
        ("109306856", 109306856),
        ("https://steamcommunity.com/profiles/76561198069572584/", 109306856),
    ]
    for text, want in ok_cases:
        got = parse_try(text)
        check("parse %r -> %r" % (text, want), got is not None and got == want)
    none_cases = [
        "76561190000000000", "76561197960265728", "[U:1:5", "U:1:5]",
        "", "abc", "0", "4294967296",
        "https://steamcommunity.com/id/name",
        "http://steamcommunity.com/profiles/76561198069572584",
        "https://evil.com/profiles/76561198069572584",
        "123 456",
    ]
    for text in none_cases:
        got = parse_try(text)
        check("parse %r -> None" % text, got is None)

def part_enabled():
    cases = [
        ("case_true", { "steam_id": "76561198069572584" }, True),
        ("case_absent", None, False),
        ("case_bad", { "steam_id": "abc" }, False),
        ("case_notdict", "notadict", False),
    ]
    for name, dl_value, expected in cases:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t_ma1", name)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "channels.json")
        entry = { "riot_id": "Old#NA1", "links": { } }
        if dl_value is not None:
            entry["deadlock"] = dl_value
        with open(path, "w") as f:
            json.dump({ "chan": entry }, f)
        bot = deadleaguebot.Bot("deadleaguebot", "chan", dry_run=False,
                                channel_settings=deadleaguebot.load_channel_settings(path, "chan"),
                                riot_id="Old#NA1", channels_path=path)
        check("enabled " + name, getattr(bot, "deadlock_enabled", None) is expected)

def part_season_cache():
    orig = deadlock._get_json
    calls = []
    deadlock._get_json = lambda path: calls.append(path) or []
    try:
        getattr(deadlock, "_SEASON_CACHE", { }).clear()
        first = deadlock.get_current_season(now=1000)
        second = deadlock.get_current_season(now=1000)
    finally:
        deadlock._get_json = orig
        getattr(deadlock, "_SEASON_CACHE", { }).clear()
    check("season None result not cached", first is None and second is None and len(calls) == 2)

def main():
    run_part(part_parse, "parse")
    run_part(part_enabled, "enabled")
    run_part(part_season_cache, "season_cache")
    shutil.rmtree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t_ma1"), ignore_errors=True)
    if fails:
        print("FAILS: %d" % len(fails))
        raise SystemExit(1)
    else:
        print("ALL TESTS PASSED")

main()
