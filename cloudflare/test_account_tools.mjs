const base = process.env.RG_STAGING_API_URL || "https://rg-assistant-api-staging.onrender.com";
const origin = "https://rg-assistant-web-staging.onrender.com";
const run = process.env.GITHUB_RUN_ID || Date.now().toString();
const headers = { "Content-Type":"application/json", "Origin":origin };
async function request(path, method="GET", cookie="", body) {
  const response = await fetch(base + path, {method, headers:{...headers,...(cookie?{Cookie:cookie}:{})}, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json().catch(()=>({})); return {status:response.status,data,response};
}
async function register(suffix) {
  const email="rg-tools-"+run+"-"+suffix+"@example.test", password="RG-Tools-"+run+"-Secure!";
  const result=await request("/api/auth/register","POST","",{email,password});
  if(result.status!==201 && result.status!==200) throw new Error("register "+suffix+": "+result.status+" "+JSON.stringify(result.data));
  const raw=result.response.headers.get("set-cookie")||"", match=raw.match(/rg_session=([A-Fa-f0-9]{64})/);
  if(!match) throw new Error("HttpOnly account cookie was not issued"); return "rg_session="+match[1];
}
const [cookieA,cookieB]=await Promise.all([register("a"),register("b")]);
const catalog=await request("/api/tools");
const ids=(catalog.data.tools||[]).filter(x=>x.enabled).map(x=>x.id);
if(catalog.status!==200 || !["datetime","calculator","wikipedia"].every(x=>ids.includes(x)) || catalog.data.paid_api_allowed!==false)
  throw new Error("free tool catalog mismatch: "+JSON.stringify(catalog.data));
const clock=await request("/api/tools/execute","POST",cookieA,{tool_id:"datetime",arguments:{action:"now"}});
if(clock.status!==200 || clock.data.result?.timezone!=="Asia/Kolkata") throw new Error("IST tool failed: "+JSON.stringify(clock.data));
const math=await request("/api/tools/execute","POST",cookieA,{tool_id:"calculator",arguments:{expression:"sqrt(81)+sin(pi/2)"}});
if(math.status!==200 || math.data.result?.result!==10) throw new Error("scientific calculator failed: "+JSON.stringify(math.data));
const chatDate=await request("/api/chat","POST",cookieA,{message:"आज क्या date है",session_id:"phase06-ci",user_id:"phase06-ci-user"});
if(chatDate.status!==200 || chatDate.data.tool!=="datetime" || !chatDate.data.reply?.includes("IST"))
  throw new Error("chat IST dispatch failed: "+chatDate.status+" "+JSON.stringify(chatDate.data));
const chatMath=await request("/api/chat","POST",cookieA,{message:"sqrt(81)",session_id:"phase06-ci",user_id:"phase06-ci-user"});
if(chatMath.status!==200 || chatMath.data.tool!=="calculator" || !chatMath.data.reply?.includes("9"))
  throw new Error("chat scientific dispatch failed: "+chatMath.status+" "+JSON.stringify(chatMath.data));
const note=await request("/api/notes","POST",cookieA,{title:"Phase06 private note",body:"owner A only"});
if(note.status!==201 || note.data.verified!==true) throw new Error("note save failed: "+note.status+" "+JSON.stringify(note.data));
const notesA=await request("/api/notes","GET",cookieA), notesB=await request("/api/notes","GET",cookieB);
if(!notesA.data.notes?.some(x=>x.id===note.data.note.id) || notesB.data.notes?.some(x=>x.id===note.data.note.id)) throw new Error("note owner isolation failed");
const denied=await request("/api/notes/"+note.data.note.id,"DELETE",cookieA,{confirmed:false});
if(denied.status!==409) throw new Error("note deletion did not require confirmation");
const removed=await request("/api/notes/"+note.data.note.id,"DELETE",cookieA,{confirmed:true});
if(removed.status!==200 || removed.data.deleted!==true) throw new Error("confirmed note delete failed");
const reminder=await request("/api/reminders","POST",cookieA,{title:"Phase06 reminder",due_at:"2026-12-25T10:00:00+05:30",notes:"test"});
if(reminder.status!==201 || reminder.data.verified!==true) throw new Error("reminder save failed");
const remindersB=await request("/api/reminders","GET",cookieB);
if(remindersB.data.reminders?.some(x=>x.id===reminder.data.reminder.id)) throw new Error("reminder owner isolation failed");
const completed=await request("/api/reminders/"+reminder.data.reminder.id+"/complete","POST",cookieA,{});
if(completed.status!==200 || completed.data.completed!==true) throw new Error("reminder completion failed");
console.log("Staging account tools PASS: note/reminder save, cross-account isolation, explicit delete confirmation, reminder completion.");