/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:23443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/memory-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 23443',checks:[]};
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
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','23443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}
  assert(serverLog.includes('Laptop:'));
  browser=await chromium.launch({executablePath:process.env.ORAYA_BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const f=await fixture(),p=f.p,box=p.getByRole('checkbox',{name:'Remember this session',exact:true});
  let enabled=false,generation=0,entries=[],tickets=new Map(),saveCalls=0,ocrCalls=0,failSave=false,failEnable=false,failClear=false,empty=false;
  let pendingOCR=null,pendingHistory=null;
  await p.unroute('**/api/read-text');
  const respond=(r,status,data)=>r.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  await p.route('**/api/read-text',async route=>{
   ocrCalls++;const headers=route.request().headers(),id=headers['x-oraya-request'];
   const requested=headers['x-oraya-memory-generation'];const captured=headers['x-oraya-captured-at'];
   if(pendingOCR)await pendingOCR;
   const raw=empty?'':'<b>ROOM</b> 204 & exit';
   const entry={observation_identity:id,browser_capture_at_utc:captured||'2026-11-23T10:00:00.000000Z',server_received_at_utc:'2026-11-23T10:01:00.000000Z',ocr_status:empty?'empty':'ok',raw_ocr_text:raw,width:640,height:480};
   const data={request_id:id,status:entry.ocr_status,raw_text:raw};
   if(requested!==undefined){
    if(enabled && String(generation)===requested){tickets.set(id,entry);data.memory={status:'ready',observation:id,generation};}
    else data.memory={status:'not-saved',message:'Memory changed.'};
   }
   return respond(route,200,data);
  });
  await p.route('**/api/memory/*',async route=>{
   const action=route.request().url().split('/').at(-1),data=JSON.parse(route.request().postData());
   if(action==='recover'){enabled=false;generation++;tickets.clear();return respond(route,200,{status:'restored',enabled:false,generation,session_identity:'00000000-0000-4000-8000-000000000001',retention_hours:24});}
   if(action==='control'){
    if(data.enabled&&failEnable)return respond(route,503,{error:{message:'MySQL unavailable. OCR still works.'}});
    enabled=data.enabled;generation++;tickets.clear();return respond(route,200,{enabled,generation});
   }
   if(action==='save'){
    saveCalls++;
    if(failSave)return respond(route,503,{error:{message:'Commit not confirmed. Retry safely.'}});
    if(!enabled||data.generation!==generation||!tickets.has(data.observation))return respond(route,409,{error:{message:'Memory changed.'}});
    if(!entries.some(e=>e.observation_identity===data.observation))entries.push(tickets.get(data.observation));
    return respond(route,200,{status:'saved'});
   }
   if(action==='cancel'){tickets.delete(data.observation);return respond(route,200,{status:'cancelled'});}
   if(action==='observation'){const entry=entries.find(e=>e.observation_identity===data.observation);return entry?respond(route,200,{entry,generation}):respond(route,410,{error:{code:'deleted',message:'Past capture deleted.'}});}
   if(action==='history'){
    let rows=entries.filter(e=>(!data.keyword||e.raw_ocr_text.includes(data.keyword))&&(!data.start||Date.parse(e.server_received_at_utc)>=Date.parse(data.start))&&(!data.end||Date.parse(e.server_received_at_utc)<=Date.parse(data.end)));
    if(pendingHistory)await pendingHistory;
    return respond(route,200,{entries:rows});
   }
   if(action==='clear'){
    enabled=false;generation++;tickets.clear();
    if(failClear)return respond(route,503,{error:{message:'Owned image cleanup incomplete. Retry Clear.'}});
    entries=[];return respond(route,200,{status:'cleared',enabled:false,generation});
   }
   throw Error('Unexpected memory action');
  });
  const read=async()=>{await f.b('Read text').click();await p.waitForFunction(()=>!ocrJob);};
  const memoryText=()=>p.locator('#memory-status').innerText();
  assert.equal(await box.isChecked(),false);
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await read();assert.equal(saveCalls,0);assert.equal(entries.length,0);assert.equal(await p.locator('#ocr-result').textContent(),'<b>ROOM</b> 204 & exit');
  const firstOCR=f.requests.find(r=>r.url.endsWith('/api/read-text'));assert(firstOCR);
  failEnable=true;await box.click();await p.waitForFunction(()=>!document.querySelector('#remember-session').checked);
  assert((await memoryText()).includes('OCR still works'));await read();assert.equal(saveCalls,0);failEnable=false;
  await box.focus();await p.keyboard.press('Space');await p.waitForFunction(()=>liveMemory.enabled);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'remember-session');assert.equal(entries.length,0);
  await read();assert.equal(saveCalls,1);assert.equal(entries.length,1);assert((await memoryText()).includes('saved to this session'));
  assert.equal(ocrCalls,3);
  evidence.checks.push('Memory off default and unavailable MySQL leave OCR working; enabling starts future-only storage; one OCR call per capture, separate save confirmation and stable checkbox focus');
  failSave=true;await read();assert((await memoryText()).includes('Text read, but not saved'));assert.equal(await p.locator('#ocr-status').innerText(),'Text read. Recognized text is below. Swipe forward to read it.');
  assert.equal(entries.length,1);await f.enabled('Retry saving last capture');
  failSave=false;const calls=saveCalls;await f.b('Retry saving last capture').click();await p.waitForFunction(()=>!liveMemory.saving);assert.equal(saveCalls,calls+1);assert.equal(entries.length,2);
  empty=true;await read();assert.equal(entries.length,3);assert.equal(entries.at(-1).ocr_status,'empty');empty=false;
  await box.uncheck();await p.waitForFunction(()=>!liveMemory.enabled&&document.querySelector('#memory-status').textContent.startsWith('Session memory off.'));
  await read();assert.equal(entries.length,3);
  evidence.checks.push('Save failure is distinct from OCR failure; retry saves without rerunning OCR; empty OCR stored distinctly; turning off retains saved entries and stops future saves');
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#history-items').options.length===4);
  await p.getByLabel('Choose a past capture',{exact:true}).selectOption(entries[0].observation_identity);
  await p.waitForFunction(()=>document.querySelector('#recalled-text').textContent==='<b>ROOM</b> 204 & exit');
  assert.equal(await p.locator('#recalled-text').textContent(),'<b>ROOM</b> 204 & exit');assert.equal(await p.locator('#recalled-text b').count(),0);
  assert((await p.locator('#recalled-time').innerText()).includes('not the current view'));
  await f.b('Read stored text aloud').click();await p.waitForFunction(()=>spokenPlayback.state==='speaking');assert((await p.evaluate(()=>spoken.at(-1).text)).startsWith('Past capture at '));assert((await p.evaluate(()=>spoken.at(-1).text)).endsWith('<b>ROOM</b> 204 & exit'));
  assert((await p.locator('#speech-source').innerText()).includes('past stored capture'));
  await f.b('Stop speaking').click();await f.b('Stop camera').click();
  await f.b('Read stored text aloud').click();await p.waitForFunction(()=>spokenPlayback.state==='speaking');assert((await p.evaluate(()=>spoken.at(-1).text)).startsWith('Past capture at '));assert((await p.evaluate(()=>spoken.at(-1).text)).endsWith('<b>ROOM</b> 204 & exit'));
  await f.b('Ask by voice').click();await f.disabled('Read stored text aloud');await f.b('Cancel listening').click();await p.evaluate(()=>attempts.at(-1).end());
  await f.b('Read stored text aloud').click();await p.waitForFunction(()=>spokenPlayback.state==='speaking');await f.b('Stop speaking').click();await f.b('Repeat').click();await p.waitForFunction(()=>spokenPlayback.state==='speaking');assert((await p.evaluate(()=>spoken.at(-1).text)).endsWith('<b>ROOM</b> 204 & exit'));await f.b('Stop speaking').click();
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await p.getByLabel('Keyword (literal text substring)',{exact:true}).fill('absent');await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#history-items').options.length===1);
  await p.getByLabel('Keyword (literal text substring)',{exact:true}).fill('ROOM');
  await p.getByLabel('From server receipt time (inclusive, your local time)',{exact:true}).fill('2026-11-23T00:00');
  await p.getByLabel('To server receipt time (inclusive, your local time)',{exact:true}).fill('2026-11-24T00:00');
  await f.b('Recent captures').click();await p.waitForFunction(()=>document.querySelector('#history-items').options.length===3);
  const historyRequests=f.requests.filter(r=>r.url.endsWith('/api/memory/history'));const filters=JSON.parse(historyRequests.at(-1).body.toString());assert.equal(filters.keyword,'ROOM');assert(filters.start.endsWith('Z')&&filters.end.endsWith('Z'));
  await f.b('Clear session memory').click();assert.equal(await p.evaluate(()=>document.activeElement.id),'clear-memory');
  await f.b('Keep saved captures').click();assert.equal(entries.length,3);assert.equal(await p.evaluate(()=>document.activeElement.id),'clear-memory');
  evidence.checks.push('Scoped chronological history, literal keyword/time filter requests, safe plain recalled text, explicitly labeled past-capture playback and Repeat; confirmation cancel deletes nothing and restores trigger focus');
  // Disable before a delayed OCR result: no confirmation/save may follow.
  await box.check();await p.waitForFunction(()=>liveMemory.enabled);
  let release;pendingOCR=new Promise(r=>release=r);const before=saveCalls;
  await f.b('Read text').click();await p.waitForFunction(()=>!!ocrJob);await box.uncheck();await p.waitForFunction(()=>!liveMemory.enabled);
  pendingOCR=null;release();await p.waitForFunction(()=>!ocrJob);assert.equal(saveCalls,before);assert.equal(entries.length,3);
  // Clear while OCR is pending. A late history response also must not resurrect entries.
  await box.check();await p.waitForFunction(()=>liveMemory.enabled);pendingOCR=new Promise(r=>release=r);
  await f.b('Read text').click();await p.waitForFunction(()=>!!ocrJob);
  await f.b('Clear session memory').click();await f.b('Delete saved captures').click();await p.waitForFunction(()=>!liveMemory.clearing);
  assert.equal(entries.length,0);assert.equal(await box.isChecked(),false);
  pendingOCR=null;release();await p.waitForFunction(()=>!ocrJob);assert.equal(saveCalls,before);assert((await memoryText()).includes('not saved'));
  assert.equal(await p.locator('#ocr-result').textContent(),'<b>ROOM</b> 204 & exit');
  await f.disabled('Read stored text aloud');assert.equal(await p.locator('#recalled-text').textContent(),'');
  evidence.checks.push('Disable/clear during delayed OCR prevents later save; clear turns memory off, invalidates recall, and preserves only current temporary OCR display');
  failClear=true;await f.b('Delete saved captures').click();await p.waitForFunction(()=>!liveMemory.clearing);assert((await memoryText()).includes('Clear incomplete'));
  failClear=false;await f.b('Delete saved captures').click();await p.waitForFunction(()=>!liveMemory.clearing);assert((await memoryText()).includes('Session memory cleared'));
  // Stale history response ignored after a second successful clear.
  let releaseHistory;pendingHistory=new Promise(r=>releaseHistory=r);await f.b('Recent captures').click();await delay(100);
  await f.b('Delete saved captures').click();await p.waitForFunction(()=>!liveMemory.clearing);pendingHistory=null;releaseHistory();await delay(100);
  assert.equal(await p.locator('#history-items option').count(),0);
  assert.equal(await p.evaluate(()=>storageWrites),0);assert(f.requests.filter(r=>r.url.includes('/api/memory/')).every(r=>!r.body?.includes(Buffer.from('Previous typed question'))));
  evidence.checks.push('Clear failure is honest and retryable; stale history ignored after clear; no browser-storage or question/audio persistence');
  await box.check();await p.waitForFunction(()=>liveMemory.enabled);
  const oldVersion=await p.evaluate(()=>liveMemory.version),oldGeneration=await p.evaluate(()=>liveMemory.generation);
  await p.evaluate(()=>liveMemory.joined('mock-new-authenticated-client'));
  assert.equal(await box.isChecked(),false);await p.evaluate(()=>liveMemory.queue);assert.notEqual(await p.evaluate(()=>liveMemory.generation),oldGeneration);
  assert((await p.evaluate(()=>liveMemory.version))>oldVersion);await p.waitForFunction(()=>document.querySelector('#memory-status').textContent.includes('Previous session history is available'));
  assert.equal(await box.isChecked(),false);assert.equal(await p.evaluate(()=>liveMemory.enabled),false);
  evidence.checks.push('A new authorized phone identity resets memory off and invalidates prior generation/history state');
  await p.locator('.memory-panel').screenshot({path:path.join(__dirname,'test-output/memory-controls.png')});
  assert.deepEqual(f.errors,[]);await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
