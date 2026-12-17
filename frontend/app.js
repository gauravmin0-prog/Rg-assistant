const API=(window.RG_CONFIG?.API_BASE_URL||"").replace(/\/$/,"");
const box=document.querySelector("#messages"),form=document.querySelector("#composer"),input=document.querySelector("#prompt");
const SESSION_KEY="rg_current_session_v1";
let sessionId=localStorage.getItem(SESSION_KEY)||"default";
let chatMessages=[];
let currentAudio=null;

function storageKey(){return "rg_chat_"+sessionId;}
function saveChat(){try{localStorage.setItem(storageKey(),JSON.stringify(chatMessages));}catch(e){console.warn("Chat history could not be saved",e);}}
function showWelcome(){
  box.innerHTML='<div class="welcome">'+
    '<div class="welcome-top"><span class="eyebrow">PERSONAL AI • READY</span><span class="status-pill"><i class="online-dot"></i> ONLINE</span></div>'+
    '<div class="core-wrap"><div class="core-ring ring-one"></div><div class="core-ring ring-two"></div><div class="core-orb">RG</div><div class="core-spark">✦</div></div>'+
    '<h2>नमस्ते! मैं RG हूँ।</h2><p class="welcome-sub">आपकी अपनी Personal AI साथी</p>'+
    '<div class="voice-hint"><span class="sound-bars"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span><span>आपकी मदद के लिए तैयार</span></div>'+
    '<div class="quick-title">आप क्या करना चाहेंगे?</div>'+
    '<div class="tool-grid"><div class="tool-tile"><b>✧</b><span>AI चैट</span></div><div class="tool-tile"><b>⌕</b><span>वेब सर्च</span></div><div class="tool-tile"><b>▧</b><span>इमेज</span></div><div class="tool-tile"><b>▷</b><span>वीडियो</span></div><div class="tool-tile"><b>♫</b><span>म्यूजिक</span></div><div class="tool-tile"><b>⌁</b><span>ट्रेडिंग</span></div><div class="tool-tile"><b>▤</b><span>न्यूज़</span></div><div class="tool-tile"><b>⌘</b><span>टूल्स</span></div></div>'+
    '<div class="welcome-foot"><span class="pulse-dot"></span> RG SYSTEM • आपकी बात सुन रही हूँ</div>'+
    '</div>';
}
function renderMessage(item){
  const d=document.createElement("div");
  d.className="bubble "+item.role;
  d.textContent=item.text;
  box.appendChild(d);
  if(item.role==="assistant" && item.text){
    const b=document.createElement("button");b.type="button";b.className="speak";b.textContent="🔊 फिर सुनें";
    b.onclick=()=>speak(item.text,b,false);
    d.appendChild(document.createElement("br"));d.appendChild(b);
  }
}
function renderChat(){
  box.innerHTML="";
  if(!chatMessages.length){showWelcome();return;}
  chatMessages.forEach(renderMessage);
  box.scrollTop=box.scrollHeight;
}
function append(role,text){
  const item={role,text,created_at:Date.now()};
  chatMessages.push(item);saveChat();renderMessage(item);box.scrollTop=box.scrollHeight;
  return item;
}
function newSession(){
  sessionId=(window.crypto?.randomUUID?.()||("rg-"+Date.now()+"-"+Math.random().toString(16).slice(2)));
  localStorage.setItem(SESSION_KEY,sessionId);
  chatMessages=[];saveChat();showWelcome();
  if(currentAudio){currentAudio.pause();currentAudio=null;}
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
async function speak(text,button,automatic=false){
  if(button){button.disabled=true;button.textContent="आवाज़ बना रही हूँ…";}
  try{
    const r=await fetch(API+"/api/speech",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text})});
    const j=await r.json();if(!r.ok)throw Error(j.detail||"Speech error");
    if(!j.audio_base64)throw Error("Audio response खाली है");
    if(currentAudio){currentAudio.pause();currentAudio=null;}
    currentAudio=new Audio("data:"+(j.mime_type||"audio/mpeg")+";base64,"+j.audio_base64);
    await currentAudio.play();
    if(button){button.textContent="🔊 फिर सुनें";button.disabled=false;}
    currentAudio.onended=()=>{currentAudio=null;};
  }catch(e){
    if(button){button.textContent="🔊 Aananya की आवाज़ में सुनें";button.disabled=false;button.title=e.message;}
    if(automatic){
      const note=document.createElement("div");note.className="speech-note";note.textContent="ऑटो आवाज़ browser ने रोक दी। नीचे बटन दबाकर सुनें।";
      const b=document.createElement("button");b.type="button";b.className="speak";b.textContent="🔊 Aananya की आवाज़ में सुनें";b.onclick=()=>speak(text,b,false);note.appendChild(b);box.appendChild(note);box.scrollTop=box.scrollHeight;
    }
  }
}
function cleanGreeting(text){
  return text.replace(/^\s*(राधे\s*राधे|Radhe\s*Radhe|Hello!\s*Namaste\.?)(\s*🙏)?[\s,।!:-]*/i,"").trim();
}
async function send(text){
  append("user",text);input.value="";
  const waiting=document.createElement("div");waiting.className="bubble assistant";waiting.textContent="सोच रही हूँ…";box.appendChild(waiting);box.scrollTop=box.scrollHeight;
  try{
    const r=await fetch(API+"/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text,session_id:sessionId})});
    const j=await r.json();if(!r.ok)throw Error(j.detail||"Server error");
    let reply=String(j.reply||"").trim();
    const isFirstAssistant=!chatMessages.some(m=>m.role==="assistant");
    reply=cleanGreeting(reply);
    if(isFirstAssistant)reply="राधे राधे 🙏"+(reply?"\n\n"+reply:"");
    waiting.remove();
    const item=append("assistant",reply);
    const b=box.lastElementChild?.querySelector(".speak");
    speak(item.text,b,true);
  }catch(e){waiting.textContent="अभी RG से कनेक्शन में समस्या है: "+e.message;}
}
form.addEventListener("submit",e=>{e.preventDefault();if(input.value.trim())send(input.value.trim());});
document.querySelector("#mic").onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){append("assistant","इस browser में voice input उपलब्ध नहीं है।");return;}const s=new SR();s.lang="hi-IN";s.onresult=e=>{input.value=e.results[0][0].transcript;};s.start();};
document.querySelector("#new-chat").onclick=newSession;
let deferred;window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;const b=document.querySelector("#install");b.hidden=false;b.onclick=()=>deferred.prompt();});
loadChat();
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js");
