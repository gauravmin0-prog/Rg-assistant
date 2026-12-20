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

    async def test_claim_model_has_no_user_id_override(self):
        claim = main.IdentityClaimIn(code="0123456789ABCDEF")
        self.assertFalse(hasattr(claim, "user_id"))


if __name__ == "__main__":
    unittest.main()
