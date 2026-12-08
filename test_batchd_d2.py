#!/usr/bin/env python3
"""Standalone test suite for Batch D - D2: @streamer witty line."""

import os
import queue
import sys
import unittest

# Import the modules under test
import deadleaguebot
import personality
import riot
import simulate_games


def get_queue_messages(bot):
    """Helper to read all messages from bot.out_queue."""
    messages = []
    while True:
        try:
            messages.append(bot.out_queue.get_nowait())
        except queue.Empty:
            break
    return messages


def test_d2_win_pool():
    """D2: win/loss pick the right pool."""
    picker = personality.LinePicker(choose=lambda xs: xs[0])
    lines = [picker.pick("STREAMER_WIN", personality.STREAMER_WIN) for _ in range(3)]
    assert all(line in personality.STREAMER_WIN for line in lines), f"Expected STREAMER_WIN lines, got {lines}"


def test_d2_loss_pool():
    """D2: win/loss pick the right pool."""
    picker = personality.LinePicker(choose=lambda xs: xs[0])
    lines = [picker.pick("STREAMER_LOSS", personality.STREAMER_LOSS) for _ in range(3)]
    assert all(line in personality.STREAMER_LOSS for line in lines), f"Expected STREAMER_LOSS lines, got {lines}"


def test_d2_streamer_default():
    """D2: STREAMER default = CHANNEL."""
    bot = deadleaguebot.Bot("deadleaguebot", "somechannel", dry_run=True, rank_wait=0)
    assert bot.streamer == "somechannel", f"Expected somechannel, got {bot.streamer}"
    bot = deadleaguebot.Bot("deadleaguebot", "somechannel", dry_run=True, rank_wait=0, streamer="@Ninja")
    assert bot.streamer == "ninja", f"Expected ninja, got {bot.streamer}"


def test_d2_bad_value_fallback():
    """D2: bad value fallback to CHANNEL."""
    # Test with invalid streamer name (too long)
    streamer = "@invalid_streamer_name_that_is_way_too_long"
    result = riot.validate_streamer(streamer, "somechannel")
    assert result == "somechannel", f"Expected fallback to somechannel, got {result}"
    
    # Test with uppercase streamer name (lowercased before validation)
    streamer = "@InvalidName123"
    result = riot.validate_streamer(streamer, "somechannel")
    assert result == "invalidname123", f"Expected lowercased valid streamer, got {result}"
    
    # Test with invalid streamer name (special chars)
    streamer = "@invalid!name"
    result = riot.validate_streamer(streamer, "somechannel")
    assert result == "somechannel", f"Expected fallback to somechannel, got {result}"
    assert riot.validate_streamer("", "somechannel") == "somechannel"
    assert riot.validate_streamer(None, "somechannel") == "somechannel"
    assert riot.validate_streamer("@NinjaTTV_1", "somechannel") == "ninjattv_1"


def test_d2_length_rule():
    """D2: length rule - if full message would pass MAX_CHAT_LENGTH, use just @streamer."""
    MAX_CHAT_LENGTH = 450
    # Create a long post-game text
    long_text = "x" * 420
    streamer_line = "@ninja clip it before the ego fades"
    full_message = streamer_line + " · " + long_text
    assert len(full_message) > MAX_CHAT_LENGTH, f"Expected long message, got {len(full_message)}"
    
    # When message is too long, should use just streamer
    result = riot.format_post_game_with_length_rule(streamer_line, long_text, MAX_CHAT_LENGTH, "ninja")
    assert result == "@ninja", f"Expected just @ninja, got {result}"
    result = riot.format_post_game_with_length_rule(streamer_line, "short stats", MAX_CHAT_LENGTH, "ninja")
    assert result == streamer_line, f"Expected the line unchanged, got {result}"


def test_d2_announce_has_streamer_line():
    """D2: announce queues a streamer line plus stats for non-remake games."""
    bot = deadleaguebot.Bot('deadleaguebot', 'somechannel', rank_wait=0, streamer='ninja')
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    bot.announce(simulate_games.make_summary(), wait_for_rank=False)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected exactly 1 message, got {len(messages)}"
    text, reply_to = messages[0]
    assert reply_to is None, f"Expected reply_to to be None, got {reply_to}"
    assert text.startswith("@ninja "), f"Expected text to start with '@ninja ', got {text!r}"
    assert "@@" not in text, f"Expected no '@@' in text, got {text!r}"
    bot.announce(simulate_games.make_summary(win=False), wait_for_rank=False)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected exactly 1 message, got {len(messages)}"
    text, reply_to = messages[0]
    assert reply_to is None, f"Expected reply_to to be None, got {reply_to}"
    assert text.startswith("@ninja "), f"Expected text to start with '@ninja ', got {text!r}"
    assert "@@" not in text, f"Expected no '@@' in text, got {text!r}"


def test_d2_remake_no_streamer_line():
    """D2: remake has no streamer line."""
    bot = deadleaguebot.Bot('deadleaguebot', 'somechannel', rank_wait=0, streamer='ninja')
    bot.picker = personality.LinePicker(choose=lambda xs: xs[0])
    bot.announce(simulate_games.make_summary(remake=True, duration=185), wait_for_rank=False)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected exactly 1 message, got {len(messages)}"
    text, reply_to = messages[0]
    assert '@ninja' not in text, f"Expected no @ninja in remake text, got {text!r}"


def test_d2_draft_lines_count():
    """D2: Draft lines aim 8+ each at build time."""
    # Check that we have enough draft lines for each pool
    assert len(personality.STREAMER_WIN) >= 8, f"Expected at least 8 STREAMER_WIN lines, got {len(personality.STREAMER_WIN)}"
    assert len(personality.STREAMER_LOSS) >= 8, f"Expected at least 8 STREAMER_LOSS lines, got {len(personality.STREAMER_LOSS)}"


def test_d2_streamer_strip_at():
    """D2: Strip a leading '@' from streamer name."""
    streamer = "@CHANNEL"
    result = riot.strip_at(streamer)
    assert result == "channel", f"Expected 'channel', got {result}"


def test_d2_streamer_lowercase():
    """D2: lowercase streamer name."""
    streamer = "@CHANNEL"
    result = riot.lowercase(streamer)
    assert result == "channel", f"Expected 'channel', got {result}"


if __name__ == "__main__":
    tests = [
        ("d2_win_pool", test_d2_win_pool),
        ("d2_loss_pool", test_d2_loss_pool),
        ("d2_streamer_default", test_d2_streamer_default),
        ("d2_bad_value_fallback", test_d2_bad_value_fallback),
        ("d2_length_rule", test_d2_length_rule),
        ("d2_announce_has_streamer_line", test_d2_announce_has_streamer_line),
        ("d2_remake_no_streamer_line", test_d2_remake_no_streamer_line),
        ("d2_draft_lines_count", test_d2_draft_lines_count),
        ("d2_streamer_strip_at", test_d2_streamer_strip_at),
        ("d2_streamer_lowercase", test_d2_streamer_lowercase),
    ]
    
    failed = []
    for name, test_func in tests:
        try:
            test_func()
            print(f"PASS: {name}")
        except AssertionError as e:
            print(f"FAIL: {name}: {e}")
            failed.append(name)
        except Exception as e:
            print(f"FAIL: {name}: {e}")
            failed.append(name)
    
    if not failed:
        print("ALL TESTS PASSED")
    else:
        print(f"FAILED: {len(failed)}")
        sys.exit(1)
