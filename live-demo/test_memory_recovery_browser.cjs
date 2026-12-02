/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:24443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/memory-recovery-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 24443',checks:[]};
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
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'test_memory_recovery_server.py'),token],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Test ready');i++){if(server.exitCode!==null)throw Error('Isolated recovery server failed');await delay(100);}
  assert(serverLog.includes('Test ready'));
  browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const f=await fixture(),p=f.p,box=p.getByRole('checkbox',{name:'Remember this session',exact:true});
  await p.waitForFunction(()=>!document.querySelector('#remember-session').disabled);
  const cookies=await f.context.cookies(base);const cookie=cookies.find(c=>c.name==='__Host-OrayaMemory');
  assert(cookie);assert(cookie.secure&&cookie.httpOnly);assert.equal(cookie.sameSite,'Strict');assert.equal(cookie.path,'/');
  assert.equal(await p.evaluate(()=>document.cookie.includes('__Host-OrayaMemory')),false);
  assert.equal(await box.isChecked(),false);
  await box.check();await p.waitForFunction(()=>liveMemory.enabled);
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await f.b('Read text').click();await p.waitForFunction(()=>!ocrJob);
  assert((await p.locator('#memory-status').innerText()).includes('saved to this session'));
  const sid=await p.locator('#memory-session').innerText();
  await p.reload();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.includes('Previous session history is available'));
  assert.equal(await p.locator('#memory-session').innerText(),sid);assert.equal(await box.isChecked(),false);
  assert.equal(await p.evaluate(()=>liveMemory.enabled),false);
  assert.equal(await p.locator('#ocr-result').innerText(),'');
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#history-items').options.length===2);
  await p.locator('#history-items').selectOption({index:1});await p.waitForFunction(()=>!!liveMemory.selectedEvidence);assert.equal(await p.locator('#recalled-text').innerText(),'ROOM 204');
  assert((await p.locator('#recalled-time').innerText()).includes('not the current view'));
  const focusBefore=await p.evaluate(()=>document.activeElement.id);
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.startsWith('Loaded 1'));
  assert.equal(await p.evaluate(()=>document.activeElement.id),'recent-captures');
  evidence.checks.push('Real Secure HttpOnly SameSite cookie; reload restores owned SQL-double history; consent off; current OCR temporary; stable focus and past labels');
  await f.field.fill('What was the last text you read?');await f.b('Ask Oraya').click();await p.waitForFunction(()=>!ocrJob);
  assert.equal(await p.locator('#answer-text').innerText(),'ROOM 204');assert.equal(await box.isChecked(),false);
  assert.equal(await p.evaluate(()=>stream),null);
  await f.b('Read answer aloud').click();await p.waitForFunction(()=>spoken.length>0);
  assert((await p.evaluate(()=>spoken.at(-1).text)).startsWith('Past capture at '));
  assert((await p.evaluate(()=>spoken.at(-1).text)).includes('ROOM 204'));
  await f.b('Stop speaking').click();
  evidence.checks.push('Camera-off Ask last text uses real authorized retrieval and observation revalidation with SQL double; consent remains off; recalled speech mock has capture-time introduction');

  await f.b('Clear session memory').click();await f.b('Delete saved captures').click();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.includes('Session memory cleared'));
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.startsWith('Loaded 0'));
  assert.equal(await box.isChecked(),false);
  await f.context.clearCookies();await p.reload();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.includes('No previous history credential'));
  assert.notEqual(await p.locator('#memory-session').innerText(),sid);assert.equal(await box.isChecked(),false);
  evidence.checks.push('Recovered session can be cleared with consent off; clearing cookies creates a separate empty scope');
  await p.route('**/api/memory/history',r=>r.fulfill({status:410,contentType:'application/json',body:JSON.stringify({error:{code:'expired',message:'Saved history expired.'}})}));
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.includes('Saved history access expired'));
  assert.equal(await box.isChecked(),false);assert.equal(await p.locator('#history-items option').count(),0);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'recent-captures');
  evidence.checks.push('Controlled expiry clears recalled history, leaves consent off and announces a concise status without moving focus');

  assert.deepEqual(f.errors,[]);await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{
  if(browser)await browser.close();
  if(server&&server.exitCode===null){server.stdin.end('stop\n');await once(server,'exit');}
  await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));
 }
})();
