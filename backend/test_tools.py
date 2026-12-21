import unittest
from datetime import date
from backend.tools.registry import _safe_math, _datetime_tool, detect_tool_request, list_tools, format_datetime_reply, normalize_tool_input


class ToolRegistryTests(unittest.TestCase):
    def test_safe_basic_and_scientific_math(self):
        self.assertEqual(_safe_math("2 + 3 * 4"), 14)
        self.assertAlmostEqual(_safe_math("sqrt(81) + sin(pi / 2)"), 10)
        self.assertEqual(_safe_math("factorial(5)"), 120)

    def test_math_rejects_code_execution_and_unsafe_calls(self):
        for expression in ["__import__('os').system('id')", "open('x')", "2 ** 999999", "1 / 0"]:
            with self.assertRaises(Exception):
                _safe_math(expression)

    def test_malformed_math_returns_safe_value_error(self):
        for expression in ["2 +", "sqrt(-1)", "abs(2, 3)", "1 / 0"]:
            with self.assertRaises(ValueError):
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

    def test_hinglish_note_search_matches_hindi_meeting_note(self):
        from backend.tools.registry import filter_saved_items
        saved = [{"title": "सुबह की मीटिंग", "body": "कल सुबह 9 बजे मीटिंग है", "id": "note-1"},
                 {"title": "किराना", "body": "दूध लेना", "id": "note-2"}]
        self.assertEqual([x["id"] for x in filter_saved_items(saved, "Meri miting kab h")], ["note-1"])
        self.assertEqual([x["id"] for x in filter_saved_items(saved, "meri meeting kab hai")], ["note-1"])

    def test_search_action_formats_matching_saved_note_not_generic_update(self):
        from backend.tools.registry import filter_saved_items, format_saved_items_reply
        saved = [
            {"title": "सुबह की मीटिंग", "body": "कल सुबह 9 बजे मीटिंग है", "id": "note-1"},
            {"title": "किराना", "body": "दूध लेना", "id": "note-2"},
        ]
        for query in ("Meri miting kab h", "1. Meri miting kab h", "meri meeting kab hai"):
            matches = filter_saved_items(saved, query)
            reply = format_saved_items_reply(matches, "notes", "search")
            self.assertIn("आपके सेव नोट के अनुसार", reply)
            self.assertIn("कल सुबह 9 बजे मीटिंग है", reply)
            self.assertNotIn("आपका काम अपडेट कर दिया गया है", reply)
            self.assertNotIn("दूध लेना", reply)

    def test_reply_placeholder_sanitizer(self):
        from backend.tools.registry import sanitize_reply_placeholders
        self.assertEqual(sanitize_reply_placeholders("Arre [user_name] ji"), "Arre  ji")
        self.assertEqual(sanitize_reply_placeholders("Hello {name}!"), "Hello!")
        self.assertNotIn("[user_name]", sanitize_reply_placeholders("जी [user_name] जी"))

    def test_registry_is_toggleable(self):
        ids = {tool["id"] for tool in list_tools()}
        self.assertTrue({"datetime","calculator","wikipedia"}.issubset(ids))


    def test_registry_exposes_all_free_tools_with_ui_labels(self):
        tools = {tool["id"]: tool for tool in list_tools()}
        self.assertTrue({"datetime", "calculator", "wikipedia", "notes", "reminders"}.issubset(tools))
        self.assertEqual(tools["datetime"]["label"], "Tool: Date & Time (IST)")
        self.assertEqual(tools["calculator"]["label"], "Tool: Calculator")
        self.assertEqual(tools["notes"]["mode"], "account-d1")
        self.assertEqual(tools["reminders"]["mode"], "account-d1")

    def test_note_and_reminder_intents(self):
        self.assertEqual(detect_tool_request("मेरे नोट्स दिखाओ"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("Mere notes dikhao"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("notes dikhao"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("notes batao"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("show my notes"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("Meri miting kab h")[0], "google_calendar")
        self.assertEqual(detect_tool_request("Meri miting kab h")[1]["action"], "list")
        self.assertEqual(detect_tool_request("meri meeting kab hai")[0], "google_calendar")
        self.assertEqual(detect_tool_request("kal kya hai")[0], "reminders")
        self.assertEqual(detect_tool_request("find my notes")[1]["action"], "search")
        note = detect_tool_request("नोट लिखो किराने का सामान लेना")
        self.assertEqual(note[0], "notes")
        self.assertIn("किराने का सामान लेना", note[1]["title"])
        reminder = detect_tool_request("रिमाइंडर लगाओ बिजली का बिल भरना")
        self.assertEqual(reminder[0], "reminders")
        self.assertEqual(reminder[1]["action"], "create")
        self.assertEqual(detect_tool_request("मेरे रिमाइंडर दिखाओ"), ("reminders", {"action": "list"}))

    def test_reminder_understands_tomorrow_due_date(self):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        result = detect_tool_request("कल रिमाइंडर लगाओ बिजली का बिल भरना")
        expected = (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()
        self.assertEqual(result[0], "reminders")
        self.assertEqual(result[1]["due_at"], expected)
        self.assertIn("बिजली का बिल भरना", result[1]["title"])

    def test_delete_intent_requires_explicit_second_confirmation(self):
        item_id = "12345678-1234-1234-1234-123456789012"
        first = detect_tool_request("नोट हटाओ " + item_id)
        self.assertEqual(first[1]["action"], "delete")
        self.assertFalse(first[1]["confirmed"])
        second = detect_tool_request("हाँ, पुष्टि नोट हटाओ " + item_id)
        self.assertTrue(second[1]["confirmed"])

    def test_reminder_delete_and_complete_intents(self):
        item_id = "12345678-1234-1234-1234-123456789012"
        delete = detect_tool_request("रिमाइंडर हटाओ " + item_id)
        self.assertEqual(delete[0], "reminders")
        self.assertEqual(delete[1]["action"], "delete")
        complete = detect_tool_request("रिमाइंडर पूरा करो " + item_id)
        self.assertEqual(complete[1]["action"], "complete")
        self.assertEqual(complete[1]["id"], item_id)

    def test_tomorrow_date_intent(self):
        result = detect_tool_request("कल क्या date है")
        self.assertEqual(result[0], "datetime")
        self.assertEqual(result[1]["days"], 1)


    def test_google_intent_priority_and_hindi_hinglish_variants(self):
        cases = [
            ("मेरा लास्ट मेल पढ़ो एक बार और मुझे उसकी समरी दो", "gmail", "list"),
            ("मेरा latest mail पढ़ो", "gmail", "list"),
            ("आज मेरा क्या schedule है?", "google_calendar", "list"),
            ("आने वाले 7 दिनों के events दिखाओ।", "google_calendar", "list"),
            ("show my calendar events next 7 days", "google_calendar", "list"),
        ]
        for message, expected_tool, expected_action in cases:
            with self.subTest(message=message):
                result = detect_tool_request(message)
                self.assertEqual(result[0], expected_tool)
                self.assertEqual(result[1]["action"], expected_action)
        self.assertEqual(detect_tool_request("आने वाले 7 दिनों के events दिखाओ।")[1]["days"], 7)

    def test_google_intent_quote_normalization(self):
        variants = [
            '"आज मेरा क्या schedule है?"',
            "'आज मेरा क्या schedule है?'",
            "“आज मेरा क्या schedule है?”",
            "‘आज मेरा क्या schedule है?’",
        ]
        for message in variants:
            with self.subTest(message=message):
                self.assertEqual(detect_tool_request(message)[0], "google_calendar")
        self.assertEqual(normalize_tool_input("\"'आज मेरा क्या schedule है?'\""), "आज मेरा क्या schedule है?")

    def test_calendar_create_requires_confirmation_and_parses_tomorrow_10am(self):
        result = detect_tool_request("कल सुबह 10 बजे मीटिंग का event बनाओ।")
        self.assertEqual(result[0], "google_calendar")
        self.assertEqual(result[1]["action"], "create")
        self.assertFalse(result[1]["confirmed"])
        self.assertEqual(result[1]["event"]["start"]["dateTime"][11:16], "10:00")
        self.assertEqual(result[1]["event"]["timeZone"], "Asia/Kolkata")

    def test_calendar_duration_followup_updates_same_pending_preview(self):
        from backend.tools.registry import parse_calendar_duration_followup, update_calendar_event_duration
        self.assertEqual(parse_calendar_duration_followup("3 ghante chalegi miting"),3)
        self.assertEqual(parse_calendar_duration_followup("मीटिंग 3 घंटे चलेगी"),3)
        self.assertIsNone(parse_calendar_duration_followup("3 ghante kaam karna hai"))
        event={"summary":"मीटिंग","start":{"dateTime":"2026-12-22T10:00:00+05:30"},"end":{"dateTime":"2026-12-22T11:00:00+05:30"},"timeZone":"Asia/Kolkata"}
        updated=update_calendar_event_duration(event,3)
        self.assertEqual(updated["start"]["dateTime"],"2026-12-22T10:00:00+05:30")
        self.assertEqual(updated["end"]["dateTime"],"2026-12-22T13:00:00+05:30")
        self.assertEqual(event["end"]["dateTime"],"2026-12-22T11:00:00+05:30")
        self.assertEqual(detect_tool_request("3 ghante chalegi miting")[1],{"action":"update_pending","duration_hours":3})

    def test_notes_remain_notes_when_explicitly_requested(self):
        self.assertEqual(detect_tool_request("मेरे नोट्स दिखाओ"), ("notes", {"action": "list"}))
        self.assertEqual(detect_tool_request("Mere notes dikhao"), ("notes", {"action": "list"}))


if __name__ == "__main__":
    unittest.main()
