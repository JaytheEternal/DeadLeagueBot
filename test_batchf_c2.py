import contextlib
import inspect
import io
import json
import os
import sys
import tempfile
import threading
import time
import types

fails = []
passes = []


def check(name, ok):
    if ok:
        passes.append(name)
    else:
        fails.append(name)
        print("FAIL " + name)


def run_part(fn, label):
    try:
        fn()
    except BaseException as e:
        check(label + " crashed: " + repr(e), False)


def env_set(values):
    """values: dict name -> str or None. Saves old values, sets them
    (None = delete), returns the saved dict."""
    saved = {}
    for name, val in values.items():
        saved[name] = os.environ.get(name)
        if val is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = val
    return saved


def env_restore(saved):
    for name, val in saved.items():
        if val is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = val


try:
    import deadleaguebot
    import riot
    import twitch_auth
except Exception:
    print("FAIL import")
    sys.exit(1)


def part_c1_load_auth_settings():
    check("C1 TOKEN_FILE basename",
          os.path.basename(str(deadleaguebot.TOKEN_FILE)) == "twitch_token.json")
    names = ["TWITCH_CLIENT_ID", "TWITCH_CLIENT_SECRET",
             "TWITCH_REFRESH_TOKEN", "TWITCH_TOKEN_FILE"]
    saved = env_set(dict.fromkeys(names, None))
    try:
        a = deadleaguebot.load_auth_settings({})
        check("C1 a client_id None", a["client_id"] is None)
        check("C1 a client_secret None", a["client_secret"] is None)
        check("C1 a refresh_token None", a["refresh_token"] is None)
        check("C1 a token_file default",
              str(a["token_file"]) == str(deadleaguebot.TOKEN_FILE))
    finally:
        env_restore(saved)
    b = deadleaguebot.load_auth_settings({
        "TWITCH_CLIENT_ID": "cid",
        "TWITCH_CLIENT_SECRET": "csec",
        "TWITCH_REFRESH_TOKEN": "rtok",
        "TWITCH_TOKEN_FILE": "X:/data/tok.json",
    })
    check("C1 b client_id", b["client_id"] == "cid")
    check("C1 b client_secret", b["client_secret"] == "csec")
    check("C1 b refresh_token", b["refresh_token"] == "rtok")
    check("C1 b token_file", str(b["token_file"]) == "X:/data/tok.json")
    saved2 = env_set({"TWITCH_CLIENT_ID": "envcid"})
    try:
        check("C1 env-only client_id",
              deadleaguebot.load_auth_settings({})["client_id"] == "envcid")
        check("C1 env dict wins",
              deadleaguebot.load_auth_settings({"TWITCH_CLIENT_ID": "filecid"})["client_id"] == "filecid")
        saved3 = env_set({"TWITCH_REFRESH_TOKEN": None})
        try:
            check("C1 empty counts unset",
                  deadleaguebot.load_auth_settings({"TWITCH_REFRESH_TOKEN": ""})["refresh_token"] is None)
        finally:
            env_restore(saved3)
    finally:
        env_restore(saved2)


