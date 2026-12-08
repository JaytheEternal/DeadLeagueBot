import threading, time, deadleaguebot


def test_match_lock():
    bot = object.__new__(deadleaguebot.Bot)
    bot.match_lock = threading.Lock()
    bot.seen_match_id = None
    bot.post_failures = {}             # C9: new Bot attribute (normally set in __init__)
    bot.dry_run = True                  # dry-run: the Session Record is not counted
    # fake functions
    deadleaguebot.riot.get_puuid = lambda: "puuid"
    deadleaguebot.riot.get_latest_match_id = lambda puuid: "MATCH1"
    def fake_summary(puuid, match_id):
        time.sleep(0.3)
        return {"match_id": "MATCH1"}
    deadleaguebot.riot.get_match_summary = fake_summary
    bot.remember = lambda summary: None
    announced = []
    bot.announce = lambda summary, wait_for_rank=False: announced.append(summary)
    results = []
    def worker():
        results.append(bot.check_for_new_match())
    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start(); t2.start()
    t1.join(); t2.join()
    assert len(announced) == 1, f"Expected 1 announcement, got {len(announced)}"
    assert sorted(results) == [False, True]
    print("PASS: match announced exactly once")

if __name__ == "__main__":
    test_match_lock()
