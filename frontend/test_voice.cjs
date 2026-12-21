const assert=require("node:assert/strict");const vm=require("node:vm");const fs=require("node:fs");const src=fs.readFileSync(require("node:path").join(__dirname,"voice.js"),"utf8");
function load(win,opts={}){vm.runInNewContext(src,{window:win,globalThis:win});return win.RGVoice.createVoiceController({windowRef:win,...opts});}
{
 const win={},errors=[];const c=load(win,{onError:m=>errors.push(m)});assert.equal(c.startListening(),false);assert.match(errors[0],/इस browser/);assert.equal(win.RGVoice.normalizeTranscript("हेलो आईजी कैसे हो"),"हेलो RG कैसे हो");assert.equal(win.RGVoice.normalizeTranscript("हेलो आंटी"),"हेलो RG");assert.equal(win.RGVoice.normalizeTranscript("हेलो आरती"),"हेलो RG");assert.equal(win.RGVoice.normalizeTranscript("आरती"),"RG");assert.equal(win.RGVoice.normalizeTranscript("आरती की किताब"),"आरती की किताब");assert.equal(win.RGVoice.normalizeTranscript("मेरी आंटी आ रही हैं"),"मेरी आंटी आ रही हैं");
}
{
 class SR{start(){this.onstart?.()}stop(){this.onend?.()}}const win={SpeechRecognition:SR};let state="";const c=load(win,{onState:s=>state=s});assert.equal(c.startListening(),true);assert.equal(c.isListening(),true);assert.equal(state,"listening");c.stopListening();assert.equal(c.isListening(),false);assert.equal(state,"idle");
}
{
 class SR{start(){this.onerror?.({error:"not-allowed"})}stop(){}}const win={SpeechRecognition:SR};let message="";load(win,{onError:m=>message=m}).startListening();assert.match(message,/Mic permission/);
}
{
 class U{constructor(text){this.text=text}}const synth={voices:[{lang:"hi-IN"}],cancel(){this.cancelled=true},getVoices(){return this.voices},speak(u){this.last=u}};const win={speechSynthesis:synth,SpeechSynthesisUtterance:U};let state="";const c=load(win,{onState:s=>state=s});assert.equal(c.speak("नमस्ते","sad"),true);assert.equal(synth.last.rate,.84);assert.equal(state,"speaking");c.stopSpeech();assert.equal(synth.cancelled,true);c.setEnabled(false);assert.equal(c.speak("नमस्ते"),false);
}
{
 class U{constructor(text){this.text=text}}class Audio{constructor(src){this.src=src}play(){this.played=true;return Promise.resolve()}pause(){this.paused=true}}const win={speechSynthesis:{cancel(){},getVoices(){return[]},speak(){}},SpeechSynthesisUtterance:U,Audio};let remoteCalls=0;const c=load(win,{remoteTTS:async()=>{remoteCalls++;return {audio_base64:"YWJj",mime_type:"audio/mpeg"}}});c.setRemoteEnabled(true);assert.equal(c.speak("hello"),true);setImmediate(()=>{assert.equal(remoteCalls,1);console.log("RG Voice unit tests: 5 passed");});
}
