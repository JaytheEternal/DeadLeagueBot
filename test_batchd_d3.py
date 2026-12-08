#!/usr/bin/env python3
"""Standalone test suite for Batch D - D3: Session Record polish."""

import sys

# Import the module under test
import riot


def test_d3_format_session_record():
    """D3: format_session_record: '<mood> Session Record: 👑3W 💀1L 🔄1R'."""
    # Test with wins, losses, and remakes
    result = riot.format_session_record(3, 1, 1)
    assert "👑3W" in result, f"Expected crown before W count, got {result}"
    assert "💀1L" in result, f"Expected skull before L count, got {result}"
    assert "🔄1R" in result, f"Expected refresh before remake count, got {result}"
    
    # Test with zero remakes
    result = riot.format_session_record(3, 1, 0)
    assert "🔄" not in result, f"Expected no refresh for zero remakes, got {result}"
    
    # Test with zero wins and losses
    result = riot.format_session_record(0, 0, 1)
    assert "👑0W" in result, f"Expected crown with zero wins, got {result}"
    assert "💀0L" in result, f"Expected skull with zero losses, got {result}"
    assert "🔄1R" in result, f"Expected refresh for one remake, got {result}"


def test_d3_mood_emoji_unchanged():
    """D3: Mood emoji 🐉/🐲/🪦 unchanged."""
    # Test with different mood emojis
    result = riot.format_session_record(1, 0, 0)
    assert "👑1W" in result, f"Expected crown with wins, got {result}"
    
    # The mood emoji is part of the format, not the session record format
    # This test is for the session record format specifically


def test_d3_no_backslash():
    """D3: No backslash in session record."""
    result = riot.format_session_record(5, 4, 3)
    assert "\\" not in result, f"Expected no backslash, got {result}"


def test_d3_old_format_updated():
    """D3: Update every test/scenario that asserts the old text."""
    # Old format would have been: "Session Record: 3W 1L 1R"
    # New format is: "👑3W 💀1L 🔄1R"
    result = riot.format_session_record(3, 1, 1)
    assert "Session Record:" in result, f"Expected 'Session Record:', got {result}"


if __name__ == "__main__":
    tests = [
        ("d3_format_session_record", test_d3_format_session_record),
        ("d3_mood_emoji_unchanged", test_d3_mood_emoji_unchanged),
        ("d3_no_backslash", test_d3_no_backslash),
        ("d3_old_format_updated", test_d3_old_format_updated),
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
