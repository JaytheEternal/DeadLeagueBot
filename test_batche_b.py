"""Fixed test for Batch E round 2 (spec-E2.txt: channels.json, greetings, links, !help, all-time wiring, !record, !session, pools).
Do NOT edit. No network. The code for this spec may not exist yet: missing features give FAIL lines, never a crash.

OLD !session EXACT ASSERTS TO UPDATE WITH THE CODE
(searched every old test_*.py for assertions that compare the !session REPLY text exactly)
  None found. Checked: test_batchd_d4.py lines 32-34 and 30-31 use "in" on the !session reply (stay as they are);
  test_batchd_d4.py lines 67-73 only count queue messages (cooldown); test_session_record.py / test_personality_bot.py /
  test_batchb_bot.py compare the record_session() RETURN text with == (unchanged by the spec, they are not the !session reply);
  test_simulate_games.py line 117 compares a record_session line printed by the simulator (unchanged too).
  simulate_games.py runs "!session" in its "commands" scenario but test_simulate_games.py only checks pool lines there.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys

import alltime
import deadleaguebot
import personality
import riot

HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(HERE, "_t")
fails = []
passes = []


def check(name, ok):
    if ok:
        passes.append(name)
    else:
        fails.append(name)
        print("FAIL", name)


def esc(s):
    return s.encode("ascii", "backslashreplace").decode("ascii")


first = lambda xs: xs[0]
URLS = {"opgg": "https://op.gg/lol/summoners/na/Example%20Player-NA1",
        "deeplol": "https://www.deeplol.gg/summoner/na/Example%20Player-NA1",
        "discord": "https://discord.gg/example"}
SETTINGS = {"links": dict(URLS)}
CHAN = "examplestreamer"
REPLY = "DRY-RUN (reply): @reply-parent-msg-id="
LURK_TXT = "Ty for the lurk, love u fr <3"


def mk(**kw):
    bot = deadleaguebot.Bot("deadleaguebot", CHAN, dry_run=True, **kw)
    bot.picker = personality.LinePicker(choose=first)
    return bot


def say(bot, text, now, msg_id="m1", user="viewer"):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        t = bot.handle_chat(user, text, now=now, msg_id=msg_id)
        if t:
            t.join(5)
    return buf.getvalue()


def game(mid, result):
    return {"match_id": mid, "win": result == "win", "remake": result == "remake"}


def rec(bot, g):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return bot.record_session(g)


def reply_line(msg_id, text):
    return REPLY + msg_id + " " + esc(text)


def wjson(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


# ---- 1 load_channel_settings
def item1():
    lcs = deadleaguebot.load_channel_settings
    good = os.path.join(T, "ch_good.json")
    wjson(good, {CHAN: SETTINGS, "other": {"links": {"discord": "https://x"}}})
    check("1 good file returns channel dict", lcs(good, CHAN) == SETTINGS)
    check("1 other channel dict", lcs(good, "other") == {"links": {"discord": "https://x"}})
    check("1 no entry for channel -> {}", lcs(good, "nobody") == {})
    check("1 missing file -> {}", lcs(os.path.join(T, "nope.json"), CHAN) == {})
    bad = os.path.join(T, "ch_bad.json")
    wjson(bad, "{not json")
    check("1 bad json -> {}", lcs(bad, CHAN) == {})
    lst = os.path.join(T, "ch_list.json")
    wjson(lst, "[1, 2]")
    check("1 json list -> {}", lcs(lst, CHAN) == {})
    wjson(lst, {CHAN: "oops"})
    check("1 entry not a dict never raises", lcs(lst, CHAN) in ({}, "oops"))
    shipped = os.path.join(HERE, "channels.example.json")
    check("1 shipped channels.example.json exists", os.path.exists(shipped))
    with open(shipped, encoding="utf-8") as f:
        data = json.load(f)
    check("1 shipped channels.example.json content", data[CHAN]["links"] == SETTINGS["links"])
    check("1 shipped via load_channel_settings", lcs(shipped, CHAN)["links"] == SETTINGS["links"])


# ---- 2 greetings
def item2():
    pools = {"hi": personality.HI, "gm": personality.GM, "gn": personality.GN,
             "lurk": personality.LURK, "unlurk": personality.UNLURK, "hello": personality.HELLO}
    for name, pool in pools.items():
        bot = mk()
        out = say(bot, "!" + name, 100.0, "m1")
        check("2 !" + name + " replies with pool[0] to m1", reply_line("m1", pool[0]) in out)
    out = say(mk(), "!lurk", 100.0, "m1")
    check("2 example !lurk output", ("@reply-parent-msg-id=m1 " + personality.LURK[0]) in out)
    out = say(mk(), "!LURK", 100.0, "m9")
    check("2 !LURK case-insensitive", reply_line("m9", personality.LURK[0]) in out)
    out = say(mk(), "!Unlurk", 100.0, "m8")
    check("2 !Unlurk case-insensitive", reply_line("m8", personality.UNLURK[0]) in out)
    bot = mk()
    o1 = say(bot, "!hi", 100.0, "a")
    o2 = say(bot, "!gm", 105.0, "b")
    o3 = say(bot, "!gn", 111.0, "c")
    check("2 first greeting answers", reply_line("a", personality.HI[0]) in o1)
    check("2 greeting inside 10 s cooldown silent", o1 != "" and o2 == "")
    check("2 greeting after cooldown answers", reply_line("c", personality.GN[0]) in o3)
    bot = mk()
    h = say(bot, "!hello", 100.0)
    out = say(bot, "!hi", 105.0)
    out2 = say(bot, "!hi", 111.0, "q")
    check("2 greeting shares cooldown with !hello", h != "" and out == "" and reply_line("q", personality.HI[0]) in out2)
    bot = mk()
    o1 = say(bot, "!hi", 100.0, "a")
    o2 = say(bot, "!hi", 111.0, "b")
    check("2 picker no-repeat used (2nd !hi differs)", reply_line("a", personality.HI[0]) in o1 and reply_line("b", personality.HI[1]) in o2)
    for n in ("hi", "gm", "gn", "lurk", "unlurk", "opgg", "deeplol", "discord", "help", "commands", "record"):
        check("2 COMMANDS has " + n, n in deadleaguebot.COMMANDS)


# ---- 3 links
def item3():
    for n in ("opgg", "deeplol", "discord"):
        out = say(mk(channel_settings=SETTINGS), "!" + n, 100.0, "m1")
        check("3 !" + n + " replies with link", reply_line("m1", URLS[n]) in out)
    check("3 !opgg exact url", URLS["opgg"] in say(mk(channel_settings=SETTINGS), "!opgg", 100.0))
    out = say(mk(channel_settings=SETTINGS), "!OPGG", 100.0, "z")
    check("3 !OPGG case-insensitive", reply_line("z", URLS["opgg"]) in out)
    bot = mk(channel_settings={})
    out = say(bot, "!opgg", 100.0, "m1")
    check("3 no link -> no output", out == "")
    out2 = say(bot, "!hi", 100.0, "m2")
    check("3 missing link does not use up cooldown (!hi at same now answers)", reply_line("m2", personality.HI[0]) in out2)
    bot = mk(channel_settings={"links": {"discord": URLS["discord"]}})
    check("3 other link missing silent", say(bot, "!deeplol", 100.0) == "")
    check("3 present link still answers", URLS["discord"] in say(bot, "!discord", 100.0))
    bot = mk()
    check("3 default settings no links", say(bot, "!discord", 100.0) == "")
    check("3 default channel_settings is {}", getattr(bot, "channel_settings", None) == {})


# ---- 4 help / commands
def item4():
    base = ["hello", "hi", "gm", "gn", "lurk", "unlurk", "rank", "session", "record"] + list(riot.STAT_COMMANDS)
    full = base + ["opgg", "deeplol", "discord"]
    exp_full = "Commands: " + " ".join("!" + c for c in full)
    out = say(mk(channel_settings=SETTINGS), "!help", 100.0, "h1")
    check("4 !help exact line with all links", reply_line("h1", exp_full) in out)
    check("4 !help starts with spec prefix", ("Commands: !hello !hi !gm !gn !lurk !unlurk !rank !session !record") in out)
    check("4 !help contains !opgg", "!opgg" in out)
    check("4 !help does not list !help", "!help" not in out.replace("DRY-RUN", ""))
    check("4 !help does not list !commands", "!commands" not in out)
    check("4 !help <= 450 chars", len(exp_full) <= 450 and len(out.strip()) > 0)
    out = say(mk(channel_settings=SETTINGS), "!commands", 100.0, "h2")
    check("4 !commands same line", reply_line("h2", exp_full) in out)
    out = say(mk(channel_settings=SETTINGS), "!COMMANDS", 100.0, "h3")
    check("4 !COMMANDS case-insensitive", reply_line("h3", exp_full) in out)
    exp_none = "Commands: " + " ".join("!" + c for c in base)
    out = say(mk(), "!help", 100.0, "h4")
    check("4 no links -> no link commands", reply_line("h4", exp_none) in out and "!opgg" not in out and "!discord" not in out)
    exp_one = "Commands: " + " ".join("!" + c for c in base + ["discord"])
    out = say(mk(channel_settings={"links": {"discord": URLS["discord"]}}), "!help", 100.0, "h5")
    check("4 only linked commands listed", reply_line("h5", exp_one) in out and "!opgg" not in out)
    out = say(mk(channel_settings=SETTINGS), "!help", 100.0, "h6")
    line = out.strip().split("@reply-parent-msg-id=h6 ", 1)[-1]
    check("4 line <= 450 as printed", 0 < len(line) <= 450)
    bot = mk(channel_settings=SETTINGS)
    say(bot, "!help", 100.0)
    check("4 help shares cooldown", say(bot, "!commands", 105.0) == "")


# ---- 5 all-time counter via record_session
def item5():
    path = os.path.join(T, "alltime5.json")
    if os.path.exists(path):
        os.remove(path)
    bot = mk(alltime_path=path)
    check("5 starts empty", bot.alltime == {})
    r1 = rec(bot, game("NA1_1", "win"))
    check("5 record_session line unchanged (win)", r1 == riot.format_session_record(1, 0, 0))
    check("5 file written after first game", os.path.exists(path))
    rec(bot, game("NA1_2", "loss"))
    r3 = rec(bot, game("NA1_1", "win"))
    check("5 duplicate returns None", r3 is None)
    r4 = rec(bot, game("NA1_3", "remake"))
    check("5 remake line unchanged", r4 == riot.format_session_record(1, 1, 1))
    check("5 in-memory totals 1W 1L", alltime.totals(bot.alltime, CHAN, "league") == (1, 1))
    state = alltime.load_alltime(path)
    check("5 file wins 1 losses 1", alltime.totals(state, CHAN, "league") == (1, 1))
    check("5 file counted ids", state.get(CHAN, {}).get("league", {}).get("counted") == ["NA1_1", "NA1_2"])
    check("5 no tmp left", not os.path.exists(path + ".tmp"))
    bot2 = mk(alltime_path=path)
    check("5 new Bot loads file", alltime.totals(bot2.alltime, CHAN, "league") == (1, 1))
    rec(bot2, game("NA1_1", "win"))
    check("5 restart + same match id not counted again", alltime.totals(bot2.alltime, CHAN, "league") == (1, 1))
    # a remake alone writes nothing
    p2 = os.path.join(T, "alltime5b.json")
    b3 = mk(alltime_path=p2)
    rec(b3, game("NA1_9", "remake"))
    check("5 remake alone writes no file", not os.path.exists(p2))
    # None -> memory only
    before = sorted(os.listdir(T))
    had = os.path.exists(os.path.join(HERE, "alltime_state.json"))
    b4 = mk()
    check("5 default alltime {}", b4.alltime == {})
    rec(b4, game("NA1_5", "win"))
    check("5 memory-only counter counts", alltime.totals(b4.alltime, CHAN, "league") == (1, 0))
    check("5 nothing written when alltime_path None",
          sorted(os.listdir(T)) == before and os.path.exists(os.path.join(HERE, "alltime_state.json")) == had)
    check("5 alltime_path attribute None", getattr(b4, "alltime_path", "missing") is None)
    check("5 alltime_path attribute kept", getattr(bot, "alltime_path", None) == path)


# ---- 6 !record  and  7 !session
def item6():
    path = os.path.join(T, "alltime6.json")
    if os.path.exists(path):
        os.remove(path)
    bot = mk(alltime_path=path)
    out = say(bot, "!record", 100.0, "r0")
    check("6 !record fresh 0W 0L", reply_line("r0", alltime.format_alltime(0, 0, "league")) in out)
    rec(bot, game("NA1_1", "win"))
    rec(bot, game("NA1_2", "loss"))
    rec(bot, game("NA1_1", "win"))
    rec(bot, game("NA1_3", "remake"))
    out = say(bot, "!record", 200.0, "r1")
    check("6 !record exact text", reply_line("r1", alltime.format_alltime(1, 1, "league")) in out)
    check("6 !record spec example wording",
          esc("All-time (League): \U0001F451" + "1W \U0001F480" + "1L") in out)
    out = say(bot, "!RECORD", 300.0, "r2")
    check("6 !RECORD case-insensitive", reply_line("r2", alltime.format_alltime(1, 1, "league")) in out)
    out = say(mk(alltime_path=path), "!record", 100.0, "r3")
    check("6 new Bot same path says 1W 1L", reply_line("r3", alltime.format_alltime(1, 1, "league")) in out)
    check("6 !record shares cooldown", say(bot, "!record", 305.0) == "")
    p = os.path.join(T, "alltime6c.json")
    wjson(p, {"other": {"league": {"wins": 9, "losses": 9, "counted": []}}})
    out = say(mk(alltime_path=p), "!record", 100.0, "r4")
    check("6 !record only this channel", reply_line("r4", alltime.format_alltime(0, 0, "league")) in out)


def item7():
    dot = " \u00b7 "
    bot = mk(alltime_path=os.path.join(T, "alltime7.json"))
    out = say(bot, "!session", 100.0, "s0")
    fresh = "\U0001F432 Session Record: \U0001F451" + "0W \U0001F480" + "0L" + dot + "no games yet" + dot + alltime.format_alltime(0, 0, "league")
    check("7 fresh !session = no games yet + all-time 0W 0L", reply_line("s0", fresh) in out)
    check("7 fresh shows 'no games yet'", "no games yet" in out)
    rec(bot, game("NA1_1", "win"))
    rec(bot, game("NA1_2", "loss"))
    rec(bot, game("NA1_1", "win"))
    rec(bot, game("NA1_3", "remake"))
    out = say(bot, "!session", 200.0, "s1")
    exp = riot.format_session_record(1, 1, 1) + dot + alltime.format_alltime(1, 1, "league")
    check("7 !session = record + dot + all-time", reply_line("s1", exp) in out)
    rec_out = say(bot, "!record", 300.0, "s2")
    rec_text = rec_out.strip().split("@reply-parent-msg-id=s2 ", 1)[-1]
    sess_line = out.strip()
    check("7 !session ends with dot + !record text", rec_text != "" and sess_line.endswith(esc(dot) + rec_text))
    check("7 !session still has Session Record part", "Session Record:" in out and "1R" in out)
    check("7 !session <= 450", 0 < len(exp) <= 450)


# ---- 8 pools
def parse_draft():
    sections, cur = {}, None
    with open(os.path.join(HERE, "lines-draft.txt"), encoding="utf-8") as f:
        for raw in f:
            s = raw.strip()
            m = re.match(r"^\[(\w+)\]$", s)
            if m:
                cur = m.group(1)
                sections[cur] = []
            elif s.startswith("- ") and cur:
                sections[cur].append(s[2:].strip())
    return sections


def item8():
    draft = parse_draft()
    names = ("HELLO", "HI", "LURK", "UNLURK", "GM", "GN")
    old_hello = ["hi chat, the bot is awake", "Hello! Stats ready when you are 5Head", "o7 hello hello"]
    check("8 draft has 15 lines per pool", all(len(draft.get(n, [])) == 15 for n in names))
    pools = {n: getattr(personality, n) for n in names}
    check("8 len HELLO == 18", len(personality.HELLO) == 18)
    for n in names[1:]:
        check("8 len %s == 15" % n, len(pools[n]) == 15)
    check("8 HELLO = draft + 3 old lines", sorted(personality.HELLO) == sorted(draft.get("HELLO", []) + old_hello))
    for n in names[1:]:
        check("8 %s = draft lines" % n, sorted(pools[n]) == sorted(draft.get(n, [])))
    check("8 LURK contains required line", LURK_TXT in personality.LURK)
    check("8 POOLS dict uses same pools", all(personality.POOLS.get(n) == pools[n] for n in names))
    allines = []
    for n in names:
        for line in pools[n]:
            allines.append(line)
            check("8 %s ok: %s" % (n, line[:25]),
                  len(line) <= 60 and '"' not in line and "\\" not in line and "@" not in line
                  and "http" not in line and not line.startswith("!") and not line.startswith("/"))
    check("8 no duplicates across the 6 pools", len(allines) == len(set(allines)))


# ---- main() wiring (source text only)
def item_main():
    with open(os.path.join(HERE, "deadleaguebot.py"), encoding="utf-8") as f:
        src = f.read()
    check("main: alltime_state.json in source", "alltime_state.json" in src)
    check("main: channels.json in source", "channels.json" in src)
    check("main: import alltime", re.search(r"^import alltime\b", src, re.M) is not None)
    check("main: ALLTIME_FILE defined", re.search(r"^ALLTIME_FILE\s*=.*alltime_state\.json", src, re.M) is not None)
    check("main: CHANNELS_FILE defined", re.search(r"^CHANNELS_FILE\s*=.*channels\.json", src, re.M) is not None)
    check("main: def load_channel_settings", "def load_channel_settings(" in src)
    body = src.split("def main():", 1)[-1]
    check("main calls make_bots", "make_bots(" in body)
    mb = src.split("def make_bots(", 1)[-1].split("def main():", 1)[0]
    check("make_bots alltime_state.json path", re.search(r"alltime_path\s*=\s*str\(\s*Path\(\s*data_dir\s*\)\s*/\s*\"alltime_state\.json\"\s*\)", mb) is not None)
    check("make_bots defaults to CHANNELS_FILE", re.search(r"channels_file\s*=\s*str\(\s*CHANNELS_FILE\s*\)", mb) is not None)
    check("make_bots passes channel_settings", re.search(r"settings\s*=\s*load_channel_settings\(\s*channels_file\s*,\s*channel\s*\)", mb) is not None and re.search(r"channel_settings\s*=\s*settings", mb) is not None)
    check("Bot.__init__ has alltime_path=None", re.search(r"alltime_path\s*=\s*None", src) is not None)
    check("Bot.__init__ has channel_settings=None", re.search(r"channel_settings\s*=\s*None", src) is not None)
    check("record_session calls alltime.record_game", "alltime.record_game(" in src and "alltime.save_alltime(" in src)


shutil.rmtree(T, ignore_errors=True)
os.makedirs(T)
try:
    for label, fn in (("item 1 load_channel_settings", item1), ("item 2 greetings", item2), ("item 3 links", item3),
                      ("item 4 help/commands", item4), ("item 5 all-time counter", item5), ("item 6 !record", item6),
                      ("item 7 !session", item7), ("item 8 pools", item8), ("main wiring", item_main)):
        try:
            fn()
        except Exception as e:
            check(label + " crashed: " + repr(e), False)
finally:
    shutil.rmtree(T, ignore_errors=True)

# ---- old suites must still pass
# test_batche_a.py is skipped here on purpose: it runs every other test_*.py (including this file), so running it from
# here would recurse forever. It runs the same old suites that are run below.
for f in sorted(os.listdir(HERE)):
    if f.startswith("test_") and f.endswith(".py") and f not in ("test_batche_b.py", "test_batche_a.py"):
        try:
            r = subprocess.run([sys.executable, "-B", f], capture_output=True, text=True, cwd=HERE, timeout=600)
            check("existing " + f, r.returncode == 0)
        except Exception as e:
            check("existing " + f + " crashed: " + repr(e), False)

total = len(passes) + len(fails)
if "--verbose" in sys.argv:
    for n in passes:
        print("PASS", n)
print("%d checks, %d passed, %d failed" % (total, len(passes), len(fails)))
print("ALL TESTS PASSED" if not fails else "%d FAILED" % len(fails))
sys.exit(1 if fails else 0)
