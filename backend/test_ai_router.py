import os
import time
import unittest
from unittest.mock import patch

import httpx

from backend import ai_router


class RouterTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        ai_router.cooldown_until.clear()
        ai_router.last_error.update({"groq": None, "gemini": None})
        ai_router.last_success.update({"groq": None, "gemini": None})

    async def test_groq_success_reports_provider_and_model(self):
        def handler(request):
            return httpx.Response(200, json={
                "model": "test-groq-model",
                "choices": [{"message": {"content": "Namaste"}}],
                "usage": {"total_tokens": 7},
            })
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client, patch.dict(
            os.environ, {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        ):
            result = await ai_router.get_ai_response([{"role": "user", "content": "hi"}], client)
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(result["reply"], "Namaste")
        self.assertFalse(result["fallback"])

    async def test_rate_limited_groq_falls_back_to_gemini(self):
        calls = []
        def handler(request):
            calls.append(request.url.host)
            if request.url.host == "api.groq.com":
                return httpx.Response(429, headers={"Retry-After": "45"})
            return httpx.Response(200, json={
                "model": "test-gemini-model",
                "choices": [{"message": {"content": "Gemini reply"}}],
            })
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client, patch.dict(
            os.environ, {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        ):
            result = await ai_router.get_ai_response([{"role": "user", "content": "hi"}], client)
        self.assertEqual(result["provider"], "gemini")
        self.assertIn("api.groq.com", calls)
        self.assertGreater(ai_router.cooldown_until["groq"], time.monotonic())
        self.assertEqual(ai_router.last_error["groq"], "rate_limited")

    async def test_no_configured_providers_returns_safe_fallback(self):
        with patch.dict(os.environ, {"LLM_API_KEY": "", "GEMINI_API_KEY": ""}, clear=False):
            result = await ai_router.get_ai_response([])
        self.assertTrue(result["fallback"])
        self.assertIsNone(result["provider"])

    async def test_groq_cooldown_skips_to_gemini(self):
        calls = []
        ai_router.cooldown_until["groq"] = time.monotonic() + 120
        def handler(request):
            calls.append(request.url.host)
            return httpx.Response(200, json={
                "choices": [{"message": {"content": "ok"}}]
            })
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client, patch.dict(
            os.environ, {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        ):
            result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(calls, ["generativelanguage.googleapis.com"])


if __name__ == "__main__":
    unittest.main()
