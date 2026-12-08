import deadleaguebot
import socket
import sys


class FakeSock:
    def __init__(self, fail_with=None):
        self.sent = []
        self.fail_with = fail_with
    
    def sendall(self, data):
        if self.fail_with is not None:
            raise self.fail_with
        self.sent.append(data)
    
    def recv(self, size):
        return b""

    def settimeout(self, value):
        pass


main_channel = "testchannel"
failures = []


def test_a():
    """Normal send"""
    bot = deadleaguebot.Bot("deadleaguebot", main_channel)
    sock = FakeSock()
    bot.out_queue.put("Hello!")
    
    result = deadleaguebot.run_session(sock, bot, main_channel)
    
    assert result == "closed", "expected closed, got %r" % (result,)
    assert sock.sent == [b"PRIVMSG #testchannel :Hello!\r\n"], "expected [b'PRIVMSG #testchannel :Hello!\\r\\n'], got %r" % (sock.sent,)
    assert bot.pending_message is None, "pending_message should be None"
    assert bot.out_queue.empty(), "queue should be empty"


def test_b():
    """Send error keeps the message"""
    bot = deadleaguebot.Bot("deadleaguebot", main_channel)
    sock = FakeSock(fail_with=OSError("broken"))
    bot.out_queue.put("Hello!")
    
    result = deadleaguebot.run_session(sock, bot, main_channel)
    
    assert result == "send-error", "expected send-error, got %r" % (result,)
    assert sock.sent == [], "expected [], got %r" % (sock.sent,)
    assert bot.pending_message == "Hello!", "expected Hello!, got %r" % (bot.pending_message,)
    assert bot.out_queue.empty(), "queue should be empty"


def test_c():
    """Socket timeout treated as send error"""
    bot = deadleaguebot.Bot("deadleaguebot", main_channel)
    sock = FakeSock(fail_with=socket.timeout("timed out"))
    bot.out_queue.put("Hello!")
    
    result = deadleaguebot.run_session(sock, bot, main_channel)
    
    assert result == "send-error", "expected send-error, got %r" % (result,)
    assert bot.pending_message == "Hello!", "expected Hello!, got %r" % (bot.pending_message,)


def test_d():
    """Retry goes first, in order"""
    bot = deadleaguebot.Bot("deadleaguebot", main_channel)
    bot.pending_message = "Old"
    bot.out_queue.put("New")
    sock = FakeSock()
    
    result = deadleaguebot.run_session(sock, bot, main_channel)
    
    assert result == "closed", "expected closed, got %r" % (result,)
    assert sock.sent == [b"PRIVMSG #testchannel :Old\r\n", b"PRIVMSG #testchannel :New\r\n"], "expected two messages in order"
    assert bot.pending_message is None, "pending_message should be None"
    assert bot.out_queue.empty(), "queue should be empty"


def test_e():
    """Nothing is lost across failure and reconnect"""
    bot = deadleaguebot.Bot("deadleaguebot", main_channel)
    bot.out_queue.put("One")
    bot.out_queue.put("Two")
    
    sock1 = FakeSock(fail_with=OSError("broken"))
    r1 = deadleaguebot.run_session(sock1, bot, main_channel)
    
    assert r1 == "send-error", "expected send-error for first session"
    assert bot.pending_message == "One", "expected One pending, got %r" % (bot.pending_message,)
    assert bot.out_queue.qsize() == 1, "queue should have one item (Two)"
    
    sock2 = FakeSock()
    r2 = deadleaguebot.run_session(sock2, bot, main_channel)
    
    assert r2 == "closed", "expected closed for second session"
    assert sock2.sent == [b"PRIVMSG #testchannel :One\r\n", b"PRIVMSG #testchannel :Two\r\n"], "expected both messages sent"
    assert bot.pending_message is None, "pending_message should be None"
    assert bot.out_queue.empty(), "queue should be empty"


def run_tests():
    tests = [
        ("a", test_a),
        ("b", test_b),
        ("c", test_c),
        ("d", test_d),
        ("e", test_e),
    ]
    
    for letter, test_fn in tests:
        try:
            test_fn()
            print("PASS: %s" % (letter,))
        except AssertionError as e:
            print("FAIL: %s: %s" % (letter, str(e),))
            failures.append(letter)
    
    total_failures = len(failures)
    if total_failures == 0:
        print("ALL TESTS PASSED")
    else:
        print("FAILED: %d" % (total_failures,))
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
