import unittest
from backend.rg_memory import is_sensitive_memory_text, is_duplicate_memory


class AutomaticMemorySafetyTests(unittest.TestCase):
    def test_rejects_secrets_and_sensitive_topics(self):
        self.assertTrue(is_sensitive_memory_text("My API key is abc123"))
        self.assertTrue(is_sensitive_memory_text("मुझे यह बीमारी है"))

    def test_allows_non_sensitive_relationship_context(self):
        self.assertFalse(is_sensitive_memory_text("User says Manish is a close friend"))

    def test_detects_duplicate_memory(self):
        existing = [{"memory": "Manish is the user's close friend"}]
        self.assertTrue(is_duplicate_memory("Manish is the user's close friend", existing))

    def test_does_not_flag_unrelated_memory_as_duplicate(self):
        existing = [{"memory": "Manish is the user's close friend"}]
        self.assertFalse(is_duplicate_memory("User has a Canon camera", existing))


if __name__ == "__main__":
    unittest.main()
