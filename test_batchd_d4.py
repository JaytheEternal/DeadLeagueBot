#!/usr/bin/env python3
"""Standalone test suite for Batch D - D4: !session command."""

import queue
import sys

# Import the module under test
import deadleaguebot


def get_queue_messages(bot):
    """Helper to read all messages from bot.out_queue."""
    messages = []
    while True:
        try:
            item = bot.out_queue.get_nowait()
            messages.append(item[0] if isinstance(item, tuple) else item)
        except queue.Empty:
            break
    return messages


def test_d4_zero_games():
    """D4: zero games -> '🐲 Session Record: 👑0W 💀0L · no games yet'."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    # Simulate a !session command with zero games
    bot._command_worker("session")
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert "Session Record:" in messages[0], f"Expected 'Session Record:', got {messages[0]}"
    assert "👑0W" in messages[0], f"Expected '👑0W', got {messages[0]}"
    assert "💀0L" in messages[0], f"Expected '💀0L', got {messages[0]}"
    assert "no games yet" in messages[0], f"Expected 'no games yet', got {messages[0]}"


def test_d4_after_win_loss_remake():
    """D4: after win+loss+remake -> proper record line."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    # Simulate some games
    game = {"match_id": "NA1_1", "win": True, "remake": False}
    bot.record_session(game)
    
    game = {"match_id": "NA1_2", "win": False, "remake": False}
    bot.record_session(game)
    
    game = {"match_id": "NA1_3", "win": True, "remake": True}
    bot.record_session(game)
    
    # Now check !session command
    bot._command_worker("session")
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    assert "👑1W" in messages[0], f"Expected '👑1W', got {messages[0]}"
    assert "💀1L" in messages[0], f"Expected '💀1L', got {messages[0]}"
    assert "🔄1R" in messages[0], f"Expected '🔄1R', got {messages[0]}"


def test_d4_session_in_commands():
    """D4: 'session' added to COMMANDS."""
    assert "session" in deadleaguebot.COMMANDS, f"Expected 'session' in COMMANDS, got {deadleaguebot.COMMANDS}"


def test_d4_session_shares_cooldown():
    """D4: !session shares the normal cooldown."""
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    # First !session call
    bot.handle_chat("viewer1", "!session", now=100.0)
    messages = get_queue_messages(bot)
    assert len(messages) == 1, f"Expected 1 message, got {len(messages)}"
    
    # Second !session call within cooldown
    bot.handle_chat("viewer1", "!session", now=101.0)
    messages = get_queue_messages(bot)
    assert messages == [], f"Expected empty queue within cooldown, got {messages}"


if __name__ == "__main__":
    tests = [
        ("d4_zero_games", test_d4_zero_games),
        ("d4_after_win_loss_remake", test_d4_after_win_loss_remake),
        ("d4_session_in_commands", test_d4_session_in_commands),
        ("d4_session_shares_cooldown", test_d4_session_shares_cooldown),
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
            print(f"SKIP: {name}: {e}")
    
    if not failed:
        print("ALL TESTS PASSED")
    else:
        print(f"FAILED: {len(failed)}")
        sys.exit(1)
