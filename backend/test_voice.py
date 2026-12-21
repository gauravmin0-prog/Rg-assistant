import os
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from starlette.requests import Request
from backend.main import SpeechIn, allow_elevenlabs_request, elevenlabs_is_enabled, speech, _elevenlabs_request_times


class ElevenLabsOptInTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        _elevenlabs_request_times.clear()

    def test_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(elevenlabs_is_enabled())

    def test_explicit_true_values(self):
        for value in ("1", "true", "YES", "on"):
            with self.subTest(value=value), patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED": value}):
                self.assertTrue(elevenlabs_is_enabled())

    def test_false_values_stay_disabled(self):
        for value in ("", "false", "0", "no"):
            with self.subTest(value=value), patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED": value}):
                self.assertFalse(elevenlabs_is_enabled())

    def test_rate_limit_is_per_account_and_expires(self):
        for n in range(8):
            self.assertTrue(allow_elevenlabs_request("account-a", now=100+n))
        self.assertFalse(allow_elevenlabs_request("account-a", now=108))
        self.assertTrue(allow_elevenlabs_request("account-b", now=108))
        self.assertTrue(allow_elevenlabs_request("account-a", now=161))

    @staticmethod
    def request():
        return Request({"type":"http","method":"POST","path":"/api/speech","headers":[],"query_string":b"","server":("test",80),"client":("127.0.0.1",1),"scheme":"http"})

    async def test_speech_requires_authenticated_account(self):
        with patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED":"true","ELEVENLABS_API_KEY":"key","ELEVENLABS_VOICE_ID":"voice"}), patch("backend.main._verified_identity_account_owner", side_effect=HTTPException(401,"login required")):
            with self.assertRaises(HTTPException) as caught:
                await speech(SpeechIn(text="नमस्ते"), self.request())
        self.assertEqual(caught.exception.status_code, 401)

    async def test_speech_rejects_overlong_text_before_upstream_call(self):
        with patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED":"true","ELEVENLABS_API_KEY":"key","ELEVENLABS_VOICE_ID":"voice"}), patch("backend.main._verified_identity_account_owner", return_value="account-a"):
            with self.assertRaises(HTTPException) as caught:
                await speech(SpeechIn(text="x"*2501), self.request())
        self.assertEqual(caught.exception.status_code, 413)

    async def test_speech_rate_limit_blocks_request(self):
        with patch.dict(os.environ, {"RG_ELEVENLABS_ENABLED":"true","ELEVENLABS_API_KEY":"key","ELEVENLABS_VOICE_ID":"voice"}), patch("backend.main._verified_identity_account_owner", return_value="account-a"), patch("backend.main.allow_elevenlabs_request", return_value=False):
            with self.assertRaises(HTTPException) as caught:
                await speech(SpeechIn(text="नमस्ते"), self.request())
        self.assertEqual(caught.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()
