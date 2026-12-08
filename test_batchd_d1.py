#!/usr/bin/env python3
"""Standalone test suite for Batch D - D1: Reply to caller (Twitch threaded reply)."""

import contextlib
import io
import queue
import sys
import unittest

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


def test_d1_tag_parsing():
    """D1: parse_tags(line) -> dict of the IRC tag block (only when line starts with '@')."""
    # Test with real Twitch sample line
    line = "@id=abc123def456;msg-id=abc123def456 PRIVMSG #testchannel :Hello"
    result = deadleaguebot.parse_tags(line)
    assert result is not None, "Expected a dict for valid tag line"
    assert result.get("id") == "abc123def456", f"Expected id='abc123def456', got {result}"

    # Probe line 1
    line1 = "@id=111aaa;msg-id=222bbb :v!v@v.tmi.twitch.tv PRIVMSG #c :hi"
    result1 = deadleaguebot.parse_tags(line1)
    assert result1 == {"id":"111aaa","msg-id":"222bbb"}, f"Unexpected tags: {result1}"

    # Probe line 2
    line2 = "@badge-info=;id=abc-123 :v!v@v.tmi.twitch.tv PRIVMSG #c :hi"
    result2 = deadleaguebot.parse_tags(line2)
    assert result2 == {"badge-info":"","id":"abc-123"}, f"Unexpected tags: {result2}"


def test_d1_bad_id_rejected():
    """D1: Bad id rejected (spaces, CR/LF, ';', 65+ chars)."""
    # Test with spaces in id
    line = "@id=abc def;msg-id=abc def PRIVMSG #testchannel :Hello"
    result = deadleaguebot.parse_tags(line)
    assert result is None, f"Expected None for bad id, got {result}"
    
    # Test with CR/LF in id
    line = "@id=abc\r\n;msg-id=abc\r\n PRIVMSG #testchannel :Hello"
    result = deadleaguebot.parse_tags(line)
    assert result is None, f"Expected None for bad id, got {result}"
    
    # Test with semicolon in id
    line = "@id=abcx;msg-id=abc PRIVMSG #testchannel :Hello"
    result = deadleaguebot.parse_tags(line)
    assert result is None, f"Expected None for bad id, got {result}"
    
    # Test with 65+ chars in id
    line = "@id=" + "a" * 65 + ";msg-id=" + "a" * 65 + " PRIVMSG #testchannel :Hello"
    result = deadleaguebot.parse_tags(line)
    assert result is None, f"Expected None for long id, got {result}"


def test_d1_reply_wire_format():
    """D1: reply wire format with @reply-parent-msg-id."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("Hello!", reply_to="abc123def456")
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert messages[0] == ("Hello!", "abc123def456"), f"Expected reply pair, got {messages[0]}"


def test_d1_plain_wire_format():
    """D1: plain wire format unchanged when no reply."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("Hello!")
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert "@" not in messages[0], f"Expected plain format, got {messages[0]}"


def test_d1_parse_privmsg():
    """D1: parse_privmsg returns (user, text, msg_id)."""
    # Valid message with msg_id
    result = deadleaguebot.parse_privmsg(":viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :!rank please")
    assert result == ("viewer1", "!rank please", None), f"Expected ('viewer1', '!rank please', None), got {result}"
    
    # Message with tags and valid msg_id
    line = "@id=123456;msg-id=123456 :viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :!rank please"
    result = deadleaguebot.parse_privmsg(line)
    assert result[2] == "123456", f"Expected msg_id='123456', got {result[2]}"
    
    # Message with tags and invalid msg_id
    line = "@id=bad-id;msg-id=123456 PRIVMSG #testchannel :!rank please"
    result = deadleaguebot.parse_privmsg(line)
    assert result[2] is None, f"Expected msg_id=None, got {result[2]}"

    # id-only line (no msg-id tag)
    line = "@id=789abc :viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :!rank please"
    result = deadleaguebot.parse_privmsg(line)
    assert result[2] == "789abc", f"Expected msg_id='789abc', got {result[2]}"

    # id and msg-id differ: spec says msg_id = tags["id"]
    line = "@id=111aaa;msg-id=222bbb :viewer1!viewer1@viewer1.tmi.twitch.tv PRIVMSG #testchannel :!rank please"
    result = deadleaguebot.parse_privmsg(line)
    assert result[2] == "111aaa", f"Expected msg_id='111aaa', got {result[2]}"


