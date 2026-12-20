import unittest

from backend.main import _explicit_memory_save_text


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


if __name__ == "__main__":
    unittest.main()
