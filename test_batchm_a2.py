import json
import os
import queue
import shutil
import sys

try:
    import deadleaguebot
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


def replies(bot):
    out = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
        except queue.Empty:
            return out
        out.append(item[0] if isinstance(item, tuple) else item)


def file_entry(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["chan"]


def make_bot(name, deadlock=None):
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t_ma2", name)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "channels.json")
    entry = { "riot_id": "Old#NA1", "links": { } }
    if deadlock is not None:
        entry["deadlock"] = deadlock
    with open(path, "w", encoding="utf-8") as f:
        json.dump({ "chan": entry }, f)
    bot = deadleaguebot.Bot("deadleaguebot", "chan", dry_run=False,
                           channel_settings=deadleaguebot.load_channel_settings(path, "chan"),
                           riot_id="Old#NA1", channels_path=path)
    calls = []
    bot.request_restart = lambda: calls.append(1)
    return bot, path, calls


def say(bot, text, now, broadcaster=True):
    bot.handle_chat("chan", text,
                    badges=({ "broadcaster" } if broadcaster else set()), now=now)


HELP = ("Usage: !dlb show | !dlb on|off <switch> | !dlb preset louis"
        " | !dlb link opgg|deeplol|discord <url>|off"
        " | !dlb account add|remove Name#TAG"
        " | !dlb steam <SteamID64 or profile link>|off")


def part1():
    bot, path, calls = make_bot("c1")
    say(bot, "!dlb steam 76561198069572584", 0)
    r = replies(bot)
    check("1 reply", r == ["Saved. Restarting in a few seconds to track Deadlock."])
    check("1 file", file_entry(path).get("deadlock") == { "steam_id": "109306856" })
    check("1 restart", len(calls) == 1)


def part2():
    bot, path, calls = make_bot("c2")
    say(bot, "!dlb steam https://steamcommunity.com/profiles/76561198069572584/", 0)
    r = replies(bot)
    check("2 reply", r == ["Saved. Restarting in a few seconds to track Deadlock."])
    check("2 file", file_entry(path).get("deadlock") == { "steam_id": "109306856" })
    check("2 restart", len(calls) == 1)

def part3():
    bot, path, calls = make_bot("c3")
    say(bot, "!dlb steam https://steamcommunity.com/id/name", 0)
    r = replies(bot)
    check("3 reply", r == ["Not saved: use your SteamID64 or a steamcommunity.com/profiles/... link"])
    check("3 file", "deadlock" not in file_entry(path))
    check("3 restart", calls == [])


def part4():
    bot, path, calls = make_bot("c4", { "steam_id": "109306856" })
    say(bot, "!dlb steam off", 0)
    r = replies(bot)
    check("4 reply", r == ["Removed Deadlock account. Restarting in a few seconds."])
    check("4 file", "deadlock" not in file_entry(path))
    check("4 restart", len(calls) == 1)


def part5():
    bot, path, calls = make_bot("c5")
    say(bot, "!dlb steam off", 0)
    r = replies(bot)
    check("5 reply", r == ["Removed Deadlock account."])
    check("5 restart", calls == [])


def part6():
    bot, path, calls = make_bot("c6")
    say(bot, "!dlb steam 76561198069572584", 0, broadcaster=False)
    r = replies(bot)
    check("6 reply", r == [])
    check("6 file", "deadlock" not in file_entry(path))
    check("6 restart", calls == [])

def part7():
    bot, path, calls = make_bot("c7")
    say(bot, "!dlb", 0)
    check("7 help", replies(bot) == [HELP])


def part8():
    bot, path, calls = make_bot("c8")
    say(bot, "!dlb steam", 0)
    check("8 help", replies(bot) == [HELP])


def part9():
    bot, path, calls = make_bot("c9a", { "steam_id": "76561198069572584" })
    say(bot, "!dlb show", 0)
    check("9 show", replies(bot) == [
        "Settings: accounts: Old#NA1 | opgg: - | deeplol: - | discord: - | deadlock: 109306856"])
    bot2, path2, calls2 = make_bot("c9b")
    say(bot2, "!dlb show", 0)
    r = replies(bot2)
    check("9b show empty", len(r) == 1 and r[0].endswith(" | deadlock: -"))


PARTS = [
    (part1, "1 steam id64"),
    (part2, "2 steam profile link"),
    (part3, "3 steam bad value"),
    (part4, "4 steam off with deadlock"),
    (part5, "5 steam off without deadlock"),
    (part6, "6 steam as viewer"),
    (part7, "7 dlb help"),
    (part8, "8 dlb steam help"),
    (part9, "9 dlb show"),
]


def main():
    for fn, label in PARTS:
        run_part(fn, label)
    shutil.rmtree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t_ma2"),
                  ignore_errors=True)
    if fails:
        print("FAILS: %d" % len(fails))
        raise SystemExit(1)
    print("ALL TESTS PASSED")


main()