def part_c1_load_settings():
    saved_load_env = deadleaguebot.load_env
    saved_env = env_set({"BOT_TOKEN": None, "BOT_NAME": "TestBot",
                         "CHANNEL": "SomeChan"})
    d = tempfile.mkdtemp()
    good = os.path.join(d, "tok.json")
    with open(good, "w", encoding="utf-8") as fh:
        json.dump({"access_token": "abc", "refresh_token": "def"}, fh)
    try:
        deadleaguebot.load_env = lambda path: {}
        saved_env["TWITCH_TOKEN_FILE"] = os.environ.get("TWITCH_TOKEN_FILE")
        os.environ["TWITCH_TOKEN_FILE"] = good
        r = deadleaguebot.load_settings()
        check("C1 load_settings a no token", r == ("", "testbot", "somechan"))
        saved_env["BOT_TOKEN"] = os.environ.get("BOT_TOKEN")
        os.environ["BOT_TOKEN"] = "xyz"
        r = deadleaguebot.load_settings()
        check("C1 load_settings b plain token", r == ("oauth:xyz", "testbot", "somechan"))
        os.environ["BOT_TOKEN"] = "oauth:xyz"
        r = deadleaguebot.load_settings()
        check("C1 load_settings c oauth token", r[0] == "oauth:xyz")
        os.environ.pop("BOT_TOKEN", None)
        os.environ["TWITCH_TOKEN_FILE"] = os.path.join(d, "missing.json")
        out = io.StringIO()
        raised = False
        try:
            with contextlib.redirect_stdout(out):
                deadleaguebot.load_settings()
        except SystemExit as e:
            raised = True
            check("C1 load_settings d exit 1", e.code == 1)
        check("C1 load_settings d raised SystemExit", raised)
        check("C1 load_settings d message",
              "Error: BOT_TOKEN is not set" in out.getvalue())
    finally:
        deadleaguebot.load_env = saved_load_env
        env_restore(saved_env)


class FakeSock:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.closed = False

    def recv(self, n):
        if self.chunks:
            return self.chunks.pop(0)
        return b""

    def sendall(self, data):
        pass

    def settimeout(self, x):
        pass

    def close(self):
        self.closed = True


def make_ctx(chunks, made):
    def wrap_socket(raw, server_hostname=None):
        s = FakeSock(chunks)
        made.append(s)
        return s
    return types.SimpleNamespace(wrap_socket=wrap_socket)


def part_c3_auth_failed():
    check("C3 AUTH_FAILED constant", deadleaguebot.AUTH_FAILED == "auth_failed")
    saved_socket = deadleaguebot.socket
    saved_ssl = deadleaguebot.ssl
    try:
        def run_case(chunks):
            made = []
            deadleaguebot.socket = types.SimpleNamespace(
                create_connection=lambda addr, timeout=None: object())
            deadleaguebot.ssl = types.SimpleNamespace(
                create_default_context=lambda: make_ctx(chunks, made))
            return deadleaguebot.connect_and_authenticate("oauth:fake", "bot")

        r = run_case([b":tmi.twitch.tv NOTICE * :Login authentication failed\r\n"])
        check("C3 auth failed notice", r == deadleaguebot.AUTH_FAILED)
        r = run_case([b":tmi.twitch.tv NOTICE * :Improperly formatted auth\r\n"])
        check("C3 improper auth notice", r == deadleaguebot.AUTH_FAILED)
        r = run_case([b":tmi.twitch.tv NOTICE * :Something else broke\r\n"])
        check("C3 other notice -> None", r is None)
        r = run_case([])
        check("C3 immediate close -> None", r is None)
        r = run_case([b":tmi.twitch.tv 001 bot :Welcome, GLHF!\r\n"])
        check("C3 welcome -> socket", r is not None and r is not deadleaguebot.AUTH_FAILED)
        # success returns the socket object itself; rebuild to compare identity
        made = []
        deadleaguebot.socket = types.SimpleNamespace(
            create_connection=lambda addr, timeout=None: object())
        deadleaguebot.ssl = types.SimpleNamespace(
            create_default_context=lambda: make_ctx([b":tmi.twitch.tv 001 bot :Welcome, GLHF!\r\n"], made))
        r = deadleaguebot.connect_and_authenticate("oauth:fake", "bot")
        check("C3 success is socket (is)", r is made[0])

        def bad_connect(addr, timeout=None):
            raise OSError("down")
        deadleaguebot.socket = types.SimpleNamespace(create_connection=bad_connect)
        deadleaguebot.ssl = types.SimpleNamespace(
            create_default_context=lambda: make_ctx([], []))
        r = deadleaguebot.connect_and_authenticate("oauth:fake", "bot")
        check("C3 connect OSError -> None", r is None)
    finally:
        deadleaguebot.socket = saved_socket
        deadleaguebot.ssl = saved_ssl


