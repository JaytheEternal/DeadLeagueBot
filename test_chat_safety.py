#!/usr/bin/env python3
"""Standalone test suite for deadleaguebot chat safety."""

import queue
import sys

# Import the module under test
import deadleaguebot
import personality


def get_queue_messages(bot):
    """Helper to read all messages from bot.out_queue."""
    messages = []
    while True:
        try:
            messages.append(bot.out_queue.get_nowait())
        except queue.Empty:
            break
    return messages


def test_a():
    """bot.say with mixed whitespace -> normalized single spaces."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("hello\r\nPRIVMSG #other :spam")
    messages = get_queue_messages(bot)
    assert messages == [("hello PRIVMSG #other :spam", None)], f"Expected [('hello PRIVMSG #other :spam', None)], got {messages}"
    assert "\r" not in messages[0] and "\n" not in messages[0], "Newlines should be removed"


def test_b():
    """bot.say with long text -> truncated to 450 chars."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("x" * 600)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert len(messages[0][0]) == 450, f"Expected length 450, got {len(messages[0][0])}"


def test_c():
    """bot.say with only whitespace -> empty queue."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("  \r\n\t ")
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue, got {messages}"


def test_d():
    """Failed !rank with RiotError -> error message queued."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    deadleaguebot.riot.get_puuid = lambda: "PUUID"
    deadleaguebot.riot.get_ranked_solo = lambda puuid: (_ for _ in ()).throw(
        deadleaguebot.riot.RiotError("HTTP 403 from Riot: forbidden (https://na1.api.riotgames.com/lol/x?api_key=FAKE-KEY-12345)")
    )
    bot._command_worker("rank")
    messages = get_queue_messages(bot)
    assert messages == [("Couldn't fetch that right now.", None)], f"Expected [('Couldn\\'t fetch that right now.', None)], got {messages}"


def test_e():
    """Failed stat command with RiotError -> error message queued."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    deadleaguebot.riot.get_puuid = lambda: (_ for _ in ()).throw(
        deadleaguebot.riot.RiotError("Could not reach Riot: https://americas.api.riotgames.com FAKE-KEY-12345")
    )
    bot._command_worker("kda")
    messages = get_queue_messages(bot)
    assert messages == [("Couldn't fetch that right now.", None)], f"Expected [('Couldn\\'t fetch that right now.', None)], got {messages}"


def test_f():
    """Non-Riot error -> error message queued."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    deadleaguebot.riot.get_puuid = lambda: "PUUID"
    deadleaguebot.riot.get_ranked_solo = lambda puuid: (_ for _ in ()).throw(KeyError("http://example.invalid/secret"))
    bot._command_worker("rank")
    messages = get_queue_messages(bot)
    assert messages == [("Couldn't fetch that right now.", None)], f"Expected [('Couldn\\'t fetch that right now.', None)], got {messages}"


def test_g():
    """Cooldown for !hello: per viewer (Owner 12/8, Batch K2)."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")

    # First call at t=100.0
    bot.handle_chat("viewer1", "!hello", now=100.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1 and messages[0][0] in personality.HELLO, f"Expected one HELLO line at t=100.0, got {messages}"

    # Another viewer at t=105.0
    bot.handle_chat("viewer2", "!hello", now=105.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1 and messages[0][0] in personality.HELLO, f"Expected one HELLO line at t=105.0, got {messages}"

    # Same viewer at t=109.9 (within 10 s)
    bot.handle_chat("viewer2", "!hello", now=109.9)
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue at t=109.9, got {messages}"

    # Same viewer at t=115.0 (10 s after 105)
    bot.handle_chat("viewer2", "!hello", now=115.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1 and messages[0][0] in personality.HELLO, f"Expected one HELLO line at t=115.0, got {messages}"


def test_h():
    """Ignored messages do not start cooldown."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    
    # Bot's own message
    bot.handle_chat("deadleaguebot", "!hello", now=100.0)
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue for bot's own message, got {messages}"
    
    # Message without command prefix
    bot.handle_chat("viewer1", "hello", now=101.0)
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue for non-command message, got {messages}"
    
    # Unknown command
    bot.handle_chat("viewer1", "!unknown", now=102.0)
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue for unknown command, got {messages}"
    
    # Valid command should work (cooldown not started)
    bot.handle_chat("viewer1", "!hello", now=103.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1 and messages[0][0] in personality.HELLO, f"Expected one HELLO line at t=103.0, got {messages}"


def test_i():
    """Command arguments are ignored and not echoed."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.handle_chat("viewer1", "!HELLO http://evil.example/x", now=100.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1 and messages[0][0] in personality.HELLO, f"Expected one HELLO line, got {messages}"


def test_j():
    """Worker path through handle_chat with RiotError."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    deadleaguebot.riot.get_puuid = lambda: "PUUID"
    deadleaguebot.riot.get_ranked_solo = lambda puuid: (_ for _ in ()).throw(
        deadleaguebot.riot.RiotError("secret FAKE-KEY-12345")
    )
    
    t = bot.handle_chat("viewer1", "!rank", now=100.0)
    assert t is not None, "Expected a worker thread, got None"
    t.join(5)
    messages = get_queue_messages(bot)
    assert messages == [("Couldn't fetch that right now.", None)], f"Expected [('Couldn\\'t fetch that right now.', None)], got {messages}"


def test_k():
    """parse_privmsg tests."""
    # Test 1
    result = deadleaguebot.parse_privmsg(":viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :!rank please")
    assert result == ("viewer1", "!rank please", None), f"Test 1 failed: expected ('viewer1', '!rank please', None), got {result}"
    
    # Test 2
    result = deadleaguebot.parse_privmsg(":Viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :hi :) and : colons")
    assert result == ("viewer1", "hi :) and : colons", None), f"Test 2 failed: expected ('viewer1', 'hi :) and : colons', None), got {result}"
    
    # Test 3
    result = deadleaguebot.parse_privmsg(":viewer2!v@v PRIVMSG #testchannel :say PRIVMSG #other :x")
    assert result == ("viewer2", "say PRIVMSG #other :x", None), f"Test 3 failed: expected ('viewer2', 'say PRIVMSG #other :x', None), got {result}"
    
    # Test 4
    result = deadleaguebot.parse_privmsg(":tmi.twitch.tv 001 deadleaguebot :Welcome")
    assert result is None, f"Test 4 failed: expected None, got {result}"
    
    # Test 5
    result = deadleaguebot.parse_privmsg("PING :tmi.twitch.tv")
    assert result is None, f"Test 5 failed: expected None, got {result}"


if __name__ == "__main__":
    tests = [
        ("a", test_a),
        ("b", test_b),
        ("c", test_c),
        ("d", test_d),
        ("e", test_e),
        ("f", test_f),
        ("g", test_g),
        ("h", test_h),
        ("i", test_i),
        ("j", test_j),
        ("k", test_k),
    ]
    
    failed = []
    for letter, test_func in tests:
        try:
            test_func()
            print(f"PASS: {letter}")
        except AssertionError as e:
            print(f"FAIL: {letter}: {e}")
            failed.append(letter)
    
    if not failed:
        print("ALL TESTS PASSED")
    else:
        print(f"FAILED: {len(failed)}")
        sys.exit(1)