import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

const base = (process.env.RG_MEMORY_API_URL || "https://rg-assistant-memory-staging.gauravmin0.workers.dev").replace(/\/$/, "");
const key = process.env.RG_MEMORY_API_KEY;
assert.ok(key, "RG_MEMORY_API_KEY is required");
const headers = { Authorization: `Bearer ${key}`, "Content-Type": "application/json" };
const suffix = `${process.env.GITHUB_RUN_ID || Date.now()}-${process.env.GITHUB_RUN_ATTEMPT || "1"}`;
const cacheSuffix = randomUUID().replace(/[0-9-]/g, "");
const question = `Japan ki rajdhani kya hai ci${cacheSuffix}`;
// Register a run-scoped account and retain its HttpOnly cookie for provider-only chat paths.
const apiBase = (process.env.RG_STAGING_API_URL || "https://rg-assistant-api-staging.onrender.com").replace(/\/$/, "");
const origin = "https://rg-assistant-web-staging.onrender.com";
const email = `rg-auto-cache-${suffix}@example.test`;
const password = `RG-CI-AutoCache-${suffix}-Secure!`;
const register = await fetch(apiBase + "/api/auth/register", {
  method: "POST", headers: { "Content-Type": "application/json", Origin: origin },
  body: JSON.stringify({ email, password })
});
const registerBody = await register.text();
assert.ok([200,201].includes(register.status), `Staging account registration failed: ${registerBody}`);
const cookie = (register.headers.get("set-cookie") || "").split(";")[0];
assert.match(cookie, /^rg_session=/, "authenticated HttpOnly session cookie required");

// Backend universal normalization removes the wrapper "kya hai" before lookup.
// Seed D1 with that canonical key, not the raw user question.
const normalized = `japan ki rajdhani ci${cacheSuffix}`;
const answer = "Japan ki rajdhani Tokyo hai.";
assert.ok(normalized.length > 20, "CI-scoped cache key must be unique per run");
const write = await fetch(base + "/auto-cache", { method: "POST", headers, body: JSON.stringify({
  normalized_key: normalized, original_question: question, reply: answer
}) });
const writeBody = await write.text();
assert.equal(write.status, 201, `D1 write failed: ${writeBody}`);
const stored = JSON.parse(writeBody);
assert.equal(stored.verified, true);
assert.equal(stored.reply, answer);

// Simulate a new chat / fresh backend process: request carries only the
// normalized public question key, with no session_id, chat_id, or owner_id.
const freshClient = await fetch(base + "/auto-cache?key=" + encodeURIComponent(normalized), { headers });
assert.equal(freshClient.status, 200);
const hit = await freshClient.json();
assert.equal(hit.hit, true);
assert.equal(hit.reply, answer);
const chat = await fetch(apiBase + "/api/chat", {
  method: "POST",
  headers: { "Content-Type": "application/json", Origin: origin, Cookie: cookie },
  body: JSON.stringify({
    message: question,
    session_id: "fresh-client-" + suffix,
    user_id: "attacker-controlled-id"
  })
});
const chatBody = await chat.text();
assert.equal(chat.status, 200, `Staging chat D1 lookup failed: ${chatBody}`);
const chatResult = JSON.parse(chatBody);
assert.equal(chatResult.cached, true, `Staging chat should return a D1 cache hit; response=${chatBody.slice(0,1200)}`);
assert.equal(chatResult.cache_source, "auto_cache");
assert.equal(chatResult.reply, answer);
assert.equal(chatResult.token_usage?.total_tokens, 0, "D1 cache hit must use zero tokens");
console.log("PASS: D1 persists across fresh-client/restart simulation and Staging chat returns the answer with 0 tokens.");
