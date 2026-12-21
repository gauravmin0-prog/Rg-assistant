import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from starlette.requests import Request

from backend.main import _execute_account_action


def _request():
    return Request({
        "type": "http", "http_version": "1.1", "method": "POST", "scheme": "https",
        "path": "/api/tools/execute", "raw_path": b"/api/tools/execute", "query_string": b"",
        "headers": [(b"cookie", b"rg_session=" + b"a" * 64)],
        "server": ("test", 443), "client": ("127.0.0.1", 1234),
    })


class AccountToolActionTests(unittest.IsolatedAsyncioTestCase):
    async def test_note_create_is_forwarded_to_account_scoped_d1(self):
        with patch("backend.main._account_worker", new=AsyncMock(return_value={"ok": True, "id": "note-1"})) as worker:
            result = await _execute_account_action(
                "notes", {"action": "create", "title": "Groceries", "body": "Milk"}, _request()
            )
        self.assertTrue(result["ok"])
        worker.assert_awaited_once_with(
            "/account/notes", "POST",
            payload={"title": "Groceries", "body": "Milk"}, session_token="a" * 64
        )

    async def test_note_list_uses_authenticated_account_session(self):
        with patch("backend.main._account_worker", new=AsyncMock(return_value={"notes": []})) as worker:
            result = await _execute_account_action("notes", {"action": "list"}, _request())
        self.assertEqual(result, {"notes": []})
        worker.assert_awaited_once_with("/account/notes", "GET", session_token="a" * 64)

    async def test_note_delete_requires_explicit_confirmation(self):
        with patch("backend.main._account_worker", new=AsyncMock()) as worker:
            with self.assertRaises(HTTPException) as raised:
                await _execute_account_action(
                    "notes", {"action": "delete", "id": "note-1", "confirmed": False}, _request()
                )
        self.assertEqual(raised.exception.status_code, 409)
        worker.assert_not_awaited()

    async def test_confirmed_reminder_delete_is_forwarded(self):
        with patch("backend.main._account_worker", new=AsyncMock(return_value={"ok": True, "deleted": True})) as worker:
            result = await _execute_account_action(
                "reminders", {"action": "delete", "id": "rem-1", "confirmed": True}, _request()
            )
        self.assertTrue(result["deleted"])
        worker.assert_awaited_once_with(
            "/account/reminders/rem-1", "DELETE",
            payload={"confirmed": True}, session_token="a" * 64
        )


if __name__ == "__main__":
    unittest.main()
