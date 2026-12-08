#!/usr/bin/env python3
"""Standalone safety tests for riot.py. No internet contact; every test replaces urlopen."""

import os
import sys
import io
import urllib.error
import urllib.request

# Import the module under test
import riot


def make_fake_urlopen(record, response_bytes=None, exc=None):
    """Return a fake urlopen that records calls and returns a fake response or raises."""
    def fake_urlopen(request, timeout=15):
        record.append((request, timeout))
        if exc is not None:
            raise exc
        # Fake response object
        class FakeResponse:
            def __init__(self, data):
                self.data = data
            def read(self):
                return self.data
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
        return FakeResponse(response_bytes)
    return fake_urlopen


def test_a():
    """Key only in the header."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, b'{"ok": 1}')
    riot._puuid_cache.clear()
    result = riot._get_json("https://na1.api.riotgames.com/lol/test")
    assert result == {"ok": 1}, f"Expected {{'ok': 1}}, got {result}"
    assert len(record) == 1, f"Expected 1 call, got {len(record)}"
    request, timeout = record[0]
    assert timeout == 15, f"Expected timeout 15, got {timeout}"
    headers = dict(request.header_items())
    assert headers["X-riot-token"] == "FAKE-KEY-12345", f"Expected X-riot-token FAKE-KEY-12345, got {headers.get('X-riot-token')}"
    assert "FAKE-KEY-12345" not in request.full_url, f"Key leaked in URL: {request.full_url}"


def test_b():
    """HTTP error does not leak the key."""
    record = []
    body = b'{"status": {"message": "Forbidden"}}'
    urllib.request.urlopen = make_fake_urlopen(record, exc=urllib.error.HTTPError(
        "https://na1.api.riotgames.com/lol/test", 403, "Forbidden", {}, io.BytesIO(body)
    ))
    riot._puuid_cache.clear()
    try:
        riot._get_json("https://na1.api.riotgames.com/lol/test")
        assert False, "Expected riot.RiotError"
    except riot.RiotError as e:
        assert "403" in str(e), f"Expected '403' in error, got {e}"
        assert "FAKE-KEY-12345" not in str(e), f"Key leaked in error: {e}"


def test_c():
    """Network error does not leak the key."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, exc=urllib.error.URLError("timed out"))
    riot._puuid_cache.clear()
    try:
        riot._get_json("https://na1.api.riotgames.com/lol/test")
        assert False, "Expected riot.RiotError"
    except riot.RiotError as e:
        assert "Could not reach Riot" in str(e), f"Expected 'Could not reach Riot' in error, got {e}"
        assert "FAKE-KEY-12345" not in str(e), f"Key leaked in error: {e}"


def test_d():
    """Missing key."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, b'{"ok": 1}')
    riot._puuid_cache.clear()
    old_key = os.environ.pop("RIOT_API_KEY", None)
    try:
        try:
            riot._get_json("https://na1.api.riotgames.com/lol/test")
            assert False, "Expected riot.RiotError"
        except riot.RiotError:
            pass
        assert len(record) == 0, f"Expected 0 calls, got {len(record)}"
    finally:
        if old_key is not None:
            os.environ["RIOT_API_KEY"] = old_key


def test_e():
    """Riot ID with risky characters is encoded."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, b'{"puuid": "P1"}')
    riot._puuid_cache.clear()
    os.environ["RIOT_ID"] = "Big Fan?&x=1#T 1"
    result = riot.get_puuid()
    assert result == "P1", f"Expected 'P1', got {result}"
    request, _ = record[0]
    expected_url = "https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Big%20Fan%3F%26x%3D1/T%201"
    assert request.full_url == expected_url, f"Expected URL {expected_url}, got {request.full_url}"
    assert "FAKE-KEY-12345" not in request.full_url, f"Key leaked in URL: {request.full_url}"


def test_f():
    """Non-ASCII name."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, b'{"puuid": "P2"}')
    riot._puuid_cache.clear()
    os.environ["RIOT_ID"] = "Jos" + chr(0xE9) + "#EUW"
    result = riot.get_puuid()
    assert result == "P2", f"Expected 'P2', got {result}"
    request, _ = record[0]
    assert request.full_url.endswith("/by-riot-id/Jos%C3%A9/EUW"), f"Expected encoded name in URL, got {request.full_url}"


def test_g():
    """Bad Riot ID."""
    record = []
    urllib.request.urlopen = make_fake_urlopen(record, b'{"puuid": "P3"}')
    riot._puuid_cache.clear()
    os.environ["RIOT_ID"] = "NoTagHere"
    try:
        riot.get_puuid()
        assert False, "Expected riot.RiotError"
    except riot.RiotError:
        pass
    assert len(record) == 0, f"Expected 0 calls, got {len(record)}"


if __name__ == "__main__":
    # Setup environment
    riot._load_env = lambda: {}
    os.environ["RIOT_API_KEY"] = "FAKE-KEY-12345"
    os.environ["RIOT_REGION"] = "na1"

    tests = [test_a, test_b, test_c, test_d, test_e, test_f, test_g]
    passed = []
    failed = []

    for test in tests:
        letter = chr(ord('a') + tests.index(test))
        try:
            test()
            print(f"PASS: {letter}")
            passed.append(letter)
        except AssertionError as e:
            print(f"FAIL: {letter}: {e}")
            failed.append(letter)
        except Exception as e:
            print(f"FAIL: {letter}: {e}")
            failed.append(letter)

    if not failed:
        print("ALL TESTS PASSED")
    else:
        print(f"FAILED: {len(failed)}")
        sys.exit(1)
