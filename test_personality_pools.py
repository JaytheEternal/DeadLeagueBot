import personality
first = lambda xs: xs[0]
p = personality.LinePicker(choose=first)
got = [p.pick("P", ["a", "b", "c"]) for _ in range(4)]
assert got == ["a", "b", "a", "b"], got

# pool ["x"] case - always returns the same value
p2 = personality.LinePicker(choose=first)
got2 = [p2.pick("X", ["x"]) for _ in range(2)]
assert got2 == ["x", "x"], got2

# two-names case - separate memories
p3 = personality.LinePicker(choose=first)
a1 = p3.pick("P", ["a", "b"])
a2 = p3.pick("Q", ["a", "b"])
assert a1 == "a" and a2 == "a", (a1, a2)

SIZES = {"DEATHLESS": 4, "BIG_KDA": 4, "ROUGH": 4, "WIN_DEFAULT": 4, "LOSS_COMFORT": 4, "REMAKE": 4, "WIN_STREAK": 4, "LOSS_STREAK": 3, "STREAK_BROKEN": 3}
assert set(SIZES) <= set(personality.POOLS), sorted(personality.POOLS)
for name, size in SIZES.items():
    pool = personality.POOLS[name]
    assert len(pool) == size, (name, len(pool))
    for line in pool:
        assert "\\" not in line, f"backslash in {name}: {line}"
        assert '"' not in line, f"quote in {name}: {line}"
        assert len(line) <= 60, f"line too long in {name}: {len(line)}"
        if name == "REMAKE":
            assert "nothing counts" in line, f"REMAKE missing text: {line}"
        if name in ("WIN_STREAK", "LOSS_STREAK", "STREAK_BROKEN"):
            assert "{n}" in line, f"{name} missing n: {line}"

print("ALL TESTS PASSED")
