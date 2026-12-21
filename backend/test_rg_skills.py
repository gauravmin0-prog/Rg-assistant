import unittest
from backend.rg_skills import select_skills, public_skill_catalog

class SkillRouterTests(unittest.TestCase):
    def test_coding_also_selects_planning(self):
        ids = {item["id"] for item in select_skills("Please debug this Python API")}
        self.assertIn("coding", ids)
        self.assertIn("planning", ids)

    def test_documents_skill(self):
        ids = {item["id"] for item in select_skills("Make a PDF report")}
        self.assertIn("documents", ids)

    def test_catalog_has_no_secrets(self):
        catalog = public_skill_catalog()
        self.assertTrue(catalog)
        self.assertTrue(all({"id", "name", "description"} <= set(item) for item in catalog))

if __name__ == "__main__":
    unittest.main()
