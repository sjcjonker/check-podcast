import unittest
from datetime import datetime, timedelta, timezone
from check_podcast import freshness, publication_interval


class OptionalIntervalTests(unittest.TestCase):
    def test_explicit_none(self):
        self.assertIsNone(publication_interval("none"))
        self.assertEqual(publication_interval("7d"), timedelta(days=7))

    def test_old_episode_without_interval(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(freshness(now, now - timedelta(days=365), None, None,
                                   timezone.utc, timedelta(hours=2), timedelta(hours=4))[0], 0)

    def test_old_episode_with_interval(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(freshness(now, now - timedelta(days=365), timedelta(days=7), None,
                                   timezone.utc, timedelta(hours=2), timedelta(hours=4))[0], 2)
