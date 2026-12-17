const API=(window.RG_CONFIG?.API_BASE_URL||"").replace(/\/$/,"");
const box=document.querySelector("#messages"), form=document.querySelector("#composer"), input=document.querySelector("#prompt");
let currentAudio=null;
function add(role,text){const w=document.querySelector(".welcome");if(w)w.remove();const d=document.createElement("div");d.className="bubble "+role;d.textContent=text;box.appendChild(d);box.scrollTop=box.scrollHeight;return d}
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
async function send(text){
  add("user",text);input.value="";const wait=add("assistant","सोच रही हूँ…");
  try{
    const r=await fetch(API+"/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text})});
    const j=await r.json();if(!r.ok)throw Error(j.detail||"Server error");
    wait.textContent=j.reply;
    const b=document.createElement("button");b.type="button";b.className="speak";b.textContent="🔊 Aananya की आवाज़ में सुनें";b.onclick=()=>speak(j.reply,b,false);
    wait.appendChild(document.createElement("br"));wait.appendChild(b);box.scrollTop=box.scrollHeight;
    speak(j.reply,b,true);
  }catch(e){wait.textContent="अभी RG से कनेक्शन में समस्या है: "+e.message;}
}
form.addEventListener("submit",e=>{e.preventDefault();if(input.value.trim())send(input.value.trim())});
document.querySelector("#mic").onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){add("assistant","इस browser में voice input उपलब्ध नहीं है।");return;}const s=new SR();s.lang="hi-IN";s.onresult=e=>{input.value=e.results[0][0].transcript;};s.start();};
let deferred;window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;const b=document.querySelector("#install");b.hidden=false;b.onclick=()=>deferred.prompt();});
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js");
