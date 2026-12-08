# Offline tests for the Session Record (Feature 1). No network, no Twitch.
import riot
import deadleaguebot

UP = chr(0x1F409)
EVEN = chr(0x1F432)
DOWN = chr(0x1FAA6)
DOT = chr(0xB7)

# 1. Format: the emoji follows the record
assert riot.format_session_record(2, 1, 0) == UP + " Session Record: \U0001f4512W \U0001f4801L"
assert riot.format_session_record(1, 1, 0) == EVEN + " Session Record: \U0001f4511W \U0001f4801L"
assert riot.format_session_record(0, 0, 1) == EVEN + " Session Record: \U0001f4510W \U0001f4800L \U0001f5041R"
assert riot.format_session_record(1, 3, 2) == DOWN + " Session Record: \U0001f4511W \U0001f4803L \U0001f5042R"
assert chr(92) not in riot.format_session_record(5, 4, 3)


def game(match_id, win, remake=False):
    return {"match_id": match_id, "win": win, "remake": remake}


def full_game(match_id, win):
    return {"match_id": match_id, "win": win, "remake": False, "surrender": False, "queue_id": 400,
            "champion": "Ezreal", "kills": 5, "deaths": 1, "assists": 9, "kill_participation": 32,
            "duration": 1722, "cs": 237, "cs_per_min": 8.3, "damage": 25183}


def fake_riot(match_id, summary):
    riot.get_puuid = lambda: "me"
    riot.get_latest_match_id = lambda puuid: match_id
    riot.get_match_summary = lambda m, puuid: summary
    riot.get_ranked_solo = lambda puuid: None

# 2. Counting: wins, losses, remakes, and each match id only once
bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
assert bot.record_session(game("NA1_1", True)) == UP + " Session Record: \U0001f4511W \U0001f4800L"
assert bot.record_session(game("NA1_2", False)) == EVEN + " Session Record: \U0001f4511W \U0001f4801L"
assert bot.record_session(game("NA1_2", False)) is None
assert bot.record_session(game("NA1_3", True, remake=True)) == EVEN + " Session Record: \U0001f4511W \U0001f4801L \U0001f5041R"
assert bot.record_session(game("NA1_4", False)) == DOWN + " Session Record: \U0001f4511W \U0001f4802L \U0001f5041R"
assert (bot.session_wins, bot.session_losses, bot.session_remakes) == (1, 2, 1)

# 3. A live announcement queues the stats line FIRST and the record line SECOND
bot = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
fake_riot("NA1_10", full_game("NA1_10", True))
assert bot.check_for_new_match() is True
first = bot.out_queue.get_nowait()[0]
second = bot.out_queue.get_nowait()[0]
assert (chr(0x1F3C6) + " WIN as Ezreal") in first, first
assert second == UP + " Session Record: \U0001f4511W \U0001f4800L", second
assert bot.out_queue.empty()
assert bot.check_for_new_match() is False
assert bot.out_queue.empty()

# 4. A live remake is announced, then the record row with the remake count
remake = full_game("NA1_11", True)
remake["remake"] = True
fake_riot("NA1_11", remake)
assert bot.check_for_new_match() is True
first = bot.out_queue.get_nowait()[0]
second = bot.out_queue.get_nowait()[0]
assert first.startswith(chr(0x1F504) + " REMAKE as Ezreal"), first
assert second == UP + " Session Record: \U0001f4511W \U0001f4800L \U0001f5041R", second

# 5. Dry-run: nothing is queued and nothing is counted
dry = deadleaguebot.Bot("deadleaguebot", "examplestreamer", dry_run=True)
fake_riot("NA1_20", full_game("NA1_20", False))
assert dry.check_for_new_match() is True
assert dry.out_queue.empty()
assert (dry.session_wins, dry.session_losses, dry.session_remakes) == (0, 0, 0)

# 6. --announce-latest (initial_setup): the game is announced but NOT counted
latest = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
fake_riot("NA1_30", full_game("NA1_30", True))
latest.initial_setup(announce_latest=True)
first = latest.out_queue.get_nowait()[0]
assert (chr(0x1F3C6) + " WIN as Ezreal") in first, first
assert latest.out_queue.empty()
assert latest.session_counted == set()

# 7. Chat sender: a message that failed to send is retried FIRST, before newer ones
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

sender = deadleaguebot.Bot("deadleaguebot", "examplestreamer")
sender.out_queue.put("STATS")
sender.out_queue.put("RECORD")
assert deadleaguebot.run_session(FakeSock(True), sender, "examplestreamer") == "send-error"
assert sender.pending_message == "STATS"
sock = FakeSock(False)
assert deadleaguebot.run_session(sock, sender, "examplestreamer") == "closed"
assert [line.split(" :", 1)[1].strip() for line in sock.sent] == ["STATS", "RECORD"], sock.sent
assert sender.pending_message is None

print("ALL TESTS PASSED")