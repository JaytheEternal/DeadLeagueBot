"""Tests for twitch_auth.py (spec-BF.txt PART A). No network ever."""
import contextlib
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

fails = []
passes = []

try:
    import twitch_auth
    from twitch_auth import (VALIDATE_URL, TOKEN_URL, NEEDED_SCOPES, TwitchAuthError,
                             TwitchAuthInvalid, strip_prefix, validate, refresh,
                             load_token_file, save_token_file, TokenManager)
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


# ---------------- fake network ----------------
CALLS = []
QUEUE = []
ALL_OUT = []


class FakeResp:
    def __init__(self, body):
        self.body = body
        self.status = 200

    def read(self):
        return self.body

    def getcode(self):
        return 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_urlopen(req, timeout=None):
    CALLS.append({"url": req.full_url, "method": req.get_method(),
                  "auth": req.get_header("Authorization"),
                  "ctype": req.get_header("Content-type"),
                  "data": req.data, "timeout": timeout})
    if not QUEUE:
        raise urllib.error.URLError("no fake response queued")
    item = QUEUE.pop(0)
    kind = item[0]
    if kind == "ok":
        return FakeResp(item[1])
    if kind == "http":
        raise urllib.error.HTTPError(req.full_url, item[1], "fake", {}, io.BytesIO(b"{}"))
    if kind == "raise":
        raise item[1]
    raise urllib.error.URLError("fake network down")


def setup(*items):
    CALLS.clear()
    QUEUE.clear()
    QUEUE.extend(items)
    urllib.request.urlopen = fake_urlopen


def j(d):
    return json.dumps(d).encode()


def quiet(fn):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            result = fn()
    except Exception as e:
        return e, buf.getvalue()
    return result, buf.getvalue()


def run_timed(fn, label, limit=5):
    box = [None, ""]

    def go():
        box[0], box[1] = quiet(fn)

    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(limit)
    if th.is_alive():
        check(label + " finished (no deadlock)", False)
        return (None, "")
    ALL_OUT.append(box[1])
    if isinstance(box[0], Exception):
        ALL_OUT.append(str(box[0]))
    return box[0], box[1]


def catch(fn, ALL_OUT=ALL_OUT):
    """Run fn; on exception record str(e) in ALL_OUT and return (exc, None)."""
    try:
        return fn()
    except Exception as e:
        ALL_OUT.append(str(e))
        return None, e


D = tempfile.mkdtemp()

OK_VALIDATE = {"client_id": "CID", "login": "deadleaguebot", "scopes": ["chat:read", "chat:edit"],
               "user_id": "1", "expires_in": 7200}
OK_REFRESH = {"access_token": "SECRETNEWACCESS1", "refresh_token": "SECRETNEWREFRESH2",
              "expires_in": 14000, "scope": ["chat:read", "chat:edit"], "token_type": "bearer"}


# ---------------- parts ----------------

def part1_constants():
    check("1 VALIDATE_URL", VALIDATE_URL == "https://id.twitch.tv/oauth2/validate")
    check("1 TOKEN_URL", TOKEN_URL == "https://id.twitch.tv/oauth2/token")
    check("1 NEEDED_SCOPES", tuple(NEEDED_SCOPES) == ("chat:read", "chat:edit"))
    check("1 TwitchAuthInvalid subclass", issubclass(TwitchAuthInvalid, TwitchAuthError))
    check("1 TwitchAuthError subclass", issubclass(TwitchAuthError, Exception))


def part2_strip_prefix():
    check("2 oauth prefix", strip_prefix("oauth:abc") == "abc")
    check("2 OAuth prefix", strip_prefix("OAuth:abc") == "abc")
    check("2 OAUTH prefix", strip_prefix("OAUTH:abc") == "abc")
    check("2 spaces", strip_prefix(" abc ") == "abc")
    check("2 spaces and prefix", strip_prefix("  oauth:abc  ") == "abc")
    check("2 plain", strip_prefix("abc") == "abc")


