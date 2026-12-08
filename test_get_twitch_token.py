import contextlib
import http.client
import http.server
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

try:
    import get_twitch_token as g
    import twitch_auth
except Exception:
    print("FAIL import")
    sys.exit(1)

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


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def make_fake_urlopen(reply_bytes=None, exception=None):
    recorded = {"request": None, "timeout": None}

    def fake_urlopen(request, timeout=None):
        recorded["request"] = request
        recorded["timeout"] = timeout
        if exception is not None:
            raise exception
        return FakeResponse(reply_bytes)

    return fake_urlopen, recorded


def part1_constants(g):
    check("REDIRECT", g.REDIRECT == "http://localhost:3000")


def part2_build_authorize_url(g):
    url = g.build_authorize_url("cid", "st")
    check("url startswith", url.startswith("https://id.twitch.tv/oauth2/authorize?"))
    check("url raw scope", "scope=chat%3Aread%20chat%3Aedit" in url)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    check("response_type", q.get("response_type") == ["code"])
    check("client_id", q.get("client_id") == ["cid"])
    check("redirect_uri", q.get("redirect_uri") == ["http://localhost:3000"])
    check("scope", q.get("scope") == ["chat:read chat:edit"])
    check("state", q.get("state") == ["st"])
    check("force_verify", q.get("force_verify") == ["true"])


def part3_parse_callback(g):
    code, text = g.parse_callback("/?code=abc&state=st", "st")
    check("happy", code == "abc" and text is None)
    code, text = g.parse_callback("/?code=SECRETCODE&state=bad", "st")
    check("state mismatch code", code is None)
    check("state mismatch text", text is not None and "state" in text)
    check("state mismatch no secret", text is None or "SECRETCODE" not in text)
    code, text = g.parse_callback("/?state=st", "st")
    check("missing code", code is None)
    check("missing code text", text is not None and "code" in text)
    code, text = g.parse_callback(
        "/?error=access_denied&error_description=The+user+denied&state=st", "st")
    check("denied code", code is None)
    check("denied error", text is not None and "access_denied" in text)
    check("denied description", text is not None and "The user denied" in text)


def part4_read_env(g):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "sample.env")
    with open(p, "w", encoding="utf-8") as f:
        f.write("A=1\n# note\n\nB = 2\nnoequals\n")
    check("read_env", g.read_env(p) == {"A": "1", "B": "2"})
    check("read_env missing", g.read_env(os.path.join(d, "missing.env")) == {})


def part5_settings(g):
    old_id = os.environ.pop("TWITCH_CLIENT_ID", None)
    old_file = os.environ.pop("TWITCH_TOKEN_FILE", None)
    try:
        check("setting from dict", g.get_setting({"TWITCH_CLIENT_ID": "x"}, "TWITCH_CLIENT_ID") == "x")
        check("setting none", g.get_setting({}, "TWITCH_CLIENT_ID") is None)
        check("setting empty none", g.get_setting({"TWITCH_CLIENT_ID": ""}, "TWITCH_CLIENT_ID") is None)
        os.environ["TWITCH_CLIENT_ID"] = "envx"
        check("setting from env", g.get_setting({}, "TWITCH_CLIENT_ID") == "envx")
        os.environ.pop("TWITCH_CLIENT_ID", None)
        p = g.token_file_path({})
        check("token file basename", os.path.basename(p) == "twitch_token.json")
        check("token file dir", os.path.dirname(os.path.abspath(p)) ==
              os.path.dirname(os.path.abspath(g.__file__)))
        check("token file override", g.token_file_path({"TWITCH_TOKEN_FILE": "X:/data/t.json"}) == "X:/data/t.json")
    finally:
        for name, old in (("TWITCH_CLIENT_ID", old_id), ("TWITCH_TOKEN_FILE", old_file)):
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old


