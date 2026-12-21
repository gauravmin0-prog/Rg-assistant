const API=(window.RG_CONFIG?.API_BASE_URL||"").replace(/\/$/,"");
const box=document.querySelector("#messages"),form=document.querySelector("#composer"),input=document.querySelector("#prompt");
const nativeFetch=window.fetch.bind(window);window.fetch=(url,options={})=>nativeFetch(url,{credentials:"include",...options});
const SESSION_KEY="rg_current_session_v1";
const USER_KEY="rg_persistent_user_v1";
let userId=localStorage.getItem(USER_KEY);
if(!userId){
  userId=window.crypto?.randomUUID?.()||("rg-user-"+Date.now()+"-"+Math.random().toString(16).slice(2));
  localStorage.setItem(USER_KEY,userId);
}
let sessionId=localStorage.getItem(SESSION_KEY)||"default";
let chatMessages=[];
let currentAudio=null;
let imageMode=false;
let accountUser=null;
let accountSyncTimer=null;
let voiceController=null;

// Link this browser's anonymous memory owner to the signed-in account owner.
// The account owner is the canonical source; existing browser memories are migrated
// by the Worker before the alias is committed. Never switch IDs unless claim succeeds.
async function linkMemoryIdentityToAccount(){
  if(!accountUser?.id)return;
  const accountMemoryUserId="rg-account-"+String(accountUser.id);
  if(userId===accountMemoryUserId)return;
  try{
    const codeResponse=await fetch(API+"/api/identity/link-code",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({user_id:userId})});
    const codeData=await codeResponse.json();
    if(!codeResponse.ok||!codeData?.code)throw new Error(codeData.detail||"Memory link code unavailable");
    const claimResponse=await fetch(API+"/api/identity/claim",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({code:codeData.code})});
    const claimData=await claimResponse.json();
    if(!claimResponse.ok||claimData?.ok!==true||claimData?.linked!==true)throw new Error(claimData.detail||"Memory identity link not confirmed");
    userId=accountMemoryUserId;
    localStorage.setItem(USER_KEY,userId);
  }catch(error){
    console.warn("RG account memory identity link not completed",error);
  }
}


function openAccountPanel(){
 let layer=document.querySelector("#rg-account-layer");
 if(!layer){layer=document.createElement("div");layer.id="rg-account-layer";layer.className="rg-account-layer";
 layer.innerHTML='<section class="rg-account-card" role="dialog" aria-modal="true" aria-label="RG Account"><button type="button" class="rg-account-close" aria-label="Close">×</button><h2>RG Account</h2><p class="rg-account-note">अपनी चैट को अपने अकाउंट से सुरक्षित रखें।</p><div class="rg-account-fields"><label>Email<input id="rg-account-email" type="email" autocomplete="email" placeholder="name@example.com"></label><label>Password<span class="rg-password-wrap"><input id="rg-account-password" type="password" minlength="10" autocomplete="current-password" placeholder="कम से कम 10 अक्षर"><button type="button" id="rg-account-password-toggle" class="rg-password-toggle" aria-label="पासवर्ड दिखाएँ" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg></button></span></label></div><div class="rg-account-buttons"><button id="rg-account-login" type="button">Login</button><button id="rg-account-register" type="button">Register</button></div><button id="rg-account-forgot" type="button" class="rg-account-forgot">पासवर्ड भूल गए?</button><p id="rg-account-status" aria-live="polite"></p><div id="rg-account-profile" hidden></div><button id="rg-account-logout" type="button" hidden>Logout</button></section>';
 document.body.appendChild(layer);layer.querySelector(".rg-account-close").onclick=()=>layer.remove();
 const status=layer.querySelector("#rg-account-status"),email=layer.querySelector("#rg-account-email"),password=layer.querySelector("#rg-account-password");
 const passwordToggle=layer.querySelector("#rg-account-password-toggle");
 passwordToggle.onclick=()=>{const show=password.type==="password";password.type=show?"text":"password";passwordToggle.setAttribute("aria-pressed",String(show));passwordToggle.setAttribute("aria-label",show?"पासवर्ड छिपाएँ":"पासवर्ड दिखाएँ");passwordToggle.innerHTML=show?'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.2A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.1 3.8M6.2 6.2C3.5 8.1 2 12 2 12s3.6 7 10 7a10 10 0 0 0 3-.5"/></svg>':'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';};
 const auth=async mode=>{status.textContent="कृपया प्रतीक्षा करें…";try{const r=await fetch(API+"/api/auth/"+mode,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:email.value.trim(),password:password.value})});const j=await r.json();if(!r.ok)throw Error(j.detail||"Request failed");accountUser=j.user;await linkMemoryIdentityToAccount();status.textContent="✓ Account "+(mode==="login"?"Login":"बन गया")+" सफल";updateAccountEntry();showAccountProfile(layer);if(mode==="register")await refreshAccountHistory();}catch(e){status.textContent=e.message;}}
 layer.querySelector("#rg-account-login").onclick=()=>auth("login");layer.querySelector("#rg-account-register").onclick=()=>auth("register");
 layer.querySelector("#rg-account-forgot").onclick=async()=>{const address=email.value.trim()||window.prompt("अपने RG अकाउंट का Gmail पता लिखें:");if(!address)return;status.textContent="Reset link भेजा जा रहा है…";try{const r=await fetch(API+"/api/auth/password-reset/request",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email:address.trim()})});const j=await r.json();if(!r.ok)throw Error(j.detail||"Reset request failed");status.textContent=j.message||"यदि अकाउंट मौजूद है, reset link ईमेल पर भेज दिया गया है।";}catch(e){status.textContent=e.message;}};
 layer.querySelector("#rg-account-logout").onclick=async()=>{await fetch(API+"/api/auth/logout",{method:"POST"});accountUser=null;updateAccountEntry();status.textContent="Logout हो गया";layer.querySelector("#rg-account-profile").hidden=true;layer.querySelector("#rg-account-logout").hidden=true;layer.querySelector(".rg-account-fields").hidden=false;layer.querySelector(".rg-account-buttons").hidden=false;};
 }
 layer.classList.add("is-open");if(accountUser)showAccountProfile(layer);else checkAccountSession(layer);
 const resetToken=new URLSearchParams(location.search).get("rg_reset");if(resetToken){const next=window.prompt("नया RG पासवर्ड लिखें (कम से कम 10 अक्षर):");if(next){(async()=>{status.textContent="पासवर्ड अपडेट हो रहा है…";try{const r=await fetch(API+"/api/auth/password-reset/confirm",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:resetToken,password:next})});const j=await r.json();if(!r.ok)throw Error(j.detail||"Reset failed");email.value=new URLSearchParams(location.search).get("email")||email.value;status.textContent=j.message||"पासवर्ड बदल गया। अब Login करें।";history.replaceState({},document.title,location.pathname);}catch(e){status.textContent=e.message;}})();}}
}
async function checkAccountSession(layer){try{const r=await fetch(API+"/api/auth/me");if(r.ok){const j=await r.json();accountUser=j.user;await linkMemoryIdentityToAccount();updateAccountEntry();showAccountProfile(layer);}}catch(_){}}
function showAccountProfile(layer){if(!accountUser)return;const p=layer.querySelector("#rg-account-profile");p.hidden=false;layer.querySelector("#rg-account-forgot").hidden=true;p.textContent="Signed in: "+accountUser.email+" · User ID: "+accountUser.id;layer.querySelector("#rg-account-logout").hidden=false;layer.querySelector(".rg-account-fields").hidden=true;layer.querySelector(".rg-account-buttons").hidden=true;layer.querySelector("#rg-account-status").textContent="आपका अकाउंट सक्रिय है।"}
function updateAccountEntry(){const el=document.querySelector("#rg-account-entry");if(el)el.querySelector("span").textContent=accountUser?accountUser.email:"Login / Register";}
async function refreshAccountHistory(){try{const r=await fetch(API+"/api/account/history");if(!r.ok)return;const j=await r.json();for(const c of j.chats||[]){if(readChatIndex().some(x=>x.id===c.session_id))continue;const h=await fetch(API+"/api/account/history/"+encodeURIComponent(c.session_id));if(!h.ok)continue;const data=await h.json();const messages=(data.messages||[]).map(m=>({role:m.role,text:m.content,created_at:m.created_at*1000}));localStorage.setItem("rg_chat_"+c.session_id,JSON.stringify(messages));const idx=readChatIndex();idx.push({id:c.session_id,title:sessionTitle(messages),pinned:false,archived:false,createdAt:Date.now(),updatedAt:c.updated_at*1000,preview:String(messages.at(-1)?.text||"").slice(0,90)});writeChatIndex(idx);}renderRecentChats();}catch(e){console.warn("Account history load failed",e);}}

