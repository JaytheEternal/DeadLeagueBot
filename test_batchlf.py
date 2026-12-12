import json, os, shutil, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "deploy", "watchdog.ps1")
TD = os.path.join(HERE, "_t_lf")

DOWN = "DeadLeagueBot: the bot keeps stopping right after start (exit code %d). Check the laptop."
UP = "DeadLeagueBot: the bot ran 10+ minutes again after crashing; it looks back up."
NOTFOUND = " Python was not found for the task."

fails = []


class _R:
    returncode = -1


def check(name, ok):
    print(("PASS  " if ok else "FAIL  ") + name)
    if not ok:
        fails.append(name)


def call(event, code, now, state, out=None, envfile=None):
    args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            SCRIPT, "-Event", event, "-Code", str(code), "-StateFile", state]
    if out is not None:
        args += ["-OutFile", out]
    if envfile is not None:
        args += ["-EnvFile", envfile]
    args += ["-Now", str(now)]
    try:
        return subprocess.run(args, capture_output=True, timeout=60, cwd=TD)
    except Exception:
        return _R()


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def rmf(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def mkstate(started, fast_exits, alerted):
    d = dict()
    d["started"] = started
    d["fast_exits"] = fast_exits
    d["alerted"] = alerted
    return d


os.makedirs(TD, exist_ok=True)

# ---- s1: three 10 s fast exits, Code 1 (state S1, shared by s3/s4) ----
S1 = os.path.join(TD, "s1", "state.json")
O1 = os.path.join(TD, "s1", "out.json")

rmf(O1)
r = call("start", 0, 0, S1, O1)
check("s1 start@0: rc 0, no OUT", r.returncode == 0 and not os.path.exists(O1))

rmf(O1)
r = call("exit", 1, 10, S1, O1)
check("s1 exit@10 (1st fast): rc 0, no OUT", r.returncode == 0 and not os.path.exists(O1))

rmf(O1)
r = call("start", 0, 100, S1, O1)
st = load_json(S1)
check("s1 start@100: keeps fast_exits=1, alerted=false, started=100",
      r.returncode == 0 and st == mkstate(100, 1, False))

rmf(O1)
r = call("exit", 1, 110, S1, O1)
check("s1 exit@110 (2nd fast): rc 0, no OUT", r.returncode == 0 and not os.path.exists(O1))

rmf(O1)
r = call("start", 0, 200, S1, O1)
rmf(O1)
r = call("exit", 1, 210, S1, O1)
b = load_json(O1)
st = load_json(S1)
check("s1 exit@210 (3rd fast): rc 0, OUT content == DOWN text (code 1)",
      r.returncode == 0 and isinstance(b, dict) and b.get("content") == (DOWN % 1))
check("s1 state after alert: alerted true, fast_exits 3",
      st == mkstate(200, 3, True))

# ---- s2: same pattern, Code 9009 (fresh state S2) ----
S2 = os.path.join(TD, "s2", "state.json")
O2 = os.path.join(TD, "s2", "out.json")

rmf(O2)
r = call("start", 0, 0, S2, O2)
rmf(O2)
r = call("exit", 9009, 10, S2, O2)
check("s2 exit@10 (1st fast): rc 0, no OUT", r.returncode == 0 and not os.path.exists(O2))

rmf(O2)
r = call("start", 0, 100, S2, O2)
rmf(O2)
r = call("exit", 9009, 110, S2, O2)
check("s2 exit@110 (2nd fast): rc 0, no OUT", r.returncode == 0 and not os.path.exists(O2))

rmf(O2)
r = call("start", 0, 200, S2, O2)
rmf(O2)
r = call("exit", 9009, 210, S2, O2)
b = load_json(O2)
c = b.get("content") if isinstance(b, dict) else None
check("s2 exit@210 (3rd fast): rc 0, OUT content ends with not-found note",
      r.returncode == 0 and isinstance(c, str) and c.endswith(NOTFOUND))
check("s2 OUT content base is DOWN text with exit code 9009",
      isinstance(c, str) and c.startswith(DOWN % 9009))

# ---- s3: 4th fast exit after the alert (same state S1) ----
rmf(O1)
r = call("start", 0, 300, S1, O1)
rmf(O1)
r = call("exit", 1, 310, S1, O1)
st = load_json(S1)
check("s3 4th fast exit: rc 0, no new OUT (alerted already), fast_exits 4",
      r.returncode == 0 and not os.path.exists(O1)
      and st == mkstate(300, 4, True))

# ---- s4: 700 s run -> UP (same state S1) ----
rmf(O1)
r = call("start", 0, 1000, S1, O1)
rmf(O1)
r = call("exit", 1, 1700, S1, O1)
b = load_json(O1)
st = load_json(S1)
check("s4 exit@1700 (700 s run): rc 0, OUT content == UP text",
      r.returncode == 0 and isinstance(b, dict) and b.get("content") == UP)
check("s4 state after UP: alerted false, fast_exits 0",
      st == mkstate(1000, 0, False))

# ---- s5: start keeps fast_exits and alerted ----
S5 = os.path.join(TD, "s5", "state.json")
O5 = os.path.join(TD, "s5", "out.json")
os.makedirs(os.path.dirname(S5), exist_ok=True)
with open(S5, "w", encoding="utf-8") as f:
    json.dump(mkstate(123, 2, True), f)
before = load_json(S5)
rmf(O5)
r = call("start", 0, 500, S5, O5)
after = load_json(S5)
exp = dict(before) if isinstance(before, dict) else dict()
exp["started"] = 500
check("s5 start keeps state except started (fast_exits 2, alerted true kept)",
      r.returncode == 0 and after == exp)

# ---- s6: Code 3 changes nothing ----
S6 = os.path.join(TD, "s6", "state.json")
O6 = os.path.join(TD, "s6", "out.json")
os.makedirs(os.path.dirname(S6), exist_ok=True)
with open(S6, "w", encoding="utf-8") as f:
    f.write('{"started": 777, "fast_exits": 2, "alerted": true}')
b4 = open(S6, "rb").read()
rmf(O6)
r = call("exit", 3, 12345, S6, O6)
b5 = open(S6, "rb").read()
check("s6 exit Code 3: rc 0, state bytes identical, no OUT",
      r.returncode == 0 and b4 == b5 and not os.path.exists(O6))

# ---- s7: damaged state behaves like missing ----
S7 = os.path.join(TD, "s7", "state.json")
O7 = os.path.join(TD, "s7", "out.json")
os.makedirs(os.path.dirname(S7), exist_ok=True)
with open(S7, "w", encoding="utf-8") as f:
    f.write("not json")
rmf(O7)
r = call("exit", 1, 10, S7, O7)
st = load_json(S7)
check("s7 damaged state: rc 0, behaves like missing, no alert, no OUT",
      r.returncode == 0 and not os.path.exists(O7)
      and st == mkstate(0, 1, False))

# ---- s8: no -OutFile, EnvFile without webhook line ----
ENV = os.path.join(TD, "s8", ".env")
S8 = os.path.join(TD, "s8", "state.json")
O8 = os.path.join(TD, "s8", "out.json")
os.makedirs(os.path.dirname(S8), exist_ok=True)
with open(ENV, "w", encoding="utf-8") as f:
    f.write("X=1\n")
rmf(O8)
r = call("exit", 1, 10, S8, out=None, envfile=ENV)
st = load_json(S8)
env_txt = open(ENV, "r", encoding="utf-8").read()
check("s8 no -OutFile + env without webhook: rc 0, nothing written",
      r.returncode == 0 and not os.path.exists(O8) and env_txt == "X=1\n")
check("s8 exit path still saves state", st == mkstate(0, 1, False))

# ---- s9: run-bot.cmd wiring ----
RB = os.path.join(HERE, "deploy", "run-bot.cmd")
try:
    with open(RB, "r", encoding="utf-8") as f:
        rb = [ln.rstrip("\r\n") for ln in f.readlines()]
except Exception:
    rb = []
START_L = r'powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\watchdog.ps1" -Event start >nul 2>&1'
EXIT_L = r'powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\watchdog.ps1" -Event exit -Code %RC% >nul 2>&1'
i_start = next((i for i, l in enumerate(rb) if l.strip() == START_L), None)
i_exit = next((i for i, l in enumerate(rb) if l.strip() == EXIT_L), None)
i_bot = next((i for i, l in enumerate(rb) if l.strip().startswith('"%BOT_PYTHON%"')), None)
i_rc = next((i for i, l in enumerate(rb) if l.strip() == "set RC=%ERRORLEVEL%"), None)
check("run-bot.cmd: start watchdog line present", i_start is not None)
check("run-bot.cmd: exit watchdog line present", i_exit is not None)
check("run-bot.cmd: start line before the %BOT_PYTHON% line",
      i_start is not None and i_bot is not None and i_start < i_bot)
check("run-bot.cmd: exit line right after set RC=%ERRORLEVEL%",
      i_exit is not None and i_rc is not None and i_exit == i_rc + 1)

shutil.rmtree(TD, ignore_errors=True)
if fails:
    print("FAILS: %d" % len(fails))
    raise SystemExit(1)
print("ALL TESTS PASSED")
