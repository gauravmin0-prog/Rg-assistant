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
  if(button){button.disabled=true;button.textContent="आवाज़ बना रही हूँ…";button.title="";}
  let audioUrl=null;
  try{
    const r=await fetch(API+"/api/speech",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text})});
    let j={};
    try{j=await r.json();}catch(_){throw Error("सर्वर से सही जवाब नहीं मिला (HTTP "+r.status+")");}
    if(!r.ok)throw Error(j.detail||("Speech API error (HTTP "+r.status+")"));
    if(!j.audio_base64)throw Error("सर्वर ने ऑडियो नहीं भेजा");
    if(currentAudio){currentAudio.pause();currentAudio=null;}
    const binary=atob(j.audio_base64),bytes=new Uint8Array(binary.length);
    for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);
    const blob=new Blob([bytes],{type:j.mime_type||"audio/mpeg"});
    audioUrl=URL.createObjectURL(blob);
    currentAudio=new Audio(audioUrl);
    currentAudio.onended=()=>{currentAudio=null;URL.revokeObjectURL(audioUrl);};
    currentAudio.onerror=()=>{if(button){button.disabled=false;button.textContent="🔊 फिर सुनें";button.title="ऑडियो चलाने में समस्या हुई";}currentAudio=null;URL.revokeObjectURL(audioUrl);};
    await currentAudio.play();
    if(button){button.textContent="🔊 फिर सुनें";button.disabled=false;}
  }catch(e){
    if(audioUrl)URL.revokeObjectURL(audioUrl);
    const message=String(e?.message||e||"Unknown error");
    if(button){button.textContent="🔊 दोबारा सुनें";button.disabled=false;button.title=message;}
    let note=button?.parentElement?.querySelector(".speech-error");
    if(!note && button?.parentElement){note=document.createElement("div");note.className="speech-error";button.parentElement.appendChild(note);}
    if(note)note.textContent="आवाज़ नहीं चल पाई: "+message;
    if(automatic){
      const note=document.createElement("div");note.className="speech-note";
      note.textContent="ऑटो आवाज़ नहीं चल पाई। नीचे बटन दबाकर दोबारा कोशिश करें। ";
      const b=document.createElement("button");b.type="button";b.className="speak";b.textContent="🔊 Aananya की आवाज़ में सुनें";
      b.onclick=()=>speak(text,b,false);note.appendChild(b);box.appendChild(note);box.scrollTop=box.scrollHeight;
    }
    console.error("RG speech playback failed:",message);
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

const toolInfo={
 chat:{title:"AI चैट",desc:"RG से सामान्य सवाल पूछें, लिखवाएँ, समझें या योजना बनाएँ।",placeholder:"RG से कुछ भी पूछें...",prompt:""},
 web:{title:"वेब सर्च",desc:"Tavily के जरिए इंटरनेट पर जानकारी खोजें। जवाब में स्रोत और तारीख माँगें।",placeholder:"क्या खोजना है?",prompt:"इंटरनेट पर खोजकर जवाब दो: "},
 news:{title:"ताज़ा न्यूज़",desc:"ताज़ा खबरें खोजें। खबर की तारीख और सीधे स्रोत लिंक शामिल करें।",placeholder:"किस विषय की खबरें चाहिए?",prompt:"आज की ताज़ा खबरें इंटरनेट पर खोजो, तारीख और स्रोत लिंक सहित: "},
 trading:{title:"ट्रेडिंग रिसर्च",desc:"NIFTY, BANKNIFTY, शेयर या किसी कंपनी की उपलब्ध ताज़ा जानकारी खोजें। यह निवेश सलाह नहीं है।",placeholder:"किस मार्केट या शेयर का विश्लेषण चाहिए?",prompt:"लाइव इंटरनेट स्रोतों से यह ट्रेडिंग रिसर्च करो। डेटा की तारीख, समय और स्रोत दो; अनुमान मत लगाना: "},
 image:{title:"AI इमेज",desc:"अभी RG में इमेज जनरेशन सेवा की API कनेक्ट नहीं है। फिलहाल RG आपके लिए विस्तृत इमेज प्रॉम्प्ट और कॉन्सेप्ट तैयार कर सकती है।",placeholder:"कैसी तस्वीर बनानी है?",prompt:"मेरे लिए AI image generation का एक detailed prompt और visual concept तैयार करो: "},
 video:{title:"AI वीडियो",desc:"वीडियो जनरेशन सेवा अभी RG सर्वर से कनेक्ट नहीं है। फिलहाल RG स्क्रिप्ट, शॉट लिस्ट और वीडियो प्रॉम्प्ट बना सकती है।",placeholder:"किस तरह का वीडियो बनाना है?",prompt:"मेरे लिए वीडियो की स्क्रिप्ट, shot list और generation prompt तैयार करो: "},
 music:{title:"AI म्यूजिक",desc:"म्यूजिक जनरेशन API अभी RG सर्वर से कनेक्ट नहीं है। फिलहाल RG गीत, बोल, धुन का आइडिया और म्यूजिक प्रॉम्प्ट तैयार कर सकती है।",placeholder:"कैसा गाना बनाना है?",prompt:"मेरे लिए एक ओरिजिनल गाने के बोल, संगीत शैली और music generation prompt तैयार करो: "},
 tools:{title:"AI टूल्स हब",desc:"अभी उपलब्ध: AI चैट, Tavily वेब सर्च, ताज़ा न्यूज़ रिसर्च और ट्रेडिंग रिसर्च। इमेज/वीडियो/म्यूजिक जनरेशन के लिए अलग सर्वर API जोड़नी बाकी है।",placeholder:"कौन-सा काम करना है?",prompt:"इस काम में मेरी मदद करो: "}
};
function openTool(name){
 const panel=document.querySelector("#tool-panel");
 const info=toolInfo[name]; if(!panel||!info)return;
 panel.hidden=false;
 panel.innerHTML='<div class="tool-panel-head"><div><strong>'+info.title+'</strong><p>'+info.desc+'</p></div><button type="button" class="panel-close" aria-label="Close">×</button></div><div class="tool-panel-actions"><button type="button" class="panel-use">इस फीचर को शुरू करें</button></div>';
 panel.querySelector(".panel-close").onclick=()=>{panel.hidden=true;};
 panel.querySelector(".panel-use").onclick=()=>{
   input.placeholder=info.placeholder;
   input.value=info.prompt;
   input.focus();
   panel.hidden=true;
   if(name==="chat") input.value="";
   box.scrollTop=box.scrollHeight;
 };
 panel.scrollIntoView({behavior:"smooth",block:"nearest"});
}
box.addEventListener("click",e=>{const tile=e.target.closest("[data-tool]");if(tile)openTool(tile.dataset.tool);});
document.querySelector(".menu-mark").onclick=()=>openTool("tools");
let deferred;window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;const b=document.querySelector("#install");b.hidden=false;b.onclick=()=>deferred.prompt();});
loadChat();
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js");
