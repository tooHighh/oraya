/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:21443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/question-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 21443',checks:[]};
async function fixture(mode='standard'){
 const context=await browser.newContext({ignoreHTTPSErrors:true,permissions:['camera'],viewport:{width:420,height:1000}});
 await context.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await context.addInitScript(mode=>{
  Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
  Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});
  window.attempts=[];window.activeRecognizers=new Set();window.spoken=[];window.cancelCount=0;window.failStart=false;window.failSpeechCancel=false;
  window.questionAnnouncements=[];window.storageWrites=0;window.cameraConstraints=[];
  Storage.prototype.setItem=function(){storageWrites++;throw Error('Unexpected persistence');};
  class MockRecognition {
   start(){if(failStart)throw new DOMException('controlled start failure','NotAllowedError');attempts.push(this);activeRecognizers.add(this);}
   stop(){this.stops=(this.stops||0)+1;}
   abort(){this.aborts=(this.aborts||0)+1;}
   end(){activeRecognizers.delete(this);this.onend?.();}
   result(segments){this.onresult?.({resultIndex:0,results:segments.map(([text,final])=>{const r=[{transcript:text}];r.isFinal=final;return r;})});}
  }
  Object.defineProperty(window,'SpeechRecognition',{value:mode==='standard'?MockRecognition:undefined,configurable:true});
  Object.defineProperty(window,'webkitSpeechRecognition',{value:mode==='prefixed'?MockRecognition:undefined,configurable:true});
  const synth=new EventTarget();synth.getVoices=()=>[{name:'Any test voice',lang:'en-US'}];
  synth.cancel=()=>{if(failSpeechCancel)throw Error('controlled cancel failure');cancelCount++;};
  synth.speak=u=>{spoken.push(u);};
  Object.defineProperty(window,'speechSynthesis',{value:synth,configurable:true});
  Object.defineProperty(window,'SpeechSynthesisUtterance',{value:class{constructor(text){this.text=text;}},configurable:true});
  navigator.mediaDevices.getUserMedia=async constraints=>{
   cameraConstraints.push(constraints);if(constraints.audio!==false)throw Error('Unexpected microphone request through camera capture');
   const c=document.createElement('canvas');c.width=640;c.height=480;const ctx=c.getContext('2d'),s=c.captureStream(0),t=s.getVideoTracks()[0];
   const timer=setInterval(()=>{if(t.readyState==='ended'){clearInterval(timer);return;}ctx.fillStyle='white';ctx.fillRect(0,0,640,480);t.requestFrame();},80);
   return s;
  };
  addEventListener('DOMContentLoaded',()=>new MutationObserver(()=>questionAnnouncements.push(document.querySelector('#question-status').textContent))
    .observe(document.querySelector('#question-status'),{childList:true,subtree:true}));
 },mode);
 const p=await context.newPage(),errors=[],requests=[];p.on('pageerror',e=>errors.push(e.name));
 p.on('request',r=>requests.push({url:r.url(),body:r.postDataBuffer()}));
 await p.route('**/api/read-text',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:r.request().headers()['x-oraya-request'],status:'ok',raw_text:'ROOM 204'})}));
 const response=await p.goto(base+'/phone?room='+token);await p.waitForFunction(()=>!!clientId);
 assert(response.headers()['permissions-policy'].includes('microphone=(self)'));
 const b=name=>p.getByRole('button',{name,exact:true});const field=p.getByRole('textbox',{name:'Your question',exact:true});
 const state=async s=>assert.equal(await p.locator('#question-status').getAttribute('data-state'),s);
 const disabled=async name=>assert.equal(await b(name).getAttribute('aria-disabled'),'true');
 const enabled=async name=>assert.equal(await b(name).getAttribute('aria-disabled'),'false');
 return {p,context,b,field,state,disabled,enabled,errors,requests};
}
async function close(f){assert.deepEqual(f.errors,[]);assert.equal(await f.p.evaluate(()=>storageWrites),0);await f.context.close();await delay(8500);}
(async()=>{
 try{
  await mkdir(path.dirname(output),{recursive:true});
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','21443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}
  assert(serverLog.includes('Laptop:'));
  browser=await chromium.launch({executablePath:process.env.ORAYA_BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const capability=await browser.newPage();
  evidence.installedBrowserCapabilities=await capability.evaluate(()=>({standardRecognition:typeof SpeechRecognition==='function',prefixedRecognition:typeof webkitSpeechRecognition==='function',speechSynthesis:!!window.speechSynthesis}));
  await capability.close();
  let f=await fixture('unsupported');await f.state('unsupported');
  await f.disabled('Ask by voice');await f.disabled('Stop listening');await f.disabled('Cancel listening');
  await f.field.fill('Typed fallback remains editable.');assert.equal(await f.field.inputValue(),'Typed fallback remains editable.');
  assert.equal(await f.p.evaluate(()=>attempts.length),0);assert.equal(await f.p.locator('form, button[type=submit]').count(),0);assert.equal(await f.b('Ask Oraya').count(),1);
  evidence.checks.push('Unsupported recognition: labeled typed field usable without microphone; explicit Ask available but no automatic submission');await close(f);

  f=await fixture();const p=f.p;await f.state('idle');
  assert.equal(await p.evaluate(()=>attempts.length),0);assert.equal(await p.evaluate(()=>cameraConstraints.length),0);
  assert.equal(await p.locator('#question-privacy').isVisible(),true);
  await f.field.fill('Previous typed question');
  await f.b('Ask by voice').focus();await p.keyboard.press('Enter');await f.state('listening');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'ask-voice');
  await f.b('Ask by voice').click({force:true});assert.equal(await p.evaluate(()=>attempts.length),1);
  assert.deepEqual(await p.evaluate(()=>[attempts[0].lang,attempts[0].continuous,attempts[0].interimResults]),['en-US',false,true]);
  await p.evaluate(()=>{attempts[0].onstart();attempts[0].result([['Interim draft',false]]);});
  assert.equal(await f.field.inputValue(),'Previous typed question');assert.equal(await p.locator('#question-draft').textContent(),'Interim draft');
  await p.evaluate(()=>attempts[0].result([['What is this?',true]]));
  assert.equal(await f.field.inputValue(),'Previous typed question');
  await f.b('Stop listening').focus();await p.keyboard.press('Space');await f.state('processing');await f.disabled('Stop listening');await f.enabled('Cancel listening');
  assert.equal(await p.evaluate(()=>attempts[0].stops),1);
  await p.evaluate(()=>attempts[0].end());await f.state('completed');assert.equal(await f.field.inputValue(),'What is this?');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'stop-listening');assert.equal(await p.evaluate(()=>spoken.length),0);
  evidence.checks.push('Explicit English start only; repeated taps ignored; interim/final text separate until end; Stop retains final transcript; Enter/Space and stable focus');

  await f.field.fill('Keep this question');await f.b('Ask by voice').click();
  await p.evaluate(()=>attempts.at(-1).result([['Discard this final',true]]));await f.b('Cancel listening').click();await f.state('cancelled');
  assert.equal(await f.field.inputValue(),'Keep this question');assert.equal(await p.locator('#question-draft').textContent(),'');
  await f.disabled('Ask by voice');
  await p.evaluate(()=>{window.cancelledAttempt=attempts.at(-1);cancelledAttempt.result([['STALE',true]]);cancelledAttempt.end();});await f.enabled('Ask by voice');
  await f.b('Ask by voice').click();
  await p.evaluate(()=>{cancelledAttempt.onstart();cancelledAttempt.onresult({results:[]});cancelledAttempt.onend();cancelledAttempt.onerror({error:'network'});});await f.state('listening');
  assert.equal(await p.evaluate(()=>activeRecognizers.size),1);
  await f.field.fill('Edited during recognition');
  await p.evaluate(()=>{attempts.at(-1).result([['Fresh voice candidate',true]]);attempts.at(-1).end();});await f.state('completed');
  assert.equal(await f.field.inputValue(),'Edited during recognition');
  assert.equal(await p.locator('#question-transcript').textContent(),'Fresh voice candidate');
  await f.b('Use voice transcript').click();assert.equal(await f.field.inputValue(),'Fresh voice candidate');
  evidence.checks.push('Cancel discards attempt and preserves question; waits for native end before retry; stale callbacks cannot affect newer session; manual edits preserved with explicit Use voice transcript');

  await f.b('Ask by voice').click();
  await f.field.fill('Temporary edit');await f.field.fill('Fresh voice candidate');
  await p.evaluate(()=>{attempts.at(-1).result([['Different replacement',true]]);attempts.at(-1).end();});
  assert.equal(await f.field.inputValue(),'Fresh voice candidate');
  evidence.checks.push('Editing and restoring the original field value still prevents automatic transcript overwrite');

  const raw='<img src=x onerror=window.injected=true> & "where?"';
  await f.b('Ask by voice').click();await p.evaluate(text=>{attempts.at(-1).result([[text,true]]);attempts.at(-1).end();},raw);
  assert.equal(await f.field.inputValue(),raw);assert.equal(await p.locator('#question-transcript img').count(),0);assert.equal(await p.evaluate(()=>window.injected),undefined);
  for(const text of await p.locator('[aria-live]').allTextContents())assert(!text.includes(raw));
  await f.field.fill('Private typed fixture');
  for(const [code,expected] of [['not-allowed','permission-denied'],['service-not-allowed','permission-denied'],['no-speech','empty'],['network','error'],['audio-capture','error'],['language-not-supported','error']]){
   await f.b('Ask by voice').click();await p.evaluate(code=>attempts.at(-1).onerror({error:code}),code);await f.state(expected);
   assert.equal(await f.field.inputValue(),'Private typed fixture');await p.evaluate(()=>attempts.at(-1).end());await f.enabled('Ask by voice');
  }
  await f.b('Ask by voice').click();await p.evaluate(()=>attempts.at(-1).end());await f.state('empty');
  await p.evaluate(()=>failStart=true);await f.b('Ask by voice').click();await f.state('permission-denied');await p.evaluate(()=>failStart=false);
  evidence.checks.push('Permission/service denial, silence, empty natural end, network/microphone/language errors and thrown start failure; typed question preserved; HTML-like text remains plain and outside live regions');

  // Controlled virtual browser time, no real 30-second microphone wait.
  await p.clock.install();await f.b('Ask by voice').click();await p.clock.fastForward(30001);await f.state('processing');
  assert.equal(await p.evaluate(()=>attempts.at(-1).stops),1);
  await p.clock.fastForward(8001);await f.state('error');await p.evaluate(()=>attempts.at(-1).end());await p.clock.resume();
  await f.enabled('Ask by voice');evidence.checks.push('30-second listening cap and 8-second finalization timeout verified with virtual browser clock');

  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await f.b('Read text').click();await p.waitForFunction(()=>document.querySelector('#read-aloud').getAttribute('aria-disabled')==='false');
  await f.b('Read aloud').click();assert.equal(await p.locator('#speech-status').getAttribute('data-state'),'speaking');
  const cancels=await p.evaluate(()=>cancelCount);
  await f.b('Ask by voice').click();assert((await p.evaluate(()=>cancelCount))>cancels);
  await f.disabled('Read aloud');await f.disabled('Repeat');
  const utterances=await p.evaluate(()=>spoken.length);await f.b('Repeat').click({force:true});assert.equal(await p.evaluate(()=>spoken.length),utterances);
  assert.equal(await p.evaluate(()=>stream.getVideoTracks()[0].readyState),'live');
  await f.b('Read text').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await f.disabled('Read aloud');await f.disabled('Repeat');
  await f.b('Stop listening').click();await p.evaluate(()=>attempts.at(-1).end());
  assert.equal(await p.evaluate(()=>stream.getVideoTracks()[0].readyState),'live');await f.enabled('Read aloud');
  assert.equal(await p.evaluate(()=>spoken.length),utterances);
  await f.b('Read aloud').click();await p.evaluate(()=>failSpeechCancel=true);const count=await p.evaluate(()=>attempts.length);
  await f.b('Ask by voice').click();await f.state('error');assert.equal(await p.evaluate(()=>attempts.length),count);
  await p.evaluate(()=>{failSpeechCancel=false;spokenPlayback.cancel();});
  evidence.checks.push('Starting recognition cancels playback; playback blocked during recognition/processing; Stop listening preserves live camera; playback cancel failure prevents microphone start');

  await f.field.fill('Keep through camera session');await f.b('Ask by voice').click();
  await p.evaluate(()=>window.cameraAttempt=attempts.at(-1));await f.b('Stop camera').click();await f.state('cancelled');
  assert.equal(await f.field.inputValue(),'Keep through camera session');await p.evaluate(()=>cameraAttempt.end());
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await p.evaluate(()=>{cameraAttempt.result([['STALE CAMERA',true]]);cameraAttempt.onerror({error:'network'});});await f.state('cancelled');
  assert.equal(await f.field.inputValue(),'Keep through camera session');
  assert(await p.evaluate(()=>cameraConstraints.every(c=>c.audio===false)&&stream.getAudioTracks().length===0));
  await f.b('Ask by voice').click();await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));});await f.state('cancelled');
  await p.evaluate(()=>attempts.at(-1).end());
  assert.equal(await f.field.inputValue(),'Keep through camera session');
  await p.evaluate(()=>Object.defineProperty(document,'hidden',{configurable:true,get:()=>false}));
  await f.b('Ask by voice').click();await p.evaluate(()=>dispatchEvent(new Event('pagehide')));await f.state('cancelled');
  await p.evaluate(()=>{attempts.at(-1).result([['STALE PAGE',true]]);attempts.at(-1).end();});
  assert.equal(await f.field.inputValue(),'Keep through camera session');
  assert(f.requests.every(r=>!r.url.includes('/audio')&&!r.url.includes('/question')));
  assert(f.requests.every(r=>!r.body?.includes(Buffer.from('Private typed fixture'))));
  assert(!serverLog.includes('Private typed fixture'));
  evidence.checks.push('Camera Stop/restart, background and page exit abort recognition without stale commits; camera acquisition always audio:false; no audio/question backend requests or browser storage');
  await close(f);

  f=await fixture('prefixed');await f.field.fill('Existing question');await f.b('Ask by voice').click();
  await f.p.evaluate(()=>{attempts[0].result([['one',true],['two interim',false]]);attempts[0].result([['one',true],['two final',true]]);attempts[0].end();});
  assert.equal(await f.field.inputValue(),'one two final');
  await f.b('Ask by voice').click();await f.p.evaluate(()=>attempts.at(-1).onnomatch());await f.state('empty');await f.p.evaluate(()=>attempts.at(-1).end());
  await f.field.fill('');await f.p.locator('.question-panel').screenshot({path:path.join(__dirname,'test-output/question-controls.png')});
  await f.p.clock.install();await f.b('Ask by voice').click();await f.b('Cancel listening').click();await f.p.clock.fastForward(8001);
  await f.state('error');await f.disabled('Ask by voice');await f.field.fill('Typing still works after shutdown failure');
  assert.equal(await f.field.inputValue(),'Typing still works after shutdown failure');
  evidence.checks.push('Prefixed feature detection, accumulated result replacement without duplication, nomatch, and missing shutdown callback lock with usable typing');
  await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