def part6_exchange_code(g):
    old_urlopen = urllib.request.urlopen
    old_token_url = twitch_auth.TOKEN_URL
    try:
        # a) success
        fake_urlopen, recorded = make_fake_urlopen(
            reply_bytes=b'{"access_token": "AT1", "refresh_token": "RT1"}')
        urllib.request.urlopen = fake_urlopen
        result = g.exchange_code("cid", "SECRETCLIENT", "CODE1")
        check("exchange returns", result == ("AT1", "RT1"))
        req = recorded["request"]
        check("url", req.full_url == twitch_auth.TOKEN_URL)
        check("method", req.get_method() == "POST")
        check("timeout", recorded["timeout"] == 10)
        body = urllib.parse.parse_qs(req.data.decode())
        check("body client_id", body.get("client_id") == ["cid"])
        check("body client_secret", body.get("client_secret") == ["SECRETCLIENT"])
        check("body code", body.get("code") == ["CODE1"])
        check("body grant_type", body.get("grant_type") == ["authorization_code"])
        check("body redirect_uri", body.get("redirect_uri") == ["http://localhost:3000"])

        def expect_auth_error(label):
            try:
                g.exchange_code("cid", "SECRETCLIENT", "CODE1")
                check(label + ": no exception", False)
                return
            except BaseException as e:
                check(label + ": is TwitchAuthError", isinstance(e, twitch_auth.TwitchAuthError))
                text = str(e)
                check(label + ": no secret", "SECRETCLIENT" not in text)
                check(label + ": no code", "CODE1" not in text)

        fake_urlopen, _ = make_fake_urlopen(
            exception=urllib.error.HTTPError(twitch_auth.TOKEN_URL, 400, "bad", None, None))
        urllib.request.urlopen = fake_urlopen
        expect_auth_error("http 400")

        fake_urlopen, _ = make_fake_urlopen(exception=urllib.error.URLError("down"))
        urllib.request.urlopen = fake_urlopen
        expect_auth_error("url error")

        fake_urlopen, _ = make_fake_urlopen(exception=http.client.IncompleteRead(b""))
        urllib.request.urlopen = fake_urlopen
        expect_auth_error("incomplete read")

        for label, reply in (("not json", b"not json"),
                             ("list json", b"[]"),
                             ("no refresh", b'{"access_token": "AT1"}'),
                             ("empty access", b'{"access_token": "", "refresh_token": "RT1"}')):
            fake_urlopen, _ = make_fake_urlopen(reply_bytes=reply)
            urllib.request.urlopen = fake_urlopen
            expect_auth_error(label)
    finally:
        urllib.request.urlopen = old_urlopen


def part7_main_missing(g):
    old_read_env = g.read_env
    old_server = http.server.HTTPServer
    old_open = g.webbrowser.open
    old_id = os.environ.pop("TWITCH_CLIENT_ID", None)
    old_secret = os.environ.pop("TWITCH_CLIENT_SECRET", None)
    try:
        g.read_env = lambda path: {}
        http.server.HTTPServer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("server started"))
        g.webbrowser.open = lambda url: None
        out = io.StringIO()
        exited = False
        exit_code = None
        try:
            with contextlib.redirect_stdout(out):
                g.main()
        except SystemExit as e:
            exited = True
            exit_code = e.code
        text = out.getvalue()
        check("main exit", exited)
        check("main code", exit_code == 1)
        check("main message", "Missing TWITCH_CLIENT_ID" in text)
    finally:
        g.read_env = old_read_env
        http.server.HTTPServer = old_server
        g.webbrowser.open = old_open
        for name, old in (("TWITCH_CLIENT_ID", old_id), ("TWITCH_CLIENT_SECRET", old_secret)):
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old


def part8_callback_reply(g):
    r = g.callback_reply("/favicon.ico", "st")
    check("favicon 404", r == (404, b"Not found", None))
    r = g.callback_reply("/", "st")
    check("bare path 404", r == (404, b"Not found", None))
    status, body, result = g.callback_reply("/?code=abc&state=st", "st")
    check("ok status", status == 200)
    check("ok body", body == b"Done. You can close this tab.")
    check("ok result", result == ("abc", None))
    status, body, result = g.callback_reply("/?code=SECRETCODE&state=bad", "st")
    check("mismatch status", status == 200)
    check("mismatch body", body == b"Login failed, see the console")
    check("mismatch code none", result[0] is None)
    check("mismatch no secret", b"SECRETCODE" not in body and "SECRETCODE" not in result[1])
    status, body, result = g.callback_reply("/?error=access_denied&state=st", "st")
    check("denied status", status == 200)
    check("denied body", body == b"Login failed, see the console")
    check("denied code none", result[0] is None)
    check("denied text", "access_denied" in result[1])


def main():
    PARTS = [
        ("constants", lambda: part1_constants(g)),
        ("build_authorize_url", lambda: part2_build_authorize_url(g)),
        ("parse_callback", lambda: part3_parse_callback(g)),
        ("read_env", lambda: part4_read_env(g)),
        ("settings", lambda: part5_settings(g)),
        ("exchange_code", lambda: part6_exchange_code(g)),
        ("main missing settings", lambda: part7_main_missing(g)),
        ("callback_reply", lambda: part8_callback_reply(g)),
    ]
    for label, fn in PARTS:
        run_part(fn, label)
    if fails:
        print("FAILS: " + str(len(fails)))
        sys.exit(1)
    print("ALL TESTS PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
