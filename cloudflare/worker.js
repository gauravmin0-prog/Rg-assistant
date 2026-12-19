export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const headers = { "Cache-Control": "no-store" };
    if (request.headers.get("Authorization") !== "Bearer " + env.RG_MEMORY_API_KEY) {
      return Response.json({ error: "Unauthorized" }, { status: 401, headers });
    }
    const owner = url.searchParams.get("owner_id") || "";
    if (!/^[a-fA-F0-9]{64}$/.test(owner)) {
      return Response.json({ error: "Invalid owner_id" }, { status: 400, headers });
    }

    try {
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS identity_links (alias_owner_id TEXT PRIMARY KEY, canonical_owner_id TEXT NOT NULL, created_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS identity_link_codes (code_hash TEXT PRIMARY KEY, source_owner_id TEXT NOT NULL, expires_at INTEGER NOT NULL, used_at INTEGER)").run();
      const resolveOwner = async (input) => {
        let current = input;
        for (let i = 0; i < 8; i++) {
          const row = await env.MEMORIES_DB.prepare("SELECT canonical_owner_id FROM identity_links WHERE alias_owner_id=?").bind(current).first();
          if (!row) return current;
          current = row.canonical_owner_id;
        }
        throw new Error("Identity link chain too deep");
      };

      if (url.pathname === "/identity/link-code" && request.method === "POST") {
        const codeBytes = new Uint8Array(8);
        crypto.getRandomValues(codeBytes);
        const code = Array.from(codeBytes, b => b.toString(16).padStart(2, "0")).join("").toUpperCase();
        const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
        const codeHash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
        const source = await resolveOwner(owner);
        await env.MEMORIES_DB.prepare("DELETE FROM identity_link_codes WHERE expires_at < ? OR used_at IS NOT NULL").bind(Math.floor(Date.now()/1000)).run();
        await env.MEMORIES_DB.prepare("INSERT INTO identity_link_codes(code_hash,source_owner_id,expires_at,used_at) VALUES(?,?,?,NULL)").bind(codeHash, source, Math.floor(Date.now()/1000)+600).run();
        return Response.json({ok:true, code, expires_in:600}, {headers});
      }

      if (url.pathname === "/identity/claim" && request.method === "POST") {
        const body = await request.json();
        const code = String(body.code || "").trim().toUpperCase();
        if (!/^[A-F0-9]{16}$/.test(code)) return Response.json({error:"Invalid or expired code"}, {status:400,headers});
        const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
        const codeHash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,"0")).join("");
        const now = Math.floor(Date.now()/1000);
        const record = await env.MEMORIES_DB.prepare("SELECT source_owner_id,expires_at,used_at FROM identity_link_codes WHERE code_hash=?").bind(codeHash).first();
        if (!record || record.used_at || record.expires_at < now) return Response.json({error:"Invalid or expired code"}, {status:400,headers});
        const source = await resolveOwner(record.source_owner_id);
        const target = await resolveOwner(owner);
        if (source === target) return Response.json({error:"These RG identities are already linked"}, {status:409,headers});
        const existing = await env.MEMORIES_DB.prepare("SELECT canonical_owner_id FROM identity_links WHERE alias_owner_id=?").bind(owner).first();
        if (existing) return Response.json({error:"This identity is already linked"}, {status:409,headers});
        // Move the target identity's existing memories into the canonical owner
        // before recording the alias, so both devices retain their prior history.
        await env.MEMORIES_DB.prepare("UPDATE memories SET owner_id=? WHERE owner_id=?").bind(source,target).run();
        await env.MEMORIES_DB.prepare("INSERT INTO identity_links(alias_owner_id,canonical_owner_id,created_at) VALUES(?,?,?)").bind(target,source,now).run();
        await env.MEMORIES_DB.prepare("UPDATE identity_link_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL").bind(now,codeHash).run();
        return Response.json({ok:true,linked:true}, {headers});
      }

      if (url.pathname !== "/memory") {
        return Response.json({ error: "Not found" }, { status: 404, headers });
      }
      const resolvedOwner = await resolveOwner(owner);
      if (request.method === "GET") {
        const { results } = await env.MEMORIES_DB.prepare(
          "SELECT id,memory,category,created_at,updated_at FROM memories WHERE owner_id=? ORDER BY updated_at DESC LIMIT 40"
        ).bind(resolvedOwner).all();
        return Response.json({ memories: results || [] }, { headers });
      }

      if (request.method === "POST") {
        const body = await request.json();
        const memory = String(body.memory || "").trim();
        const category = String(body.category || "general").slice(0, 40);
        if (!memory || memory.length > 2000) {
          return Response.json({ error: "Invalid memory" }, { status: 400, headers });
        }

        // TEMPORARY DEVELOPMENT GUARD: block exact duplicate memories across
        // every staging owner_id. Do not reveal the other owner's identity and
        // do not move, merge, or update their record. Remove this global guard
        // when per-user identity is finalized for production.
        const existing = await env.MEMORIES_DB.prepare(
          "SELECT id FROM memories WHERE lower(trim(memory))=lower(trim(?)) LIMIT 1"
        ).bind(memory).first();
        if (existing) {
          return Response.json({ ok: true, id: existing.id, duplicate: true, created: false }, { headers });
        }

        const id = crypto.randomUUID();
        await env.MEMORIES_DB.prepare(
          "INSERT INTO memories(id,owner_id,memory,category) VALUES(?,?,?,?)"
        ).bind(id, resolvedOwner, memory, category).run();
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
        ).bind(memory, category, id, resolvedOwner).run();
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
        ).bind(id, resolvedOwner).run();
        return Response.json({ ok: true }, { headers });
      }

      return Response.json({ error: "Method not allowed" }, { status: 405, headers });
    } catch (error) {
      console.error("Persistent memory operation failed", error && error.name);
      return Response.json({ error: "Database operation failed" }, { status: 500, headers });
    }
  }
};