def part3_validate_ok():
    setup(("ok", j(OK_VALIDATE)))
    try:
        r = validate("oauth:SECRETTOKEN123")
    except Exception as e:
        ALL_OUT.append(str(e))
        r = None
    check("3 result", r == OK_VALIDATE)
    check("3 one call", len(CALLS) == 1)
    if CALLS:
        c = CALLS[0]
        check("3 url", c["url"] == VALIDATE_URL)
        check("3 method", c["method"] == "GET")
        check("3 auth", c["auth"] == "OAuth SECRETTOKEN123")
        check("3 timeout", c["timeout"] == 10)
    else:
        check("3 url", False)
        check("3 method", False)
        check("3 auth", False)
        check("3 timeout", False)


def part4_validate_errors():
    setup(("http", 401))
    r, e = catch(lambda: validate("oauth:SECRETTOKEN123"))
    check("4 401 raises TwitchAuthInvalid", isinstance(e, TwitchAuthInvalid))
    check("4 401 no token in msg", "SECRETTOKEN123" not in str(e))

    setup(("http", 500))
    r, e = catch(lambda: validate("oauth:SECRETTOKEN123"))
    check("4 500 raises TwitchAuthError", isinstance(e, TwitchAuthError))
    check("4 500 not invalid", not isinstance(e, TwitchAuthInvalid))
    check("4 500 no token in msg", "SECRETTOKEN123" not in str(e))

    setup(("down",))
    r, e = catch(lambda: validate("oauth:SECRETTOKEN123"))
    check("4 down raises TwitchAuthError", isinstance(e, TwitchAuthError))
    check("4 down not invalid", not isinstance(e, TwitchAuthInvalid))
    check("4 down no token in msg", "SECRETTOKEN123" not in str(e))

    setup(("ok", b"not json"))
    r, e = catch(lambda: validate("oauth:SECRETTOKEN123"))
    check("4 bad json raises TwitchAuthError", isinstance(e, TwitchAuthError))
    check("4 bad json not invalid", not isinstance(e, TwitchAuthInvalid))
    check("4 bad json no token in msg", "SECRETTOKEN123" not in str(e))


def part5_refresh_ok():
    setup(("ok", j(OK_REFRESH)))
    try:
        r = refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")
    except Exception as e:
        ALL_OUT.append(str(e))
        r = None
    check("5 result", r == ("SECRETNEWACCESS1", "SECRETNEWREFRESH2"))
    check("5 one call", len(CALLS) == 1)
    if CALLS:
        c = CALLS[0]
        check("5 url", c["url"] == TOKEN_URL)
        check("5 method", c["method"] == "POST")
        check("5 ctype", c["ctype"] == "application/x-www-form-urlencoded")
        check("5 timeout", c["timeout"] == 10)
        check("5 body", urllib.parse.parse_qs(c["data"].decode()) ==
              {"client_id": ["CID"], "client_secret": ["SECRETCLIENT789"],
               "grant_type": ["refresh_token"], "refresh_token": ["SECRETREFRESH456"]})
    else:
        check("5 url", False)
        check("5 method", False)
        check("5 ctype", False)
        check("5 timeout", False)
        check("5 body", False)
    setup(("ok", j(OK_REFRESH)))
    try:
        refresh("CID", "SECRETCLIENT789", "a+b/c=d&e")
    except Exception as e:
        ALL_OUT.append(str(e))
        r = None
    check("5 url-encoding", urllib.parse.parse_qs(CALLS[0]["data"].decode())["refresh_token"] == ["a+b/c=d&e"])


def part6_refresh_keeps_old():
    setup(("ok", j({"access_token": "SECRETNEWACCESS1"})))
    try:
        r = refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")
    except Exception as e:
        ALL_OUT.append(str(e))
        r = None
    check("6 no refresh token in reply", r == ("SECRETNEWACCESS1", "SECRETREFRESH456"))
    setup(("ok", j({"access_token": "SECRETNEWACCESS1", "refresh_token": ""})))
    try:
        r = refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")
    except Exception as e:
        ALL_OUT.append(str(e))
        r = None
    check("6 empty refresh token in reply", r == ("SECRETNEWACCESS1", "SECRETREFRESH456"))


