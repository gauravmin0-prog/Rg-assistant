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
        // Ensure graph tables exist before migrating older identities.
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_entities (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, entity_type TEXT NOT NULL, canonical_name TEXT NOT NULL, display_name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}', source_memory_id TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, UNIQUE(owner_id, entity_type, canonical_name))").run();
        await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_entities_owner ON memory_entities(owner_id, entity_type)").run();
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_relations (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, source_entity_id TEXT NOT NULL, relation_type TEXT NOT NULL, target_entity_id TEXT NOT NULL, source_memory_id TEXT, confidence REAL NOT NULL DEFAULT 0.8, created_at INTEGER NOT NULL, UNIQUE(owner_id, source_entity_id, relation_type, target_entity_id))").run();
        await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_relations_owner ON memory_relations(owner_id)").run();
        // Migrate memories and graph rows atomically before linking identities.
        const statements = [
          env.MEMORIES_DB.prepare("UPDATE memories SET owner_id=? WHERE owner_id=?").bind(source,target),
          env.MEMORIES_DB.prepare("UPDATE memory_entities SET owner_id=? WHERE owner_id=?").bind(source,target),
          env.MEMORIES_DB.prepare("UPDATE memory_relations SET owner_id=? WHERE owner_id=?").bind(source,target),
          env.MEMORIES_DB.prepare("INSERT INTO identity_links(alias_owner_id,canonical_owner_id,created_at) VALUES(?,?,?)").bind(target,source,now),
          env.MEMORIES_DB.prepare("UPDATE identity_link_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL").bind(now,codeHash),
        ];
        await env.MEMORIES_DB.batch(statements);
        return Response.json({ok:true,linked:true}, {headers});
      }

      const resolvedOwner = await resolveOwner(owner);

      // Additive hybrid Knowledge Graph; existing memory records remain intact.
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_entities (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, entity_type TEXT NOT NULL, canonical_name TEXT NOT NULL, display_name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}', source_memory_id TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, UNIQUE(owner_id, entity_type, canonical_name))").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_entities_owner ON memory_entities(owner_id, entity_type)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_relations (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, source_entity_id TEXT NOT NULL, relation_type TEXT NOT NULL, target_entity_id TEXT NOT NULL, source_memory_id TEXT, confidence REAL NOT NULL DEFAULT 0.8, created_at INTEGER NOT NULL, UNIQUE(owner_id, source_entity_id, relation_type, target_entity_id))").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_relations_owner ON memory_relations(owner_id)").run();

      if (url.pathname === "/graph" && request.method === "GET") {
        const entities = await env.MEMORIES_DB.prepare("SELECT id,entity_type,canonical_name,display_name,metadata_json,source_memory_id,created_at,updated_at FROM memory_entities WHERE owner_id=? ORDER BY updated_at DESC LIMIT 300").bind(resolvedOwner).all();
        const relations = await env.MEMORIES_DB.prepare("SELECT id,source_entity_id,relation_type,target_entity_id,source_memory_id,confidence,created_at FROM memory_relations WHERE owner_id=? ORDER BY created_at DESC LIMIT 500").bind(resolvedOwner).all();
        return Response.json({entities: entities.results || [], relations: relations.results || []}, {headers});
      }

      if (url.pathname === "/graph/entity" && request.method === "POST") {
        const body = await request.json();
        const entityType = String(body.entity_type || "person").trim().toLowerCase().slice(0, 40);
        const displayName = String(body.display_name || "").trim().slice(0, 160);
        const canonicalName = String(body.canonical_name || displayName).trim().toLowerCase().slice(0, 160);
        if (!displayName || !canonicalName || !/^[\p{L}\p{N} _.-]+$/u.test(displayName)) return Response.json({error:"Invalid entity"}, {status:400,headers});
        const id = crypto.randomUUID();
        const now = Math.floor(Date.now()/1000);
        await env.MEMORIES_DB.prepare("INSERT INTO memory_entities(id,owner_id,entity_type,canonical_name,display_name,metadata_json,source_memory_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(owner_id,entity_type,canonical_name) DO UPDATE SET display_name=excluded.display_name,metadata_json=excluded.metadata_json,source_memory_id=COALESCE(excluded.source_memory_id,memory_entities.source_memory_id),updated_at=excluded.updated_at").bind(id,resolvedOwner,entityType,canonicalName,displayName,JSON.stringify(body.metadata && typeof body.metadata==="object" ? body.metadata : {}),String(body.source_memory_id || "").slice(0,80)||null,now,now).run();
        const row = await env.MEMORIES_DB.prepare("SELECT id,entity_type,canonical_name,display_name FROM memory_entities WHERE owner_id=? AND entity_type=? AND canonical_name=?").bind(resolvedOwner,entityType,canonicalName).first();
        return Response.json({ok:true,entity:row}, {status:201,headers});
      }

      if (url.pathname === "/graph/relation" && request.method === "POST") {
        const body = await request.json();
        const sourceId=String(body.source_entity_id || ""), targetId=String(body.target_entity_id || "");
        const relationType=String(body.relation_type || "").trim().toLowerCase().slice(0,60);
        if (!sourceId || !targetId || sourceId===targetId || !/^[a-z0-9_-]{2,60}$/.test(relationType)) return Response.json({error:"Invalid relation"}, {status:400,headers});
        const source=await env.MEMORIES_DB.prepare("SELECT id FROM memory_entities WHERE id=? AND owner_id=?").bind(sourceId,resolvedOwner).first();
        const target=await env.MEMORIES_DB.prepare("SELECT id FROM memory_entities WHERE id=? AND owner_id=?").bind(targetId,resolvedOwner).first();
        if (!source || !target) return Response.json({error:"Entity not found for this owner"}, {status:404,headers});
        const id=crypto.randomUUID();
        const confidence=Math.max(0,Math.min(1,Number(body.confidence ?? 0.8)));
        await env.MEMORIES_DB.prepare("INSERT OR IGNORE INTO memory_relations(id,owner_id,source_entity_id,relation_type,target_entity_id,source_memory_id,confidence,created_at) VALUES(?,?,?,?,?,?,?,?)").bind(id,resolvedOwner,sourceId,relationType,targetId,String(body.source_memory_id || "").slice(0,80)||null,confidence,Math.floor(Date.now()/1000)).run();
        const row=await env.MEMORIES_DB.prepare("SELECT id,source_entity_id,relation_type,target_entity_id,confidence FROM memory_relations WHERE owner_id=? AND source_entity_id=? AND relation_type=? AND target_entity_id=?").bind(resolvedOwner,sourceId,relationType,targetId).first();
        return Response.json({ok:true,relation:row}, {status:201,headers});
      }

      if (url.pathname !== "/memory") {
        return Response.json({ error: "Not found" }, { status: 404, headers });
      }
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

        // Duplicate protection is strictly owner-scoped; one user's memory
        // must never suppress another user's independent save.
        const existing = await env.MEMORIES_DB.prepare(
          "SELECT id FROM memories WHERE owner_id=? AND lower(trim(memory))=lower(trim(?)) LIMIT 1"
        ).bind(resolvedOwner, memory).first();
        if (existing) {
          const confirmed = await env.MEMORIES_DB.prepare(
            "SELECT id,memory,category FROM memories WHERE id=? AND owner_id=?"
          ).bind(existing.id, resolvedOwner).first();
          if (!confirmed || confirmed.memory !== memory) {
            return Response.json({ ok: false, error: "Existing memory could not be verified" }, { status: 500, headers });
          }
          return Response.json({ ok: true, id: confirmed.id, duplicate: true, created: false, verified: true }, { headers });
        }

        const id = crypto.randomUUID();
        const write = await env.MEMORIES_DB.prepare(
          "INSERT INTO memories(id,owner_id,memory,category) VALUES(?,?,?,?)"
        ).bind(id, resolvedOwner, memory, category).run();
        if (!write || write.success !== true || !write.meta || write.meta.changes !== 1) {
          return Response.json({ ok: false, error: "Memory write was not confirmed" }, { status: 500, headers });
        }
        const confirmed = await env.MEMORIES_DB.prepare(
          "SELECT id,memory,category FROM memories WHERE id=? AND owner_id=?"
        ).bind(id, resolvedOwner).first();
        if (!confirmed || confirmed.memory !== memory || confirmed.category !== category) {
          return Response.json({ ok: false, error: "Memory save could not be verified" }, { status: 500, headers });
        }
        return Response.json({ ok: true, id: confirmed.id, duplicate: false, created: true, verified: true }, { status: 201, headers });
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
        if (!result || result.success !== true || !result.meta || result.meta.changes !== 1) {
          return Response.json({ ok: false, error: "Memory update was not confirmed" }, { status: 404, headers });
        }
        const confirmed = await env.MEMORIES_DB.prepare(
          "SELECT id,memory,category FROM memories WHERE id=? AND owner_id=?"
        ).bind(id, resolvedOwner).first();
        if (!confirmed || confirmed.memory !== memory || confirmed.category !== category) {
          return Response.json({ ok: false, error: "Memory update could not be verified" }, { status: 500, headers });
        }
        return Response.json({ ok: true, id, updated: true, verified: true }, { headers });
      }

      if (request.method === "DELETE") {
        const id = url.searchParams.get("id") || "";
        if (!id) return Response.json({ ok: false, deleted: false, error: "Missing id" }, { status: 400, headers });
        const result = await env.MEMORIES_DB.prepare(
          "DELETE FROM memories WHERE id=? AND owner_id=?"
        ).bind(id, resolvedOwner).run();
        if (!result || result.success !== true || !result.meta || result.meta.changes !== 1) {
          return Response.json({ ok: false, deleted: false, error: "Memory delete was not confirmed" }, { status: 404, headers });
        }
        const remaining = await env.MEMORIES_DB.prepare(
          "SELECT id FROM memories WHERE id=? AND owner_id=?"
        ).bind(id, resolvedOwner).first();
        if (remaining) {
          return Response.json({ ok: false, deleted: false, error: "Deletion could not be verified" }, { status: 500, headers });
        }
        return Response.json({ ok: true, deleted: true, id }, { headers });
      }

      return Response.json({ error: "Method not allowed" }, { status: 405, headers });
    } catch (error) {
      console.error("Persistent memory operation failed", error && error.name);
      return Response.json({ error: "Database operation failed" }, { status: 500, headers });
    }
  }
};