function setCoreState(state="idle"){
  const core=document.querySelector(".core-wrap");
  if(!core)return;
  core.classList.remove("is-listening","is-speaking","is-thinking");
  if(state!=="idle")core.classList.add("is-"+state);
}

voiceController=window.RGVoice?.createVoiceController({
  onState(state){
    setCoreState(state==="listening"?"listening":state==="speaking"?"speaking":"idle");
    const mic=document.querySelector("#mic");
    if(mic){mic.classList.toggle("is-listening",state==="listening");mic.setAttribute("aria-pressed",String(state==="listening"));mic.title=state==="listening"?"सुनना बंद करें":"हिंदी में बोलने के लिए दबाएँ";}
    const stop=document.querySelector("#voice-stop");if(stop)stop.hidden=state!=="speaking";
  },
  onTranscript(value){input.value=value;input.dispatchEvent(new Event("input",{bubbles:true}));},
  onError(message){append("assistant",message);},
  remoteTTS:async(text,mood)=>{const r=await fetch(API+"/api/speech",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text,mood})});if(!r.ok)throw Error("Optional voice service unavailable");return r.json();}
});
fetch(API+"/api/voice/status",{cache:"no-store"}).then(r=>r.ok?r.json():null).then(j=>voiceController?.setRemoteEnabled(!!j?.elevenlabs_enabled)).catch(()=>{});
function finishLoadingScreen(){
  const screen=document.querySelector("#rg-loading-screen");
  if(!screen||screen.classList.contains("is-done"))return;
  screen.classList.add("is-done");
  window.setTimeout(()=>screen.remove(),650);
}
window.setTimeout(finishLoadingScreen,2600);
function storageKey(){return "rg_chat_"+sessionId;}
function saveChat(){try{localStorage.setItem(storageKey(),JSON.stringify(chatMessages));upsertChatMeta();}catch(e){console.warn("Chat history could not be saved",e);}if(accountUser&&chatMessages.length){clearTimeout(accountSyncTimer);accountSyncTimer=setTimeout(syncAccountChat,700);}}
async function syncAccountChat(){if(!accountUser||!chatMessages.length)return;try{const r=await fetch(API+"/api/account/history",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({session_id:sessionId,messages:chatMessages.map(m=>({role:m.role,content:String(m.text||""),created_at:Math.floor((m.created_at||Date.now())/1000)}))})});if(!r.ok)throw Error("Account history sync failed");}catch(e){console.warn("Account history sync unavailable",e);}}
const CHAT_INDEX_KEY="rg_chat_index_v1";
function readChatIndex(){
  try{const value=JSON.parse(localStorage.getItem(CHAT_INDEX_KEY)||"[]");return Array.isArray(value)?value:[];}catch(_){return [];}
}
function writeChatIndex(items){try{localStorage.setItem(CHAT_INDEX_KEY,JSON.stringify(items));}catch(e){console.warn("Chat index could not be saved",e);}}
function sessionTitle(messages){
  const first=(messages||[]).find(m=>m.role==="user"&&String(m.text||"").trim());
  const raw=String(first?.text||"नई चैट").replace(/\s+/g," ").trim();
  return raw.length>42?raw.slice(0,42)+"…":raw;
}
function upsertChatMeta(){
  if(!chatMessages.length)return;
  const list=readChatIndex(),old=list.find(x=>x.id===sessionId);
  const firstUser=chatMessages.find(m=>m.role==="user");
  const item={id:sessionId,title:old?.customTitle||sessionTitle(chatMessages),customTitle:old?.customTitle||"",pinned:!!old?.pinned,archived:!!old?.archived,createdAt:old?.createdAt||Date.now(),updatedAt:Date.now(),preview:String(chatMessages[chatMessages.length-1]?.text||"").slice(0,90)};
  if(firstUser)item.title=old?.customTitle||sessionTitle(chatMessages);
  const next=list.filter(x=>x.id!==sessionId);next.push(item);writeChatIndex(next);
}
function openChatHistory(){
  let layer=document.querySelector("#chat-history-layer");
  if(!layer){
    layer=document.createElement("div");layer.id="chat-history-layer";layer.className="chat-history-layer";
    layer.innerHTML='<div class="chat-history-backdrop" data-history-close></div><aside class="chat-history-drawer" role="dialog" aria-modal="true" aria-label="Chat History"><div class="chat-history-head"><div><strong>चैट हिस्ट्री</strong><small>आपकी पुरानी बातचीत</small></div><button type="button" data-history-close aria-label="बंद करें">×</button></div><label class="chat-history-search"><span>⌕</span><input id="chat-history-search" type="search" placeholder="चैट खोजें..."></label><div class="chat-history-actions"><button type="button" id="history-new-chat">＋ नई चैट</button><button type="button" id="history-show-archived">आर्काइव</button></div><div id="chat-history-list" class="chat-history-list"></div></aside>';
    document.body.appendChild(layer);
    layer.addEventListener("click",e=>{
      if(e.target.closest("[data-history-close]")){layer.classList.remove("is-open");return;}
      const action=e.target.closest("[data-chat-action]");if(!action)return;
      const id=action.dataset.id,kind=action.dataset.chatAction;
      if(kind==="open"){openSavedSession(id);layer.classList.remove("is-open");}
      if(kind==="pin"||kind==="archive"||kind==="delete"||kind==="rename")manageSavedSession(id,kind);
    });
    layer.querySelector("#history-new-chat").onclick=()=>{newSession();layer.classList.remove("is-open");};
    layer.querySelector("#history-show-archived").onclick=()=>{showArchivedChats=!showArchivedChats;renderChatHistory();layer.querySelector("#history-show-archived").textContent=showArchivedChats?"सभी चैट":"आर्काइव";};
    layer.querySelector("#chat-history-search").addEventListener("input",renderChatHistory);
  }
  layer.classList.add("is-open");renderChatHistory();
}
let showArchivedChats=false;
function renderChatHistory(){
  const layer=document.querySelector("#chat-history-layer");if(!layer)return;
  const host=layer.querySelector("#chat-history-list"),query=(layer.querySelector("#chat-history-search")?.value||"").trim().toLowerCase();
  const list=readChatIndex().filter(x=>!!x.archived===showArchivedChats).filter(x=>{
    let haystack=x.title+" "+(x.preview||"");
    if(query){try{const messages=JSON.parse(localStorage.getItem("rg_chat_"+x.id)||"[]");haystack+=" "+messages.map(m=>m.text||"").join(" ");}catch(_){}}
    return haystack.toLowerCase().includes(query);
  });
  list.sort((a,b)=>(Number(b.pinned)-Number(a.pinned))||(b.updatedAt-a.updatedAt));
  host.innerHTML="";
  if(!list.length){host.innerHTML='<p class="chat-history-empty">यहाँ अभी कोई चैट नहीं है। नई चैट शुरू करें।</p>';return;}
  for(const item of list){
    const row=document.createElement("article");row.className="chat-history-item"+(item.id===sessionId?" is-current":"");
    const open=document.createElement("button");open.type="button";open.className="chat-history-open";open.dataset.chatAction="open";open.dataset.id=item.id;
    const title=document.createElement("strong");title.textContent=(item.pinned?"📌 ":"")+item.title;const preview=document.createElement("small");preview.textContent=item.preview||"बातचीत";
    open.append(title,preview);
    const tools=document.createElement("div");tools.className="chat-history-tools";
    const defs=[["pin",item.pinned?"📌":"☆",item.pinned?"Unpin":"Pin"],["rename","✎","नाम बदलें"],["archive",item.archived?"↩":"▣",item.archived?"वापस लाएँ":"Archive"],["delete","⌫","Delete"]];
    for(const [kind,label,titleText] of defs){const b=document.createElement("button");b.type="button";b.textContent=label;b.title=titleText;b.dataset.chatAction=kind;b.dataset.id=item.id;tools.appendChild(b);}
    row.append(open,tools);host.appendChild(row);
  }
}
async function openSavedSession(id){
  if(id===sessionId){renderChat();return;}
  saveChat();sessionId=id;localStorage.setItem(SESSION_KEY,sessionId);chatMessages=[];
  try{const saved=localStorage.getItem(storageKey());if(accountUser){const remote=await fetch(API+"/api/account/history/"+encodeURIComponent(sessionId));if(remote.ok){const j=await remote.json();chatMessages=(j.messages||[]).map(m=>({role:m.role,text:m.content,created_at:m.created_at*1000}));localStorage.setItem(storageKey(),JSON.stringify(chatMessages));}else if(saved)chatMessages=JSON.parse(saved)||[];}else if(saved)chatMessages=JSON.parse(saved)||[];else{
    const r=await fetch(API+"/api/history?session_id="+encodeURIComponent(sessionId));
    if(r.ok){const j=await r.json();chatMessages=(j.messages||[]).map(m=>({role:m.role,text:m.content,created_at:m.created_at}));saveChat();}
  }}catch(e){console.warn("Could not restore chat",e);}
  renderChat();upsertChatMeta();
  if(currentAudio){currentAudio.pause();currentAudio=null;}
}
async function manageSavedSession(id,action){
  const list=readChatIndex(),item=list.find(x=>x.id===id);if(!item)return;
  if(action==="pin")item.pinned=!item.pinned;
  if(action==="archive")item.archived=!item.archived;
  if(action==="rename"){
    const name=window.prompt("इस चैट का नया नाम लिखें:",item.title);
    if(name===null)return;
    if(!name.trim()){window.alert("चैट का नाम खाली नहीं हो सकता।");return;}
    item.customTitle=name.trim().slice(0,70);item.title=item.customTitle;
  }
  if(action==="delete"){
    if(!window.confirm('क्या "'+item.title+'" चैट हमेशा के लिए डिलीट करनी है?'))return;
    if(accountUser){try{const response=await fetch(API+"/api/account/history/"+encodeURIComponent(id),{method:"DELETE"});if(!response.ok)throw new Error("Server-side delete failed");}catch(e){window.alert("सर्वर से चैट डिलीट नहीं हुई: "+e.message);return;}}
    localStorage.removeItem("rg_chat_"+id);writeChatIndex(list.filter(x=>x.id!==id));
    if(id===sessionId){newSession();}
    renderChatHistory();return;
  }
  item.updatedAt=Date.now();writeChatIndex(list);renderChatHistory();
}

