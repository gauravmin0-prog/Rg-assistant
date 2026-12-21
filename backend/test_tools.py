import unittest
from datetime import date
from backend.tools.registry import _safe_math, _datetime_tool, detect_tool_request, list_tools, format_datetime_reply


class ToolRegistryTests(unittest.TestCase):
    def test_safe_basic_and_scientific_math(self):
        self.assertEqual(_safe_math("2 + 3 * 4"), 14)
        self.assertAlmostEqual(_safe_math("sqrt(81) + sin(pi / 2)"), 10)
        self.assertEqual(_safe_math("factorial(5)"), 120)

    def test_math_rejects_code_execution_and_unsafe_calls(self):
        for expression in ["__import__('os').system('id')", "open('x')", "2 ** 999999", "1 / 0"]:
            with self.assertRaises(Exception):
                _safe_math(expression)

    def test_ist_datetime_has_timezone_and_day(self):
        result = _datetime_tool("now")
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertIn("T", result["iso"])
        self.assertTrue(result["day"])

    def test_date_calculation(self):
        result = _datetime_tool("add_days", value="2026-12-21", days=1)
        self.assertEqual(result["date"], "2026-12-22")
        self.assertEqual(result["day"], "Tuesday")
        self.assertIn("मंगलवार", format_datetime_reply(result, "add_days"))
        self.assertIn("2026-12-22", format_datetime_reply(result, "add_days"))

    def test_intent_detection(self):
        self.assertEqual(detect_tool_request("आज की तारीख क्या है")[0], "datetime")
        self.assertEqual(detect_tool_request("आज क्या date है")[0], "datetime")
        self.assertEqual(detect_tool_request("aaj kya date hai")[0], "datetime")
        self.assertEqual(detect_tool_request("कल कौन सा दिन होगा")[1]["days"], 1)
        self.assertEqual(detect_tool_request("Wikipedia पर चंद्रयान 3 की जानकारी खोजो")[1]["query"], "चंद्रयान 3")

    def test_registry_is_toggleable(self):
        ids = {tool["id"] for tool in list_tools()}
        self.assertTrue({"datetime","calculator","wikipedia"}.issubset(ids))


if __name__ == "__main__":
    unittest.main()
