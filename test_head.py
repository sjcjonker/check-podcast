import unittest
from unittest.mock import patch, MagicMock
from email.message import Message
from datetime import datetime, timezone
import check_podcast as plugin


class HeadTests(unittest.TestCase):
    def test_request_method(self):
        with patch.object(plugin.urllib.request, "urlopen") as opener:
            plugin.request("https://example.org/audio.m4a", 15, method="HEAD")
            self.assertEqual(opener.call_args.args[0].get_method(), "HEAD")

    def test_head_validation(self):
        for mime, expected in (("audio/mp4", 0), ("text/html", 2)):
            with self.subTest(mime=mime):
                feed = MagicMock()
                audio = MagicMock()
                audio.status = 200
                audio.headers = Message()
                audio.headers["Content-Type"] = mime
                with patch.object(plugin, "request", side_effect=[feed, audio]) as request, \
                     patch.object(plugin, "latest_episode", return_value=(datetime.now(timezone.utc), "https://example.org/audio.m4a")), \
                     patch("sys.argv", ["check_podcast", "--url", "https://example.org/feed", "--interval", "none", "--check-head"]):
                    feed.__enter__.return_value.read.return_value = b"feed"
                    audio.__enter__.return_value = audio
                    self.assertEqual(plugin.main(), expected)
                    self.assertEqual(request.call_args.kwargs, {"method": "HEAD"})
                    audio.read.assert_not_called()
