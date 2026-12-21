import os
import unittest
from unittest.mock import patch

from backend.main import elevenlabs_is_enabled


class ElevenLabsOptInTests(unittest.TestCase):
    def test_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(elevenlabs_is_enabled())

    def test_explicit_true_values(self):
        for value in ("1", "true", "YES", "on"):
            with self.subTest(value=value), patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED": value}):
                self.assertTrue(elevenlabs_is_enabled())

    def test_false_values_stay_disabled(self):
        for value in ("", "false", "0", "no"):
            with self.subTest(value=value), patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED": value}):
                self.assertFalse(elevenlabs_is_enabled())


if __name__ == "__main__":
    unittest.main()
