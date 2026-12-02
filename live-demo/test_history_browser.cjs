/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:25443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/history-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 25443',checks:[]};
let memoryRoute;
async function fixture(mode='standard'){
 const context=await browser.newContext({ignoreHTTPSErrors:true,permissions:['camera'],viewport:{width:420,height:1000}});
 await context.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await context.addInitScript(mode=>{
  Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
  Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});
  window.attempts=[];window.activeRecognizers=new Set();window.spoken=[];window.cancelCount=0;window.failStart=false;window.failSpeechCancel=false;
  window.questionAnnouncements=[];window.captureCalls=0;
  const draw=CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage=function(...args){if(args[0] instanceof HTMLVideoElement)captureCalls++;return draw.apply(this,args);};window.storageWrites=0;window.cameraConstraints=[];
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
   const timer=setInterval(()=>{if(t.readyState==='ended'){clearInterval(timer);return;}ctx.fillStyle=window.frameColor||'white';ctx.fillRect(0,0,640,480);t.requestFrame();},80);
   return s;
  };
  addEventListener('DOMContentLoaded',()=>new MutationObserver(()=>questionAnnouncements.push(document.querySelector('#question-status').textContent))
    .observe(document.querySelector('#question-status'),{childList:true,subtree:true}));
 },mode);
 const p=await context.newPage(),errors=[],requests=[];p.on('pageerror',e=>errors.push(e.name));
 p.on('request',r=>requests.push({url:r.url(),body:r.postDataBuffer()}));
 await p.route('**/api/read-text',r=>r.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:r.request().headers()['x-oraya-request'],status:'ok',raw_text:'ROOM 204'})}));
 await p.route('**/api/memory/*',r=>memoryRoute(r));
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
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','25443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}
  assert(serverLog.includes('Laptop:'));
  browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const id=i=>'00000000-0000-4000-8000-'+String(i).padStart(12,'0');
  let entries=Array.from({length:23},(_,i)=>({observation_identity:id(i+1),browser_capture_at_utc:'2026-11-24T09:59:00.000000Z',server_received_at_utc:'2026-11-24T09:59:00.000000Z',ocr_status:'ok',raw_ocr_text:i===22?'<b>LIBRARY</b> & exit':'LIBRARY '+(i+1),width:640,height:480}));
  let failure=null,pendingRetrieve=null,pendingObservation=null,generation=1,retrievals=[],observationCalls=0;
  const reply=(r,status,body)=>r.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
  memoryRoute=async r=>{
   const action=r.request().url().split('/').at(-1),data=JSON.parse(r.request().postData());
   if(action==='recover')return reply(r,200,{status:'restored',enabled:false,generation,retention_hours:24,session_identity:id(90),expires_at_utc:'2026-11-25T10:00:00Z'});
   if(action==='retrieve'){
    retrievals.push(data);if(pendingRetrieve)await pendingRetrieve;
    if(failure)return reply(r,failure==='expired'?410:503,{error:{code:failure,message:failure==='expired'?'Saved history expired.':'Database lookup failed. Try again.'}});
    let rows=entries.filter(e=>(!data.keyword||e.raw_ocr_text.toLowerCase().includes(data.keyword.toLowerCase()))&&(!data.start||e.server_received_at_utc>=data.start)&&(!data.end||e.server_received_at_utc<=data.end));
    if(data.mode==='last')rows=rows.slice(-1);else if(data.mode==='previous')rows=rows.slice(-2,-1);
    if(data.cursor)rows=rows.filter(e=>e.observation_identity>data.cursor.observation);
    const page=rows.slice(0,10),more=rows.length>10?{time:page.at(-1).server_received_at_utc,observation:page.at(-1).observation_identity}:null;
    return reply(r,200,{status:!entries.length?'no_history':page.length?'ok':'no_match',entries:page,next_cursor:more,anchor:data.anchor||'2026-11-24T10:00:00.000000Z',generation});
   }
   if(action==='observation'){
    observationCalls++;if(pendingObservation)await pendingObservation;
    const entry=entries.find(e=>e.observation_identity===data.observation);
    return entry?reply(r,200,{entry,generation}):reply(r,410,{error:{code:'deleted',message:'Saved observation deleted. Search again.'}});
   }
   if(action==='clear'){entries=[];generation++;return reply(r,200,{status:'cleared',generation,enabled:false});}
   if(action==='control')return reply(r,200,{enabled:data.enabled,generation:++generation});
   throw Error('Unexpected mocked history action');
  };
  const f=await fixture(),p=f.p;
  await p.waitForFunction(()=>!document.querySelector('#remember-session').disabled);
  const ask=async q=>{await f.field.fill(q);await f.b('Ask Oraya').click();await p.waitForFunction(()=>!ocrJob);};
  const status=()=>p.locator('#answer-status').innerText();
  const supported=['What was the last text you read?','Read the previous capture.','Find earlier text containing library.','What text did you read in the last five minutes?'];
  assert((await p.evaluate(q=>q.map(historyIntent),supported)).every(Boolean));
  for(const q of ['What was on the door?','Read the previous capture and translate it','Do not read the previous capture','Find earlier text containing library and door','What was the last text you read??','<b>Read the previous capture</b>']){
   await ask(q);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'unsupported');
  }
  assert.equal(retrievals.length,0);assert.equal(await p.evaluate(()=>captureCalls),0);
  await ask(supported[0]);assert.equal(await p.locator('#answer-text').innerText(),'<b>LIBRARY</b> & exit');assert.equal(await p.locator('#answer-text b').count(),0);
  assert((await p.locator('#answer-metadata').innerText()).includes(id(23)));assert((await p.locator('#answer-metadata').innerText()).includes('Past capture, not the current view'));
  assert.equal(await p.evaluate(()=>captureCalls),0);assert.equal(await p.locator('#remember-session').isChecked(),false);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'ask-oraya');
  assert.equal(await p.evaluate(()=>spoken.length),0);
  await f.b('Read answer aloud').click();await p.waitForFunction(()=>spoken.length===1);
  const speech=await p.evaluate(()=>spoken.at(-1).text);assert(speech.startsWith('Past capture at '));assert(speech.includes('<b>LIBRARY</b> & exit'));
  await f.b('Stop speaking').click();const checked=observationCalls;
  await f.b('Repeat').click();await p.waitForFunction(()=>spoken.length===2);assert.equal(observationCalls,checked+1);assert.equal(await p.evaluate(()=>spoken.at(-1).text),speech);
  await f.b('Stop speaking').click();await ask(supported[1]);assert((await p.locator('#answer-metadata').innerText()).includes(id(22)));
  evidence.checks.push('Exact history/current intent routing; unsupported scene and compound requests do not retrieve/capture; camera-off last/previous, immutable evidence/time/ID, plain HTML-like OCR, consent off, revalidated speech and Repeat');
  await ask(supported[2]);assert.equal(await p.locator('#recall-matches option').count(),11);assert.equal(await p.locator('#answer-text').innerText(),'');
  await p.locator('#recall-matches').selectOption(id(1));await p.waitForFunction(()=>!ocrJob);assert.equal(await p.locator('#answer-text').innerText(),'LIBRARY 1');
  await f.b('Load more saved matches').click();await p.waitForFunction(()=>!ocrJob);assert.equal(await p.locator('#recall-matches option').count(),21);
  await f.b('Load more saved matches').click();await p.waitForFunction(()=>!ocrJob);assert.equal(await p.locator('#recall-matches option').count(),24);
  assert.equal(await f.b('Load more saved matches').getAttribute('aria-disabled'),'true');assert(retrievals.at(-1).anchor);
  assert(await p.locator('#recall-mode').evaluate(el=>parseFloat(getComputedStyle(el).minHeight)>=56));
  assert(await p.locator('#recall-keyword').evaluate(el=>parseFloat(getComputedStyle(el).minHeight)>=56));
  await p.locator('#recall-mode').focus();await p.keyboard.press('Tab');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'recall-keyword');
  assert(await p.locator('#recall-keyword').evaluate(el=>parseFloat(getComputedStyle(el).outlineWidth)>=5));
  await p.getByLabel('Saved text selection',{exact:true}).selectOption('search');await p.getByLabel('Saved text keyword (literal substring, search mode)',{exact:true}).fill('absent');
  await p.getByLabel('Saved text from receipt time (inclusive, local time, search mode)',{exact:true}).fill('2026-11-24T00:00');
  await p.getByLabel('Saved text to receipt time (inclusive, local time, search mode)',{exact:true}).fill('2026-11-25T00:00');
  await f.b('Find saved text').focus();await p.keyboard.press('Enter');await p.waitForFunction(()=>!ocrJob);assert.equal(await p.evaluate(()=>document.activeElement.id),'find-saved-text');assert((await status()).includes('No saved text matches'));
  assert.equal(retrievals.at(-1).keyword,'absent');assert(retrievals.at(-1).start&&retrievals.at(-1).end);
  await ask(supported[3]);assert.equal(retrievals.at(-1).mode,'window');
  evidence.checks.push('Bounded selectable lists and anchored pagination; accessible structured literal keyword/inclusive time controls; fixed five-minute route');
  entries.at(-1).raw_ocr_text='';entries.at(-1).ocr_status='empty';await ask(supported[0]);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'empty');
  const saved=entries;entries=[];await ask(supported[0]);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'no_history');entries=saved;
  failure='database';await ask(supported[0]);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'history-error');assert((await status()).includes('Database lookup failed'));
  failure='expired';await ask(supported[0]);assert((await status()).includes('expired'));failure=null;
  evidence.checks.push('Successful empty OCR, no saved history, no match, expired credential and database failure remain distinct');
  // Ignore AbortSignal intentionally: stale-response protections must stand alone.
  await p.evaluate(()=>{const original=fetch;window.fetch=(url,options)=>original(url,{...options,signal:undefined});});
  let release;pendingRetrieve=new Promise(r=>release=r);
  await f.field.fill(supported[0]);await f.b('Ask Oraya').click();await p.waitForFunction(()=>!!ocrJob);
  await f.field.fill('Edited while pending');pendingRetrieve=null;release();await p.waitForFunction(()=>!ocrJob);
  assert.equal(await p.locator('#submitted-question').innerText(),supported[0]);assert.equal(await f.field.inputValue(),'Edited while pending');
  pendingRetrieve=new Promise(r=>release=r);await f.field.fill(supported[0]);await f.b('Ask Oraya').click();await delay(100);
  const before=retrievals.length;await p.evaluate(()=>document.querySelector('#ask-oraya').click());assert.equal(retrievals.length,before);
  await f.b('Cancel request').click();await p.waitForFunction(()=>!ocrJob);
  pendingRetrieve=null;release();await ask(supported[1]);await delay(100);assert((await p.locator('#answer-metadata').innerText()).includes(id(22)));
  pendingRetrieve=new Promise(r=>release=r);await f.field.fill(supported[0]);await f.b('Ask Oraya').click();await delay(100);
  await f.b('Clear session memory').click();await f.b('Delete saved captures').click();await p.waitForFunction(()=>!liveMemory.clearing);
  pendingRetrieve=null;release();await delay(100);assert.equal(await p.locator('#answer-output').isHidden(),true);
  evidence.checks.push('Question edits cannot relabel submitted history; repeated taps cannot queue; Cancel/new request and Clear reject stale replies even with ignored abort');
  entries=saved;entries.at(-1).raw_ocr_text='LIBRARY';entries.at(-1).ocr_status='ok';await ask(supported[0]);
  let releaseCheck;pendingObservation=new Promise(r=>releaseCheck=r);const utterances=await p.evaluate(()=>spoken.length);
  await f.b('Read answer aloud').click();await p.waitForFunction(()=>spokenPlayback.state==='checking');await f.b('Stop speaking').click();
  pendingObservation=null;releaseCheck();await delay(100);assert.equal(await p.evaluate(()=>spoken.length),utterances);
  entries.pop();await f.b('Read answer aloud').click();await delay(150);assert.equal(await p.evaluate(()=>spoken.length),utterances);assert.equal(await p.locator('#answer-output').isHidden(),true);
  assert.equal(await p.evaluate(()=>captureCalls),0);assert.equal(f.requests.filter(r=>r.url.endsWith('/api/read-text')).length,0);
  assert(!f.requests.filter(r=>r.url.includes('/api/memory/')).some(r=>r.body?.includes(Buffer.from('What was the last text you read'))));
  evidence.checks.push('Stop cancels a delayed playback validation; deleted evidence cannot play; no new camera/OCR, consent, question transcript or browser-storage persistence');
  assert.deepEqual(f.errors,[]);await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
