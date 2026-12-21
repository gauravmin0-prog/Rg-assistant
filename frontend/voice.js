(function(root){
"use strict";
const MOODS={sad:{rate:.84,pitch:.94},urgent:{rate:.92,pitch:.98},frustrated:{rate:.88,pitch:.98},technical:{rate:.96,pitch:1},playful:{rate:1.04,pitch:1.13},affectionate:{rate:.92,pitch:1.1},happy:{rate:1.03,pitch:1.12},general:{rate:1,pitch:1.1}};
function normalizeTranscript(value){
  const text=String(value||"").trim();
  if(/^आरती$/u.test(text))return "RG";
  return text.replace(/(^|[\\s,])(?:आईजी|आइजी)(?=$|[\\s,.!?])/giu,"$1RG").replace(/(^|[\\s,])हेलो\\s+(?:आंटी|आरती)(?=$|[\\s,.!?])/giu,"$1हेलो RG");
}
function createVoiceController(options={}){
 const win=options.windowRef||root, onState=options.onState||(()=>{}), onTranscript=options.onTranscript||(()=>{}), onError=options.onError||(()=>{});
 let recognition=null,listening=false,enabled=true,utterance=null,remoteEnabled=false,remoteAudio=null,speechSeq=0;
 const state=s=>onState(s);
 function stopListening(){if(recognition){try{recognition.stop();}catch(_){} } listening=false;state("idle");}
 function startListening(){
  const SR=win.SpeechRecognition||win.webkitSpeechRecognition;
  if(!SR){onError("इस browser में mic से लिखने की सुविधा नहीं है। Android पर Chrome में RG खोलकर कोशिश करें।");return false;}
  if(listening){stopListening();return true;}
  try{
   recognition=new SR();recognition.lang="hi-IN";recognition.interimResults=true;recognition.continuous=false;recognition.maxAlternatives=1;
   recognition.onstart=()=>{listening=true;state("listening");};
   recognition.onresult=e=>{let finalText="",interim="";for(let i=e.resultIndex||0;i<e.results.length;i++){const r=e.results[i];if(r.isFinal)finalText+=r[0].transcript;else interim+=r[0].transcript;}const value=normalizeTranscript(finalText||interim);if(value)onTranscript(value);};
   recognition.onerror=e=>{listening=false;state("idle");const messages={"not-allowed":"Mic permission बंद है। Browser Settings में RG के लिए Microphone Allow करें।", "service-not-allowed":"Browser की speech service उपलब्ध नहीं है। Chrome में दोबारा कोशिश करें।", "audio-capture":"Microphone नहीं मिला या किसी दूसरी app में इस्तेमाल हो रहा है।","no-speech":"आवाज़ सुनाई नहीं दी। Mic दबाकर फिर बोलें।","network":"Speech recognition service से connection नहीं हुआ।"};onError(messages[e.error]||("Mic में समस्या हुई: "+(e.error||"unknown")));};
   recognition.onend=()=>{listening=false;state("idle");recognition=null;};
   recognition.start();return true;
  }catch(e){listening=false;state("idle");onError("Mic शुरू नहीं हो पाया। Permission और browser settings जाँचें।");return false;}
 }
 function stopSpeech(){speechSeq++;try{win.speechSynthesis?.cancel();}catch(_){}utterance=null;if(remoteAudio){try{remoteAudio.pause();remoteAudio.currentTime=0;}catch(_){}remoteAudio=null;}if(!listening)state("idle");}
 function speak(text,mood="general",button=null){
  if(!enabled)return false;
  if(!win.speechSynthesis||!win.SpeechSynthesisUtterance){if(button)button.title="इस browser में आवाज़ चलाने की सुविधा नहीं है।";return false;}
  stopSpeech();const clean=String(text||"").replace(/\\n/g," ").replace(/\*\*/g,"").replace(/\*/g,"").replace(/[\p{Extended_Pictographic}\uFE0F\u200D\u20E3]/gu," ").replace(/\s+/g," ").trim();if(!clean)return false;
  const seq=++speechSeq;
  if(remoteEnabled&&options.remoteTTS){
   Promise.resolve().then(()=>options.remoteTTS(clean,mood)).then(data=>{
    if(seq!==speechSeq||!enabled)return;
    if(!data?.audio_base64)throw new Error("ElevenLabs audio missing");
    const audio=new win.Audio("data:"+(data.mime_type||"audio/mpeg")+";base64,"+data.audio_base64);remoteAudio=audio;state("speaking");
    audio.onended=()=>{if(remoteAudio===audio)remoteAudio=null;state("idle");};audio.onerror=()=>{if(remoteAudio===audio)remoteAudio=null;playBrowser(clean,mood);};
    return audio.play();
   }).catch(()=>{if(seq===speechSeq&&enabled)playBrowser(clean,mood);});
   return true;
  }
  return playBrowser(clean,mood);
 }
 function playBrowser(clean,mood){
  const u=new win.SpeechSynthesisUtterance(clean),voice=(win.speechSynthesis.getVoices()||[]).find(v=>/^hi(-|_)?in$/i.test(v.lang))||(win.speechSynthesis.getVoices()||[]).find(v=>/^hi/i.test(v.lang))||(win.speechSynthesis.getVoices()||[]).find(v=>/^en(-|_)?in$/i.test(v.lang));
  const style=MOODS[mood]||MOODS.general;if(voice)u.voice=voice;u.lang=voice?.lang||"hi-IN";u.rate=style.rate;u.pitch=style.pitch;u.volume=1;utterance=u;state("speaking");
  u.onend=()=>{if(utterance===u)utterance=null;state("idle");};u.onerror=()=>{if(utterance===u)utterance=null;state("idle");};
  win.speechSynthesis.speak(u);return true;
 }
 function setRemoteEnabled(value){remoteEnabled=!!value;return remoteEnabled;}
 function setEnabled(value){enabled=!!value;if(!enabled)stopSpeech();return enabled;}
 return {startListening,stopListening,isListening:()=>listening,speak,stopSpeech,setEnabled,isEnabled:()=>enabled,setRemoteEnabled};
}
root.RGVoice={createVoiceController,normalizeTranscript};
})(typeof window!=="undefined"?window:globalThis);
