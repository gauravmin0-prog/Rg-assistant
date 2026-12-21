import assert from "node:assert/strict";
import { createHash, randomUUID } from "node:crypto";

const api = process.env.RG_STAGING_API_URL || "https://rg-assistant-api-staging.onrender.com";
const worker = process.env.RG_MEMORY_API_URL || "https://rg-assistant-memory-staging.gauravmin0.workers.dev";
const key = process.env.RG_MEMORY_API_KEY;
const origin = "https://rg-assistant-web-staging.onrender.com";
const run = process.env.GITHUB_RUN_ID || String(Date.now());
const attempt = process.env.GITHUB_RUN_ATTEMPT || "1";
const issuedCodes = new Set();
assert.ok(key, "RG_MEMORY_API_KEY is required");

const ownerHash = value => createHash("sha256").update(value).digest("hex");
const headers = { "Content-Type": "application/json", Origin: origin };
async function request(url, options = {}) {
  return fetch(url, { ...options, headers: { ...headers, ...(options.headers || {}) } });
}
async function register(suffix) {
  const email = `rg-link-${run}-${attempt}-${suffix}-${randomUUID()}@example.test`;
  const response = await request(`${api}/api/auth/register`, {
    method: "POST", body: JSON.stringify({ email, password: `RG-CI-${run}-Secure!9` })
  });
  const data = await response.json();
  // Staging may return 201 for a newly-created account or 200 when a prior
  // retry already created this unique CI account; both are successful.
  assert.ok([200, 201].includes(response.status), `account ${suffix} registration: ${JSON.stringify(data)}`);
  const cookie = (response.headers.get("set-cookie") || "").split(";")[0];
  assert.match(cookie, /^rg_session=/, "registration must return the HttpOnly session cookie");
  assert.ok(data.user?.id, "registration must return verified account id");
  return { cookie, id: data.user.id };
}
async function apiPost(path, cookie, body) {
  let last = null;
  for (let attempt = 1; attempt <= 4; attempt++) {
    const response = await request(`${api}${path}`, {
      method: "POST", headers: { Cookie: cookie }, body: JSON.stringify(body)
    });
    const raw = await response.text();
    let data;
    try { data = JSON.parse(raw); } catch { data = { raw: raw.slice(0, 500) }; }
    last = { status: response.status, body: data };
    // Render/edge may briefly return an HTML 502/503 during simultaneous requests.
    // Retry only transient server errors; preserve normal 4xx/2xx semantics.
    if (response.status < 500 || attempt === 4) return last;
  }
  return last;
}
async function workerCall(path, owner, method = "GET", body) {
  const response = await fetch(`${worker}${path}?owner_id=${owner}`, {
    method,
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) })
  });
  return { status: response.status, body: await response.json() };
}
async function makeCode(account, sourceLabel) {
  // A fresh random source identity forces a newly-issued, never-reused link code,
  // including when GitHub reruns the same workflow attempt.
  const sourceId = `rg-ci-${run}-${attempt}-${sourceLabel}-${randomUUID()}`;
  const sourceOwner = ownerHash(sourceId);
  const result = await apiPost("/api/identity/link-code", account.cookie, { user_id: sourceId });
  assert.equal(result.status, 200, `issue link code: ${JSON.stringify(result.body)}`);
  assert.match(result.body.code || "", /^[A-F0-9]{16}$/);
  assert.ok(!issuedCodes.has(result.body.code), "each identity scenario must use a fresh, previously unused link code");
  issuedCodes.add(result.body.code);
  return { code: result.body.code, sourceOwner };
}
async function saveSourceMemory(sourceOwner, marker) {
  const saved = await workerCall("/memory", sourceOwner, "POST", { memory: marker, category: "ci_security" });
  assert.equal(saved.status, 201, `source memory save: ${JSON.stringify(saved.body)}`);
  assert.equal(saved.body.verified, true);
}

