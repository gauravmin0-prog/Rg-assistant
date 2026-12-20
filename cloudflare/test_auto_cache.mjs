import assert from "node:assert/strict";

const base = (process.env.RG_MEMORY_API_URL || "https://rg-assistant-memory-staging.gauravmin0.workers.dev").replace(/\/$/, "");
const key = process.env.RG_MEMORY_API_KEY;
assert.ok(key, "RG_MEMORY_API_KEY is required");
const headers = { Authorization: `Bearer ${key}`, "Content-Type": "application/json" };
const normalized = `japan ki rajdhani kya hai ci${process.env.GITHUB_RUN_ID || Date.now()}`;
const answer = "Japan ki rajdhani Tokyo hai.";
assert.ok(normalized.length > 20, "CI-scoped cache key must be unique per run");
const write = await fetch(base + "/auto-cache", { method: "POST", headers, body: JSON.stringify({
  normalized_key: normalized, original_question: "Japan ki rajdhani kya hai", reply: answer
}) });
assert.equal(write.status, 201, `D1 write failed: ${await write.text()}`);
const stored = await write.json();
assert.equal(stored.verified, true);
assert.equal(stored.reply, answer);

// Simulate a new chat / fresh backend process: request carries only the
// normalized public question key, with no session_id, chat_id, or owner_id.
const freshClient = await fetch(base + "/auto-cache?key=" + encodeURIComponent(normalized), { headers });
assert.equal(freshClient.status, 200);
const hit = await freshClient.json();
assert.equal(hit.hit, true);
assert.equal(hit.reply, answer);
const apiBase = (process.env.RG_STAGING_API_URL || "https://rg-assistant-api-staging.onrender.com").replace(/\\/$/, "");
const chat = await fetch(apiBase + "/api/chat", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    message: "Japan ki rajdhani kya hai",
    session_id: "fresh-client-" + (process.env.GITHUB_RUN_ID || Date.now()),
    user_id: "ci-fresh-client"
  })
});
assert.equal(chat.status, 200, `Staging chat D1 lookup failed: ${await chat.text()}`);
const chatResult = await chat.json();
assert.equal(chatResult.cached, true, "Staging chat should return a D1 cache hit");
assert.equal(chatResult.cache_source, "auto_cache");
assert.equal(chatResult.reply, answer);
assert.equal(chatResult.token_usage?.total_tokens, 0, "D1 cache hit must use zero tokens");
console.log("PASS: D1 persists across fresh-client/restart simulation and Staging chat returns the answer with 0 tokens.");
