import unittest
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from check_podcast import expected_slot, freshness, latest_episode, duration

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
        for hours, status in [(0, 0), (2, 1), (4, 2)]:
            for baseline in (None, "06:00"):
                with self.subTest(hours=hours, baseline=baseline):
                    self.assertEqual(freshness(slot + timedelta(hours=hours),
                        slot - timedelta(days=1), duration("1d"), baseline,
                        ZONE, duration("2h"), duration("4h"))[0], status)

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