async function saveSourceGraph(sourceOwner, marker) {
  const person = await workerCall("/graph/entity", sourceOwner, "POST", {
    entity_type: "person", display_name: marker + " person", canonical_name: marker + " person"
  });
  const project = await workerCall("/graph/entity", sourceOwner, "POST", {
    entity_type: "project", display_name: marker + " project", canonical_name: marker + " project"
  });
  assert.equal(person.status, 201, `source graph person: ${JSON.stringify(person.body)}`);
  assert.equal(project.status, 201, `source graph project: ${JSON.stringify(project.body)}`);
  const relation = await workerCall("/graph/relation", sourceOwner, "POST", {
    source_entity_id: person.body.entity.id, relation_type: "works_on",
    target_entity_id: project.body.entity.id, confidence: 0.95
  });
  assert.equal(relation.status, 201, `source graph relation: ${JSON.stringify(relation.body)}`);
  return { person: person.body.entity, project: project.body.entity, relation: relation.body.relation };
}
async function apiGetGraph(cookie, query = "") {
  const response = await request(`${api}/api/graph${query}`, { headers: { Cookie: cookie } });
  return { status: response.status, body: await response.json() };
}

const [accountA, accountB] = await Promise.all([register("a"), register("b")]);
const ownerA = ownerHash(`rg-account-${accountA.id}`);
const ownerB = ownerHash(`rg-account-${accountB.id}`);
const chatSession = `rg-ci-chat-${run}-${attempt}`;
const chatUserId = `rg-account-${accountA.id}`;

console.log("TEST 0b/5 authenticated /api/chat passes usage gate and returns a free-provider reply");
const liveChat = await apiPost("/api/chat", accountA.cookie, {
  message: `For unique staging probe ${run}-${attempt}, explain in one short sentence what causes a rainbow.`,
  session_id: chatSession,
  user_id: chatUserId
});
assert.equal(liveChat.status, 200, `authenticated /api/chat: ${JSON.stringify(liveChat.body)}`);
assert.equal(typeof liveChat.body.reply, "string");
assert.ok(liveChat.body.reply.trim().length > 0, "AI reply must be non-empty");
assert.ok(["groq", "gemini", "local"].includes(liveChat.body.provider), `expected a real free-first provider (Groq/Gemini/local fallback), got ${liveChat.body.provider}`);
console.log(`PASS: authenticated /api/chat returned a real ${liveChat.body.provider} reply after usage reservation`);

