import os, tempfile, unittest
from unittest.mock import AsyncMock, patch
from cryptography.fernet import Fernet
from backend.integrations.google_oauth import GoogleOAuthService, OAuthStateError, SCOPES

class GoogleOAuthTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.NamedTemporaryFile(delete=False); self.tmp.close()
        self.env=patch.dict(os.environ,{
            "GOOGLE_OAUTH_CLIENT_ID":"test-client","GOOGLE_OAUTH_CLIENT_SECRET":"test-secret",
            "GOOGLE_OAUTH_REDIRECT_URI":"https://staging.example/api/integrations/google/callback",
            "RG_OAUTH_STATE_SECRET":"test-state-secret","RG_OAUTH_ENCRYPTION_KEY":Fernet.generate_key().decode()
        }); self.env.start(); self.service=GoogleOAuthService(self.tmp.name)
    def tearDown(self):
        self.env.stop(); os.unlink(self.tmp.name)
    def test_state_is_signed_and_owner_scoped(self):
        state=self.service.make_state("owner-a",now=1000)
        self.assertEqual(self.service.read_state(state,now=1100),"owner-a")
        with self.assertRaises(OAuthStateError): self.service.read_state(state+"x",now=1100)
    def test_state_expires(self):
        state=self.service.make_state("owner-a",now=1000)
        with self.assertRaises(OAuthStateError): self.service.read_state(state,now=1701)
    def test_tokens_are_encrypted_and_owner_scoped(self):
        self.service.save_tokens("owner-a",{"access_token":"secret-token","refresh_token":"refresh"})
        self.assertEqual(self.service.load_tokens("owner-a")["access_token"],"secret-token")
        self.assertIsNone(self.service.load_tokens("owner-b"))
        with open(self.tmp.name,"rb") as f: self.assertNotIn(b"secret-token",f.read())
    def test_disconnect_removes_only_selected_owner(self):
        self.service.save_tokens("owner-a",{"access_token":"a"}); self.service.save_tokens("owner-b",{"access_token":"b"})
        self.service.disconnect("owner-a")
        self.assertIsNone(self.service.load_tokens("owner-a")); self.assertEqual(self.service.load_tokens("owner-b")["access_token"],"b")
    def test_scopes_are_read_and_draft_only_for_gmail(self):
        self.assertIn("https://www.googleapis.com/auth/gmail.readonly",SCOPES)
        self.assertIn("https://www.googleapis.com/auth/gmail.compose",SCOPES)
        self.assertNotIn("https://www.googleapis.com/auth/gmail.send",SCOPES)

class CalendarConfirmationTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_requires_confirmation_before_api_call(self):
        service=GoogleOAuthService(":memory:")
        service._request=AsyncMock()
        with self.assertRaises(PermissionError):
            await service.create_event(owner_id="owner",event={"summary":"Meeting","start":{},"end":{}},confirmed=False)
        service._request.assert_not_awaited()
    async def test_confirmed_event_calls_google_api(self):
        service=GoogleOAuthService(":memory:"); service._request=AsyncMock(return_value={"id":"event-1"})
        result=await service.create_event(owner_id="owner",event={"summary":"Meeting","start":{},"end":{}},confirmed=True)
        self.assertEqual(result["id"],"event-1"); service._request.assert_awaited_once()
