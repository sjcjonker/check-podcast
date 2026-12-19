import unittest
from check_podcast import audio_signature


class AudioSignatureTests(unittest.TestCase):
    def test_mp3(self):
        self.assertTrue(audio_signature(b"ID3\x04\x00\x00\x00\x00\x00\x00"))
        self.assertTrue(audio_signature(bytes.fromhex("fffb9064")))

    def test_m4a(self):
        self.assertTrue(audio_signature(b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00"))

    def test_invalid(self):
        for data in (b"", b"<html>error</html>", b"ID3", b"\xff\xff\xff\xff"):
            self.assertFalse(audio_signature(data))
