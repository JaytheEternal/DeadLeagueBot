# get_twitch_token.py - one-time helper to get the first access + refresh token
# (spec-BF.txt PART B). Never prints the code, tokens or secret.
import http.client
import http.server
import json
import os
import secrets
import sys
import time
import urllib.parse
import urllib.request
import webbrowser

import twitch_auth

REDIRECT = "http://localhost:3000"


def read_env(path):
    """KEY=VALUE lines -> dict. Skip blank / '#' / no '='. Missing file -> {}."""
    env = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, value = line.split("=", 1)
                env[name.strip()] = value.strip()
    except OSError:
        return {}
    return env


def get_setting(env, name):
    """env.get(name) or os.getenv(name) or None."""
    value = env.get(name) or os.getenv(name)
    return value if value else None


def token_file_path(env):
    """TWITCH_TOKEN_FILE setting, else twitch_token.json next to this script."""
    path = get_setting(env, "TWITCH_TOKEN_FILE")
    if path:
        return path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "twitch_token.json")


def build_authorize_url(client_id, state):
    params = [
        ("response_type", "code"),
        ("client_id", client_id),
        ("redirect_uri", REDIRECT),
        ("scope", "chat:read chat:edit"),
        ("state", state),
        ("force_verify", "true"),
    ]
    return "https://id.twitch.tv/oauth2/authorize?" + urllib.parse.urlencode(
        params, quote_via=urllib.parse.quote)


def parse_callback(path, expected_state):
    """(code, None) on success, else (None, error text). The code value never appears in text."""
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
    state = (query.get("state") or [None])[0]
    code = (query.get("code") or [None])[0]
    if state == expected_state and code:
        return code, None
    parts = ["state mismatch" if state != expected_state else "no code"]
    error = (query.get("error") or [None])[0]
    description = (query.get("error_description") or [None])[0]
    if error:
        parts.append("error=" + error)
    if description:
        parts.append("description=" + description)
    return None, "; ".join(parts)


def callback_reply(path, expected_state):
    """(status, body, result) for one GET to the local server."""
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
    if not any(name in query for name in ("code", "state", "error")):
        return 404, b"Not found", None
    result = parse_callback(path, expected_state)
    if result[0] is not None:
        body = b"Done. You can close this tab."
    else:
        body = b"Login failed, see the console"
    return 200, body, result


def exchange_code(client_id, client_secret, code):
    """POST TOKEN_URL, return (access_token, refresh_token)."""
    body = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT,
    })
    try:
        req = urllib.request.Request(
            twitch_auth.TOKEN_URL, data=body.encode("utf-8"), method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise twitch_auth.TwitchAuthError(
            "token exchange failed: " + twitch_auth._reason(e))
    if not isinstance(data, dict):
        raise twitch_auth.TwitchAuthError(
            "token exchange failed: no token in reply")
    access = data.get("access_token")
    refresh = data.get("refresh_token")
    if not (isinstance(access, str) and access and isinstance(refresh, str) and refresh):
        raise twitch_auth.TwitchAuthError(
            "token exchange failed: no token in reply")
    return access, refresh


def main():
    env = read_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    client_id = get_setting(env, "TWITCH_CLIENT_ID")
    client_secret = get_setting(env, "TWITCH_CLIENT_SECRET")
    for name, value in (("TWITCH_CLIENT_ID", client_id),
                        ("TWITCH_CLIENT_SECRET", client_secret)):
        if not value:
            print("Missing " + name + " in .env or the environment.")
            sys.exit(1)

    state = secrets.token_urlsafe(16)
    url = build_authorize_url(client_id, state)
    print("Open this URL and log in as the bot account:")
    print(url)
    webbrowser.open(url)

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 5

        def do_GET(self):
            status, body, result = callback_reply(self.path, state)
            if result is not None:
                self.server.result = result
            self.send_response(status)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 3000), Handler)
    server.result = None
    server.timeout = 5
    print("Waiting for the login at http://localhost:3000 ...")
    deadline = time.monotonic() + 300
    while server.result is None and time.monotonic() < deadline:
        server.handle_request()
    server.server_close()

    if server.result is None:
        print("Login failed: no reply from the browser within 5 minutes.")
        sys.exit(1)

    code, error_text = server.result
    if code is None:
        print("Login failed: " + error_text)
        sys.exit(1)

    try:
        access, refresh = exchange_code(client_id, client_secret, code)
    except twitch_auth.TwitchAuthError as e:
        print(str(e))
        sys.exit(1)

    path = token_file_path(env)
    twitch_auth.save_token_file(path, access, refresh)

    try:
        info = twitch_auth.validate(access)
        print("Saved token for %s, scopes: %s. Start the bot normally."
              % (info.get("login"), ", ".join(info.get("scopes") or [])))
    except twitch_auth.TwitchAuthError as e:
        print("Saved the token, but checking it failed: " + str(e))


if __name__ == "__main__":
    main()
