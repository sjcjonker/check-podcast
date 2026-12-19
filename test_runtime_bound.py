import contextlib
import io
import sys
import time
import unittest
from unittest.mock import patch
import check_podcast as plugin

class RuntimeTests(unittest.TestCase):
    def test_stalled_request_returns_critical(self):
        with patch.object(sys, 'argv', ['check', '--url', 'https://example.org/feed', '--interval', 'none', '--timeout', '1']), patch.object(plugin, 'request', side_effect=lambda *a, **k: time.sleep(3)), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plugin.main(), 2)
        self.assertIn('TimeoutError', out.getvalue())
