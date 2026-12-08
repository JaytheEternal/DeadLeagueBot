class FakeSock:
    def __init__(self, incoming=None, fail_with=None):
        self.calls = []
        self.incoming = list(incoming) if incoming else []
        self.fail_with = fail_with

    def settimeout(self, value):
        self.calls.append(("timeout", value))

    def sendall(self, data):
        if self.fail_with is not None:
            raise self.fail_with
        self.calls.append(("send", data))

    def recv(self, size):
        if self.incoming:
            return self.incoming.pop(0)
        return b""


def test_a():
    """Message send is wrapped by the timeouts"""
    import deadleaguebot
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.out_queue.put("Hello!")
    sock = FakeSock()
    result = deadleaguebot.run_session(sock, bot, "testchannel")
    assert result == "closed", "expected closed, got %r" % (result,)
    assert sock.calls == [("timeout", 15.0), ("send", b"PRIVMSG #testchannel :Hello!\r\n"), ("timeout", 1.0)], "expected specific calls, got %r" % (sock.calls,)


def test_b():
    """PONG send is wrapped too"""
    import deadleaguebot
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    sock = FakeSock(incoming=[b"PING :tmi.twitch.tv\r\n"])
    result = deadleaguebot.run_session(sock, bot, "testchannel")
    assert result == "closed", "expected closed, got %r" % (result,)
    assert sock.calls == [("timeout", 15.0), ("send", b"PONG :tmi.twitch.tv\r\n"), ("timeout", 1.0)], "expected specific calls, got %r" % (sock.calls,)


def test_c():
    """A failed send keeps the message and does not restore the timeout"""
    import deadleaguebot
    bot = deadleaguebot.Bot("deadleaguebot", "testchannel")
    bot.out_queue.put("Hello!")
    sock = FakeSock(fail_with=OSError("broken"))
    result = deadleaguebot.run_session(sock, bot, "testchannel")
    assert result == "send-error", "expected send-error, got %r" % (result,)
    assert sock.calls == [("timeout", 15.0)], "expected only one timeout call, got %r" % (sock.calls,)
    assert bot.pending_message == "Hello!", "expected pending message Hello!, got %r" % (bot.pending_message,)


def test_d():
    """Constants"""
    import deadleaguebot
    assert deadleaguebot.SEND_TIMEOUT == 15.0, "expected SEND_TIMEOUT == 15.0, got %r" % (deadleaguebot.SEND_TIMEOUT,)
    assert deadleaguebot.SOCKET_TIMEOUT == 1.0, "expected SOCKET_TIMEOUT == 1.0, got %r" % (deadleaguebot.SOCKET_TIMEOUT,)


if __name__ == "__main__":
    import sys

    failed = []

    for letter in "abcd":
        try:
            eval("test_%s()" % letter)
            print("PASS: %s" % letter)
        except Exception as error:
            print("FAIL: %s: %s" % (letter, error))
            failed.append(letter)

    if not failed:
        print("ALL TESTS PASSED")
    else:
        print("FAILED: %d" % len(failed))
        sys.exit(1)
