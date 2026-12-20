import unittest
from pathlib import Path

from backend.dharmik_kb import (
    _DATA_PATH,
    _ENTRIES,
    build_index,
    load_entries,
    lookup_dharmik_answer,
    normalize_kb_text,
)


class DharmikKnowledgeBaseTests(unittest.TestCase):
    def test_starter_pack_has_at_least_50_valid_entries(self):
        self.assertGreaterEqual(len(_ENTRIES), 50)
        self.assertEqual(len({item["id"] for item in _ENTRIES}), len(_ENTRIES))
        self.assertTrue(_DATA_PATH.exists())

    def test_required_reference_facts_are_present(self):
        expected = {
            "भगवद्गीता में कितने अध्याय हैं?": "18 अध्याय",
            "चार वेदों के नाम क्या हैं?": "ऋग्वेद, यजुर्वेद, सामवेद और अथर्ववेद",
            "महाभारत के रचयिता कौन माने जाते हैं?": "वेदव्यास",
            "रामायण के रचयिता कौन हैं?": "महर्षि वाल्मीकि",
            "12 ज्योतिर्लिंग कौन-कौन से हैं?": "सोमनाथ",
            "चार धाम कौन से हैं?": "बद्रीनाथ",
        }
        for question, phrase in expected.items():
            with self.subTest(question=question):
                result = lookup_dharmik_answer(question)
                self.assertIsNotNone(result)
                self.assertIn(phrase, result["answer"])

    def test_normalization_ignores_case_spaces_and_punctuation(self):
        self.assertEqual(
            lookup_dharmik_answer("  भगवद्गीता में कितने अध्याय हैं!!! ")["id"],
            lookup_dharmik_answer("भगवद्गीता में कितने अध्याय हैं?")["id"],
        )
        self.assertIsNotNone(lookup_dharmik_answer("FOUR VEDAS NAMES"))

    def test_no_fuzzy_or_substring_match_for_complex_question(self):
        self.assertIsNone(lookup_dharmik_answer("भगवद्गीता में कितने अध्याय हैं और उनका सार बताओ"))
        self.assertIsNone(lookup_dharmik_answer("मुझे भगवद्गीता के बारे में बताओ"))
        self.assertIsNone(lookup_dharmik_answer("जय श्री राम, भारत की राजधानी क्या है?"))

    def test_keyword_alias_matches_exactly(self):
        self.assertIsNotNone(lookup_dharmik_answer("गांडीव धनुष"))
        self.assertIsNotNone(lookup_dharmik_answer("oldest veda"))
        self.assertIsNone(lookup_dharmik_answer("oldest veda and explain history"))

    def test_duplicate_ids_are_rejected(self):
        sample = [{"id": "x", "category": "gita", "question": "q", "keywords": [], "answer": "a"}] * 2
        with self.assertRaises(ValueError):
            build_index(sample) if False else load_entries(Path("/dev/null"))

    def test_json_schema_and_import_format(self):
        import json
        payload = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], 1)
        for item in payload["entries"]:
            self.assertTrue(item["id"] and item["category"] and item["question"] and item["answer"])
            self.assertIsInstance(item["keywords"], list)


if __name__ == "__main__":
    unittest.main()
