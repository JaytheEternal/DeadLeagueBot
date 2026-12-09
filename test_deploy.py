import os
import sys
import shutil
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEPLOY = os.path.join(HERE, "deploy")

fails = []


def check(name, ok):
    if not ok:
        print("FAIL " + name)
        fails.append(name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        msg = label + " crashed: " + repr(e)
        print("FAIL " + msg)
        fails.append(msg)


def g(cwd, *args):
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(args)
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", "timeout")


def ps_run(path, cwd, *args):
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path] + list(args)
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60)


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def copy_deploy_script(name, dst_dir):
    dst = os.path.join(dst_dir, name)
    shutil.copyfile(os.path.join(DEPLOY, name), dst)
    return dst


def combined(r):
    return (r.stdout or "") + "\n" + (r.stderr or "")


SHARED = {}


def shared_setup():
    if "A" in SHARED:
        return
    root = tempfile.mkdtemp(prefix="td_repos_")
    if g(root, "init", "--bare", "-b", "main", "origin.git").returncode != 0:
        raise RuntimeError("git init bare origin failed")
    a = os.path.join(root, "A")
    b = os.path.join(root, "B")
    if g(root, "clone", "--quiet", os.path.join(root, "origin.git"), "A").returncode != 0:
        raise RuntimeError("clone A failed")
    os.makedirs(os.path.join(a, "deploy"))
    shutil.copyfile(os.path.join(DEPLOY, "update.ps1"), os.path.join(a, "deploy", "update.ps1"))
    with open(os.path.join(a, "deadleaguebot.py"), "w") as f:
        f.write("X = 1\n")
    g(a, "checkout", "-q", "-B", "main")
    g(a, "config", "user.name", "t")
    g(a, "config", "user.email", "t@t")
    g(a, "add", "-A")
    if g(a, "commit", "-q", "-m", "init").returncode != 0:
        raise RuntimeError("A initial commit failed")
    if g(a, "push", "-q", "-u", "origin", "main").returncode != 0:
        raise RuntimeError("A push failed")
    if g(root, "clone", "--quiet", os.path.join(root, "origin.git"), "B").returncode != 0:
        raise RuntimeError("clone B failed")
    g(b, "config", "user.name", "t")
    g(b, "config", "user.email", "t@t")
    with open(os.path.join(b, "bump.txt"), "w") as f:
        f.write("v2\n")
    g(b, "add", "bump.txt")
    if g(b, "commit", "-q", "-m", "bump v2").returncode != 0:
        raise RuntimeError("B commit failed")
    if g(b, "push", "-q", "origin", "main").returncode != 0:
        raise RuntimeError("B push failed")
    SHARED["root"] = root
    SHARED["A"] = a
    SHARED["B"] = b