function startLogoSequence(){
  const orb=document.querySelector(".logo-typewriter");
  if(!orb)return;
  const stages=[
    {text:"RG",className:"logo-rg"},
    {text:"Red Gold",className:"logo-redgold"}
  ];
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  (async()=>{
    while(orb.isConnected){
      for(const stage of stages){
        if(!orb.isConnected)return;
        orb.className="core-word logo-typewriter "+stage.className;
        orb.textContent="";
        for(const char of stage.text){
          if(!orb.isConnected)return;
          orb.textContent+=char;
          await wait(650);
        }
        await wait(2400);
        if(!orb.isConnected)return;
        orb.classList.add("logo-fade");
        await wait(850);
      }
    }
  })();
}
function showWelcome(){
  box.innerHTML='<div class="welcome">'+
    '<div class="welcome-top"><span class="eyebrow">PERSONAL AI • READY</span><span class="status-pill"><i class="online-dot"></i> ONLINE</span></div>'+
    '<div class="core-wrap"><div class="core-ring ring-one"></div><div class="core-ring ring-two"></div><div class="core-orb" aria-label="RG Red Gold"><span class="core-word logo-typewriter" aria-live="off">R</span></div><div class="core-spark">✦</div></div>'+
    '<h2>नमस्ते! मैं RG हूँ।</h2><p class="welcome-sub">आपकी अपनी Personal AI साथी</p>'+
    '<div class="voice-hint"><span class="sound-bars"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span><span>आपकी मदद के लिए तैयार</span></div>'+
    '<div class="quick-title">आप क्या करना चाहेंगे?</div>'+
    '<div class="tool-grid">'+
    '<button type="button" class="tool-tile" data-tool="chat"><b>✧</b><span>AI चैट</span></button>'+
    '<button type="button" class="tool-tile" data-tool="web"><b>⌕</b><span>वेब सर्च</span></button>'+
    '<button type="button" class="tool-tile" data-tool="image"><b>▧</b><span>इमेज</span></button>'+
    '<button type="button" class="tool-tile" data-tool="video"><b>▷</b><span>वीडियो</span></button>'+
    '<button type="button" class="tool-tile" data-tool="music"><b>♫</b><span>म्यूजिक</span></button>'+
    '<button type="button" class="tool-tile" data-tool="trading"><b>⌁</b><span>ट्रेडिंग</span></button>'+
    '<button type="button" class="tool-tile" data-tool="news"><b>▤</b><span>न्यूज़</span></button>'+
    '<button type="button" class="tool-tile" data-tool="tools"><b>⌘</b><span>टूल्स</span></button>'+
    '</div><div id="tool-panel" class="tool-panel" hidden></div>'+
    '<div class="welcome-foot"><span class="pulse-dot"></span> RG SYSTEM • आपकी बात सुन रही हूँ</div>'+
    '</div>';
  startLogoSequence();
}
function appendInlineMarkdown(parent,text){const pattern=/(\x60[^\x60]+\x60|\*\*[^*]+\*\*|\*[^*\n]+\*|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g;let last=0,match;while((match=pattern.exec(text))){if(match.index>last)parent.appendChild(document.createTextNode(text.slice(last,match.index)));const token=match[0];let node;if(token.charCodeAt(0)===96){node=document.createElement('code');node.textContent=token.slice(1,-1);}else if(token.startsWith('**')){node=document.createElement('strong');node.textContent=token.slice(2,-2);}else if(token.startsWith('*')){node=document.createElement('em');node.textContent=token.slice(1,-1);}else{const m=token.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);node=document.createElement('a');node.textContent=m[1];node.href=m[2];node.target='_blank';node.rel='noopener noreferrer';}parent.appendChild(node);last=pattern.lastIndex;}if(last<text.length)parent.appendChild(document.createTextNode(text.slice(last)));}
function renderMarkdown(target,source){const lines=String(source||'').replace(/\\n/g,'\n').replace(/\r\n?/g,'\n').split('\n');let i=0;while(i<lines.length){const line=lines[i];if(!line.trim()){i++;continue;}if(line.startsWith('```')){const lang=line.slice(3).trim();i++;const code=[];while(i<lines.length&&!lines[i].startsWith('```'))code.push(lines[i++]);if(i<lines.length)i++;const wrap=document.createElement('section');wrap.className='code-block';const head=document.createElement('div');head.className='code-block-head';const label=document.createElement('span');label.textContent=lang||'Code';const copy=document.createElement('button');copy.type='button';copy.className='copy-code';copy.textContent='Copy code';const pre=document.createElement('pre');const el=document.createElement('code');el.textContent=code.join('\n');pre.appendChild(el);copy.onclick=async()=>{try{await copyText(code.join('\n'));copy.textContent='Copied ✓';}catch(_){copy.textContent='Copy failed';}setTimeout(()=>copy.textContent='Copy code',1500);};head.append(label,copy);wrap.append(head,pre);target.appendChild(wrap);continue;}if(/^#{1,6}\s/.test(line)){const level=line.match(/^#+/)[0].length;const h=document.createElement('h'+Math.min(level,4));appendInlineMarkdown(h,line.replace(/^#{1,6}\s+/,''));target.appendChild(h);i++;continue;}if(/^\s*\|/.test(line)&&i+1<lines.length&&/^\s*\|?\s*:?-{3,}/.test(lines[i+1])){const parse=s=>s.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(x=>x.trim());const wrap=document.createElement('div');wrap.className='markdown-table-wrap';const table=document.createElement('table');const head=document.createElement('thead');const row=document.createElement('tr');parse(line).forEach(v=>{const th=document.createElement('th');appendInlineMarkdown(th,v);row.appendChild(th);});head.appendChild(row);table.appendChild(head);i+=2;const body=document.createElement('tbody');while(i<lines.length&&/^\s*\|/.test(lines[i])){const tr=document.createElement('tr');parse(lines[i++]).forEach(v=>{const td=document.createElement('td');appendInlineMarkdown(td,v);tr.appendChild(td);});body.appendChild(tr);}table.appendChild(body);wrap.appendChild(table);target.appendChild(wrap);continue;}if(/^\s*[-*+]\s+/.test(line)||/^\s*\d+[.)]\s+/.test(line)){const ordered=/^\s*\d+[.)]\s+/.test(line);const list=document.createElement(ordered?'ol':'ul');while(i<lines.length&&(/^\s*[-*+]\s+/.test(lines[i])||/^\s*\d+[.)]\s+/.test(lines[i]))){const li=document.createElement('li');appendInlineMarkdown(li,lines[i++].replace(/^\s*(?:[-*+]|\d+[.)])\s+/,''));list.appendChild(li);}target.appendChild(list);continue;}const p=document.createElement('p');appendInlineMarkdown(p,line);target.appendChild(p);i++;}}
async function copyText(value){if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(String(value));return;}const area=document.createElement('textarea');area.value=String(value);area.setAttribute('readonly','');area.style.cssText='position:fixed;left:-9999px;top:0;opacity:0';document.body.appendChild(area);area.select();const ok=document.execCommand('copy');area.remove();if(!ok)throw Error('Copy failed');}
let activeChatController=null;
let chatPending=false;
function renderMessage(item,index=chatMessages.indexOf(item)){const d=document.createElement('article');d.className='bubble '+item.role;d.dataset.messageIndex=String(index);const content=document.createElement('div');content.className='message-content';renderMarkdown(content,item.text);d.appendChild(content);if(item.role==='assistant'&&(item.provider||item.model||item.fallback)){const meta=document.createElement('small');meta.className='provider-meta';const source=item.cache_source||(item.model?.includes('Dharmik Local Knowledge Base')?'dharmik_kb':item.model?.includes('RG Auto-Cache')?'auto_cache':item.model?.includes('Fixed Reply Cache')?'fixed_reply_cache':null);const label=source==='auto_cache'?'RG Auto-Cache':source==='dharmik_kb'?'Dharmik KB':source==='fixed_reply_cache'?'RG Fixed Reply Cache':item.provider==='groq'?'Groq':item.provider==='gemini'?'Gemini':item.provider==='cerebras'?'Cerebras':item.provider==='openrouter'?'OpenRouter Free':item.provider==='local'?'RG Local':'Unknown';meta.textContent=item.fallback?'AI Provider: Fallback':'AI Provider: '+label+(item.provider==='cache'?' • 0 tokens':(item.model?' • '+item.model:''));d.appendChild(meta);}if(item.text){const actions=document.createElement('div');actions.className='message-actions';const add=(symbol,label,fn)=>{const b=document.createElement('button');b.type='button';b.className='message-action-icon';b.textContent=symbol;b.title=label;b.setAttribute('aria-label',label);b.onclick=async()=>{try{await fn(b);}catch(e){console.warn(label+' failed',e);b.title=label+' असफल';}};actions.appendChild(b);};add('⧉','Copy',async b=>{await copyText(item.text);b.textContent='✓';setTimeout(()=>b.textContent='⧉',1200);});add('⌗','Select Text',()=>{const range=document.createRange();range.selectNodeContents(content);const sel=window.getSelection();sel.removeAllRanges();sel.addRange(range);});if(item.role==='assistant'){add('♫','Read Aloud / Stop',b=>{if(window.speechSynthesis?.speaking){window.speechSynthesis.cancel();setCoreState('idle');}else speak(item.text,b,false,item.mood||'general');});add('↻','Regenerate',()=>{const idx=chatMessages.findLastIndex(m=>m.role==='user');if(idx<0)return;const text=chatMessages[idx].text;chatMessages=chatMessages.slice(0,idx+1);saveChat();renderChat();send(text);});add('↗','Share',async b=>{if(navigator.share)await navigator.share({title:'RG Assistant',text:item.text});else{await copyText(item.text);b.textContent='✓';setTimeout(()=>b.textContent='↗',1200);}});}else{add('✎','Edit & Resend',()=>{const edited=window.prompt('अपना संदेश बदलें:',item.text);if(edited===null||!edited.trim())return;chatMessages=chatMessages.slice(0,index);saveChat();renderChat();send(edited.trim());});}d.appendChild(actions);}box.appendChild(d);}
function renderChat(){
  box.innerHTML="";
  if(!chatMessages.length){showWelcome();return;}
  chatMessages.forEach((item,index)=>renderMessage(item,index));
  box.scrollTop=box.scrollHeight;
}
function append(role,text,metadata={}){
  const item={role,text,created_at:Date.now(),...metadata};
  chatMessages.push(item);saveChat();renderMessage(item,chatMessages.length-1);box.scrollTop=box.scrollHeight;
  return item;
}
function newSession(){
  saveChat();
  sessionId=(window.crypto?.randomUUID?.()||("rg-"+Date.now()+"-"+Math.random().toString(16).slice(2)));
  localStorage.setItem(SESSION_KEY,sessionId);
  chatMessages=[];saveChat();showWelcome();
  if(currentAudio){currentAudio.pause();currentAudio=null;}
}
function openIdentityLink(){
  const panel=document.createElement("section");
  panel.className="bubble assistant";
  panel.style.cssText="width:100%;box-sizing:border-box;margin:12px 0;padding:16px;border:1px solid rgba(190,150,255,.35);border-radius:14px;";
  const heading=document.createElement("strong");heading.textContent="🔐 RG Memory Linking";panel.appendChild(heading);
  const info=document.createElement("p");info.textContent="पुराने फोन पर कोड बनाएँ। नए फोन पर वही कोड डालें। कोड 10 मिनट में expire होगा और एक बार ही चलेगा।";panel.appendChild(info);
  const create=document.createElement("button");create.type="button";create.textContent="इस डिवाइस के लिए लिंक कोड बनाएँ";panel.appendChild(create);
  const codeView=document.createElement("p");codeView.style.cssText="font-size:20px;font-weight:700;letter-spacing:2px;overflow-wrap:anywhere;";panel.appendChild(codeView);
  const divider=document.createElement("hr");divider.style.cssText="opacity:.25;margin:14px 0";panel.appendChild(divider);
  const label=document.createElement("label");label.textContent="दूसरे डिवाइस का 16-अक्षर कोड";label.style.display="block";panel.appendChild(label);
  const codeInput=document.createElement("input");codeInput.autocomplete="one-time-code";codeInput.maxLength=16;codeInput.placeholder="उदाहरण: A1B2C3D4E5F60708";codeInput.style.cssText="width:100%;box-sizing:border-box;margin:8px 0;padding:12px;border-radius:9px;";panel.appendChild(codeInput);
  const claim=document.createElement("button");claim.type="button";claim.textContent="कोड verify करके Memory जोड़ें";panel.appendChild(claim);
  const status=document.createElement("p");status.setAttribute("aria-live","polite");panel.appendChild(status);
  const close=document.createElement("button");close.type="button";close.textContent="बंद करें";close.style.marginLeft="8px";close.onclick=()=>panel.remove();panel.appendChild(close);
  box.appendChild(panel);box.scrollTop=box.scrollHeight;
  create.onclick=async()=>{
    create.disabled=true;status.textContent="कोड बनाया जा रहा है…";
    try{const r=await fetch(API+"/api/identity/link-code",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({user_id:userId})});const j=await r.json();if(!r.ok)throw Error(j.detail||"कोड नहीं बना");
      codeView.textContent=j.code;status.textContent="यह कोड केवल पुराने डिवाइस पर दिखेगा। नए डिवाइस में डालें। 10 मिनट में expire होगा।";
    }catch(e){status.textContent="समस्या: "+e.message;}finally{create.disabled=false;}
  };
  claim.onclick=async()=>{
    const code=codeInput.value.trim().toUpperCase();if(!/^[A-F0-9]{16}$/.test(code)){status.textContent="16 अक्षर का सही कोड डालें।";return;}
    claim.disabled=true;status.textContent="कोड verify हो रहा है…";
    try{const r=await fetch(API+"/api/identity/claim",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({user_id:userId,code})});const j=await r.json();if(!r.ok)throw Error(j.detail||"Link नहीं हुआ");
      status.textContent="✓ दोनों डिवाइस की RG Memory link हो गई। पेज reload करें।";codeInput.value="";
    }catch(e){status.textContent="Link नहीं हुआ: "+e.message;}finally{claim.disabled=false;}
  };
}
async function loadAiNetworkStatus(){
  const orb=document.querySelector(".core-wrap");if(orb){orb.classList.remove("rg-refresh-pulse");void orb.offsetWidth;orb.classList.add("rg-refresh-pulse");window.setTimeout(()=>orb.classList.remove("rg-refresh-pulse"),950);}
  const badge=document.querySelector("#ai-network-status");
  if(!badge)return;
  try{
    const response=await fetch(API+"/api/ai-status",{cache:"no-store"});
    if(!response.ok)throw new Error("status unavailable");
    const data=await response.json();
    const providers=data.providers||[];
    const ready=providers.filter(p=>p.configured);
    badge.textContent=ready.length+" AI configured";
    badge.title=ready.length
      ? "Configured providers: "+ready.map(p=>p.provider).join(", ")+" (live availability is checked when a request runs)"
      : "अभी कोई AI provider configured नहीं है";
    badge.classList.toggle("is-empty",ready.length===0);
  }catch(e){
    badge.textContent="AI नेटवर्क स्थिति अज्ञात";
    badge.title="AI network status could not be loaded";
    badge.classList.add("is-empty");
  }
}
async function loadChat(){
  try{
    const saved=localStorage.getItem(storageKey());
    if(saved){chatMessages=JSON.parse(saved)||[];renderChat();return;}
  }catch(e){console.warn("Saved chat could not be read",e);}
  try{
    const r=await fetch(API+"/api/history?session_id="+encodeURIComponent(sessionId));
    if(r.ok){
      const j=await r.json();
      chatMessages=(j.messages||[]).map(m=>({role:m.role,text:m.content,created_at:m.created_at}));
      saveChat();
    }
  }catch(e){console.warn("History sync unavailable",e);}
  renderChat();
}
function speak(text,button,automatic=false,mood="general"){
  if(!voiceController){if(automatic)append("assistant","इस browser में voice सुविधा अभी तैयार नहीं है।");return;}
  if(automatic&&!voiceController.isEnabled())return;
  voiceController.speak(text,mood,button);
}
function cleanGreeting(text){
  return text.replace(/^\s*(राधे\s*राधे|Radhe\s*Radhe|Hello!\s*Namaste\.?)(\s*🙏)?[\s,।!:-]*/i,"").trim();
}
async function sendImage(prompt){
  append("user",prompt);
  input.value="";
  imageMode=false;
  const waiting=document.createElement("div");
  waiting.className="bubble assistant";
  waiting.textContent="इमेज बना रही हूँ…";
  box.appendChild(waiting);
  box.scrollTop=box.scrollHeight;
  try{
    const r=await fetch(API+"/api/image",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt})});
    const j=await r.json();
    if(!r.ok) throw Error(j.detail||"Image generation failed");
    if(!j.image_base64) throw Error("इमेज डेटा नहीं मिला।");
    waiting.textContent="आपकी इमेज तैयार है ✨";
    const image=document.createElement("img");
    image.src="data:"+(j.mime_type||"image/jpeg")+";base64,"+j.image_base64;
    image.alt="RG AI generated image";
    image.loading="lazy";
    image.style.cssText="display:block;width:100%;max-width:640px;border-radius:14px;margin:10px 0;";
    waiting.appendChild(image);
    const source=document.createElement("small");
    source.textContent="Provider: "+(j.provider||"Image service")+(j.model?" • "+j.model:"");
    source.style.cssText="display:block;opacity:.65;font-size:12px;margin-top:6px;";
    waiting.appendChild(source);
    box.scrollTop=box.scrollHeight;
  }catch(e){
    waiting.textContent="इमेज नहीं बन पाई: "+e.message;
  }
}
async function requestWithRecovery(url,options){
  // A failed POST may already have reached the server. Never replay it automatically.
  try{return await fetch(url,options);}
  catch(firstError){
    if(!(firstError instanceof TypeError))throw firstError;
    try{const health=await fetch(API+"/api/health",{cache:"no-store"});if(!health.ok)throw new Error("Backend health HTTP "+health.status);await health.json();}
    catch(healthError){throw new Error("Backend health check असफल: "+healthError.message);}
    throw new Error("Network response खो गया। Duplicate AI request से बचने के लिए automatic retry रोका गया है; chat history जाँचकर ही दोबारा Send करें।");
  }
}
async function send(text){
  if(chatPending)return false;
  const message=String(text||"").trim();if(!message)return false;
  chatPending=true;
  voiceController?.stopListening();voiceController?.stopSpeech();
  if(imageMode){try{await sendImage(message);}finally{chatPending=false;updateComposerState();}return true;}
  append("user",message);input.value="";
  setCoreState("thinking");
  const waiting=document.createElement("div");waiting.className="bubble assistant";waiting.textContent="सोच रही हूँ…";box.appendChild(waiting);box.scrollTop=box.scrollHeight;
  try{
    activeChatController=new AbortController();updateComposerState();const r=await requestWithRecovery(API+"/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},signal:activeChatController.signal,body:JSON.stringify({message,session_id:sessionId,user_id:userId})});
    let j={};try{j=await r.json();}catch(_){throw new Error("Backend ने valid JSON नहीं दिया (HTTP "+r.status+")");}
    if(!r.ok)throw Error(j.detail||("Server HTTP "+r.status));
    let reply=String(j.reply||"").trim();const isFirstAssistant=!chatMessages.some(m=>m.role==="assistant");reply=cleanGreeting(reply);
    if(isFirstAssistant)reply="राधे राधे 🙏"+(reply?"\\n\\n"+reply:"");
    waiting.remove();
    const item=append("assistant",reply,{provider:j.provider||null,model:j.model||null,cache_source:j.cache_source||null,fallback:!!j.fallback,mood:j.mood||"general"});
    const b=box.lastElementChild?.querySelector(".speak");speak(item.text,b,true,item.mood||"general");
  }catch(e){
    setCoreState("idle");
    if(e.name==="AbortError"){waiting.textContent="Generation रोक दी गई।";return false;}
    waiting.textContent="RG कनेक्शन जाँच: "+String(e.message||e)+"। संदेश चैट में सुरक्षित है; दोबारा भेजने से पहले chat history जाँचें।";
    console.warn("RG chat connection diagnostic:",e);return false;
  }finally{activeChatController=null;chatPending=false;setCoreState("idle");updateComposerState();}
  return true;
}
function updateComposerState(){const stop=document.querySelector("#stop-generation"),sendBtn=form.querySelector(".send"),running=chatPending;if(stop)stop.hidden=!running;if(sendBtn)sendBtn.hidden=running;}
function stopGeneration(){if(activeChatController){activeChatController.abort();setCoreState("idle");}}
form.addEventListener("submit",e=>{e.preventDefault();if(input.value.trim())send(input.value.trim());});
window.rgSendToChat = (text) => { input.value = String(text || ""); send(input.value.trim()); };
document.querySelector("#stop-generation").onclick=stopGeneration;
input.addEventListener("input",()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,132)+"px";});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();form.requestSubmit();}});
document.querySelector("#mic").onclick=()=>{if(!voiceController)return;voiceController.isListening()?voiceController.stopListening():voiceController.startListening();};
document.querySelector("#voice-toggle").onclick=()=>{if(!voiceController)return;const enabled=voiceController.setEnabled(!voiceController.isEnabled());const b=document.querySelector("#voice-toggle");b.textContent=enabled?"🔊":"🔇";b.title=enabled?"RG की आवाज़ चालू है":"RG की आवाज़ बंद है";b.setAttribute("aria-pressed",String(enabled));};
document.querySelector("#voice-stop").onclick=()=>voiceController?.stopSpeech();
document.querySelector("#new-chat").onclick=newSession;
function renderRecentChats(){
 const host=document.querySelector("#rg-recent-chats");if(!host)return;
 const list=readChatIndex().filter(x=>!x.archived).sort((a,b)=>(Number(b.pinned)-Number(a.pinned))||(b.updatedAt-a.updatedAt)).slice(0,20);
 host.innerHTML="";
 if(!list.length){const empty=document.createElement("p");empty.className="rg-recent-empty";empty.textContent="अभी कोई पुरानी चैट नहीं";host.appendChild(empty);return;}
 for(const item of list){const b=document.createElement("button");b.type="button";b.className="rg-recent-chat"+(item.id===sessionId?" is-current":"");b.dataset.recentSession=item.id;b.textContent=(item.pinned?"📌 ":"")+item.title;b.title=item.title;b.onclick=()=>{closeRgMenu();openSavedSession(item.id);};host.appendChild(b);}
}
// Chat history is available from the main navigation drawer.
const historyMenuButton=document.createElement("button");historyMenuButton.type="button";historyMenuButton.dataset.menuAction="chat-history";historyMenuButton.textContent="◷ चैट हिस्ट्री";document.querySelector("#rg-menu")?.appendChild(historyMenuButton);

