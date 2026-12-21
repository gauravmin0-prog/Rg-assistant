import os, tempfile, unittest
from unittest.mock import AsyncMock, patch, patch
from cryptography.fernet import Fernet
from backend.integrations.google_oauth import GoogleOAuthService, OAuthStateError, SCOPES

class GoogleOAuthTests(unittest.IsolatedAsyncioTestCase):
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
        owner, verifier = self.service.read_state(state,now=1100)
        self.assertEqual(owner,"owner-a"); self.assertTrue(verifier)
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


    async def test_persistent_google_tokens_round_trip_encrypted_payload(self):
        service = self.service
        captured = {}
        async def request(method, owner_id, payload=None):
            self.assertEqual(owner_id, "owner-a")
            if method == "PUT":
                captured["encrypted"] = payload["encrypted_payload"]
                return {"ok": True, "verified": True}
            if method == "GET":
                return {"encrypted_payload": captured.get("encrypted")}
            if method == "DELETE":
                captured.clear()
                return {"connected": False, "verified": True}
        service._persistent_tokens_request = AsyncMock(side_effect=request)
        await service.save_tokens_persistent("owner-a", {"access_token":"persist-access","refresh_token":"persist-refresh","expires_in":3600}, now=1000)
        self.assertNotIn("persist-access", captured["encrypted"])
        restored = await service.load_tokens_persistent("owner-a")
        self.assertEqual(restored["access_token"], "persist-access")
        self.assertEqual(restored["refresh_token"], "persist-refresh")
        await service.disconnect_persistent("owner-a")
        self.assertIsNone(await service.load_tokens_persistent("owner-a"))

    async def test_mocked_oauth_code_exchange_stores_credentials_without_returning_them(self):
        class Response:
            def raise_for_status(self): pass
            def json(self): return {"access_token":"mock-access","refresh_token":"mock-refresh","expires_in":3600}
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return False
            async def post(self,*args,**kwargs): return Response()
        self.service._persistent_tokens_request = AsyncMock(return_value={"ok":True,"verified":True})
        with patch("backend.integrations.google_oauth.httpx.AsyncClient",return_value=Client()):
            state=self.service.make_state("owner-a")
            owner, verifier=self.service.read_state(state)
            result=await self.service.exchange_code("mock-code",owner,verifier)
        self.assertEqual(result,{"connected":True,"provider":"google"})
        self.service._persistent_tokens_request.assert_awaited_with("PUT","owner-a",unittest.mock.ANY)
        self.assertNotIn("access_token",result)


    async def test_gmail_full_message_body_is_retrieved_and_decoded(self):
        import base64
        body = base64.urlsafe_b64encode("यह वास्तविक ईमेल बॉडी है।".encode()).decode().rstrip("=")
        service = GoogleOAuthService(":memory:")
        service._request = AsyncMock(return_value={
            "id": "msg-body-1", "threadId": "thread-1", "snippet": "snippet",
            "payload": {"mimeType": "text/plain", "headers": [
                {"name": "From", "value": "sender@example.com"},
                {"name": "Subject", "value": "Actual body test"},
                {"name": "Date", "value": "Mon, 21 Dec 2026 10:00:00 +0530"},
            ], "body": {"data": body}}
        })
        result = await service.get_message(owner_id="owner-a", message_id="msg-body-1")
        self.assertIn("यह वास्तविक ईमेल बॉडी है।", result["body"])
        self.assertEqual(result["subject"], "Actual body test")
        self.assertEqual(service._request.await_args.kwargs["params"]["format"], "full")

    def test_gmail_decodes_nested_plain_and_html_mime_parts(self):
        import base64
        enc=lambda value: base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
        payload={"mimeType":"multipart/alternative","parts":[
            {"mimeType":"text/html","body":{"data":enc("<html><head><style>hidden</style></head><body><p>नमस्ते &amp; स्वागत</p></body></html>")}},
            {"mimeType":"multipart/related","parts":[{"mimeType":"text/plain","headers":[{"name":"Content-Type","value":"text/plain; charset=UTF-8"}],"body":{"data":enc("साफ़ plain text ईमेल।")}}]}
        ]}
        self.assertEqual(GoogleOAuthService._extract_message_body(payload),"साफ़ plain text ईमेल।")

    def test_gmail_html_fallback_strips_markup_and_decodes_entities(self):
        import base64
        encoded=base64.urlsafe_b64encode("<html><body><h2>नमस्ते</h2><p>आपका &amp; हमारा अपडेट</p></body></html>".encode()).decode().rstrip("=")
        result=GoogleOAuthService._extract_message_body({"mimeType":"text/html","body":{"data":encoded}})
        self.assertIn("नमस्ते",result); self.assertIn("आपका & हमारा अपडेट",result); self.assertNotIn("<p>",result)

    async def test_gmail_fetches_large_text_attachment_body(self):
        import base64
        encoded=base64.urlsafe_b64encode("यह attachment में रखा पूरा मेल है।".encode()).decode().rstrip("=")
        service=GoogleOAuthService(":memory:")
        service._request=AsyncMock(side_effect=[
            {"id":"msg-attach","payload":{"mimeType":"text/plain","body":{"attachmentId":"att-1"},"headers":[{"name":"Subject","value":"Attachment body"}]}},
            {"data":encoded}
        ])
        result=await service.get_message(owner_id="owner-a",message_id="msg-attach")
        self.assertIn("यह attachment में रखा पूरा मेल है।",result["body"])
        self.assertIn("/attachments/att-1",service._request.await_args_list[1].args[2])

    async def test_gmail_reply_creates_draft_endpoint_only(self):
        service=GoogleOAuthService(":memory:")
        service._request=AsyncMock(side_effect=[
            {"id":"msg-1","threadId":"thread-1","payload":{"headers":[{"name":"From","value":"friend@example.com"},{"name":"Subject","value":"Hello"}]}},
            {"id":"draft-1"}
        ])
        result=await service.create_reply_draft(owner_id="owner-a",message_id="msg-1",body="Namaste")
        self.assertEqual(result["id"],"draft-1")
        self.assertEqual(service._request.await_args_list[-1].args[1],"POST")
        self.assertIn("/drafts",service._request.await_args_list[-1].args[2])
        self.assertNotIn("/send",service._request.await_args_list[-1].args[2])

class CalendarConfirmationTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_requires_confirmation_before_api_call(self):
        service=GoogleOAuthService(":memory:")
        service._request=AsyncMock()
        with self.assertRaises(PermissionError):
            await service.create_event(owner_id="owner",event={"summary":"Meeting","start":{"dateTime":"2026-12-22T10:00:00+05:30"},"end":{"dateTime":"2026-12-22T11:00:00+05:30"}},confirmed=False)
        service._request.assert_not_awaited()
    async def test_confirmed_event_calls_google_api(self):
        service=GoogleOAuthService(":memory:"); service._request=AsyncMock(return_value={"id":"event-1"})
        result=await service.create_event(owner_id="owner",event={"summary":"Meeting","start":{"dateTime":"2026-12-22T10:00:00+05:30"},"end":{"dateTime":"2026-12-22T11:00:00+05:30"}},confirmed=True)
        self.assertEqual(result["id"],"event-1"); service._request.assert_awaited_once()
