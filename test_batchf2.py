import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile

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


def save_path():
    d = tempfile.mkdtemp()
    p = pathlib.Path(d) / "tok.json"
    twitch_auth.save_token_file(p, "A1", "R1")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    check("path file written", data == {"access_token": "A1", "refresh_token": "R1"})
    check("path no tmp left", not os.path.exists(str(p) + ".tmp"))
    check("path load", twitch_auth.load_token_file(p) == {"access_token": "A1", "refresh_token": "R1"})


def save_str():
    d = tempfile.mkdtemp()
    s = os.path.join(d, "tok.json")
    twitch_auth.save_token_file(s, "A2", "R2")
    check("str load", twitch_auth.load_token_file(s) == {"access_token": "A2", "refresh_token": "R2"})
    check("str no tmp left", not os.path.exists(s + ".tmp"))


def check_refresh_path():
    old_validate = twitch_auth.validate
    old_refresh = twitch_auth.refresh
    try:
        def fake_validate(token):
            raise twitch_auth.TwitchAuthInvalid("expired")

        def fake_refresh(client_id, client_secret, refresh_token):
            return ("NEWA", "NEWR")

        twitch_auth.validate = fake_validate
        twitch_auth.refresh = fake_refresh
        d = tempfile.mkdtemp()
        p = pathlib.Path(d) / "tok.json"
        tm = twitch_auth.TokenManager("OLDA", "OLDR", "cid", "csecret", p)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = tm.check()
        printed = out.getvalue()
        check("refresh status", r == "refreshed")
        check("refresh file", twitch_auth.load_token_file(p) == {"access_token": "NEWA", "refresh_token": "NEWR"})
        check("refresh memory", tm.access_token == "NEWA" and tm.refresh_token == "NEWR")
        check("refresh printed", "Twitch token refreshed" in printed)
    finally:
        twitch_auth.validate = old_validate
        twitch_auth.refresh = old_refresh


def save_error_survives():
    old_refresh = twitch_auth.refresh
    old_save = twitch_auth.save_token_file
    try:
        def fake_refresh(client_id, client_secret, refresh_token):
            return ("NEWA", "NEWR")

        def fake_save(path, access_token, refresh_token):
            raise TypeError("boom")

        twitch_auth.refresh = fake_refresh
        twitch_auth.save_token_file = fake_save
        d = tempfile.mkdtemp()
        p = pathlib.Path(d) / "tok.json"
        tm = twitch_auth.TokenManager("OLDA", "OLDR", "cid", "csecret", p)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = tm.refresh_now()
        printed = out.getvalue()
        check("error status", r == "refreshed")
        check("error memory", tm.access_token == "NEWA" and tm.refresh_token == "NEWR")
        check("error printed", "Could not save Twitch token file: boom" in printed)
    finally:
        twitch_auth.refresh = old_refresh
        twitch_auth.save_token_file = old_save


PARTS = [
    ("save_path", save_path),
    ("save_str", save_str),
    ("check_refresh_path", check_refresh_path),
    ("save_error_survives", save_error_survives),
]


def main():
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: " + str(len(fails)))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


try:
    import twitch_auth
except Exception:
    print("FAIL import")
    sys.exit(1)

main()