def t1():
    r_root = tempfile.mkdtemp(prefix="td1_")
    d = os.path.join(r_root, "deploy")
    os.makedirs(d)
    copy_deploy_script("run-bot.cmd", d)
    with open(os.path.join(r_root, "exit3.py"), "w") as f:
        f.write("import sys\nsys.exit(3)\n")
    env = dict(os.environ, BOT_SCRIPT="exit3.py", RESTART_DELAY="1", BOT_PYTHON=sys.executable)
    try:
        r = subprocess.run(["cmd", "/c", os.path.join(d, "run-bot.cmd")], cwd=r_root, env=env,
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        check("T1 wrapper finished in time", False)
        return
    check("T1 exit code 3", r.returncode == 3)
    log = os.path.join(r_root, "logs", "wrapper.log")
    ok = os.path.isfile(log) and "Not restarting" in read_text(log)
    check("T1 wrapper.log has 'Not restarting'", ok)


def t2():
    r_root = tempfile.mkdtemp(prefix="td2_")
    d = os.path.join(r_root, "deploy")
    os.makedirs(d)
    copy_deploy_script("run-bot.cmd", d)
    with open(os.path.join(r_root, "two.py"), "w") as f:
        f.write(
            "import os, sys\n"
            "with open('count.txt', 'a') as c:\n"
            "    c.write('x\\n')\n"
            "with open('count.txt') as c:\n"
            "    n = len(c.read().splitlines())\n"
            "if n >= 2:\n"
            "    os.makedirs('deploy', exist_ok=True)\n"
            "    open(os.path.join('deploy', 'STOP'), 'w').close()\n"
            "sys.exit(1)\n"
        )
    env = dict(os.environ, BOT_SCRIPT="two.py", RESTART_DELAY="1", BOT_PYTHON=sys.executable)
    try:
        r = subprocess.run(["cmd", "/c", os.path.join(d, "run-bot.cmd")], cwd=r_root, env=env,
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        check("T2 wrapper finished in time", False)
        return
    check("T2 exit code 0", r.returncode == 0)
    count = os.path.join(r_root, "count.txt")
    lines = read_text(count).splitlines() if os.path.isfile(count) else []
    check("T2 count.txt has exactly 2 lines", len(lines) == 2)
    log = os.path.join(r_root, "logs", "wrapper.log")
    text = read_text(log) if os.path.isfile(log) else ""
    check("T2 log has 'Restarting in 1 seconds'", "Restarting in 1 seconds" in text)
    check("T2 log has 'STOP file found'", "STOP file found" in text)


def t3():
    shared_setup()
    a = SHARED["A"]
    old = g(a, "rev-parse", "HEAD").stdout.strip()
    try:
        r = ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-CheckOnly", "-NoTask")
    except subprocess.TimeoutExpired:
        check("T3 update finished in time", False)
        return
    check("T3 exit 0", r.returncode == 0)
    check("T3 output has 'Update available'", "Update available" in combined(r))
    check("T3 HEAD unchanged", bool(old) and g(a, "rev-parse", "HEAD").stdout.strip() == old)


def t4():
    shared_setup()
    a = SHARED["A"]
    try:
        r = ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-NoTask")
    except subprocess.TimeoutExpired:
        check("T4 update finished in time", False)
        return
    check("T4 exit 0", r.returncode == 0)
    check("T4 output has 'Updated'", "Updated" in combined(r))
    head = g(a, "rev-parse", "HEAD").stdout.strip()
    omain = g(a, "rev-parse", "origin/main").stdout.strip()
    check("T4 HEAD == origin/main", bool(head) and head == omain)


def t5():
    shared_setup()
    a = SHARED["A"]
    try:
        r = ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-NoTask")
    except subprocess.TimeoutExpired:
        check("T5 update finished in time", False)
        return
    check("T5 exit 0", r.returncode == 0)
    check("T5 output has 'Already up to date'", "Already up to date" in combined(r))


def t6():
    shared_setup()
    a = SHARED["A"]
    b = SHARED["B"]
    with open(os.path.join(a, "deadleaguebot.py"), "w") as f:
        f.write("X = 2\n")
    with open(os.path.join(b, "bump.txt"), "w") as f:
        f.write("v3\n")
    g(b, "add", "bump.txt")
    g(b, "commit", "-q", "-m", "bump v3")
    g(b, "push", "-q", "origin", "main")
    old = g(a, "rev-parse", "HEAD").stdout.strip()
    try:
        r = ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-NoTask")
    except subprocess.TimeoutExpired:
        check("T6 update finished in time", False)
        return
    check("T6 exit 1", r.returncode == 1)
    check("T6 output has 'Local code changes found'", "Local code changes found" in combined(r))
    check("T6 HEAD unchanged", bool(old) and g(a, "rev-parse", "HEAD").stdout.strip() == old)
    check("T6 deadleaguebot.py still modified",
          read_text(os.path.join(a, "deadleaguebot.py")) == "X = 2\n")


def t7():
    shared_setup()
    a = SHARED["A"]
    b = SHARED["B"]
    g(a, "checkout", "--", ".")
    check("T7 A clean before run", g(a, "status", "--porcelain").stdout.strip() == "")
    try:
        ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-NoTask")
    except subprocess.TimeoutExpired:
        pass
    with open(os.path.join(b, "deadleaguebot.py"), "w") as f:
        f.write("raise RuntimeError('bad')\n")
    g(b, "add", "deadleaguebot.py")
    g(b, "commit", "-q", "-m", "bad")
    g(b, "push", "-q", "origin", "main")
    bad_parent = g(b, "rev-parse", "HEAD~1").stdout.strip()
    old = g(a, "rev-parse", "HEAD").stdout.strip()
    try:
        r = ps_run(os.path.join(a, "deploy", "update.ps1"), a, "-NoTask")
    except subprocess.TimeoutExpired:
        check("T7 update finished in time", False)
        return
    check("T7 exit 1", r.returncode == 1)
    check("T7 output has 'going back to'", "going back to" in combined(r))
    head = g(a, "rev-parse", "HEAD").stdout.strip()
    check("T7 HEAD == commit before the bad one", bool(bad_parent) and head == bad_parent)
    check("T7 HEAD unchanged from before run", bool(old) and head == old)


def t8():
    p = os.path.join(DEPLOY, "install-task.ps1")
    try:
        text = read_text(p)
    except OSError:
        check("T8 install-task.ps1 readable", False)
        return
    check("T8 has 'S4U'", "S4U" in text)
    check("T8 has 'AtStartup'", "AtStartup" in text)
    check("T8 has 'MultipleInstances'", "MultipleInstances" in text)
    check("T8 has 'IgnoreNew'", "IgnoreNew" in text)
    check("T8 has '-Remove'", "-Remove" in text)
    check("T8 has no '-Password'", "-Password" not in text)


def t9():
    p = os.path.join(DEPLOY, "update.ps1")
    try:
        text = read_text(p)
    except OSError:
        check("T9 update.ps1 readable", False)
        return
    check("T9 has 'StopOnly'", "StopOnly" in text)
    check("T9 has 'StartOnly'", "StartOnly" in text)


def t10():
    r_root = tempfile.mkdtemp(prefix="td10_")
    d = os.path.join(r_root, "deploy")
    os.makedirs(d)
    copy_deploy_script("run-bot.cmd", d)
    copy_deploy_script("update.ps1", d)
    with open(os.path.join(r_root, "deadleaguebot.py"), "w") as f:
        f.write("import time\ntime.sleep(120)\n")
    env = dict(os.environ, RESTART_DELAY="60", BOT_PYTHON=sys.executable)
    w = subprocess.Popen(["cmd", "/c", os.path.join(d, "run-bot.cmd")], cwd=r_root, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        def bot_procs():
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*deadleaguebot.py*' } | ForEach-Object { $_.CommandLine }"],
                capture_output=True, text=True, timeout=30)
            root = r_root.lower()
            return [line for line in r.stdout.splitlines() if root in line.lower()]

        found = []
        for _ in range(15):
            found = bot_procs()
            if found:
                break
            time.sleep(1)
        check("T10 bot started with full path", len(found) > 0)
        open(os.path.join(d, "STOP"), "w").close()
        r = ps_run(os.path.join(d, "update.ps1"), r_root, "-StopOnly", "-NoTask")
        check("T10 StopOnly exit 0", r.returncode == 0)
        check("T10 StopOnly printed", "Bot stopped" in combined(r))
        left = bot_procs()
        for _ in range(10):
            if not left:
                break
            time.sleep(1)
            left = bot_procs()
        check("T10 bot process gone", left == [])
        try:
            w.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        check("T10 wrapper exited", w.poll() is not None)
    finally:
        if w.poll() is None:
            w.kill()


def t11():
    p = os.path.join(DEPLOY, "install-task.ps1")
    try:
        text = read_text(p)
    except OSError:
        check("T11 install-task.ps1 readable", False)
        return
    check("T11 has '-Update'", "-Update" in text)
    check("T11 has 'RepetitionInterval'", "RepetitionInterval" in text)
    check("T11 has 'update.ps1'", "update.ps1" in text)
    check("T11 has 'Highest'", "Highest" in text)
    check("T11 still no '-Password'", "-Password" not in text)


PARTS = [("T1", t1), ("T2", t2), ("T3", t3), ("T4", t4), ("T5", t5), ("T6", t6), ("T7", t7), ("T8", t8), ("T9", t9), ("T10", t10), ("T11", t11)]


def main():
    if sys.platform != "win32":
        print("SKIP: Windows only")
        sys.exit(0)
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: " + str(len(fails)))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