console.log("TEST 0c/5 name stop-list, name upsert/overwrite, and family-name recall");
const nameOne = await apiPost("/api/chat", accountA.cookie, { message: "मेरा नाम बंदना है", session_id: chatSession, user_id: chatUserId });
assert.equal(nameOne.status, 200, `first name save: ${JSON.stringify(nameOne.body)}`);
const nameTwo = await apiPost("/api/chat", accountA.cookie, { message: "मेरा नाम वंदना कंवर है", session_id: chatSession, user_id: chatUserId });
assert.equal(nameTwo.status, 200, `name overwrite: ${JSON.stringify(nameTwo.body)}`);
const nameRecall = await apiPost("/api/chat", accountA.cookie, { message: "मेरा नाम क्या है", session_id: chatSession, user_id: chatUserId });
assert.equal(nameRecall.status, 200, `name recall: ${JSON.stringify(nameRecall.body)}`);
assert.match(nameRecall.body.reply || "", /वंदना कंवर/);
assert.doesNotMatch(nameRecall.body.reply || "", /क्या/);
const brotherSave = await apiPost("/api/chat", accountA.cookie, { message: "मेरे बड़े भाई का नाम गौरव है", session_id: chatSession, user_id: chatUserId });
assert.equal(brotherSave.status, 200, `elder brother save: ${JSON.stringify(brotherSave.body)}`);
const brotherRecall = await apiPost("/api/chat", accountA.cookie, { message: "मेरे बड़े भाई का नाम क्या है", session_id: chatSession, user_id: chatUserId });
assert.equal(brotherRecall.status, 200, `elder brother recall: ${JSON.stringify(brotherRecall.body)}`);
assert.match(brotherRecall.body.reply || "", /गौरव/);
const storedNames = await workerCall("/memory", ownerA);
assert.equal(storedNames.status, 200);
const nameRecords = storedNames.body.memories.filter(item => /^User's name is /i.test(item.memory || ""));
assert.equal(nameRecords.length, 1, "account must contain exactly one canonical user-name memory");
assert.equal(nameRecords[0].memory, "User's name is वंदना कंवर");
console.log("PASS: question-word query did not save; name overwrite kept one latest record; elder-brother name recalled");


console.log("TEST 0/5 usage meter route and D1 schema initialization");
const usage = await workerCall("/usage/reserve", ownerA, "POST", {});
assert.equal(usage.status, 200, `usage reserve route: ${JSON.stringify(usage.body)}`);
assert.equal(usage.body.allowed, true, "usage reservation must be allowed");
assert.ok(usage.body.reservation_id, "usage reservation id must be returned");
const cancelled = await workerCall("/usage/cancel", ownerA, "POST", { reservation_id: usage.body.reservation_id });
assert.equal(cancelled.status, 200, `usage cancellation: ${JSON.stringify(cancelled.body)}`);
assert.equal(cancelled.body.finalized, true);
console.log("PASS: /usage/reserve and /usage/cancel create and use rg_usage_meter in Staging D1");

console.log("TEST 1/5 two-account cross-account claim rejects Account B");
const cross = await makeCode(accountA, "cross");
const wrongClaim = await apiPost("/api/identity/claim", accountB.cookie, { code: cross.code });
assert.equal(wrongClaim.status, 403, `Account B must be rejected: ${JSON.stringify(wrongClaim.body)}`);
console.log("PASS: Account B cannot claim a code issued for Account A");

console.log("TEST 2/5 authorized claim migrates memory and Account B remains isolated");
const migration = await makeCode(accountA, "migration");
const crossMemory = `RG_CI_${run}_cross_account_memory`;
await saveSourceMemory(migration.sourceOwner, crossMemory);
const graphMarker = `RG_CI_${run}_migrated_graph`;
const sourceGraph = await saveSourceGraph(migration.sourceOwner, graphMarker);
const rightClaim = await apiPost("/api/identity/claim", accountA.cookie, { code: migration.code });
let claimVerified = rightClaim.status === 200;
if (!claimVerified && rightClaim.status === 409 && /already used/i.test(String(rightClaim.body?.detail || rightClaim.body?.error || ""))) {
  // A gateway can return 502 after D1 committed the claim; apiPost then retries
  // and receives 409 from the now-consumed code. Verify the atomic migration
  // before treating that replay response as a successful first claim.
  const [replayedGraph, replayedMemory] = await Promise.all([
    apiGetGraph(accountA.cookie),
    workerCall("/memory", ownerA)
  ]);
  claimVerified = replayedGraph.status === 200
    && replayedGraph.body.entities?.some(item => item.id === sourceGraph.person.id)
    && replayedGraph.body.entities?.some(item => item.id === sourceGraph.project.id)
    && replayedGraph.body.relations?.some(item => item.id === sourceGraph.relation.id)
    && replayedMemory.status === 200
    && replayedMemory.body.memories?.some(item => item.memory === crossMemory);
}
assert.equal(claimVerified, true, `Account A claim and migration verification: ${JSON.stringify(rightClaim.body)}`);
// Distinct account cookies represent separate browser/device sessions.
// The graph created under the browser-local identity must migrate to Account A.
const migratedGraph = await apiGetGraph(accountA.cookie, `?user_id=attacker-${run}`);
assert.equal(migratedGraph.status, 200, `authenticated graph read: ${JSON.stringify(migratedGraph.body)}`);
assert.ok(migratedGraph.body.entities.some(item => item.id === sourceGraph.person.id), "migrated person entity must belong to Account A");
assert.ok(migratedGraph.body.entities.some(item => item.id === sourceGraph.project.id), "migrated project entity must belong to Account A");
assert.ok(migratedGraph.body.relations.some(item => item.id === sourceGraph.relation.id), "migrated relation must belong to Account A");
const graphB = await apiGetGraph(accountB.cookie);
assert.equal(graphB.status, 200);
assert.ok(!graphB.body.entities.some(item => item.id === sourceGraph.person.id || item.id === sourceGraph.project.id), "Account B must not see Account A graph entities");
assert.ok(!graphB.body.relations.some(item => item.id === sourceGraph.relation.id), "Account B must not see Account A graph relations");
const unauthGraph = await request(`${api}/api/graph`);
assert.equal(unauthGraph.status, 401, "unauthenticated graph reads must be rejected");
const readA = await workerCall("/memory", ownerA);
const readB = await workerCall("/memory", ownerB);
assert.equal(readA.status, 200);
assert.ok(readA.body.memories.some(item => item.memory === crossMemory), "Account A must read migrated source memory");
assert.equal(readB.status, 200);
assert.ok(!readB.body.memories.some(item => item.memory === crossMemory), "Account B must not see Account A memory");
console.log("PASS: Account A Save→Claim/Migrate→Read succeeds; Account B isolation holds");
console.log("PASS: authenticated Graph E2E, cross-owner entity/relation isolation, and separate-session graph migration verified");

console.log("TEST 3/5 double-claim prevention");
const double = await apiPost("/api/identity/claim", accountA.cookie, { code: migration.code });
assert.ok([400, 409].includes(double.status), `second claim must reject as consumed/invalid: ${JSON.stringify(double.body)}`);
console.log("PASS: consumed link code cannot be reused");

console.log("TEST 4/5 concurrent-claim permits exactly one winner");
const concurrent = await makeCode(accountA, "concurrent");
const claims = await Promise.all([
  apiPost("/api/identity/claim", accountA.cookie, { code: concurrent.code }),
  apiPost("/api/identity/claim", accountA.cookie, { code: concurrent.code })
]);
const successes = claims.filter(item => item.status === 200).length;
const rejected = claims.filter(item => item.status === 409).length;
assert.equal(successes, 1, `exactly one claim must succeed: ${JSON.stringify(claims)}`);
assert.equal(rejected, 1, `exactly one claim must be rejected: ${JSON.stringify(claims)}`);
console.log("PASS: concurrent claims produced exactly one success and one 409 rejection");
// Durable Google OAuth credential storage: encrypted blobs only, isolated by owner.
{
  const owner = ownerHash("rg-google-token-ci-" + run + "-" + attempt + "-" + randomUUID());
  const encrypted = "gAAAAABtest_only_ciphertext_blob_1234567890==";
  const saved = await workerCall("/google/tokens", owner, "PUT", { encrypted_payload: encrypted });
  assert.equal(saved.status, 200, "encrypted Google token save");
  assert.equal(saved.body.ok, true);
  assert.equal(saved.body.verified, true);
  const loaded = await workerCall("/google/tokens", owner);
  assert.equal(loaded.status, 200, "encrypted Google token read");
  assert.equal(loaded.body.connected, true);
  assert.equal(loaded.body.encrypted_payload, encrypted);
  const other = await workerCall("/google/tokens", ownerHash(owner + "-other"));
  assert.equal(other.status, 200);
  assert.equal(other.body.connected, false, "Google token must not cross account boundaries");
  const removed = await workerCall("/google/tokens", owner, "DELETE");
  assert.equal(removed.status, 200);
  assert.equal(removed.body.connected, false);
  const after = await workerCall("/google/tokens", owner);
  assert.equal(after.body.connected, false, "Google token disconnect must persist");
}


console.log("TEST 5/5 password-reset request is public behind service-key auth; protected account routes still require a session");
const invalidReset = await fetch(`${worker}/account/password-reset/request`, {
  method: "POST",
  headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
  body: JSON.stringify({ email: "not-an-email" })
});
const invalidResetBody = await invalidReset.json();
assert.equal(invalidReset.status, 400, `password-reset route must be reached without X-RG-Session: ${JSON.stringify(invalidResetBody)}`);
assert.match(invalidResetBody.error || "", /Valid email required/);
const noServiceKey = await fetch(`${worker}/account/password-reset/request`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "not-an-email" })
});
assert.equal(noServiceKey.status, 401, "password-reset must still require the Worker service key");
assert.equal((await noServiceKey.json()).error, "Unauthorized");
const protectedNoSession = await workerCall("/account/notes", ownerA);
assert.equal(protectedNoSession.status, 401, "protected account routes must still require X-RG-Session");
assert.equal(protectedNoSession.body.error, "Authentication required");
console.log("PASS: password-reset public route is reachable without account session; service-key and protected-session guards remain enforced");

console.log("ALL FIVE STAGING USAGE/IDENTITY/MEMORY SECURITY TESTS PASSED");
