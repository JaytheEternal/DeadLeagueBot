"""Fixed test for Batch E round 1 (E1 no-repeat window, E3 all-time counter). Do NOT edit. No network."""
import json
import os
import shutil
import subprocess
import sys

import alltime
import personality

fails = []


def check(name, ok):
    if not ok:
        fails.append(name)
        print("FAIL", name)


first = lambda xs: xs[0]

# ---- E1 no-repeat window = len(pool) // 2
p = personality.LinePicker(choose=first)
pool6 = ["a", "b", "c", "d", "e", "f"]
got = [p.pick("P", pool6) for _ in range(8)]
check("window 3 of 6", got == ["a", "b", "c", "d", "a", "b", "c", "d"])
for i in range(len(got) - 3):
    check("no repeat in any 4 picks %d" % i, len(set(got[i:i + 4])) == 4)
p = personality.LinePicker(choose=first)
check("pool 3 = old behaviour", [p.pick("Q", ["a", "b", "c"]) for _ in range(4)] == ["a", "b", "a", "b"])
p = personality.LinePicker(choose=first)
check("pool 2 alternates", [p.pick("R", ["a", "b"]) for _ in range(4)] == ["a", "b", "a", "b"])
p = personality.LinePicker(choose=first)
check("pool 1 repeats", [p.pick("S", ["x"]) for _ in range(3)] == ["x", "x", "x"])
check("pool 1 keeps recent empty", p.recent.get("S", []) == [])
p = personality.LinePicker(choose=first)
p.pick("T", ["a", "b", "c", "d"])
p.pick("U", ["a", "b", "c", "d"])
check("names separate", p.recent["T"] == ["a"] and p.recent["U"] == ["a"])
check("last_line kept", p.last_line["U"] == "a")
p = personality.LinePicker(choose=first)
for _ in range(10):
    p.pick("V", pool6)
check("recent trimmed to window", len(p.recent["V"]) == 3)
p = personality.LinePicker(choose=first)
p.pick("W", ["a", "b", "c", "d", "e", "f"])
p.pick("W", ["a", "b", "c", "d", "e", "f"])
check("pool shrinks safely", p.pick("W", ["a", "b"]) in ("a", "b"))
seen = []
p = personality.LinePicker(choose=lambda xs: seen.append(list(xs)) or xs[-1])
p.pick("X", pool6)
p.pick("X", pool6)
check("candidates exclude recent", seen[1] == ["a", "b", "c", "d", "e"])
p = personality.LinePicker()
lines = [p.pick("HELLO", pool6) for _ in range(30)]
check("random never repeats inside window", all(len(set(lines[i:i + 4])) == 4 for i in range(27)))
for name in ("LURK", "UNLURK", "HI", "GM", "GN"):
    check("pool " + name, name in personality.POOLS and len(personality.POOLS[name]) >= 1)
check("lurk line kept", "Ty for the lurk, love u fr <3" in personality.LURK)

# ---- E3 all-time counter
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_t")
shutil.rmtree(d, ignore_errors=True)
os.makedirs(d)
try:
    path = os.path.join(d, "alltime_state.json")
    check("load missing", alltime.load_alltime(path) == {})
    with open(path, "w", encoding="utf-8") as f:
        f.write("{not json")
    check("load bad json", alltime.load_alltime(path) == {})
    with open(path, "w", encoding="utf-8") as f:
        f.write("[1, 2]")
    check("load not dict", alltime.load_alltime(path) == {})

    s = {}
    check("win counted", alltime.record_game(s, "examplestreamer", "league", "NA1_1", "win") is True)
    check("loss counted", alltime.record_game(s, "examplestreamer", "league", "NA1_2", "loss") is True)
    check("dup not counted", alltime.record_game(s, "examplestreamer", "league", "NA1_1", "win") is False)
    check("remake not counted", alltime.record_game(s, "examplestreamer", "league", "NA1_3", "remake") is False)
    check("remake id not stored", "NA1_3" not in s["examplestreamer"]["league"]["counted"])
    check("totals", alltime.totals(s, "examplestreamer", "league") == (1, 1))
    check("totals other channel", alltime.totals(s, "other", "league") == (0, 0))
    check("totals other game", alltime.totals(s, "examplestreamer", "deadlock") == (0, 0))
    check("shape", s == {"examplestreamer": {"league": {"wins": 1, "losses": 1, "counted": ["NA1_1", "NA1_2"]}}})
    alltime.record_game(s, "examplestreamer", "deadlock", "D_1", "win")
    check("games separate", alltime.totals(s, "examplestreamer", "deadlock") == (1, 0) and alltime.totals(s, "examplestreamer", "league") == (1, 1))

    s2 = {}
    for i in range(alltime.KEEP_IDS + 5):
        alltime.record_game(s2, "c", "league", "M%d" % i, "win")
    ids = s2["c"]["league"]["counted"]
    check("ids trimmed", len(ids) == alltime.KEEP_IDS and ids[0] == "M5" and ids[-1] == "M%d" % (alltime.KEEP_IDS + 4))
    check("wins all counted", alltime.totals(s2, "c", "league") == (alltime.KEEP_IDS + 5, 0))

    alltime.save_alltime(path, s)
    check("no tmp left", not os.path.exists(path + ".tmp"))
    check("round trip", alltime.load_alltime(path) == s)
    with open(path, encoding="utf-8") as f:
        check("file is json", json.load(f) == s)

    check("format league", alltime.format_alltime(12, 9, "league") == "\U0001F3C6 All-time (League): \U0001F451" + "12W \U0001F480" + "9L")
    check("format deadlock", alltime.format_alltime(0, 0, "deadlock") == "\U0001F3C6 All-time (Deadlock): \U0001F451" + "0W \U0001F480" + "0L")
    check("format unknown game", alltime.format_alltime(1, 2, "tft").startswith("\U0001F3C6 All-time (tft): "))
finally:
    shutil.rmtree(d, ignore_errors=True)

# ---- old suites must still pass
for f in sorted(os.listdir(".")):
    if f.startswith("test_") and f.endswith(".py") and f != "test_batche_a.py":
        r = subprocess.run([sys.executable, "-B", f], capture_output=True, text=True)
        check("existing " + f, r.returncode == 0)

print("ALL TESTS PASSED" if not fails else "%d FAILED" % len(fails))
sys.exit(1 if fails else 0)
