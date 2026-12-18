import unittest
from backend.rg_workflows import build_workflow

class WorkflowTests(unittest.TestCase):
    def test_coding_and_testing_use_software_change_pipeline(self):
        workflow = build_workflow(["coding", "webapp_testing", "planning"])
        self.assertEqual(workflow["id"], "software_change")
        stage_ids = [stage["id"] for stage in workflow["stages"]]
        self.assertEqual(stage_ids, ["inspect", "plan", "implement", "test", "report"])

    def test_documents_use_document_pipeline(self):
        workflow = build_workflow(["documents"])
        self.assertEqual(workflow["id"], "document")
        self.assertIn("validate", [stage["id"] for stage in workflow["stages"]])

    def test_unknown_skill_uses_general_pipeline(self):
        self.assertEqual(build_workflow([])["id"], "general")

if __name__ == "__main__":
    unittest.main()
