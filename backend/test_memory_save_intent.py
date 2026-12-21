import unittest

from backend.main import _explicit_memory_save_text, fixed_reply_for, normalize_fixed_reply_key


class ExplicitMemorySaveIntentTests(unittest.TestCase):
    def test_extracts_fact_before_hinglish_persistent_memory_instruction(self):
        message = (
            "RG_DELETE_TEST_2026: मेरा पसंदीदा टेस्ट रंग नीला है। "
            "इसे मेरी Persistent Memory में सेव करो। सेव होने के बाद पुष्टि करो कि यह डेटाबेस में सेव हुआ है।"
        )
        self.assertEqual(
            _explicit_memory_save_text(message),
            "RG_DELETE_TEST_2026: मेरा पसंदीदा टेस्ट रंग नीला है",
        )

    def test_keeps_existing_remember_phrase(self):
        self.assertEqual(
            _explicit_memory_save_text("Manish मेरा दोस्त है, इसे याद रखना"),
            "Manish मेरा दोस्त है",
        )

    def test_does_not_extract_without_explicit_save_intent(self):
        self.assertIsNone(_explicit_memory_save_text("आज मौसम अच्छा है"))

    def test_extracts_permanent_hinglish_remember_phrase(self):
        self.assertEqual(
            _explicit_memory_save_text(
                "RG-2026 ko meri Persistent Memory mein permanently remember karo."
            ),
            "RG-2026",
        )

    def test_extracts_fact_without_memory_instruction_wrapper(self):
        self.assertEqual(
            _explicit_memory_save_text(
                "Mera test code RG-2026 hai, ise meri memory mein permanently remember karo."
            ),
            "Mera test code RG-2026 hai",
        )


    def test_system_prompt_separates_rg_identity_from_saved_user_name(self):
        from pathlib import Path
        source = Path(__file__).with_name("main.py").read_text(encoding="utf-8")
        self.assertIn("Your name is ALWAYS RG", source)
        self.assertIn("user's saved name belongs ONLY to the user", source)
        self.assertIn("NEVER treat a user's name as your own", source)
        self.assertIn("Never output an unresolved template placeholder or variable token", source)
        self.assertIn("address them naturally with", source)
        self.assertNotIn("[user_name]", source)
        self.assertNotIn("[name]", source)
        self.assertIn("Do not repeat a save confirmation when answering a name question", source)

    def test_relationship_name_save_and_recall_are_wired(self):
        from pathlib import Path
        source = Path(__file__).with_name("main.py").read_text(encoding="utf-8")
        self.assertIn("stated_relationship = extract_relationship_name(msg)", source)
        self.assertIn("recall_relationship_name(msg, persistent_memories)", source)
        self.assertIn('"provider": "memory"', source)
        self.assertIn('"memory_recalled": True', source)

    def test_chat_name_save_and_context_are_wired(self):
        from pathlib import Path
        source = Path(__file__).with_name("main.py").read_text(encoding="utf-8")
        self.assertIn("stated_user_name = extract_user_name(msg)", source)
        self.assertIn("explicit_save_text = f\"User's name is {stated_user_name}\"", source)
        self.assertIn("ORDER BY id DESC LIMIT 8", source)


class FixedReplyCacheTests(unittest.TestCase):
    def test_english_greetings_case_and_punctuation_are_normalized(self):
        for phrase in ("HI", "hii", "Hello!!!", " hello  ", "HeLLo,"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(fixed_reply_for(phrase))

    def test_hindi_greetings_preserve_matras_and_ignore_punctuation(self):
        for phrase in ("नमस्ते", "नमस्ते!!!", "हेल्लो", "राधे राधे", "राधे-राधे!", "राम राम", "राम, राम।"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(fixed_reply_for(phrase))

    def test_time_greetings_are_cached(self):
        for phrase in ("गुड मॉर्निंग", "गुड आफ्टरनून", "गुड ईवनिंग", "गुड नाइट", "good morning", "GOOD NIGHT"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(fixed_reply_for(phrase))

    def test_courtesy_and_small_talk_are_cached(self):
        for phrase in ("कैसे हो", "क्या हाल है", "थैंक यू", "धन्यवाद", "शुक्रिया", "ओके", "ठीक है", "बढ़िया", "बाय", "फिर मिलेंगे", "thank you", "thanks", "okay", "bye"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(fixed_reply_for(phrase))

    def test_rg_identity_questions_are_cached(self):
        for phrase in ("तुम कौन हो", "तुम्हारा नाम क्या है", "तुम्हें किसने बनाया", "तुम क्या कर सकती हो"):
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(fixed_reply_for(phrase))

    def test_real_question_with_greeting_is_not_cached(self):
        for phrase in ("हेलो, भारत की राजधानी क्या है?", "hi, can you explain this?", "नमस्ते मुझे मदद चाहिए"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(fixed_reply_for(phrase))

    def test_only_exact_normalized_message_matches(self):
        self.assertEqual(normalize_fixed_reply_key("  HELLO!!! "), "hello")
        self.assertIsNone(fixed_reply_for("hello what is your name"))


if __name__ == "__main__":
    unittest.main()