class FakeTM:
    def __init__(self, status):
        self.password = "oauth:old"
        self.status = status
        self.refresh_calls = 0

    def irc_password(self):
        return self.password

    def refresh_now(self):
        self.refresh_calls += 1
        if self.status == "refreshed":
            self.password = "oauth:new"
        return self.status


def part_c4_connect_with_auth():
    saved_fn = deadleaguebot.connect_and_authenticate
    SOCK = object()
    try:
        def make_fake(answers):
            seen = []
            answers = list(answers)

            def fake(token, bot_name):
                seen.append((token, bot_name))
                return answers.pop(0) if answers else None
            return fake, seen

        deadleaguebot.connect_and_authenticate = make_fake([SOCK])[0]
        fake, seen = make_fake([SOCK])
        deadleaguebot.connect_and_authenticate = fake
        tm = FakeTM("refreshed")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = deadleaguebot.connect_with_auth(tm, "bot")
        check("C4 success -> (SOCK, 0)", r == (SOCK, 0))
        check("C4 success no refresh", tm.refresh_calls == 0)
        check("C4 success seen old token", seen[0] == ("oauth:old", "bot"))

        fake, seen = make_fake([None])
        deadleaguebot.connect_and_authenticate = fake
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = deadleaguebot.connect_with_auth(FakeTM("refreshed"), "bot")
        check("C4 None -> (None, 5)", r == (None, 5))
        check("C4 None message", "Retrying in 5 seconds..." in out.getvalue())

        fake, seen = make_fake([deadleaguebot.AUTH_FAILED])
        deadleaguebot.connect_and_authenticate = fake
        tm = FakeTM("refreshed")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = deadleaguebot.connect_with_auth(tm, "bot")
        check("C4 refreshed -> (None, 5)", r == (None, 5))
        check("C4 refreshed message",
              "Twitch token refreshed; logging in again in 5 seconds..." in out.getvalue())
        check("C4 refreshed one refresh call", tm.refresh_calls == 1)

        fake, seen = make_fake([deadleaguebot.AUTH_FAILED])
        deadleaguebot.connect_and_authenticate = fake
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = deadleaguebot.connect_with_auth(FakeTM("error"), "bot")
        check("C4 error -> (None, 60)", r == (None, 60))
        check("C4 error message",
              "Twitch token refresh failed; retrying in 60 seconds..." in out.getvalue())

        fake, seen = make_fake([deadleaguebot.AUTH_FAILED])
        deadleaguebot.connect_and_authenticate = fake
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = deadleaguebot.connect_with_auth(FakeTM("invalid"), "bot")
        check("C4 invalid -> (None, None)", r == (None, None))
        check("C4 invalid message",
              "Twitch login failed and the token cannot be refreshed. Stopping." in out.getvalue())

        # RECOVERY: first attempt fails, token refreshed, second attempt succeeds
        fake, seen = make_fake([deadleaguebot.AUTH_FAILED, SOCK])
        deadleaguebot.connect_and_authenticate = fake
        tm = FakeTM("refreshed")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r1 = deadleaguebot.connect_with_auth(tm, "bot")
            r2 = deadleaguebot.connect_with_auth(tm, "bot")
        check("C4 recovery first -> (None, 5)", r1 == (None, 5))
        check("C4 recovery second -> (SOCK, 0)", r2 == (SOCK, 0))
        check("C4 recovery new token used", seen[1][0] == "oauth:new")
    finally:
        deadleaguebot.connect_and_authenticate = saved_fn