const toolInfo={
 chat:{title:"AI चैट",desc:"RG से सामान्य सवाल पूछें, लिखवाएँ, समझें या योजना बनाएँ।",placeholder:"RG से कुछ भी पूछें...",prompt:""},
 web:{title:"वेब सर्च",desc:"Tavily के जरिए इंटरनेट पर जानकारी खोजें। जवाब में स्रोत और तारीख माँगें।",placeholder:"क्या खोजना है?",prompt:"इंटरनेट पर खोजकर जवाब दो: "},
 news:{title:"ताज़ा न्यूज़",desc:"ताज़ा खबरें खोजें। खबर की तारीख और सीधे स्रोत लिंक शामिल करें।",placeholder:"किस विषय की खबरें चाहिए?",prompt:"आज की ताज़ा खबरें इंटरनेट पर खोजो, तारीख और स्रोत लिंक सहित: "},
 trading:{title:"ट्रेडिंग रिसर्च",desc:"NIFTY, BANKNIFTY, शेयर या किसी कंपनी की उपलब्ध ताज़ा जानकारी खोजें। यह निवेश सलाह नहीं है।",placeholder:"किस मार्केट या शेयर का विश्लेषण चाहिए?",prompt:"लाइव इंटरनेट स्रोतों से यह ट्रेडिंग रिसर्च करो। डेटा की तारीख, समय और स्रोत दो; अनुमान मत लगाना: "},
 image:{title:"AI इमेज",desc:"सीधे Cloudflare AI से तस्वीर बनाएँ। नीचे prompt लिखकर भेजें।",placeholder:"तस्वीर कैसी बनानी है? यहाँ लिखें...",prompt:""},
 video:{title:"AI वीडियो",desc:"वीडियो जनरेशन सेवा अभी RG सर्वर से कनेक्ट नहीं है। फिलहाल RG स्क्रिप्ट, शॉट लिस्ट और वीडियो प्रॉम्प्ट बना सकती है।",placeholder:"किस तरह का वीडियो बनाना है?",prompt:"मेरे लिए वीडियो की स्क्रिप्ट, shot list और generation prompt तैयार करो: "},
 music:{title:"AI म्यूजिक",desc:"म्यूजिक जनरेशन API अभी RG सर्वर से कनेक्ट नहीं है। फिलहाल RG गीत, बोल, धुन का आइडिया और म्यूजिक प्रॉम्प्ट तैयार कर सकती है।",placeholder:"कैसा गाना बनाना है?",prompt:"मेरे लिए एक ओरिजिनल गाने के बोल, संगीत शैली और music generation prompt तैयार करो: "},
 tools:{title:"AI टूल्स हब",desc:"अभी उपलब्ध: AI चैट, Tavily वेब सर्च, ताज़ा न्यूज़ रिसर्च और ट्रेडिंग रिसर्च। इमेज/वीडियो/म्यूजिक जनरेशन के लिए अलग सर्वर API जोड़नी बाकी है।",placeholder:"कौन-सा काम करना है?",prompt:"इस काम में मेरी मदद करो: "},
 admin:{title:"Owner Dashboard",desc:"यह निजी Admin Dashboard है। केवल RG Owner Token रखने वाला व्यक्ति इसे खोल सकता है। यहाँ AI Network और usage आँकड़े देखे जा सकते हैं।",placeholder:"",prompt:""}
};
function openTool(name){
 const panel=document.querySelector("#tool-panel");
 const info=toolInfo[name]; if(!panel||!info)return;
 panel.hidden=false;
 panel.innerHTML='<div class="tool-panel-head"><div><strong>'+info.title+'</strong><p>'+info.desc+'</p></div><button type="button" class="panel-close" aria-label="Close">×</button></div><div class="tool-panel-actions"><button type="button" class="panel-use">इस फीचर को शुरू करें</button></div>';
 panel.querySelector(".panel-close").onclick=()=>{panel.hidden=true;};
 panel.querySelector(".panel-use").onclick=()=>{
   if(name==="admin"){window.location.href="admin.html";return;}
   input.placeholder=info.placeholder;
   imageMode=(name==="image");
   input.value=imageMode?"":info.prompt;
   input.focus();
   panel.hidden=true;
   if(name==="chat") input.value="";
   box.scrollTop=box.scrollHeight;
 };
 panel.scrollIntoView({behavior:"smooth",block:"nearest"});
}
box.addEventListener("click",e=>{const tile=e.target.closest("[data-tool]");if(!tile)return;if(tile.dataset.tool==="image"){imageMode=true;input.placeholder="तस्वीर कैसी बनानी है? यहाँ लिखें...";input.value="";input.focus();const panel=document.querySelector("#tool-panel");if(panel)panel.hidden=true;return;}imageMode=false;openTool(tile.dataset.tool);});
const menu=document.querySelector("#rg-menu"),menuBackdrop=document.querySelector("#rg-menu-backdrop");

