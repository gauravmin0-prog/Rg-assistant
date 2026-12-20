import tempfile
import unittest
from pathlib import Path

from backend.universal_qa import (
    init_auto_cache,
    is_public_cache_eligible,
    lookup_auto_cache,
    normalize_universal_question,
    save_auto_cache,
)


class UniversalQuestionTests(unittest.TestCase):
    def test_wrappers_and_deity_aliases_converge(self):
        self.assertEqual(normalize_universal_question("Who is Bholenath?"), "shiv")
        self.assertEqual(normalize_universal_question("Mahakal ke baare mein batao"), "shiv")
        self.assertEqual(normalize_universal_question("Please tell me who is Kanha"), "krishna")
        self.assertEqual(normalize_universal_question("Madhav kya hota hai?"), "krishna")

    def test_place_aliases_converge_and_intent_is_preserved(self):
        self.assertEqual(normalize_universal_question("Kashi kya hai?"), "varanasi")
        self.assertEqual(normalize_universal_question("Banaras"), "varanasi")
        self.assertNotEqual(normalize_universal_question("Krishna history"), normalize_universal_question("Krishna teachings"))

    def test_first_public_question_is_generated_once_then_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "rg-test.db")
            init_auto_cache(db)
            calls = []
            question = "What is photosynthesis?"
            cached = lookup_auto_cache(db, question)
            if cached is None:
                calls.append("groq")
                answer = "Photosynthesis is the process by which plants convert light into chemical energy."
                self.assertTrue(save_auto_cache(db, question, answer))
            self.assertEqual(lookup_auto_cache(db, "Please explain photosynthesis!"),
                             "Photosynthesis is the process by which plants convert light into chemical energy.")
            self.assertEqual(len(calls), 1)
            self.assertEqual(lookup_auto_cache(db, "What is photosynthesis?"),
                             "Photosynthesis is the process by which plants convert light into chemical energy.")

    def test_personal_and_private_questions_are_never_cached(self):
        blocked = [
            "Mere papa ka naam kya hai?",
            "What is my account password?",
            "Mujhe mera account balance batao",
            "Main kaun hoon?",
            "Tell me my family details",
            "What is your name?",
        ]
        for question in blocked:
            with self.subTest(question=question):
                self.assertFalse(is_public_cache_eligible(question))
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "rg-test.db")
            init_auto_cache(db)
            self.assertFalse(save_auto_cache(db, "Mere papa ka naam kya hai?", "private answer"))
            self.assertIsNone(lookup_auto_cache(db, "Mere papa ka naam kya hai?"))

    def test_live_or_transactional_questions_are_not_cached(self):
        for question in ("What is the weather today?", "Latest stock price", "Book a hotel near me"):
            with self.subTest(question=question):
                self.assertFalse(is_public_cache_eligible(question))


if __name__ == "__main__":
    unittest.main()
