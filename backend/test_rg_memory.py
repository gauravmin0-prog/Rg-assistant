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


    def test_rejects_question_words_as_names_without_question_mark(self):
        from backend.rg_memory import extract_user_name, is_user_name_question
        for phrase in ("मेरा नाम क्या है", "मेरा नाम कौन है", "मेरा नाम कैसे है", "My name is what", "My name is unknown"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(extract_user_name(phrase))
        self.assertTrue(is_user_name_question("मेरा नाम क्या है"))
        self.assertTrue(is_user_name_question("मेरा नाम क्या है?"))
        self.assertFalse(is_user_name_question("मेरा नाम वंदना है"))

    def test_latest_valid_name_memory_filters_old_and_invalid_records(self):
        from backend.rg_memory import filter_user_name_memories, latest_valid_user_name_memory
        records = [
            {"id": "old", "memory": "User's name is बंदना", "created_at": "2026-12-20T10:00:00Z"},
            {"id": "bad", "memory": "User's name is क्या", "created_at": "2026-12-21T10:00:00Z"},
            {"id": "new", "memory": "User's name is वंदना कंवर", "created_at": "2026-12-20T11:00:00Z"},
            {"id": "other", "memory": "User's elder brother name is Gaurav"},
        ]
        self.assertEqual(latest_valid_user_name_memory(records)["id"], "new")
        filtered = filter_user_name_memories(records)
        self.assertEqual([x["id"] for x in filtered], ["new", "other"])

    def test_extracts_hindi_relationship_names(self):
        from backend.rg_memory import extract_relationship_name
        cases = {
            "मेरे बड़े भाई का नाम गौरव है": ("elder brother", "गौरव"),
            "मेरे छोटे भाई का नाम मोहित है।": ("younger brother", "मोहित"),
            "मेरी बहन का नाम पूजा है": ("sister", "पूजा"),
            "मेरे पापा का नाम अमर सिंह है": ("father", "अमर सिंह"),
            "मेरे पिताजी का नाम राम सिंह है": ("father", "राम सिंह"),
            "मेरी मम्मी का नाम सुनीता है": ("mother", "सुनीता"),
            "मेरी माँ का नाम कमला है": ("mother", "कमला"),
            "मेरे दोस्त का नाम मनीष है": ("friend", "मनीष"),
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(extract_relationship_name(phrase), expected)
        # A user's own-name statement must not be classified as a family/relationship name.
        self.assertIsNone(extract_relationship_name("मेरा नाम वंदना है"))

    def test_extracts_english_relationship_names(self):
        from backend.rg_memory import extract_relationship_name
        cases = {
            "my elder brother's name is Gaurav": ("elder brother", "Gaurav"),
            "my younger brother's name is Mohit": ("younger brother", "Mohit"),
            "my sister's name is Pooja": ("sister", "Pooja"),
            "my father's name is Amar Singh": ("father", "Amar Singh"),
            "my mom's name is Sunita": ("mother", "Sunita"),
            "my friend's name is Manish": ("friend", "Manish"),
        }
        for phrase, expected in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(extract_relationship_name(phrase), expected)

    def test_relationship_extractor_rejects_questions(self):
        from backend.rg_memory import extract_relationship_name
        for phrase in ("मेरे बड़े भाई का नाम क्या है?", "what is my sister's name?", "मेरी माँ कौन है?"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(extract_relationship_name(phrase))

    def test_relationship_recall_reads_only_matching_saved_relation(self):
        from backend.rg_memory import recall_relationship_name
        memories = [
            {"memory": "User's elder brother's name is Gaurav"},
            {"memory": "User's sister's name is Pooja"},
        ]
        self.assertEqual(recall_relationship_name("मेरे बड़े भाई का नाम क्या है?", memories), "Gaurav")
        self.assertEqual(recall_relationship_name("what is my sister's name?", memories), "Pooja")
        self.assertIsNone(recall_relationship_name("मेरे छोटे भाई का नाम क्या है?", memories))

class AutomaticMemoryExtractionTests(unittest.IsolatedAsyncioTestCase):

    async def test_name_question_without_question_mark_never_calls_ai_memory_extractor(self):
        ai = AsyncMock(return_value={"reply": """{"memories":[{"memory":"User's name is क्या","category":"user"}]}""", "fallback": False})
        result = await extract_memory_candidates("मेरा नाम क्या है", [], ai)
        self.assertEqual(result, [])
        ai.assert_not_awaited()

    async def test_ai_extractor_rejects_question_word_as_name(self):
        ai = AsyncMock(return_value={"reply": """{"memories":[{"memory":"User's name is what","category":"user"}]}""", "fallback": False})
        result = await extract_memory_candidates("Please remember my name is what", [], ai)
        self.assertEqual(result, [])
        ai.assert_awaited_once()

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
