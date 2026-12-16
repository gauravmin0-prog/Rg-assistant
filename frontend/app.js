const API=(window.RG_CONFIG?.API_BASE_URL||"").replace(/\/$/,"");
const box=document.querySelector("#messages"), form=document.querySelector("#composer"), input=document.querySelector("#prompt");
function add(role,text){const w=document.querySelector(".welcome");if(w)w.remove();const d=document.createElement("div");d.className="bubble "+role;d.textContent=text;box.appendChild(d);box.scrollTop=box.scrollHeight;return d}
async function send(text){add("user",text);input.value="";const wait=add("assistant","सोच रही हूँ…");try{const r=await fetch(API+"/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message:text})});const j=await r.json();if(!r.ok)throw Error(j.detail||"Server error");wait.textContent=j.reply;}catch(e){wait.textContent="अभी RG server से कनेक्शन नहीं हुआ। Backend चालू होने पर चैट काम करेगी।";}}
form.addEventListener("submit",e=>{e.preventDefault();if(input.value.trim())send(input.value.trim())});
document.querySelector("#mic").onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){add("assistant","इस browser में voice input उपलब्ध नहीं है।");return;}const s=new SR();s.lang="hi-IN";s.onresult=e=>{input.value=e.results[0][0].transcript;};s.start();};
let deferred;window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferred=e;const b=document.querySelector("#install");b.hidden=false;b.onclick=()=>deferred.prompt();});
if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js");
