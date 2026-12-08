"""
Test suite for log_filter.py - plain assert statements.
"""
import tempfile
import os
import subprocess
import sys

# Import the functions to test
import log_filter

# Test data from LOG FORMAT examples
test_lines = [
    "19:02:10 Watcher: started",
    "19:02:10 Spectator check: HTTP 404",
    "19:03:12 Spectator check: HTTP 429",
    "Connected to Twitch chat for channel #examplestreamer as deadleaguebot",
    "Watcher: in game, waiting for it to end...",
    "19:04:01 Watcher: game detected",
    "19:31:44 Watcher: game end result: {'detected': 'not_in_game', 'attempts': 412}",
    "Watcher: game ended, polling Match-V5 for new match...",
    "19:31:58 Watcher: new match announced.",
    "19:31:58 Chat: sent message, 78",
    "19:40:00 Poller: new match announced.",
    "Poller: error: HTTP 403 from Riot: {\"status\":{\"message\":\"Forbidden\",\"status_code\":403}}",
    ""  # blank line
]

# Test a: summarize() on test data
result = log_filter.summarize(test_lines)
assert result["total_lines"] == 12, f"Expected 12 total lines, got {result['total_lines']}"
assert result["spectator_checks"] == 2, f"Expected 2 spectator checks, got {result['spectator_checks']}"
assert result["http_404"] == 1, f"Expected 1 HTTP 404, got {result['http_404']}"
assert result["http_429"] == 1, f"Expected 1 HTTP 429, got {result['http_429']}"
assert result["pct_429"] == 50.0, f"Expected 50.0% 429 rate, got {result['pct_429']}"
assert result["sessions"] == 1, f"Expected 1 session, got {result['sessions']}"
assert result["announced_watcher"] == 1, f"Expected 1 watcher announcement, got {result['announced_watcher']}"
assert result["announced_poller"] == 1, f"Expected 1 poller announcement, got {result['announced_poller']}"
assert result["chat_sent"] == 1, f"Expected 1 chat message, got {result['chat_sent']}"
assert result["errors"] == 1, f"Expected 1 error line, got {result['errors']}"

# Check non_routine lines
assert len(result["non_routine"]) == 10, f"Expected 10 non-routine lines, got {len(result['non_routine'])}"

# Verify routine lines are NOT in non_routine
for line_num, line in result["non_routine"]:
    assert not (line.strip() == "Spectator check: HTTP 404" or line.strip() == "Spectator check: HTTP 429"), f"Routine line found in non_routine: {line}"

# Verify Poller error line is in non_routine
found_poller_error = False
for line_num, line in result["non_routine"]:
    if "Poller: error:" in line:
        found_poller_error = True
        assert line_num == 12, f"Expected Poller error at line 12, got {line_num}"
assert found_poller_error, "Poller error line not found in non_routine"

# Test b: line without timestamp is still routine
routine_lines = ["Spectator check: HTTP 404"]
routine_result = log_filter.summarize(routine_lines)
assert routine_result["spectator_checks"] == 1, "Line without timestamp should count as spectator check"
assert len(routine_result["non_routine"]) == 0, "Routine line should not appear in non_routine"

# Test c: pct_429 is 0.0 for empty list
empty_result = log_filter.summarize([])
assert empty_result["pct_429"] == 0.0, "pct_429 should be 0.0 for empty list"

# Test d: read_log_lines() with UTF-16 file
with tempfile.NamedTemporaryFile(mode='w', encoding='utf-16', delete=False, suffix='.txt') as f:
    utf16_lines = ["Line 1", "Line 2", "Line 3"]
    f.write('\n'.join(utf16_lines))
    temp_path = f.name

try:
    read_lines = log_filter.read_log_lines(temp_path)
    assert read_lines == utf16_lines, f"UTF-16 read failed: expected {utf16_lines}, got {read_lines}"
finally:
    os.unlink(temp_path)

# Test e: format_report() output
report = log_filter.format_report(result)
assert "Games announced: 2 (watcher 1, poller 1)" in report, "Format report should contain correct games announced line"

# Test f: a line that says no errors is not an error line
no_err = log_filter.summarize(["19:00:00 Run finished with no errors", "Result: No Error found"])
assert no_err["errors"] == 0, f"Expected 0 error lines, got {no_err['errors']}"

# Test g: real error lines still count
real_err = log_filter.summarize(["Poller: error: boom", "Traceback (most recent call last):", "all fine"])
assert real_err["errors"] == 2, f"Expected 2 error lines, got {real_err['errors']}"

# Test h: read_log_lines() with a UTF-8 file that starts with a BOM
with tempfile.NamedTemporaryFile(mode='wb', delete=False, suffix='.txt') as f:
    f.write(b'\xef\xbb\xbfLine 1\nLine 2')
    bom_path = f.name

try:
    bom_lines = log_filter.read_log_lines(bom_path)
    assert bom_lines == ["Line 1", "Line 2"], f"BOM read failed: got {bom_lines}"
finally:
    os.unlink(bom_path)

# Test i: the report label says the count skips blank lines
label_report = log_filter.format_report(log_filter.summarize(["a", "", "b"]))
assert "Non-blank lines: 2" in label_report, f"Label missing in report: {label_report}"

# Test j: SCENARIO lines are counted apart and left out of every other count
mixed = ["19:02:10 Watcher: started", "", "[SCENARIO] GAME 1: win 7/3/4", "[SCENARIO] DRY-RUN: hello", "19:31:58 Chat: sent message, 78"]
mixed_result = log_filter.summarize(mixed)
assert mixed_result["scenario_lines"] == 2, f"Expected 2 scenario lines, got {mixed_result['scenario_lines']}"
assert mixed_result["first_scenario_line"] == 3, f"Expected first scenario line 3, got {mixed_result['first_scenario_line']}"
assert mixed_result["total_lines"] == 2, f"Expected 2 counted lines, got {mixed_result['total_lines']}"
assert mixed_result["chat_sent"] == 1, f"Expected 1 chat line, got {mixed_result['chat_sent']}"
assert mixed_result["sessions"] == 1, f"Expected 1 session, got {mixed_result['sessions']}"
assert len(mixed_result["non_routine"]) == 2, f"Expected 2 non-routine lines, got {mixed_result['non_routine']}"
mixed_report = log_filter.format_report(mixed_result)
expected_warning = "WARNING: 2 SCENARIO (fake game) lines found, first at line 3. This is NOT a pure live log; they are left out of every count below."
assert mixed_report.splitlines()[0] == expected_warning, f"Wrong first report line: {mixed_report.splitlines()[0]}"
clean_result = log_filter.summarize(test_lines)
assert clean_result["scenario_lines"] == 0 and clean_result["first_scenario_line"] is None, "Clean log should have no scenario lines"
assert "WARNING" not in log_filter.format_report(clean_result), "Clean report must not warn"

# Test k: exit code 3 for a log with SCENARIO lines, 0 for a clean log
def run_filter(data):
    with tempfile.NamedTemporaryFile(mode='wb', delete=False, suffix='.log') as f:
        f.write(data)
        path = f.name
    try:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "log_filter.py")
        return subprocess.run([sys.executable, "-B", script, path], capture_output=True).returncode
    finally:
        os.unlink(path)

assert run_filter(b"19:02:10 Watcher: started\n[SCENARIO] GAME 1: win\n") == 3, "Mixed log should exit 3"
assert run_filter(b"19:02:10 Watcher: started\n") == 0, "Clean log should exit 0"

print("ALL TESTS PASSED")