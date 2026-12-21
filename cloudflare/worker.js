import { scrypt } from "node:crypto";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const headers = { "Cache-Control": "no-store" };
    if (request.headers.get("Authorization") !== "Bearer " + env.RG_MEMORY_API_KEY) {
      return Response.json({ error: "Unauthorized" }, { status: 401, headers });
    }
    const accountTables = async () => {
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_users (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE, password_salt TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user', created_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL, revoked_at INTEGER)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_sessions_user ON rg_sessions(user_id, expires_at)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_chat_messages (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_chat_user_session ON rg_chat_messages(user_id, session_id, created_at)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_auth_attempts (id TEXT PRIMARY KEY, ip_hash TEXT NOT NULL, created_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_auth_attempts_ip_time ON rg_auth_attempts(ip_hash, created_at)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_password_resets (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL, used_at INTEGER)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_password_resets_user ON rg_password_resets(user_id, expires_at)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_notes (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_notes_user_updated ON rg_notes(user_id, updated_at)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_reminders (id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL, due_at TEXT, notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_reminders_user_status_due ON rg_reminders(user_id, status, due_at)").run();
    };
    const hex = bytes => Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2,"0")).join("");
    const digest = async value => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value)));
    const passwordHash = async (password, saltHex) => {
      const salt=Uint8Array.from(saltHex.match(/../g),x=>parseInt(x,16));
      const derived=await new Promise((resolve,reject)=>scrypt(password,salt,32,{N:32768,r:8,p:1,maxmem:64*1024*1024},(error,key)=>error?reject(error):resolve(key)));
      return hex(derived);
    };
    const authRateAllowed = async (request,email) => {
      const now=Math.floor(Date.now()/1000);
      const ipHash=await digest((request.headers.get("CF-Connecting-IP")||"unknown")+"|"+String(email||"").trim().toLowerCase());
      await env.MEMORIES_DB.prepare("DELETE FROM rg_auth_attempts WHERE created_at < ?").bind(now-86400).run();
      const count=await env.MEMORIES_DB.prepare("SELECT COUNT(*) AS n FROM rg_auth_attempts WHERE ip_hash=? AND created_at>?").bind(ipHash,now-900).first();
      if((count?.n||0)>=10) return false;
      await env.MEMORIES_DB.prepare("INSERT INTO rg_auth_attempts(id,ip_hash,created_at) VALUES(?,?,?)").bind(crypto.randomUUID(),ipHash,now).run();
      return true;
    };
    const accountSession = async request => {
      const token = request.headers.get("X-RG-Session") || "";
      if (!/^[A-Fa-f0-9]{64}$/.test(token)) return null;
      const tokenHash = await digest(token);
      const now = Math.floor(Date.now()/1000);
      const row = await env.MEMORIES_DB.prepare("SELECT s.user_id,u.email,u.role FROM rg_sessions s JOIN rg_users u ON u.id=s.user_id WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>?").bind(tokenHash,now).first();
      return row || null;
    };
    if (url.pathname.startsWith("/account/")) {
      try {
        await accountTables();
        const now = Math.floor(Date.now()/1000);
        if (url.pathname === "/account/register" && request.method === "POST") {
          const body=await request.json(), email=String(body.email||"").trim().toLowerCase(), password=String(body.password||"");
          if(!(await authRateAllowed(request,email))) return Response.json({error:"Too many attempts. Please wait 15 minutes."},{status:429,headers});
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || email.length>254 || password.length<10 || password.length>256) return Response.json({error:"Valid email and a 10-256 character password are required"},{status:400,headers});
          const exists=await env.MEMORIES_DB.prepare("SELECT id FROM rg_users WHERE email=? COLLATE NOCASE").bind(email).first();
          if(exists) return Response.json({error:"An account with this email already exists"},{status:409,headers});
          const id=crypto.randomUUID(), salt=hex(crypto.getRandomValues(new Uint8Array(16))), hash=await passwordHash(password,salt);
          const write=await env.MEMORIES_DB.prepare("INSERT INTO rg_users(id,email,password_salt,password_hash,role,created_at) VALUES(?,?,?,?, 'user', ?)").bind(id,email,salt,hash,now).run();
          if(!write?.success || write.meta?.changes!==1) throw new Error("Account write not confirmed");
          const token=hex(crypto.getRandomValues(new Uint8Array(32))), tokenHash=await digest(token), expires=now+60*60*24*30;
          await env.MEMORIES_DB.prepare("INSERT INTO rg_sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)").bind(tokenHash,id,expires,now).run();
          const confirmed=await env.MEMORIES_DB.prepare("SELECT id,email,role,created_at FROM rg_users WHERE id=?").bind(id).first();
          if(!confirmed || confirmed.email!==email) throw new Error("Account verification failed");
          return Response.json({ok:true,session_token:token,expires_at:expires,user:confirmed},{status:201,headers});
        }
        if (url.pathname === "/account/login" && request.method === "POST") {
          const body=await request.json(), email=String(body.email||"").trim().toLowerCase(), password=String(body.password||"");
          if(!(await authRateAllowed(request,email))) return Response.json({error:"Too many attempts. Please wait 15 minutes."},{status:429,headers});
          if(password.length>256 || email.length>254) return Response.json({error:"Invalid credentials"},{status:400,headers});
          const user=await env.MEMORIES_DB.prepare("SELECT id,email,password_salt,password_hash,role,created_at FROM rg_users WHERE email=? COLLATE NOCASE").bind(email).first();
          const salt=user?.password_salt || "00000000000000000000000000000000", candidate=await passwordHash(password,salt);
          if(!user || candidate!==user.password_hash) return Response.json({error:"Email or password is incorrect"},{status:401,headers});
          const token=hex(crypto.getRandomValues(new Uint8Array(32))), tokenHash=await digest(token), expires=now+60*60*24*30;
          await env.MEMORIES_DB.prepare("INSERT INTO rg_sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)").bind(tokenHash,user.id,expires,now).run();
          return Response.json({ok:true,session_token:token,expires_at:expires,user:{id:user.id,email:user.email,role:user.role,created_at:user.created_at}},{headers});
        }

        if (url.pathname === "/account/password-reset/request" && request.method === "POST") {
          const body=await request.json(), email=String(body.email||"").trim().toLowerCase();
          if(email.length>254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return Response.json({error:"Valid email required"},{status:400,headers});
          if(!(await authRateAllowed(request,email))) return Response.json({error:"Too many attempts. Please wait 15 minutes."},{status:429,headers});
          const user=await env.MEMORIES_DB.prepare("SELECT id,email FROM rg_users WHERE email=? COLLATE NOCASE").bind(email).first();
          // Always return the same response to avoid revealing whether an account exists.
          if(user){
            if(!env.RESEND_API_KEY || !env.RG_AUTH_FROM_EMAIL) return Response.json({error:"Password reset email service is not configured"},{status:503,headers});
            const token=hex(crypto.getRandomValues(new Uint8Array(32))), tokenHash=await digest(token), expires=now+1800;
            await env.MEMORIES_DB.prepare("DELETE FROM rg_password_resets WHERE user_id=?").bind(user.id).run();
            const saved=await env.MEMORIES_DB.prepare("INSERT INTO rg_password_resets(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)").bind(tokenHash,user.id,expires,now).run();
            if(!saved?.success || saved.meta?.changes!==1) throw new Error("Reset token save failed");
            const resetUrl="https://rg-assistant-web-staging.onrender.com/?rg_reset="+encodeURIComponent(token);
            const html="<p>RG Assistant password reset request received.</p><p><a href=\""+resetUrl+"\">Set a new RG password</a></p><p>This link expires in 30 minutes. If you did not request it, ignore this email.</p>";
            const mail=await fetch("https://api.resend.com/emails",{method:"POST",headers:{"Authorization":"Bearer "+env.RESEND_API_KEY,"Content-Type":"application/json"},body:JSON.stringify({from:env.RG_AUTH_FROM_EMAIL,to:[user.email],subject:"Reset your RG Assistant password",html})});
            if(!mail.ok){await env.MEMORIES_DB.prepare("DELETE FROM rg_password_resets WHERE token_hash=?").bind(tokenHash).run();throw new Error("Reset email delivery failed");}
          }
          return Response.json({ok:true,message:"यदि इस ईमेल से RG अकाउंट मौजूद है, तो password reset link भेज दिया गया है।"},{headers});
        }
        if (url.pathname === "/account/password-reset/confirm" && request.method === "POST") {
          const body=await request.json(), token=String(body.token||""), password=String(body.password||"");
          if(!/^[A-Fa-f0-9]{64}$/.test(token) || password.length<10 || password.length>256) return Response.json({error:"Invalid reset request"},{status:400,headers});
          const tokenHash=await digest(token);
          const reset=await env.MEMORIES_DB.prepare("SELECT user_id,expires_at,used_at FROM rg_password_resets WHERE token_hash=?").bind(tokenHash).first();
          if(!reset || reset.used_at || reset.expires_at<=now) return Response.json({error:"Reset link अमान्य या expire हो चुका है।"},{status:400,headers});
          const salt=hex(crypto.getRandomValues(new Uint8Array(16))), hash=await passwordHash(password,salt);
          const changed=await env.MEMORIES_DB.prepare("UPDATE rg_users SET password_salt=?,password_hash=? WHERE id=?").bind(salt,hash,reset.user_id).run();
          if(!changed?.success || changed.meta?.changes!==1) throw new Error("Password update failed");
          await env.MEMORIES_DB.batch([
            env.MEMORIES_DB.prepare("UPDATE rg_password_resets SET used_at=? WHERE token_hash=? AND used_at IS NULL").bind(now,tokenHash),
            env.MEMORIES_DB.prepare("UPDATE rg_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL").bind(now,reset.user_id),
            env.MEMORIES_DB.prepare("DELETE FROM rg_password_resets WHERE user_id=? AND token_hash<>?").bind(reset.user_id,tokenHash)
          ]);
          const verify=await env.MEMORIES_DB.prepare("SELECT password_salt,password_hash FROM rg_users WHERE id=?").bind(reset.user_id).first();
          if(!verify || verify.password_salt!==salt || verify.password_hash!==hash) throw new Error("Password update verification failed");
          return Response.json({ok:true,message:"पासवर्ड सफलतापूर्वक बदल गया। अब नए पासवर्ड से Login करें।"},{headers});
        }
        if (url.pathname === "/account/logout" && request.method === "POST") {
          const token=request.headers.get("X-RG-Session")||"";
          if(/^[A-Fa-f0-9]{64}$/.test(token)) await env.MEMORIES_DB.prepare("UPDATE rg_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL").bind(now,await digest(token)).run();
          return Response.json({ok:true},{headers});
        }
        if(url.pathname === "/account/users" && request.method === "GET") {
          const users=await env.MEMORIES_DB.prepare("SELECT id,email,role,created_at FROM rg_users ORDER BY created_at DESC LIMIT 500").all();
          return Response.json({users:users.results||[]},{headers});
        }
        const account=await accountSession(request);
        if(!account) return Response.json({error:"Authentication required"},{status:401,headers});
        if(url.pathname === "/account/notes" && request.method === "GET") {
          const rows=await env.MEMORIES_DB.prepare("SELECT id,title,body,created_at,updated_at FROM rg_notes WHERE user_id=? ORDER BY updated_at DESC LIMIT 200").bind(account.user_id).all();
          return Response.json({notes:rows.results||[]},{headers});
        }
        if(url.pathname === "/account/notes" && request.method === "POST") {
          const body=await request.json(), title=String(body.title||"").trim(), note=String(body.body||"");
          if(!title || title.length>160 || note.length>5000) return Response.json({error:"Invalid note"},{status:400,headers});
          const id=crypto.randomUUID();
          const write=await env.MEMORIES_DB.prepare("INSERT INTO rg_notes(id,user_id,title,body,created_at,updated_at) VALUES(?,?,?,?,?,?)").bind(id,account.user_id,title,note,now,now).run();
          if(!write?.success || write.meta?.changes!==1) return Response.json({error:"Note save not confirmed"},{status:500,headers});
          const saved=await env.MEMORIES_DB.prepare("SELECT id,title,body,created_at,updated_at FROM rg_notes WHERE id=? AND user_id=?").bind(id,account.user_id).first();
          if(!saved || saved.title!==title || saved.body!==note) return Response.json({error:"Note verification failed"},{status:500,headers});
          return Response.json({ok:true,verified:true,note:saved},{status:201,headers});
        }
        const noteMatch=url.pathname.match(/^\/account\/notes\/([^/]+)$/);
        if(noteMatch && request.method==="DELETE") {
          const body=await request.json();
          if(body.confirmed!==true) return Response.json({error:"Explicit confirmation required"},{status:409,headers});
          const id=decodeURIComponent(noteMatch[1]);
          const removed=await env.MEMORIES_DB.prepare("DELETE FROM rg_notes WHERE id=? AND user_id=?").bind(id,account.user_id).run();
          if(!removed?.success || removed.meta?.changes!==1) return Response.json({error:"Note not found"},{status:404,headers});
          const left=await env.MEMORIES_DB.prepare("SELECT id FROM rg_notes WHERE id=? AND user_id=?").bind(id,account.user_id).first();
          if(left) return Response.json({error:"Note deletion could not be verified"},{status:500,headers});
          return Response.json({ok:true,deleted:true,id},{headers});
        }
        if(url.pathname === "/account/reminders" && request.method === "GET") {
          const rows=await env.MEMORIES_DB.prepare("SELECT id,title,due_at,notes,status,created_at,updated_at FROM rg_reminders WHERE user_id=? ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END,due_at ASC LIMIT 200").bind(account.user_id).all();
          return Response.json({reminders:rows.results||[]},{headers});
        }
        if(url.pathname === "/account/reminders" && request.method === "POST") {
          const body=await request.json(), title=String(body.title||"").trim(), notes=String(body.notes||"").trim(), dueAt=body.due_at?String(body.due_at).slice(0,64):null;
          if(!title || title.length>160 || notes.length>1000) return Response.json({error:"Invalid reminder"},{status:400,headers});
          const id=crypto.randomUUID();
          const write=await env.MEMORIES_DB.prepare("INSERT INTO rg_reminders(id,user_id,title,due_at,notes,status,created_at,updated_at) VALUES(?,?,?,?,?,'open',?,?)").bind(id,account.user_id,title,dueAt,notes,now,now).run();
          if(!write?.success || write.meta?.changes!==1) return Response.json({error:"Reminder save not confirmed"},{status:500,headers});
          const saved=await env.MEMORIES_DB.prepare("SELECT id,title,due_at,notes,status,created_at,updated_at FROM rg_reminders WHERE id=? AND user_id=?").bind(id,account.user_id).first();
          if(!saved || saved.title!==title || saved.status!=="open") return Response.json({error:"Reminder verification failed"},{status:500,headers});
          return Response.json({ok:true,verified:true,reminder:saved},{status:201,headers});
        }
        const reminderComplete=url.pathname.match(/^\/account\/reminders\/([^/]+)\/complete$/);
        if(reminderComplete && request.method==="POST") {
          const id=decodeURIComponent(reminderComplete[1]);
          const changed=await env.MEMORIES_DB.prepare("UPDATE rg_reminders SET status='completed',updated_at=? WHERE id=? AND user_id=? AND status='open'").bind(now,id,account.user_id).run();
          if(!changed?.success || changed.meta?.changes!==1) return Response.json({error:"Open reminder not found"},{status:404,headers});
          const saved=await env.MEMORIES_DB.prepare("SELECT id,status FROM rg_reminders WHERE id=? AND user_id=?").bind(id,account.user_id).first();
          if(!saved || saved.status!=="completed") return Response.json({error:"Reminder completion not verified"},{status:500,headers});
          return Response.json({ok:true,completed:true,id},{headers});
        }
        const reminderMatch=url.pathname.match(/^\/account\/reminders\/([^/]+)$/);
        if(reminderMatch && request.method==="DELETE") {
          const body=await request.json();
          if(body.confirmed!==true) return Response.json({error:"Explicit confirmation required"},{status:409,headers});
          const id=decodeURIComponent(reminderMatch[1]);
          const removed=await env.MEMORIES_DB.prepare("DELETE FROM rg_reminders WHERE id=? AND user_id=?").bind(id,account.user_id).run();
          if(!removed?.success || removed.meta?.changes!==1) return Response.json({error:"Reminder not found"},{status:404,headers});
          const left=await env.MEMORIES_DB.prepare("SELECT id FROM rg_reminders WHERE id=? AND user_id=?").bind(id,account.user_id).first();
          if(left) return Response.json({error:"Reminder deletion could not be verified"},{status:500,headers});
          return Response.json({ok:true,deleted:true,id},{headers});
        }
        if(url.pathname === "/account/me" && request.method === "GET") return Response.json({user:{id:account.user_id,email:account.email,role:account.role}},{headers});
        if(url.pathname === "/account/history" && request.method === "GET") {
          const rows=await env.MEMORIES_DB.prepare("SELECT session_id,MAX(created_at) AS updated_at,COUNT(*) AS message_count FROM rg_chat_messages WHERE user_id=? GROUP BY session_id ORDER BY updated_at DESC LIMIT 100").bind(account.user_id).all();
          return Response.json({chats:rows.results||[]},{headers});
        }
        if(url.pathname === "/account/history" && request.method === "POST") {
          const body=await request.json(), sessionId=String(body.session_id||"").slice(0,128), messages=Array.isArray(body.messages)?body.messages.slice(-100):[];
          if(!sessionId || !messages.length || messages.some(m=>!["user","assistant"].includes(m.role)||typeof m.content!=="string"||m.content.length>20000)) return Response.json({error:"Invalid chat history"},{status:400,headers});
          const statements=[env.MEMORIES_DB.prepare("DELETE FROM rg_chat_messages WHERE user_id=? AND session_id=?").bind(account.user_id,sessionId),...messages.map(m=>env.MEMORIES_DB.prepare("INSERT INTO rg_chat_messages(id,user_id,session_id,role,content,created_at) VALUES(?,?,?,?,?,?)").bind(crypto.randomUUID(),account.user_id,sessionId,m.role,m.content,Number(m.created_at)||now))];
          await env.MEMORIES_DB.batch(statements);
          const check=await env.MEMORIES_DB.prepare("SELECT COUNT(*) AS n FROM rg_chat_messages WHERE user_id=? AND session_id=?").bind(account.user_id,sessionId).first();
          if(!check || check.n!==messages.length) return Response.json({error:"Chat history save could not be verified"},{status:500,headers});
          return Response.json({ok:true,verified:true},{headers});
        }
        const historyMatch=url.pathname.match(/^\/account\/history\/([^/]+)$/);
        if(historyMatch && request.method==="GET") {
          const sid=decodeURIComponent(historyMatch[1]);
          const rows=await env.MEMORIES_DB.prepare("SELECT role,content,created_at FROM rg_chat_messages WHERE user_id=? AND session_id=? ORDER BY created_at ASC LIMIT 500").bind(account.user_id,sid).all();
          return Response.json({session_id:sid,messages:rows.results||[]},{headers});
        }
        if(historyMatch && request.method==="DELETE") {
          const sid=decodeURIComponent(historyMatch[1]);
          await env.MEMORIES_DB.prepare("DELETE FROM rg_chat_messages WHERE user_id=? AND session_id=?").bind(account.user_id,sid).run();
          const left=await env.MEMORIES_DB.prepare("SELECT 1 AS found FROM rg_chat_messages WHERE user_id=? AND session_id=? LIMIT 1").bind(account.user_id,sid).first();
          if(left) return Response.json({error:"Chat deletion could not be verified"},{status:500,headers});
          return Response.json({ok:true,deleted:true},{headers});
        }
        return Response.json({error:"Not found"},{status:404,headers});
      } catch(error) {
        console.error("Account operation failed",error&&error.name,String(error&&error.message||"").slice(0,180));
        return Response.json({error:"Account operation failed"},{status:500,headers});
      }
    }
    if (url.pathname.startsWith("/usage/")) {
      const usageOwner = url.searchParams.get("owner_id") || "";
      if (!/^[a-fA-F0-9]{64}$/.test(usageOwner)) return Response.json({error:"Invalid owner_id"},{status:400,headers});
      try {
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_usage_meter (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, created_at INTEGER NOT NULL, day_utc TEXT NOT NULL, status TEXT NOT NULL, provider TEXT, prompt_tokens INTEGER NOT NULL DEFAULT 0, completion_tokens INTEGER NOT NULL DEFAULT 0, total_tokens INTEGER NOT NULL DEFAULT 0)").run();
        await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_rg_usage_owner_time ON rg_usage_meter(owner_id,created_at,status)").run();
        const now=Math.floor(Date.now()/1000), day=new Date(now*1000).toISOString().slice(0,10);
        if(url.pathname==="/usage/reserve" && request.method==="POST") {
          const perMinute=Math.max(1,Math.min(1000,Number.parseInt(env.RG_REQUESTS_PER_MINUTE||"10",10)||10));
          const perDay=Math.max(1,Math.min(100000,Number.parseInt(env.RG_REQUESTS_PER_DAY||"500",10)||500));
          const id=crypto.randomUUID();
          const result=await env.MEMORIES_DB.prepare("INSERT INTO rg_usage_meter(id,owner_id,created_at,day_utc,status) SELECT ?,?,?,?,'reserved' WHERE (SELECT COUNT(*) FROM rg_usage_meter WHERE owner_id=? AND created_at>? AND status IN ('reserved','completed')) < ? AND (SELECT COUNT(*) FROM rg_usage_meter WHERE owner_id=? AND day_utc=? AND status IN ('reserved','completed')) < ?")
            .bind(id,usageOwner,now,day,usageOwner,now-60,perMinute,usageOwner,day,perDay).run();
          if(!result?.success || result.meta?.changes!==1) return Response.json({allowed:false,error:"Quota exceeded"},{status:429,headers});
          return Response.json({allowed:true,reservation_id:id,limits:{per_minute:perMinute,per_day:perDay}},{headers});
        }
        if((url.pathname==="/usage/complete" || url.pathname==="/usage/cancel") && request.method==="POST") {
          const body=await request.json(), id=String(body.reservation_id||"");
          if(!id) return Response.json({error:"reservation_id required"},{status:400,headers});
          let result;
          if(url.pathname==="/usage/cancel") result=await env.MEMORIES_DB.prepare("UPDATE rg_usage_meter SET status='cancelled' WHERE id=? AND owner_id=? AND status='reserved'").bind(id,usageOwner).run();
          else {
            const provider=String(body.provider||"unknown").toLowerCase();
            if(!["groq","gemini","cerebras","openrouter","local"].includes(provider)) return Response.json({error:"Unsupported provider"},{status:400,headers});
            const prompt=Math.max(0,Number(body.prompt_tokens)||0), completion=Math.max(0,Number(body.completion_tokens)||0);
            const total=Math.max(0,Number(body.total_tokens)||prompt+completion);
            result=await env.MEMORIES_DB.prepare("UPDATE rg_usage_meter SET status='completed',provider=?,prompt_tokens=?,completion_tokens=?,total_tokens=? WHERE id=? AND owner_id=? AND status='reserved'").bind(provider,prompt,completion,total,id,usageOwner).run();
          }
          if(!result?.success || result.meta?.changes!==1) return Response.json({ok:false,error:"Reservation not found or already finalized"},{status:409,headers});
          return Response.json({ok:true,finalized:true},{headers});
        }
        return Response.json({error:"Method not allowed"},{status:405,headers});
      } catch(error) { console.error("Usage meter operation failed",error?.name); return Response.json({error:"Usage meter failed"},{status:500,headers}); }
    }

    const owner = url.searchParams.get("owner_id") || "";
    if (url.pathname !== "/auto-cache" && !/^[a-fA-F0-9]{64}$/.test(owner)) {
      return Response.json({ error: "Invalid owner_id" }, { status: 400, headers });
    }

    try {
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS identity_links (alias_owner_id TEXT PRIMARY KEY, canonical_owner_id TEXT NOT NULL, created_at INTEGER NOT NULL)").run();
      await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS identity_link_codes (code_hash TEXT PRIMARY KEY, source_owner_id TEXT NOT NULL, target_owner_id TEXT, expires_at INTEGER NOT NULL, used_at INTEGER)").run();
      try { await env.MEMORIES_DB.prepare("ALTER TABLE identity_link_codes ADD COLUMN target_owner_id TEXT").run(); } catch (_) { /* column already exists */ }
      const resolveOwner = async (input) => {
        let current = input;
        for (let i = 0; i < 8; i++) {
          const row = await env.MEMORIES_DB.prepare("SELECT canonical_owner_id FROM identity_links WHERE alias_owner_id=?").bind(current).first();
          if (!row) return current;
          current = row.canonical_owner_id;
        }
        throw new Error("Identity link chain too deep");
      };

      if (url.pathname === "/google/tokens") {
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS rg_google_tokens (owner_id TEXT PRIMARY KEY, encrypted_payload TEXT NOT NULL, updated_at INTEGER NOT NULL)").run();
        const resolvedGoogleOwner = await resolveOwner(owner);
        if (request.method === "GET") {
          const row = await env.MEMORIES_DB.prepare("SELECT encrypted_payload FROM rg_google_tokens WHERE owner_id=?").bind(resolvedGoogleOwner).first();
          return Response.json({ connected: !!row, encrypted_payload: row?.encrypted_payload || null }, { headers });
        }
        if (request.method === "PUT") {
          const body = await request.json();
          const encrypted = String(body.encrypted_payload || "");
          if (!encrypted || encrypted.length > 20000 || !/^[A-Za-z0-9_=-]+$/.test(encrypted)) {
            return Response.json({ error: "Invalid encrypted Google credential payload" }, { status: 400, headers });
          }
          const now = Math.floor(Date.now()/1000);
          const write = await env.MEMORIES_DB.prepare(
            "INSERT INTO rg_google_tokens(owner_id,encrypted_payload,updated_at) VALUES(?,?,?) ON CONFLICT(owner_id) DO UPDATE SET encrypted_payload=excluded.encrypted_payload,updated_at=excluded.updated_at"
          ).bind(resolvedGoogleOwner, encrypted, now).run();
          const row = await env.MEMORIES_DB.prepare("SELECT encrypted_payload FROM rg_google_tokens WHERE owner_id=?").bind(resolvedGoogleOwner).first();
          const verified = !!write?.success && write.meta?.changes === 1 && row?.encrypted_payload === encrypted;
          return Response.json({ ok: verified, verified }, { status: verified ? 200 : 500, headers });
        }
        if (request.method === "DELETE") {
          await env.MEMORIES_DB.prepare("DELETE FROM rg_google_tokens WHERE owner_id=?").bind(resolvedGoogleOwner).run();
          const row = await env.MEMORIES_DB.prepare("SELECT owner_id FROM rg_google_tokens WHERE owner_id=?").bind(resolvedGoogleOwner).first();
          return Response.json({ connected: false, verified: !row }, { headers });
        }
        return Response.json({ error: "Method not allowed" }, { status: 405, headers });
      }

      if (url.pathname === "/identity/link-code" && request.method === "POST") {
        const codeBytes = new Uint8Array(8);
        crypto.getRandomValues(codeBytes);
        const code = Array.from(codeBytes, b => b.toString(16).padStart(2, "0")).join("").toUpperCase();
        const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
        const codeHash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
        const body = await request.json();
        const targetOwner = String(body.target_owner_id || "");
        if (!/^[a-fA-F0-9]{64}$/.test(targetOwner)) return Response.json({error:"Authenticated target owner required"},{status:400,headers});
        const source = await resolveOwner(owner);
        const target = await resolveOwner(targetOwner);
        if (source === target) return Response.json({error:"These RG identities are already linked"},{status:409,headers});
        await env.MEMORIES_DB.prepare("DELETE FROM identity_link_codes WHERE expires_at < ? OR used_at IS NOT NULL").bind(Math.floor(Date.now()/1000)).run();
        await env.MEMORIES_DB.prepare("INSERT INTO identity_link_codes(code_hash,source_owner_id,target_owner_id,expires_at,used_at) VALUES(?,?,?,?,NULL)").bind(codeHash, source, target, Math.floor(Date.now()/1000)+600).run();
        return Response.json({ok:true, code, expires_in:600}, {headers});
      }

      if (url.pathname === "/identity/claim" && request.method === "POST") {
        const body = await request.json();
        const code = String(body.code || "").trim().toUpperCase();
        if (!/^[A-F0-9]{16}$/.test(code)) return Response.json({error:"Invalid or expired code"}, {status:400,headers});
        const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
        const codeHash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2,"0")).join("");
        const now = Math.floor(Date.now()/1000);
        const record = await env.MEMORIES_DB.prepare("SELECT source_owner_id,target_owner_id,expires_at,used_at FROM identity_link_codes WHERE code_hash=?").bind(codeHash).first();
        if (!record) return Response.json({error:"Invalid or expired code"}, {status:400,headers});
        if (record.used_at) return Response.json({error:"Link code already used"}, {status:409,headers});
        if (record.expires_at < now) return Response.json({error:"Invalid or expired code"}, {status:410,headers});
        const source = await resolveOwner(record.source_owner_id);
        const target = await resolveOwner(owner);
        if (!record.target_owner_id || await resolveOwner(record.target_owner_id) !== target) return Response.json({error:"This link code belongs to another account"},{status:403,headers});
        if (source === target) return Response.json({error:"These RG identities are already linked"},{status:409,headers});
        const existing = await env.MEMORIES_DB.prepare("SELECT canonical_owner_id FROM identity_links WHERE alias_owner_id=?").bind(source).first();
        if (existing) return Response.json({error:"This source identity is already linked"},{status:409,headers});
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_entities (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, entity_type TEXT NOT NULL, canonical_name TEXT NOT NULL, display_name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}', source_memory_id TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, UNIQUE(owner_id, entity_type, canonical_name))").run();
        await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_entities_owner ON memory_entities(owner_id, entity_type)").run();
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS memory_relations (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, source_entity_id TEXT NOT NULL, relation_type TEXT NOT NULL, target_entity_id TEXT NOT NULL, source_memory_id TEXT, confidence REAL NOT NULL DEFAULT 0.8, created_at INTEGER NOT NULL, UNIQUE(owner_id, source_entity_id, relation_type, target_entity_id))").run();
        await env.MEMORIES_DB.prepare("CREATE INDEX IF NOT EXISTS idx_memory_relations_owner ON memory_relations(owner_id)").run();
        // D1 batch is transactional. A unique per-attempt marker prevents a losing
        // concurrent request from matching the winner's used_at value in later SQL.
        const claimMarker = Date.now() * 1000 + (crypto.getRandomValues(new Uint32Array(1))[0] % 1000);
        const statements = [
          env.MEMORIES_DB.prepare("UPDATE identity_link_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL AND expires_at>=?").bind(claimMarker,codeHash,now),
          env.MEMORIES_DB.prepare("UPDATE memories SET owner_id=? WHERE owner_id=? AND EXISTS (SELECT 1 FROM identity_link_codes WHERE code_hash=? AND used_at=?)").bind(target,source,codeHash,claimMarker),
          env.MEMORIES_DB.prepare("UPDATE memory_entities SET owner_id=? WHERE owner_id=? AND EXISTS (SELECT 1 FROM identity_link_codes WHERE code_hash=? AND used_at=?)").bind(target,source,codeHash,claimMarker),
          env.MEMORIES_DB.prepare("UPDATE memory_relations SET owner_id=? WHERE owner_id=? AND EXISTS (SELECT 1 FROM identity_link_codes WHERE code_hash=? AND used_at=?)").bind(target,source,codeHash,claimMarker),
          env.MEMORIES_DB.prepare("INSERT INTO identity_links(alias_owner_id,canonical_owner_id,created_at) SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM identity_link_codes WHERE code_hash=? AND used_at=?)").bind(source,target,now,codeHash,claimMarker),
        ];
        const results = await env.MEMORIES_DB.batch(statements);
        if (!results?.[0]?.success || results[0].meta?.changes !== 1) {
          return Response.json({error:"Invalid, expired, or already used code"},{status:409,headers});
        }
        return Response.json({ok:true,linked:true}, {headers});
      }

      if (url.pathname === "/auto-cache" && (request.method === "GET" || request.method === "POST")) {
        await env.MEMORIES_DB.prepare("CREATE TABLE IF NOT EXISTS auto_cache (normalized_key TEXT PRIMARY KEY, original_question TEXT NOT NULL, reply TEXT NOT NULL, created_at INTEGER NOT NULL)").run();
        if (request.method === "GET") {
          const key = String(url.searchParams.get("key") || "");
          if (!/^[\p{L}\p{N} _-]{2,500}$/u.test(key)) return Response.json({error:"Invalid cache key"},{status:400,headers});
          const row = await env.MEMORIES_DB.prepare("SELECT reply FROM auto_cache WHERE normalized_key=?").bind(key).first();
          return Response.json({hit:!!row,reply:row?.reply || null},{headers});
        }
        const body = await request.json();
        const key = String(body.normalized_key || "").trim();
        const question = String(body.original_question || "").trim();
        const reply = String(body.reply || "").trim();
        if (!/^[\p{L}\p{N} _-]{2,500}$/u.test(key) || !question || question.length>500 || !reply || reply.length>12000) return Response.json({error:"Invalid cache entry"},{status:400,headers});
        await env.MEMORIES_DB.prepare("INSERT INTO auto_cache(normalized_key,original_question,reply,created_at) VALUES(?,?,?,?) ON CONFLICT(normalized_key) DO NOTHING").bind(key,question,reply,Math.floor(Date.now()/1000)).run();
        const row = await env.MEMORIES_DB.prepare("SELECT reply FROM auto_cache WHERE normalized_key=?").bind(key).first();
        return Response.json({ok:!!row,verified:!!row,created:row?.reply===reply,reply:row?.reply || null},{status:201,headers});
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