def part7_refresh_errors():
    setup(("http", 400))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 400 invalid", isinstance(e, TwitchAuthInvalid))
    check("7 400 hint", "get_twitch_token.py" in str(e))
    check("7 400 no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))

    setup(("http", 401))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 401 invalid", isinstance(e, TwitchAuthInvalid))
    check("7 401 no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))

    setup(("http", 503))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 503 error", isinstance(e, TwitchAuthError))
    check("7 503 not invalid", not isinstance(e, TwitchAuthInvalid))
    check("7 503 no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))

    setup(("down",))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 down error", isinstance(e, TwitchAuthError))
    check("7 down not invalid", not isinstance(e, TwitchAuthInvalid))
    check("7 down no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))

    setup(("ok", j({"token_type": "bearer"})))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 missing access error", isinstance(e, TwitchAuthError))
    check("7 missing access not invalid", not isinstance(e, TwitchAuthInvalid))
    check("7 missing access no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))

    setup(("ok", b"not json"))
    r, e = catch(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456"))
    check("7 bad json error", isinstance(e, TwitchAuthError))
    check("7 bad json not invalid", not isinstance(e, TwitchAuthInvalid))
    check("7 bad json no secrets", "SECRETCLIENT789" not in str(e) and "SECRETREFRESH456" not in str(e))


def part8_load_token_file():
    def p(name):
        return os.path.join(D, name)

    check("8 missing file -> None", load_token_file(p("8_missing.json")) is None)

    f = p("8_two.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "A1", "refresh_token": "R1"}).decode())
    check("8 two values", load_token_file(f) == {"access_token": "A1", "refresh_token": "R1"})

    f = p("8_extra.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "A1", "refresh_token": "R1", "extra": 5}).decode())
    check("8 extra key ignored", load_token_file(f) == {"access_token": "A1", "refresh_token": "R1"})

    f = p("8_bad.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write("not json")
    check("8 not json -> None", load_token_file(f) is None)

    f = p("8_empty.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "", "refresh_token": "R1"}).decode())
    check("8 empty access -> None", load_token_file(f) is None)

    f = p("8_int.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "A1", "refresh_token": 123}).decode())
    check("8 int refresh -> None", load_token_file(f) is None)

    f = p("8_one.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "A1"}).decode())
    check("8 missing refresh -> None", load_token_file(f) is None)

    f = p("8_list.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j(["A1", "R1"]).decode())
    check("8 list -> None", load_token_file(f) is None)

    check("8 folder path -> None", load_token_file(D) is None)

    # none of the above may raise; run_part catches unexpected raises


def part9_save_token_file():
    pth = os.path.join(D, "tok.json")
    try:
        save_token_file(pth, "A2", "R2")
    except OSError:
        check("9 save ok", False)
        return
    with open(pth, encoding="utf-8") as fh:
        data = json.load(fh)
    check("9 json content", data == {"access_token": "A2", "refresh_token": "R2"})
    check("9 no leftover tmp", not os.path.exists(pth + ".tmp"))
    save_token_file(pth, "A3", "R3")
    check("9 overwrite", load_token_file(pth) == {"access_token": "A3", "refresh_token": "R3"})
    try:
        save_token_file(os.path.join(D, "nofolder", "tok.json"), "A4", "R4")
        check("9 missing folder raises OSError", False)
    except OSError:
        check("9 missing folder raises OSError", True)


def part10_token_manager():
    tm = TokenManager("oauth:SECRETTOKEN123")
    check("10 access stripped", tm.access_token == "SECRETTOKEN123")
    check("10 login None", tm.login is None)
    check("10 irc_password", tm.irc_password() == "oauth:SECRETTOKEN123")
    check("10 can_refresh False", tm.can_refresh() is False)
    check("10 lock", hasattr(tm.lock, "acquire"))

    tm2 = TokenManager("x", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    check("10 full creds can refresh", tm2.can_refresh() is True)

    tm3 = TokenManager("x", "SECRETREFRESH456", "CID", "")
    check("10 empty secret can refresh False", tm3.can_refresh() is False)

    tm4 = TokenManager("x", None, "CID", "SECRETCLIENT789")
    check("10 no refresh token can refresh False", tm4.can_refresh() is False)

    tm5 = TokenManager("x", "R", "C", "S", None)
    check("10 refresh_token kept", tm5.refresh_token == "R")
    check("10 client_id kept", tm5.client_id == "C")
    check("10 client_secret kept", tm5.client_secret == "S")
    check("10 token_file None", tm5.token_file is None)


def part11_token_file():
    f = os.path.join(D, "11_tok.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "SECRETFILEACCESS", "refresh_token": "SECRETFILEREFRESH"}).decode())
    tm = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789", f)
    check("11 file access wins", tm.access_token == "SECRETFILEACCESS")
    check("11 file refresh wins", tm.refresh_token == "SECRETFILEREFRESH")
    check("11 file irc_password", tm.irc_password() == "oauth:SECRETFILEACCESS")

    tm2 = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789",
                       os.path.join(D, "11_missing.json"))
    check("11 missing file access", tm2.access_token == "SECRETTOKEN123")
    check("11 missing file refresh", tm2.refresh_token == "SECRETREFRESH456")


def part12_check_ok():
    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("ok", j(OK_VALIDATE)))
    r, out = run_timed(tm.check, "12 check")
    check("12 result ok", r == "ok")
    check("12 login stored", tm.login == "deadleaguebot")
    check("12 ok message", "Twitch token OK for deadleaguebot (expires in 120 min)" in out)
    check("12 no scope warning", "missing scope" not in out)
    check("12 one call", len(CALLS) == 1)


def part13_check_missing_scope():
    reply = dict(OK_VALIDATE)
    reply["scopes"] = ["chat:read"]
    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("ok", j(reply)))
    r, out = run_timed(tm.check, "13 check")
    check("13 result ok", r == "ok")
    check("13 scope warning", out.count("Twitch token is missing scope(s): chat:edit") == 1)


def part14_check_network():
    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("down",))
    r, out = run_timed(tm.check, "14 check")
    check("14 result error", r == "error")
    check("14 network message", "Twitch token check failed (network?): " in out)
    check("14 token kept", tm.access_token == "SECRETTOKEN123")


def part15_check_invalid_refresh():
    p = os.path.join(D, "tm15.json")
    tm = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789", p)
    setup(("http", 401), ("ok", j(OK_REFRESH)))
    r, out = run_timed(tm.check, "15 check")
    check("15 result refreshed", r == "refreshed")
    check("15 two calls", len(CALLS) == 2)
    check("15 new access", tm.access_token == "SECRETNEWACCESS1")
    check("15 new refresh", tm.refresh_token == "SECRETNEWREFRESH2")
    check("15 new irc_password", tm.irc_password() == "oauth:SECRETNEWACCESS1")
    check("15 file saved", load_token_file(p) == {"access_token": "SECRETNEWACCESS1",
                                                  "refresh_token": "SECRETNEWREFRESH2"})
    check("15 refreshed message", "Twitch token refreshed" in out)


def part16_check_invalid_no_refresh():
    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("http", 401))
    r, out = run_timed(tm.check, "16 check")
    check("16 result invalid", r == "invalid")
    check("16 one call", len(CALLS) == 1)
    check("16 cannot refresh message", "Twitch token invalid and cannot refresh" in out)


def part17_refresh_now_rejected():
    tm = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    setup(("http", 400))
    r, out = run_timed(tm.refresh_now, "17 refresh_now")
    check("17 result invalid", r == "invalid")
    check("17 rejected message", "Twitch refresh token rejected; run get_twitch_token.py" in out)
    check("17 access unchanged", tm.access_token == "SECRETTOKEN123")
    check("17 refresh unchanged", tm.refresh_token == "SECRETREFRESH456")


def part18_refresh_now_network():
    tm = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    setup(("down",))
    r, out = run_timed(tm.refresh_now, "18 refresh_now")
    check("18 result error", r == "error")
    check("18 network message", "Twitch token refresh failed (network?): " in out)
    check("18 access unchanged", tm.access_token == "SECRETTOKEN123")
    check("18 refresh unchanged", tm.refresh_token == "SECRETREFRESH456")


def part19_refresh_now_save_fails():
    tm = TokenManager("x", "SECRETREFRESH456", "CID", "SECRETCLIENT789",
                      os.path.join(D, "nofolder", "t.json"))
    setup(("ok", j(OK_REFRESH)))
    r, out = run_timed(tm.refresh_now, "19 refresh_now")
    check("19 result refreshed", r == "refreshed")
    check("19 save failure message", "Could not save Twitch token file: " in out)
    check("19 refreshed message", "Twitch token refreshed" in out)
    check("19 new access kept", tm.access_token == "SECRETNEWACCESS1")


def part20_refresh_now_no_file():
    tm = TokenManager("x", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    setup(("ok", j(OK_REFRESH)))
    r, out = run_timed(tm.refresh_now, "20 refresh_now")
    check("20 result refreshed", r == "refreshed")
    check("20 no save complaint", "Could not save" not in out)


def part21_refresh_now_lock():
    tm = TokenManager("x", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    setup(("ok", j(OK_REFRESH)))
    box = []
    buf = io.StringIO()

    def worker():
        with contextlib.redirect_stdout(buf):
            box.append(tm.refresh_now())

    got = False
    try:
        tm.lock.acquire()
        th = threading.Thread(target=worker, daemon=True)
        th.start()
        th.join(0.5)
        check("21 worker waits for lock", th.is_alive())
        tm.lock.release()
        got = True
        th.join(5)
        check("21 worker finished after release", not th.is_alive())
        check("21 worker refreshed", box and box[0] == "refreshed")
    finally:
        if not got and tm.lock.locked():
            tm.lock.release()
    ALL_OUT.append(buf.getvalue())


def part22_loop_survives_error():
    tm = TokenManager("x")
    count = [0]

    def fake_check():
        count[0] += 1
        if count[0] == 1:
            raise RuntimeError("boom")
        return "ok"

    tm.check = fake_check
    ev = threading.Event()
    buf = io.StringIO()
    th = threading.Thread(target=tm.validate_loop, args=(ev, 0.05), daemon=True)
    with contextlib.redirect_stdout(buf):
        th.start()
        time.sleep(0.4)
        ev.set()
        th.join(2)
    text = buf.getvalue()
    ALL_OUT.append(text)
    check("22 loop stopped", not th.is_alive())
    check("22 loop kept going", count[0] >= 2)
    check("22 error logged", "Twitch token check error: boom" in text)


def part23_loop_wait_first():
    tm = TokenManager("x")
    count = [0]
    tm.check = lambda: count.__setitem__(0, count[0] + 1)

    ev = threading.Event()
    buf1 = io.StringIO()
    th = threading.Thread(target=tm.validate_loop, args=(ev, 5), daemon=True)
    with contextlib.redirect_stdout(buf1):
        th.start()
        time.sleep(0.2)
        ev.set()
        th.join(2)
    ALL_OUT.append(buf1.getvalue())
    check("23 first loop stopped", not th.is_alive())
    check("23 first loop no checks", count[0] == 0)

    count = [0]
    tm.check = lambda: count.__setitem__(0, count[0] + 1)
    ev2 = threading.Event()
    ev2.set()
    buf2 = io.StringIO()
    th2 = threading.Thread(target=tm.validate_loop, args=(ev2, 0.05), daemon=True)
    with contextlib.redirect_stdout(buf2):
        th2.start()
        th2.join(2)
    ALL_OUT.append(buf2.getvalue())
    check("23 second loop stopped", not th2.is_alive())
    check("23 second loop no checks", count[0] == 0)


def part25_non_dict_json():
    def strict(fn):
        def go():
            fn()
            raise RuntimeError("expected an exception, got a value")
        return go

    setup(("ok", b"[]"))
    r, e = catch(strict(lambda: validate("oauth:SECRETTOKEN123")))
    check("25 validate list error", isinstance(e, TwitchAuthError))
    check("25 validate list not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("ok", b"null"))
    r, e = catch(strict(lambda: validate("oauth:SECRETTOKEN123")))
    check("25 validate null error", isinstance(e, TwitchAuthError))
    check("25 validate null not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("ok", b"[]"))
    r, e = catch(strict(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")))
    check("25 refresh list error", isinstance(e, TwitchAuthError))
    check("25 refresh list not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("ok", b'"text"'))
    r, e = catch(strict(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")))
    check("25 refresh string error", isinstance(e, TwitchAuthError))
    check("25 refresh string not invalid", not isinstance(e, TwitchAuthInvalid))

    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("ok", b"[]"))
    r, out = run_timed(tm.check, "25 check")
    check("25 check result error", r == "error")


def part26_http_client_errors():
    def strict(fn):
        def go():
            fn()
            raise RuntimeError("expected an exception, got a value")
        return go

    setup(("raise", http.client.IncompleteRead(b"")))
    r, e = catch(strict(lambda: validate("oauth:SECRETTOKEN123")))
    check("26 validate IncompleteRead error", isinstance(e, TwitchAuthError))
    check("26 validate IncompleteRead not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("raise", http.client.BadStatusLine("x")))
    r, e = catch(strict(lambda: validate("oauth:SECRETTOKEN123")))
    check("26 validate BadStatusLine error", isinstance(e, TwitchAuthError))
    check("26 validate BadStatusLine not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("raise", http.client.IncompleteRead(b"")))
    r, e = catch(strict(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")))
    check("26 refresh IncompleteRead error", isinstance(e, TwitchAuthError))
    check("26 refresh IncompleteRead not invalid", not isinstance(e, TwitchAuthInvalid))

    setup(("raise", http.client.BadStatusLine("x")))
    r, e = catch(strict(lambda: refresh("CID", "SECRETCLIENT789", "SECRETREFRESH456")))
    check("26 refresh BadStatusLine error", isinstance(e, TwitchAuthError))
    check("26 refresh BadStatusLine not invalid", not isinstance(e, TwitchAuthInvalid))

    tm = TokenManager("oauth:SECRETTOKEN123")
    setup(("raise", http.client.IncompleteRead(b"")))
    r, out = run_timed(tm.check, "26 check")
    check("26 check result error", r == "error")

    tm2 = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789")
    setup(("raise", http.client.BadStatusLine("x")))
    r, out = run_timed(tm2.refresh_now, "26 refresh_now")
    check("26 refresh_now result error", r == "error")
    check("26 refresh_now access unchanged", tm2.access_token == "SECRETTOKEN123")


def part27_token_file_prefix():
    f = os.path.join(D, "27_tok.json")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(j({"access_token": "oauth:SECRETFILEACCESS",
                    "refresh_token": "SECRETFILEREFRESH"}).decode())
    tm = TokenManager("oauth:SECRETTOKEN123", "SECRETREFRESH456", "CID", "SECRETCLIENT789", f)
    check("27 file access kept", tm.access_token == "SECRETFILEACCESS")
    check("27 file irc_password", tm.irc_password() == "oauth:SECRETFILEACCESS")


def part24_no_secrets():
    text = "\n".join(ALL_OUT)
    for name in ["SECRETTOKEN123", "SECRETREFRESH456", "SECRETCLIENT789",
                 "SECRETNEWACCESS1", "SECRETNEWREFRESH2", "SECRETFILEACCESS",
                 "SECRETFILEREFRESH"]:
        check("24 no " + name + " in output", name not in text)
    check("24 enough captured output", len(ALL_OUT) >= 10)


PARTS = [
    (part1_constants, "part1"),
    (part2_strip_prefix, "part2"),
    (part3_validate_ok, "part3"),
    (part4_validate_errors, "part4"),
    (part5_refresh_ok, "part5"),
    (part6_refresh_keeps_old, "part6"),
    (part7_refresh_errors, "part7"),
    (part8_load_token_file, "part8"),
    (part9_save_token_file, "part9"),
    (part10_token_manager, "part10"),
    (part11_token_file, "part11"),
    (part12_check_ok, "part12"),
    (part13_check_missing_scope, "part13"),
    (part14_check_network, "part14"),
    (part15_check_invalid_refresh, "part15"),
    (part16_check_invalid_no_refresh, "part16"),
    (part17_refresh_now_rejected, "part17"),
    (part18_refresh_now_network, "part18"),
    (part19_refresh_now_save_fails, "part19"),
    (part20_refresh_now_no_file, "part20"),
    (part21_refresh_now_lock, "part21"),
    (part22_loop_survives_error, "part22"),
    (part23_loop_wait_first, "part23"),
    (part25_non_dict_json, "part25"),
    (part26_http_client_errors, "part26"),
    (part27_token_file_prefix, "part27"),
    (part24_no_secrets, "part24"),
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
