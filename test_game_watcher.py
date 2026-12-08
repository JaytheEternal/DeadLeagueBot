import unittest
from unittest.mock import patch, MagicMock
from game_watcher import GameWatcher
import urllib.error

class TestGameWatcher(unittest.TestCase):
    def setUp(self):
        self.gw = GameWatcher("puuid", "na1", "key", poll_seconds=0.01)

    @patch("urllib.request.urlopen")
    def test_still_in_game_then_ends(self, mock_urlopen):
        mock_resp1 = MagicMock()
        mock_resp1.status = 200
        mock_resp2 = MagicMock()
        mock_resp2.status = 404
        mock_urlopen.side_effect = [mock_resp1, mock_resp2]
        result = self.gw.wait_for_game_end(timeout_seconds=10)
        self.assertEqual(result["detected"], "not_in_game")
        self.assertEqual(result["attempts"], 2)

    @patch("urllib.request.urlopen")
    def test_timeout(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_urlopen.return_value = mock_resp
        result = self.gw.wait_for_game_end(timeout_seconds=0.05)
        self.assertEqual(result["detected"], "timeout")

    @patch("urllib.request.urlopen")
    def test_429_retry(self, mock_urlopen):
        http_error = urllib.error.HTTPError("url", 429, None, None, None)
        http_error.headers = {"Retry-After": "0.01"}
        mock_resp = MagicMock()
        mock_resp.status = 404
        mock_urlopen.side_effect = [http_error, mock_resp]
        result = self.gw.wait_for_game_end(timeout_seconds=10)
        self.assertEqual(result["detected"], "not_in_game")

    @patch("urllib.request.urlopen")
    def test_fetch_new_match_returns_id(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b"[\"NA1_123\"]"
        mock_urlopen.return_value = mock_resp
        result = self.gw.fetch_new_match(0)
        self.assertEqual(result, "NA1_123")

    @patch("urllib.request.urlopen")
    def test_fetch_new_match_returns_none(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b"[]"
        mock_urlopen.return_value = mock_resp
        result = self.gw.fetch_new_match(0)
        self.assertIsNone(result)

    @patch("urllib.request.urlopen")
    def test_is_in_game_returns_true(self, mock_urlopen):
        mock_urlopen.return_value = MagicMock(status=200)
        self.assertTrue(self.gw.is_in_game())

    @patch("urllib.request.urlopen")
    def test_is_in_game_returns_false_on_404(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.HTTPError("u", 404, "nf", {}, None)
        self.assertFalse(self.gw.is_in_game())

if __name__ == "__main__":
    unittest.main()
