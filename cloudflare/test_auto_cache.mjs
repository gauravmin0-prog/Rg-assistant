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
console.log("PASS: D1 Auto-Cache write/read survives fresh-client (new-chat/restart) simulation; lookup is global and has no session/account key.");
