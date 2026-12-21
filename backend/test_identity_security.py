import unittest
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from backend import main


class IdentitySessionSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_link_code_requires_authenticated_cookie(self):
        request = type("RequestStub", (), {"cookies": {}, "headers": {}})()
        with self.assertRaises(HTTPException) as raised:
            await main._verified_identity_account_owner(request)
        self.assertEqual(raised.exception.status_code, 401)

    async def test_account_owner_is_derived_from_verified_session_not_body(self):
        request = type("RequestStub", (), {
            "cookies": {"rg_session": "a" * 64}, "headers": {"origin": "https://rg-assistant-web-staging.onrender.com"}
        })()
        with patch.object(main, "_account_worker", new=AsyncMock(return_value={
            "user": {"id": "verified-account-123", "email": "verified@example.test"}
        })) as account_worker:
            owner = await main._verified_identity_account_owner(request)
        account_worker.assert_awaited_once_with("/account/me", "GET", session_token="a" * 64)
        self.assertEqual(owner, main._memory_owner_id("rg-account-verified-account-123"))


    async def test_graph_requires_authenticated_account_session(self):
        from starlette.requests import Request
        request = Request({"type": "http", "method": "GET", "path": "/api/graph",
                           "headers": [(b"origin", b"https://rg-assistant-web-staging.onrender.com")],
                           "query_string": b"user_id=attacker", "server": ("test", 80),
                           "scheme": "http", "client": ("test", 1), "root_path": ""})
        with patch.object(main, "_verified_identity_account_owner", new=AsyncMock(
            side_effect=HTTPException(401, "Authenticated account identity unavailable")
        )):
            with self.assertRaises(HTTPException) as raised:
                await main.get_knowledge_graph(request)
        self.assertEqual(raised.exception.status_code, 401)

    async def test_graph_owner_comes_from_verified_session_not_query_parameter(self):
        from starlette.requests import Request
        request = Request({"type": "http", "method": "GET", "path": "/api/graph",
                           "headers": [(b"origin", b"https://rg-assistant-web-staging.onrender.com")],
                           "query_string": b"user_id=attacker", "server": ("test", 80),
                           "scheme": "http", "client": ("test", 1), "root_path": ""})
        expected_owner = main._memory_owner_id("rg-account-verified-account-123")
        graph = {"entities": [{"id": "own-entity"}], "relations": []}
        with patch.object(main, "_verified_identity_account_owner", new=AsyncMock(return_value=expected_owner)) as verified, \
             patch.object(main, "cloudflare_graph_request", new=AsyncMock(return_value=graph)) as graph_request:
            result = await main.get_knowledge_graph(request)
        verified.assert_awaited_once_with(request)
        graph_request.assert_awaited_once_with("/graph", expected_owner)
        self.assertEqual(result, graph)

    async def test_claim_model_has_no_user_id_override(self):
        claim = main.IdentityClaimIn(code="0123456789ABCDEF")
        self.assertFalse(hasattr(claim, "user_id"))


if __name__ == "__main__":
    unittest.main()


class PasswordResetProxyTests(unittest.IsolatedAsyncioTestCase):
    async def test_password_reset_request_is_forwarded_without_session(self):
        from starlette.requests import Request
        request = Request({"type":"http","method":"POST","path":"/api/auth/password-reset/request","headers":[(b"origin",b"https://rg-assistant-web-staging.onrender.com")]})
        body = main.PasswordResetRequestIn(email="gauravmin0@gmail.com")
        expected = {"ok":True,"message":"If account exists, reset link sent"}
        with patch.object(main,"_account_worker",new=AsyncMock(return_value=expected)) as worker:
            result = await main.account_password_reset_request(body,request)
        worker.assert_awaited_once_with("/account/password-reset/request","POST",payload={"email":"gauravmin0@gmail.com"})
        self.assertEqual(result,expected)

    async def test_password_reset_confirm_requires_strong_password_and_token(self):
        from starlette.requests import Request
        request = Request({"type":"http","method":"POST","path":"/api/auth/password-reset/confirm","headers":[(b"origin",b"https://rg-assistant-web-staging.onrender.com")]})
        with self.assertRaises(HTTPException):
            await main.account_password_reset_confirm(main.PasswordResetConfirmIn(token="bad",password="short"),request)
