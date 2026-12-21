import unittest

from backend.main import fixed_reply_for, normalize_fixed_reply_key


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
