const assert=require("node:assert/strict");const vm=require("node:vm");const fs=require("node:fs");const src=fs.readFileSync(require("node:path").join(__dirname,"voice.js"),"utf8");
function load(win){vm.runInNewContext(src,{window:win,globalThis:win});return win.RGVoice.createVoiceController({windowRef:win});}
{
 const win={};const errors=[];vm.runInNewContext(src,{window:win,globalThis:win});const c=win.RGVoice.createVoiceController({windowRef:win,onError:m=>errors.push(m)});
 assert.equal(c.startListening(),false);assert.match(errors[0],/इस browser/);
}
{
 class SR{start(){this.onstart?.()}stop(){this.onend?.()}}
 const win={SpeechRecognition:SR};vm.runInNewContext(src,{window:win,globalThis:win});let state="";let transcript="";const c=win.RGVoice.createVoiceController({windowRef:win,onState:s=>state=s,onTranscript:t=>transcript=t});
 assert.equal(c.startListening(),true);assert.equal(c.isListening(),true);assert.equal(state,"listening");
 c.stopListening();assert.equal(c.isListening(),false);assert.equal(state,"idle");
}
{
 class SR{start(){this.onerror?.({error:"not-allowed"})}stop(){}}
 const win={SpeechRecognition:SR};vm.runInNewContext(src,{window:win,globalThis:win});let message="";const c=win.RGVoice.createVoiceController({windowRef:win,onError:m=>message=m});c.startListening();assert.match(message,/Mic permission/);
}
{
 class U{constructor(text){this.text=text}}const synth={voices:[{lang:"hi-IN"}],speaking:false,cancel(){this.cancelled=true},getVoices(){return this.voices},speak(u){this.last=u}};
 const win={speechSynthesis:synth,SpeechSynthesisUtterance:U};vm.runInNewContext(src,{window:win,globalThis:win});let state="";const c=win.RGVoice.createVoiceController({windowRef:win,onState:s=>state=s});
 assert.equal(c.speak("नमस्ते","sad"),true);assert.equal(synth.last.rate,.84);assert.equal(state,"speaking");c.stopSpeech();assert.equal(synth.cancelled,true);
 c.setEnabled(false);assert.equal(c.speak("नमस्ते"),false);assert.equal(c.isEnabled(),false);
}
console.log("RG Voice unit tests: 4 passed");
