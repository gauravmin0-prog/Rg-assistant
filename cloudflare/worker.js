export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const headers = { "Cache-Control": "no-store" };
    if (request.headers.get("Authorization") !== "Bearer " + env.RG_MEMORY_API_KEY) {
      return Response.json({ error: "Unauthorized" }, { status: 401, headers });
    }
    if (url.pathname !== "/memory") {
      return Response.json({ error: "Not found" }, { status: 404, headers });
    }
    const owner = url.searchParams.get("owner_id") || "";
    if (!/^[a-fA-F0-9]{64}$/.test(owner)) {
      return Response.json({ error: "Invalid owner_id" }, { status: 400, headers });
    }

    try {
      if (request.method === "GET") {
        const { results } = await env.MEMORIES_DB.prepare(
          "SELECT id,memory,category,created_at,updated_at FROM memories WHERE owner_id=? ORDER BY updated_at DESC LIMIT 40"
        ).bind(owner).all();
        return Response.json({ memories: results || [] }, { headers });
      }

      if (request.method === "POST") {
        const body = await request.json();
        const memory = String(body.memory || "").trim();
        const category = String(body.category || "general").slice(0, 40);
        if (!memory || memory.length > 2000) {
          return Response.json({ error: "Invalid memory" }, { status: 400, headers });
        }

        // Exact duplicate guard. The backend also performs near-duplicate checks.
        const existing = await env.MEMORIES_DB.prepare(
          "SELECT id,memory,category FROM memories WHERE owner_id=? AND lower(trim(memory))=lower(trim(?)) LIMIT 1"
        ).bind(owner, memory).first();
        if (existing) {
          await env.MEMORIES_DB.prepare(
            "UPDATE memories SET category=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND owner_id=?"
          ).bind(category, existing.id, owner).run();
          return Response.json({ ok: true, id: existing.id, duplicate: true, updated: true }, { headers });
        }

        const id = crypto.randomUUID();
        await env.MEMORIES_DB.prepare(
          "INSERT INTO memories(id,owner_id,memory,category) VALUES(?,?,?,?)"
        ).bind(id, owner, memory, category).run();
        return Response.json({ ok: true, id, duplicate: false, created: true }, { status: 201, headers });
      }

      if (request.method === "PUT") {
        const id = url.searchParams.get("id") || "";
        const body = await request.json();
        const memory = String(body.memory || "").trim();
        const category = String(body.category || "general").slice(0, 40);
        if (!id || !memory || memory.length > 2000) {
          return Response.json({ error: "Invalid memory update" }, { status: 400, headers });
        }
        const result = await env.MEMORIES_DB.prepare(
          "UPDATE memories SET memory=?,category=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND owner_id=?"
        ).bind(memory, category, id, owner).run();
        if (!result.meta || result.meta.changes === 0) {
          return Response.json({ error: "Memory not found" }, { status: 404, headers });
        }
        return Response.json({ ok: true, id, updated: true }, { headers });
      }

      if (request.method === "DELETE") {
        const id = url.searchParams.get("id") || "";
        if (!id) return Response.json({ error: "Missing id" }, { status: 400, headers });
        await env.MEMORIES_DB.prepare(
          "DELETE FROM memories WHERE id=? AND owner_id=?"
        ).bind(id, owner).run();
        return Response.json({ ok: true }, { headers });
      }

      return Response.json({ error: "Method not allowed" }, { status: 405, headers });
    } catch (error) {
      console.error("Persistent memory operation failed", error && error.name);
      return Response.json({ error: "Database operation failed" }, { status: 500, headers });
    }
  }
};
