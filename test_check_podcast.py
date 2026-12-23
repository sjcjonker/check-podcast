import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from check_podcast import expected_slot, freshness, latest_episode, duration, publication_window
import contextlib
import io
from email.message import Message
from unittest.mock import patch, MagicMock
import check_podcast as plugin

UTC = timezone.utc
ZONE = ZoneInfo("Europe/Amsterdam")


class PodcastTests(unittest.TestCase):
    def test_daily(self):
        now = datetime(2026, 12, 11, 5, tzinfo=UTC)
        self.assertEqual(expected_slot(now, duration("1d"), "06:00", ZONE), now)

    def test_weekly(self):
        now = datetime(2026, 12, 7, 11, tzinfo=UTC)
        self.assertEqual(expected_slot(now, duration("7d"), "Mon 12:00", ZONE), now)

    def test_twice_daily(self):
        now = datetime(2026, 12, 11, 18, tzinfo=UTC)
        self.assertEqual(expected_slot(now, duration("12h"), "06:00", ZONE), now - timedelta(hours=1))

    def test_dst(self):
        now = datetime(2026, 3, 29, 4, tzinfo=UTC)
        self.assertEqual(expected_slot(now, duration("1d"), "06:00", ZONE), now)

    def test_thresholds(self):
        slot = datetime(2026, 12, 11, 5, tzinfo=UTC)
        for minutes, status in [(0, 0), (144, 0), (263, 0), (264, 1), (383, 1), (384, 2)]:
            for baseline in (None, "06:00"):
                with self.subTest(minutes=minutes, baseline=baseline):
                    self.assertEqual(freshness(slot + timedelta(minutes=minutes),
                        slot - timedelta(days=1), duration("1d"), baseline,
                        ZONE, duration("2h"), duration("4h"))[0], status)

    def test_publication_margin(self):
        for interval, minutes in (("12h", 72), ("1d", 144), ("7d", 1008)):
            with self.subTest(interval=interval):
                nominal = duration(interval)
                self.assertEqual(publication_window(nominal), interval + " +10%")
                self.assertEqual(nominal / 10, timedelta(minutes=minutes))
                now = datetime(2026, 12, 14, 11, tzinfo=UTC)
                warning = duration("2h")
                critical = duration("4h")
                due = nominal + timedelta(minutes=minutes)
                for age, expected in ((due, 0), (due + warning - timedelta(seconds=1), 0),
                                      (due + warning, 1), (due + critical, 2)):
                    self.assertEqual(freshness(now, now - age, nominal, None, ZONE,
                                               warning, critical)[0], expected)

    def test_baseline_accepts_early_release_without_drift(self):
        slot = datetime(2026, 12, 14, 11, tzinfo=UTC)
        interval = duration("7d")
        grace = interval / 10
        warning, critical = duration("2h"), duration("4h")
        now = slot + grace + critical
        self.assertEqual(freshness(now, slot - grace, interval,
                                   "Mon 12:00", ZONE, warning, critical)[0], 0)
        self.assertEqual(freshness(now, slot - grace - timedelta(seconds=1), interval,
                                   "Mon 12:00", ZONE, warning, critical)[0], 2)
        self.assertEqual(expected_slot(slot + interval, interval, "Mon 12:00", ZONE),
                         slot + interval)

    def test_baseline_grace_across_dst(self):
        # The scheduled hour stays at 06:00 local after the spring-forward.
        slot = datetime(2026, 3, 29, 4, tzinfo=UTC)
        previous = datetime(2026, 3, 28, 5, tzinfo=UTC)
        interval = duration("1d")
        warning, critical = duration("2h"), duration("4h")
        now = slot + interval / 10 + warning
        self.assertEqual(freshness(now, previous, interval, "06:00", ZONE,
                                   warning, critical)[0], 1)

    def test_cli_reports_checks_and_disabled_options(self):
        feed, audio = MagicMock(), MagicMock()
        feed.__enter__.return_value.read.return_value = b"feed"
        audio.__enter__.return_value = audio
        audio.status = 206
        audio.headers = Message()
        audio.headers["Content-Type"] = "audio/mpeg"
        audio.headers["Content-Range"] = "bytes 0-4095/8192"
        audio.read.return_value = bytes.fromhex("fffb9064")
        published = datetime.now(UTC)
        for flags, interval, expected, labels in (
            ([], "1d", 0, ("Feed: OK", "Audio: off", "Freshness: OK (1d +10%)")),
            ([], "none", 0, ("Feed: OK", "Audio: off", "Freshness: off")),
            (["--check-head"], "7d", 0, ("Audio: off", "HEAD: OK", "Freshness: OK (7d +10%)")),
            (["--check-audio"], "1d", 0, ("Audio: OK", "Freshness: OK (1d +10%)")),
            (["--check-range", "--check-head"], "1d", 0, ("Audio: OK", "Range: OK", "HEAD: skipped")),
        ):
            with self.subTest(flags=flags, interval=interval), \
                 patch.object(plugin, "request", side_effect=[feed, audio]), \
                 patch.object(plugin, "latest_episode", return_value=(published, "https://example.org/audio")), \
                 patch("sys.argv", ["check", "--url", "https://example.org/feed", "--interval", interval, *flags]), \
                 contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(plugin.main(), expected)
                for label in labels:
                    self.assertIn(label, out.getvalue())
                self.assertIn("latest:", out.getvalue())
                self.assertTrue(out.getvalue().startswith("OK - Feed: OK, Audio: "))
                self.assertNotIn("|", out.getvalue())
        # A range failure must not erase the successful audio validation.
        audio.status = 200
        with patch.object(plugin, "request", side_effect=[feed, audio]), \
             patch.object(plugin, "latest_episode", return_value=(published, "https://example.org/audio")), \
             patch("sys.argv", ["check", "--url", "https://example.org/feed", "--interval", "1d", "--check-range"]), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plugin.main(), 2)
            self.assertIn("Audio: OK", out.getvalue())
            self.assertIn("Range: failed", out.getvalue())
            self.assertNotIn("|", out.getvalue())

    def test_feed_error_keeps_credentials_out_of_output(self):
        with patch.object(plugin, "request", side_effect=ValueError("private-token")), \
             patch("sys.argv", ["check", "--url", "https://example.org/feed", "--interval", "1d", "--check-audio"]), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plugin.main(), 2)
            self.assertIn("Feed: failed", out.getvalue())
            self.assertIn("Audio: skipped", out.getvalue())
            self.assertIn("Freshness: skipped", out.getvalue())
            self.assertNotIn("private-token", out.getvalue())
            self.assertNotIn("|", out.getvalue())

    def test_rss(self):
        data = b"""<rss><channel>
        <item><pubDate>Thu, 10 Dec 2026 06:00:00 +0100</pubDate><enclosure url="https://example.org/old"/></item>
        <item><pubDate>Fri, 11 Dec 2026 06:00:00 +0100</pubDate><enclosure url="https://example.org/new"/></item>
        </channel></rss>"""
        self.assertEqual(latest_episode(data)[1], "https://example.org/new")

    def test_atom(self):
        data = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <published>2026-12-11T05:00:00+00:00</published>
        <link rel="enclosure" href="https://example.org/audio"/>
        </entry></feed>"""
        self.assertEqual(latest_episode(data)[0], datetime(2026, 12, 11, 5, tzinfo=UTC))


if __name__ == "__main__":
    unittest.main()