def part_c7_watcher_retries():
    saved_retry = deadleaguebot.WATCHER_PUUID_RETRY_SECONDS
    saved_watcher = deadleaguebot.game_watcher.GameWatcher
    try:
        deadleaguebot.WATCHER_PUUID_RETRY_SECONDS = 0.05

        def make_bot():
            return deadleaguebot.Bot("deadleaguebot", "examplestreamer",
                                     dry_run=False, streamer="examplestreamer",
                                     riot_api_key="x")

        # a) RECOVERY: two failures then success
        bot = make_bot()
        made = []

        class FakeWatcher:
            def __init__(self, puuid, region, key):
                made.append(puuid)
                bot.stop_event.set()

            def is_in_game(self):
                return False

        deadleaguebot.game_watcher.GameWatcher = FakeWatcher
        calls = {"n": 0}

        def fake_get_puuid(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise RuntimeError("riot down")
            return "me"

        saved_get = riot.get_puuid
        riot.get_puuid = fake_get_puuid
        try:
            out = io.StringIO()
            t = threading.Thread(target=bot.watch_live_game, daemon=True)
            with contextlib.redirect_stdout(out):
                t.start()
                t.join(5)
            check("C7a thread finished", not t.is_alive())
            check("C7a get_puuid called 3 times", calls["n"] == 3)
            check("C7a watcher made with puuid", made == ["me"])
            check("C7a retry message x2",
                  out.getvalue().count("Spectator watcher could not get puuid: riot down; retrying in 60 s") == 2)

            # b) STOP while failing
            bot2 = make_bot()
            made2 = []

            class FakeWatcher2:
                def __init__(self, puuid, region, key):
                    made2.append(puuid)
                    bot2.stop_event.set()

                def is_in_game(self):
                    return False

            deadleaguebot.game_watcher.GameWatcher = FakeWatcher2
            calls2 = {"n": 0}

            def always_fail(*args, **kwargs):
                calls2["n"] += 1
                raise RuntimeError("riot down")

            riot.get_puuid = always_fail
            t2 = threading.Thread(target=bot2.watch_live_game, daemon=True)
            out2 = io.StringIO()
            with contextlib.redirect_stdout(out2):
                t2.start()
                time.sleep(0.3)
                bot2.stop_event.set()
                t2.join(5)
            check("C7b thread finished", not t2.is_alive())
            check("C7b no watcher created", made2 == [])
            check("C7b get_puuid at least 2 calls", calls2["n"] >= 2)
        finally:
            riot.get_puuid = saved_get
    finally:
        deadleaguebot.WATCHER_PUUID_RETRY_SECONDS = saved_retry
        deadleaguebot.game_watcher.GameWatcher = saved_watcher


def part_c8_gitignore():
    with open(".gitignore", encoding="utf-8") as fh:
        lines = [line.strip() for line in fh]
    check("C8 twitch_token.json in .gitignore", "twitch_token.json" in lines)
    check("C8 twitch_token.json.tmp in .gitignore", "twitch_token.json.tmp" in lines)
    check("C8 .env still in .gitignore", ".env" in lines)


def part_c2_wiring():
    src = inspect.getsource(deadleaguebot.main)
    check("C2 main uses load_auth_settings", "load_auth_settings(" in src)
    check("C2 main builds TokenManager", "twitch_auth.TokenManager(" in src)
    check("C2 main calls check()", ".check()" in src)
    check("C2 main invalid message", "Twitch token is not usable. Stopping." in src)
    check("C2 main starts validate_loop", "validate_loop" in src)
    check("C2 main uses connect_with_auth", "connect_with_auth(" in src)
    check("C2 main does not call connect_and_authenticate directly",
          "connect_and_authenticate(" not in src)
    check("C2 module has twitch_auth", hasattr(deadleaguebot, "twitch_auth"))
    check("C2 connect_with_auth calls connect_and_authenticate",
          "connect_and_authenticate(" in inspect.getsource(deadleaguebot.connect_with_auth))


PARTS = [
    ("C1 load_auth_settings", part_c1_load_auth_settings),
    ("C1 load_settings", part_c1_load_settings),
    ("C3 AUTH_FAILED", part_c3_auth_failed),
    ("C4 connect_with_auth", part_c4_connect_with_auth),
    ("C7 watcher retries", part_c7_watcher_retries),
    ("C8 gitignore", part_c8_gitignore),
    ("C2 wiring", part_c2_wiring),
]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: %d" % len(fails))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
