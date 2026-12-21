import unittest
from unittest.mock import AsyncMock
from backend.rg_memory import extract_memory_candidates, is_sensitive_memory_text, is_duplicate_memory

class AutomaticMemorySafetyTests(unittest.TestCase):
    def test_rejects_secrets_and_sensitive_topics(self):
        self.assertTrue(is_sensitive_memory_text("My API key is abc123"))
        self.assertTrue(is_sensitive_memory_text("मुझे यह बीमारी है"))
        self.assertTrue(is_sensitive_memory_text("OTP 123456"))
    def test_allows_non_sensitive_relationship_context(self):
        self.assertFalse(is_sensitive_memory_text("User says Manish is a close friend"))
    def test_detects_duplicate_memory(self):
        existing = [{"memory": "Manish is the user's close friend"}]
        self.assertTrue(is_duplicate_memory("Manish is the user's close friend", existing))
    def test_does_not_flag_unrelated_memory_as_duplicate(self):
        existing = [{"memory": "Manish is the user's close friend"}]
        self.assertFalse(is_duplicate_memory("User has a Canon camera", existing))


    def test_extracts_hindi_and_english_first_person_names(self):
        from backend.rg_memory import extract_user_name
        cases = {
            "मेरा नाम वंदना है": "वंदना",
            "मेरा नाम Vandana है।": "Vandana",
            "I am Vandana": "Vandana",
            "I'm Vandana.": "Vandana",
            "My name is Vandana Sharma": "Vandana Sharma",
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(extract_user_name(phrase), expected)

    def test_name_extractor_rejects_questions_and_non_name_statements(self):
        from backend.rg_memory import extract_user_name
        for phrase in ("मेरा नाम क्या है?", "I am fine", "I am a student", "आज मौसम अच्छा है", "My name is"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(extract_user_name(phrase))

class AutomaticMemoryExtractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_empty_for_casual_chat_when_model_says_no_memory(self):
        ai = AsyncMock(return_value={"reply": '{"memories":[]}', "fallback": False})
        result = await extract_memory_candidates("I lost ten rupees", [], ai)
        self.assertEqual(result, [])
        ai.assert_awaited_once()
    async def test_updates_existing_memory_when_later_context_enriches_it(self):
        ai = AsyncMock(return_value={
            "reply": '{"memories":[{"action":"update","existing_id":"mem-786","memory":"User lost a note identified by serial number 786","category":"event"}]}',
            "fallback": False,
        })
        result = await extract_memory_candidates(
            "The lost note's serial number was 786",
            [{"id": "mem-786", "memory": "User lost a note"}], ai,
            recent_context=[{"role": "user", "content": "I lost a note yesterday"}],
        )
        self.assertEqual(result[0]["action"], "update")
        self.assertEqual(result[0]["existing_id"], "mem-786")

    async def test_explicit_delete_accepts_only_exact_existing_id(self):
        ai = AsyncMock(return_value={
            "reply": '{"memories":[{"action":"delete","existing_id":"mem-123","memory":"User plans a test event","category":"event"}]}',
            "fallback": False,
        })
        result = await extract_memory_candidates(
            'Delete the memory "User plans a test event"',
            [{"id": "mem-123", "memory": "User plans a test event"}],
            ai,
            force_delete=True,
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["action"], "delete")
        self.assertEqual(result[0]["existing_id"], "mem-123")

    async def test_explicit_delete_rejects_unknown_id(self):
        ai = AsyncMock(return_value={
            "reply": '{"memories":[{"action":"delete","existing_id":"other-user-id","memory":"Some memory","category":"event"}]}',
            "fallback": False,
        })
        result = await extract_memory_candidates(
            "Delete the wedding memory",
            [{"id": "owned-id", "memory": "User plans a wedding"}],
            ai,
            force_delete=True,
        )
        self.assertEqual(result, [])

    async def test_keeps_user_report_attributed_and_passes_recent_context(self):
        ai = AsyncMock(return_value={
            "reply": '{"memories":[{"memory":"User reported that Sumit took money; user felt betrayed","category":"relationship"}]}',
            "fallback": False,
        })
        result = await extract_memory_candidates(
            "Sumit stole my money and I feel betrayed", [], ai,
            recent_context=[{"role": "user", "content": "I went to the market with Manish"}],
        )
        self.assertIn("User reported", result[0]["memory"])
        self.assertIn("RECENT CONVERSATION", ai.await_args.args[0][1]["content"])

if __name__ == "__main__":
    unittest.main()
