import os
import time
import unittest
from unittest.mock import patch

import httpx

from backend import ai_router


class RouterTests(unittest.IsolatedAsyncioTestCase):
    def test_chat_api_imports_and_calls_the_new_router(self):
        import inspect
        from backend import main as api_main

        self.assertIs(api_main.get_ai_response, ai_router.get_ai_response)
        chat_source = inspect.getsource(api_main.chat)
        self.assertIn("get_ai_response(model_messages, preferred_provider=preferred_provider)", chat_source)
        self.assertIn('preferred_provider = "groq"', chat_source)

    def setUp(self):
        ai_router.cooldown_until.clear()
        for name in ai_router.PROVIDER_ORDER:
            ai_router.last_error[name] = None
            ai_router.last_success[name] = None

    async def test_groq_success_reports_provider_and_model(self):
        def handler(request):
            return httpx.Response(200, json={
                "model": "test-groq-model",
                "choices": [{"message": {"content": "Namaste"}}],
                "usage": {"total_tokens": 7},
            })
        env = {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([{"role": "user", "content": "hi"}], client)
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(result["reply"], "Namaste")
        self.assertFalse(result["fallback"])

    async def test_provider_request_allows_2048_output_tokens(self):
        captured = {}
        def handler(request):
            captured.update(__import__("json").loads(request.content))
            return httpx.Response(200, json={
                "model": "test-groq-model",
                "choices": [{"message": {"content": "Long answer"}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
            })
        with patch.dict(os.environ, {"LLM_API_KEY": "test-groq"}, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([{"role": "user", "content": "write a detailed article"}], client)
        self.assertEqual(captured["max_tokens"], 2048)
        self.assertEqual(result["provider"], "groq")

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
        env = {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([{"role": "user", "content": "hi"}], client)
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(calls, ["api.groq.com", "generativelanguage.googleapis.com"])
        self.assertGreater(ai_router.cooldown_until["groq"], time.monotonic())
        self.assertEqual(ai_router.last_error["groq"], "rate_limited")

    async def test_preferred_gemini_is_tried_before_groq(self):
        calls = []
        def handler(request):
            calls.append(request.url.host)
            return httpx.Response(200, json={"model": "preferred", "choices": [{"message": {"content": "ok"}}]})
        env = {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client, preferred_provider="gemini")
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(calls, ["generativelanguage.googleapis.com"])

    async def test_no_configured_providers_returns_safe_fallback(self):
        with patch.dict(os.environ, {}, clear=True):
            result = await ai_router.get_ai_response([])
        self.assertTrue(result["fallback"])
        self.assertIsNone(result["provider"])

    async def test_groq_cooldown_skips_to_gemini(self):
        calls = []
        ai_router.cooldown_until["groq"] = time.monotonic() + 120
        def handler(request):
            calls.append(request.url.host)
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        env = {"LLM_API_KEY": "test-groq", "GEMINI_API_KEY": "test-gemini"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(calls, ["generativelanguage.googleapis.com"])

    async def test_cerebras_is_used_after_groq_and_gemini_fail(self):
        calls = []
        def handler(request):
            calls.append(request.url.host)
            if request.url.host in ("api.groq.com", "generativelanguage.googleapis.com"):
                return httpx.Response(429)
            return httpx.Response(200, json={"choices": [{"message": {"content": "Cerebras reply"}}]})
        env = {
            "LLM_API_KEY": "groq", "GEMINI_API_KEY": "gemini",
            "CEREBRAS_API_KEY": "cerebras",
        }
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "cerebras")
        self.assertEqual(calls, ["api.groq.com", "generativelanguage.googleapis.com", "api.cerebras.ai"])

    async def test_openrouter_only_accepts_free_model_suffix(self):
        env = {
            "OPENROUTER_API_KEY": "router-key",
            "OPENROUTER_FREE_MODEL": "provider/model",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertNotIn("openrouter", [p["name"] for p in ai_router._provider_configs()])
        env["OPENROUTER_FREE_MODEL"] = "provider/model:free"
        with patch.dict(os.environ, env, clear=True):
            config = next(p for p in ai_router._provider_configs() if p["name"] == "openrouter")
        self.assertEqual(config["model"], "provider/model:free")

    async def test_openrouter_free_model_is_called_when_prior_providers_absent(self):
        captured = {}
        def handler(request):
            captured["url"] = str(request.url)
            captured["auth"] = request.headers.get("Authorization")
            captured["model"] = __import__("json").loads(request.content)["model"]
            return httpx.Response(200, json={"choices": [{"message": {"content": "Free route"}}]})
        env = {
            "OPENROUTER_API_KEY": "router-key",
            "OPENROUTER_FREE_MODEL": "provider/model:free",
        }
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "openrouter")
        self.assertEqual(captured["model"], "provider/model:free")
        self.assertEqual(captured["auth"], "Bearer router-key")

    async def test_local_openai_compatible_endpoint_needs_no_api_key(self):
        captured = {}
        def handler(request):
            captured["url"] = str(request.url)
            captured["auth"] = request.headers.get("Authorization")
            captured["model"] = __import__("json").loads(request.content)["model"]
            return httpx.Response(200, json={"choices": [{"message": {"content": "Offline reply"}}]})
        env = {"LLM_LOCAL_BASE_URL": "http://127.0.0.1:8080/v1", "LLM_LOCAL_MODEL": "qwen-local"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "local")
        self.assertEqual(captured["url"], "http://127.0.0.1:8080/v1/chat/completions")
        self.assertIsNone(captured["auth"])
        self.assertEqual(captured["model"], "qwen-local")

    async def test_timeout_cools_down_groq_and_falls_back(self):
        calls = []
        def handler(request):
            calls.append(request.url.host)
            if request.url.host == "api.groq.com":
                raise httpx.ReadTimeout("simulated timeout")
            return httpx.Response(200, json={"choices": [{"message": {"content": "Gemini after timeout"}}]})
        env = {"LLM_API_KEY": "groq", "GEMINI_API_KEY": "gemini"}
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                result = await ai_router.get_ai_response([], client)
        self.assertEqual(result["provider"], "gemini")
        self.assertEqual(ai_router.last_error["groq"], "timeout")
        self.assertGreater(ai_router.cooldown_until["groq"], time.monotonic())
        self.assertEqual(calls, ["api.groq.com", "generativelanguage.googleapis.com"])

    async def test_missing_optional_keys_are_skipped_without_crash(self):
        env = {
            "LLM_API_KEY": "", "GEMINI_API_KEY": "", "CEREBRAS_API_KEY": "",
            "OPENROUTER_API_KEY": "", "LLM_LOCAL_BASE_URL": "",
        }
        with patch.dict(os.environ, env, clear=True):
            configs = ai_router._provider_configs()
            result = await ai_router.get_ai_response([])
        self.assertEqual(configs, [])
        self.assertTrue(result["fallback"])
        self.assertEqual(len(ai_router.provider_status()), 5)

    async def test_provider_status_never_exposes_keys_and_reports_optional_routes(self):
        env = {
            "CEREBRAS_API_KEY": "secret-cerebras",
            "OPENROUTER_API_KEY": "secret-router",
            "OPENROUTER_FREE_MODEL": "provider/model:free",
            "LLM_LOCAL_BASE_URL": "http://localhost:11434/v1",
        }
        with patch.dict(os.environ, env, clear=True):
            status = ai_router.provider_status()
        self.assertEqual([item["provider"] for item in status], list(ai_router.PROVIDER_ORDER))
        serialized = str(status)
        self.assertNotIn("secret-cerebras", serialized)
        self.assertNotIn("secret-router", serialized)
        self.assertTrue(next(item for item in status if item["provider"] == "local")["configured"])


if __name__ == "__main__":
    unittest.main()