async function openGoogleIntegration(){
 let layer=document.querySelector("#rg-google-integration");
 if(!layer){
  layer=document.createElement("div");layer.id="rg-google-integration";layer.className="rg-google-layer";
  layer.innerHTML='<section class="rg-google-card" role="dialog" aria-modal="true" aria-label="Google Integration"><button type="button" class="rg-google-close" aria-label="Close">×</button><h2>Google Integration</h2><p>Gmail पढ़ना और reply draft बनाना • Calendar events देखना और confirmed event बनाना</p><p class="rg-google-status" aria-live="polite">कनेक्शन जाँच रहे हैं…</p><div class="rg-google-actions"><button type="button" class="rg-google-connect">Google Connect</button><button type="button" class="rg-google-disconnect">Disconnect</button></div><small>Email अपने-आप कभी send नहीं होगा। Calendar event बनाने से पहले confirmation आवश्यक है।</small></section>';
  document.body.append(layer);
  layer.querySelector(".rg-google-close").onclick=()=>layer.hidden=true;
  layer.addEventListener("click",e=>{if(e.target===layer)layer.hidden=true;});
  layer.querySelector(".rg-google-connect").onclick=async()=>{
   const b=layer.querySelector(".rg-google-connect");b.disabled=true;
   try{const r=await fetch(API+"/api/integrations/google/connect");const d=await r.json();if(!r.ok)throw new Error(d.detail||"Google connect unavailable");window.location.href=d.authorization_url;}
   catch(e){layer.querySelector(".rg-google-status").textContent=e.message;b.disabled=false;}
  };
  layer.querySelector(".rg-google-disconnect").onclick=async()=>{
   if(!window.confirm("Google account disconnect करें?"))return;
   const r=await fetch(API+"/api/integrations/google",{method:"DELETE"});const d=await r.json();
   layer.querySelector(".rg-google-status").textContent=r.ok?"Google account disconnected.":(d.detail||"Disconnect failed");
  };
 }
 layer.hidden=false;
 try{const r=await fetch(API+"/api/integrations/google/status");const d=await r.json();layer.querySelector(".rg-google-status").textContent=r.ok?(d.connected?"Google account connected.":"Google account not connected."):(d.detail||"Google OAuth अभी configure नहीं है।");}
 catch(e){layer.querySelector(".rg-google-status").textContent="Connection status unavailable.";}
}
function closeRgMenu(){menu.hidden=true;menuBackdrop.hidden=true;}
function openRgMenu(){menu.hidden=false;menuBackdrop.hidden=false;renderRecentChats();}
document.querySelector(".menu-mark").onclick=openRgMenu;
document.querySelector("#rg-menu-close").onclick=closeRgMenu;
menuBackdrop.onclick=closeRgMenu;
menu.addEventListener("click",e=>{
  const action=e.target.closest("[data-menu-action]")?.dataset.menuAction;
  if(!action)return;
  if(action==="account"){openAccountPanel();return;}
   if(action==="more-tools"){const panel=document.querySelector("#rg-more-tools");if(panel)panel.hidden=!panel.hidden;return;}
  closeRgMenu();
  if(action==="chat-history"||action==="more-chats"){openChatHistory();return;}
  if(action==="admin"){window.location.href="admin.html";return;}
  if(action==="user-dashboard"){window.location.href="user-dashboard.html";return;}
  if(action==="new-chat"){newSession();return;}
  if(action==="identity-link"){openIdentityLink();return;}
  if(action==="google-integration"){openGoogleIntegration();return;}
  if(action==="python-lab"){window.RGPythonLab?.open();return;}
  if(action==="tools"){if(!chatMessages.length){openTool("tools");}else{append("assistant","AI टूल्स इस्तेमाल करने के लिए चैट स्क्रीन के ऊपर मेन्यू में AI टूल्स चुनें।");}return;}
});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeRgMenu();});
let deferred;window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;const b=document.querySelector("#install");b.hidden=false;b.onclick=()=>deferred.prompt();});
loadChat().then(()=>{if(chatMessages.length)upsertChatMeta();fetch(API+"/api/auth/me").then(r=>r.ok?r.json():null).then(j=>{if(j?.user){accountUser=j.user;updateAccountEntry();refreshAccountHistory();}}).catch(()=>{});});
loadAiNetworkStatus();
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js");
