import personality
GAMES = [
    ("win", 1, None),
    ("win", 2, None),
    ("remake", 2, None),
    ("win", 3, ("WIN_STREAK", 3)),
    ("win", 4, ("WIN_STREAK", 4)),
    ("loss", -1, None),
    ("loss", -2, None),
    ("loss", -3, ("LOSS_STREAK", 3)),
    ("win", 1, ("STREAK_BROKEN", 3)),
    ("win", 2, None),
]
streak = 0
for result, want_new, want_pool in GAMES:
    old = streak
    streak = personality.streak_after(old, result)
    assert streak == want_new, (result, old, streak, want_new)
    got = personality.streak_pool(old, streak)
    assert got == want_pool, (result, old, streak, got, want_pool)
assert len(GAMES) == 10
assert personality.streak_after(0, "remake") == 0
print("ALL TESTS PASSED")