def test_d1_handle_chat_reply():
    """D1: handle_chat sends reply to msg_id for every command answer."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.handle_chat("viewer1", "!rank", now=100.0, msg_id="abc123")
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert isinstance(messages[0], tuple) and messages[0][1] == "abc123", f"Expected reply pair, got {messages[0]}"


def test_d1_handle_chat_plain():
    """D1: handle_chat sends plain message when no msg_id."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.handle_chat("viewer1", "!hello", now=100.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert "@" not in messages[0], f"Expected plain format, got {messages[0]}"


def test_d1_dry_run():
    """D1: Dry-run print shows 'DRY-RUN (reply): ...' for replies."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel", dry_run=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bot.say("Hello!", reply_to="abc123")
    out = buf.getvalue()
    # In dry-run mode, nothing should be queued
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue in dry-run, got {messages}"
    assert "DRY-RUN (reply): " in out, f"Expected 'DRY-RUN (reply): ' in dry-run output, got: {out!r}"


def test_d1_retry_after_send_error():
    """D1: retry after send-error keeps the reply id."""
    class FakeSock:
        def __init__(self, fail_first):
            self.fail_first = fail_first
            self.sent = []
        
        def sendall(self, data):
            if self.fail_first:
                self.fail_first = False
                raise OSError("fake send failure")
            self.sent.append(data.decode("utf-8"))
        
        def settimeout(self, value):
            pass
        
        def recv(self, size):
            return b""
    
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("Hello!", reply_to="abc123")
    sock = FakeSock(True)
    result = deadleaguebot.run_session(sock, bot, "testchannel")
    assert result == "send-error", f"Expected send-error, got {result}"
    assert bot.pending_message == ("Hello!", "abc123"), f"Expected pending message, got {bot.pending_message}"
    
    # Retry after success
    sock = FakeSock(False)
    result = deadleaguebot.run_session(sock, bot, "testchannel")
    assert result == "closed", f"Expected closed, got {result}"
    assert bot.pending_message is None, f"Expected no pending message, got {bot.pending_message}"


def test_d1_old_chat_safety():
    """D1: old chat-safety tests still pass."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.say("hello\r\nPRIVMSG #other :spam")
    messages = get_queue_messages(bot)
    assert messages == [("hello PRIVMSG #other :spam", None)], f"Expected normalized message, got {messages}"
    assert "\r" not in messages[0][0] and "\n" not in messages[0][0], "Newlines should be removed"


def test_d1_use_parse_tags():
    """D1: parse_privmsg uses parse_tags for msg_id extraction."""
    original_parse_tags = deadleaguebot.parse_tags
    try:
        def stub_parse_tags(line):
            return {'id': 'beef'}
        deadleaguebot.parse_tags = stub_parse_tags
        parsed = deadleaguebot.parse_privmsg("@x=1 :v!v@v.tmi.twitch.tv PRIVMSG #c :hi")
        assert parsed[2] == 'beef', f"Expected 'beef', got {parsed[2]}"
    finally:
        deadleaguebot.parse_tags = original_parse_tags


if __name__ == "__main__":
    tests = [
        ("d1_tag_parsing", test_d1_tag_parsing),
        ("d1_bad_id_rejected", test_d1_bad_id_rejected),
        ("d1_reply_wire_format", test_d1_reply_wire_format),
        ("d1_plain_wire_format", test_d1_plain_wire_format),
        ("d1_parse_privmsg", test_d1_parse_privmsg),
        ("d1_handle_chat_reply", test_d1_handle_chat_reply),
        ("d1_handle_chat_plain", test_d1_handle_chat_plain),
        ("d1_dry_run", test_d1_dry_run),
        ("d1_retry_after_send_error", test_d1_retry_after_send_error),
        ("d1_old_chat_safety", test_d1_old_chat_safety),
        ("d1_use_parse_tags", test_d1_use_parse_tags),
    ]
    
    failed = []
    for name, test_func in tests:
        try:
            test_func()
            print(f"PASS: {name}")
        except AssertionError as e:
            print(f"FAIL: {name}: {e}")
            failed.append(name)
    
    if not failed:
        print("ALL TESTS PASSED")
    else:
        print(f"FAILED: {len(failed)}")
        sys.exit(1)
