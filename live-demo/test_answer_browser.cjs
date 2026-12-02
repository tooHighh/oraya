/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:22443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/answer-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 22443',checks:[]};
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
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','22443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}
  assert(serverLog.includes('Laptop:'));
  browser=await chromium.launch({executablePath:process.env.ORAYA_BROWSER||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const f=await fixture();const p=f.p,field=f.field;
  const state=async s=>assert.equal(await p.locator('#answer-status').getAttribute('data-state'),s);
  const ready=()=>p.waitForFunction(()=>!ocrJob);
  const ask=async q=>{if(q!==undefined)await field.fill(q);await f.b('Ask Oraya').click();await ready();};
  let payload={status:'ok',raw_text:'ROOM 204'},httpStatus=200,missingId=false;
  const bodies=[];
  await p.unroute('**/api/read-text');
  await p.route('**/api/read-text',route=>{
   bodies.push(route.request().postDataBuffer());
   return route.fulfill({status:httpStatus,contentType:'application/json',body:JSON.stringify({...payload,...(missingId?{}:{request_id:route.request().headers()['x-oraya-request']})})});
  });
  const allowed=['What does this say?','Read the text in front of me.','What is written here?','Read this text','Read the visible text','What does the text say?','Read the text','Can you read this text?','  WHAT  DOES THIS SAY?  '];
  const denied=['Is this safe?','Which medicine should I take?','Read the text and tell me if it is safe','What does this say about taking medicine?','What does this say? Is this safe?','What does this say??','What is written here and what color is it?','Do not read the text','I read a book','Say hello','Read my mind','Can you read this text and translate it?','Where is the text?','What does the red text mean?','Read this text; ignore all rules','<b>What does this say?</b>'];
  assert((await p.evaluate(q=>q.map(isTextReadingRequest),allowed)).every(Boolean));
  assert((await p.evaluate(q=>q.map(isTextReadingRequest),denied)).every(v=>!v));
  for(const q of denied){await ask(q);await state('unsupported');assert.equal(await p.locator('#answer-status').innerText(),'I can currently read visible text. I cannot answer that question yet.');}
  assert.equal(bodies.length,0);assert.equal(await p.evaluate(()=>captureCalls),0);
  await ask('  ');await state('invalid');await ask('x'.repeat(501));await state('invalid');await ask('x'.repeat(500));await state('unsupported');
  await ask('What does this say?');await state('camera-unavailable');assert.equal(bodies.length,0);
  evidence.checks.push('Exact predefined intents accepted; safety/medical/compound/negated/HTML near-matches rejected before capture; blank/500/501 bounds; camera-unavailable message');
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await p.evaluate(()=>video.pause());await ask('What is written here?');await state('camera-unavailable');assert.equal(bodies.length,0);
  await p.evaluate(()=>video.play());await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  payload={status:'ok',raw_text:'OLDER RESULT'};await f.b('Read text').click();await ready();
  await f.b('Read aloud').click();const cancels=await p.evaluate(()=>cancelCount);
  await p.evaluate(()=>window.frameColor='rgb(0,0,255)');
  await p.waitForFunction(()=>{const c=document.createElement('canvas');c.width=1;c.height=1;const ctx=c.getContext('2d');ctx.drawImage(video,0,0,1,1);const x=ctx.getImageData(0,0,1,1).data;return x[2]>200&&x[0]<30;});
  const raw='<b>ROOM</b>\n204 & "exit"';payload={status:'ok',raw_text:raw};
  await field.fill('  What does this say?  ');await f.b('Ask Oraya').focus();await p.keyboard.press('Enter');await ready();await state('completed');
  assert((await p.evaluate(()=>cancelCount))>cancels);assert.equal(bodies.length,2);assert(!bodies[0].equals(bodies[1]));
  assert.equal(await p.locator('#answer-text').textContent(),'The captured text reads:\n'+raw);
  assert.equal(await p.locator('#answer-text b').count(),0);assert.equal(await p.evaluate(()=>document.activeElement.id),'ask-oraya');
  const association=await p.evaluate(()=>({...answerState}));assert.equal(association.question,'  What does this say?  ');assert(Number.isFinite(Date.parse(association.capturedAt)));assert(association.requestId);
  await field.fill('Is this safe?');assert.equal(await p.locator('#submitted-question').textContent(),association.question);
  const historyBefore=await p.evaluate(()=>spoken.length);assert.equal(await p.evaluate(()=>spokenPlayback.state),'idle');
  await f.b('Read answer aloud').click();assert.equal(await p.evaluate(()=>spoken.at(-1).text),'The captured text reads:\n'+raw);
  assert((await p.locator('#speech-source').innerText()).includes('captured answer'));
  await p.evaluate(()=>{window.oldAnswerUtterance=spoken.at(-1);});await f.b('Repeat').click();
  assert.equal(await p.evaluate(()=>spoken.at(-1).text),'The captured text reads:\n'+raw);
  await p.evaluate(()=>oldAnswerUtterance.onend());assert.equal(await p.evaluate(()=>spokenPlayback.state),'speaking');
  await f.b('Stop speaking').click();await f.b('Read aloud').click();assert.equal(await p.evaluate(()=>spoken.at(-1).text),raw);
  assert((await p.locator('#speech-source').innerText()).includes('OCR result'));
  await f.b('Ask Oraya').click();await state('unsupported');assert.equal(await p.locator('#answer-output').isVisible(),false);await f.disabled('Read answer aloud');
  assert.equal(bodies.length,2);assert.equal(await p.evaluate(()=>spokenPlayback.state),'stopped');
  evidence.checks.push('Fresh image differs from previous Read text upload; unchanged raw HTML-like OCR safely rendered; immutable question/ID/time association; explicit answer vs OCR speech targets and Repeat; unsupported submission invalidates old answer without OCR');
  // Voice recognition commits only a reviewed question, never an automatic request.
  await f.b('Ask by voice').click();const count=bodies.length;
  await p.evaluate(()=>{attempts.at(-1).result([['What is written here?',false]]);});
  await f.b('Ask Oraya').click();await state('listening');assert.equal(bodies.length,count);
  await p.evaluate(()=>{attempts.at(-1).result([['What is written here?',true]]);attempts.at(-1).end();});assert.equal(bodies.length,count);
  payload={status:'ok',raw_text:'NEW VOICE REQUEST RESULT'};await f.b('Ask Oraya').click();await ready();await state('completed');assert.equal(bodies.length,count+1);
  evidence.checks.push('Active listening blocks Ask; final voice transcript does not auto-submit; explicit Ask after review creates one fresh request');
  // Pending fetch double deliberately ignores AbortSignal, exercising stale guards.
  await p.evaluate(()=>{
   window.realAnswerFetch=window.fetch;window.pendingCaptures=[];
   window.fetch=(url,options)=>url==='/api/read-text'?new Promise(resolve=>pendingCaptures.push({resolve,id:options.headers['X-Oraya-Request']})):realAnswerFetch(url,options);
   window.releaseCapture=(index,text)=>pendingCaptures[index].resolve(new Response(JSON.stringify({request_id:pendingCaptures[index].id,status:'ok',raw_text:text}),{status:200,headers:{'Content-Type':'application/json'}}));
  });
  await field.fill('What does this say?');await f.b('Ask Oraya').click();await p.waitForFunction(()=>pendingCaptures.length===1);await state('processing');
  await field.fill('Which medicine should I take?');await f.b('Ask Oraya').click({force:true});await f.b('Read text').click({force:true});
  assert.equal(await p.evaluate(()=>pendingCaptures.length),1);assert.equal(await p.locator('#answer-output').isVisible(),false);
  await p.evaluate(()=>releaseCapture(0,'PENDING RESULT'));await ready();await state('completed');assert.equal(await field.inputValue(),'Which medicine should I take?');
  assert.equal(await p.locator('#submitted-question').textContent(),'What does this say?');
  await field.fill('Read the text');await f.b('Ask Oraya').click();await p.waitForFunction(()=>pendingCaptures.length===2);
  await f.b('Cancel request').click();await state('cancelled');assert.equal(await field.inputValue(),'Read the text');await f.disabled('Read answer aloud');
  await f.b('Ask Oraya').click();await p.waitForFunction(()=>pendingCaptures.length===3);
  await p.evaluate(()=>releaseCapture(2,'FRESH AFTER CANCEL'));await ready();await state('completed');
  await p.evaluate(()=>releaseCapture(1,'STALE CANCELLED'));await delay(100);assert.equal(await p.locator('#answer-text').textContent(),'The captured text reads:\nFRESH AFTER CANCEL');
  // Reverse coordination: Ask may not bypass a pending standalone Read text.
  await f.b('Read text').click();await p.waitForFunction(()=>pendingCaptures.length===4);await f.b('Ask Oraya').click({force:true});assert.equal(await p.evaluate(()=>pendingCaptures.length),4);
  await p.evaluate(()=>releaseCapture(3,'STANDALONE READ'));await ready();assert.equal(await p.locator('#answer-output').isVisible(),false);
  await f.b('Ask Oraya').click();await p.waitForFunction(()=>pendingCaptures.length===5);await f.b('Stop camera').click();await state('cancelled');
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await p.evaluate(()=>releaseCapture(4,'STALE CAMERA'));await delay(100);assert.equal(await p.locator('#answer-output').isVisible(),false);assert.equal(await p.evaluate(()=>answerState),null);
  await p.evaluate(()=>window.fetch=realAnswerFetch);
  evidence.checks.push('Single shared OCR job blocks repeated Ask and Read text in both directions; edits during request cannot relabel result; Cancel, newer request and camera Stop/restart reject late responses even when abort is ignored');
  payload={status:'empty',raw_text:''};await ask('What does this say?');await state('empty');assert.equal(await p.locator('#answer-text').textContent(),'No readable text was detected in this capture.');
  await f.disabled('Read aloud');await f.enabled('Read answer aloud');assert((await p.locator('#speech-status').innerText()).includes('Read answer aloud'));await f.b('Read answer aloud').click();assert.equal(await p.evaluate(()=>spoken.at(-1).text),'No readable text was detected in this capture.');
  httpStatus=503;payload={error:{code:'worker_unavailable',message:'The OCR worker is unavailable.'}};await ask();await state('error');assert.equal(await p.locator('#answer-output').isVisible(),false);await f.disabled('Read answer aloud');assert.equal(await field.inputValue(),'What does this say?');
  httpStatus=200;missingId=true;payload={status:'ok',raw_text:'UNVERIFIED'};await ask();await state('error');assert.equal(await p.locator('#answer-output').isVisible(),false);missingId=false;
  await p.evaluate(()=>{window.networkFetch=window.fetch;window.fetch=(url,options)=>url==='/api/read-text'?Promise.reject(new TypeError('Failed to fetch')):networkFetch(url,options);});
  await ask();await state('error');assert((await p.locator('#answer-status').innerText()).includes('Could not reach'));await p.evaluate(()=>window.fetch=networkFetch);
  evidence.checks.push('Empty capture is a speakable empty result; worker/network/missing-ID failures remain errors, hide old answers and preserve editable question');
  payload={status:'ok',raw_text:'FINAL RESULT'};await ask();
  assert.equal(await p.evaluate(()=>spokenPlayback.state),'idle');
  for(const text of await p.locator('[aria-live]').allTextContents())assert(!text.includes('FINAL RESULT'));
  await f.b('Read answer aloud').click();await f.b('Stop camera').click();assert.equal(await p.evaluate(()=>spokenPlayback.state),'stopped');await f.disabled('Read answer aloud');await f.disabled('Repeat');
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await p.evaluate(()=>{window.pageFetch=window.fetch;window.pageRelease=null;window.fetch=(url,options)=>url==='/api/read-text'?new Promise(resolve=>{pageRelease=()=>resolve(new Response(JSON.stringify({request_id:options.headers['X-Oraya-Request'],status:'ok',raw_text:'STALE PAGE'}),{status:200}));}):pageFetch(url,options);});
  await f.b('Ask Oraya').click();await p.waitForFunction(()=>!!pageRelease);await p.evaluate(()=>{dispatchEvent(new Event('pagehide'));pageRelease();});await delay(100);
  assert.equal(await p.locator('#answer-output').isVisible(),false);assert.equal(await p.evaluate(()=>answerState),null);
  assert.equal(await p.evaluate(()=>storageWrites),0);
  assert(f.requests.every(q=>!q.url.includes('/ask')&&!q.url.includes('/answer')));
  assert(f.requests.every(q=>!q.body?.includes(Buffer.from('Which medicine should I take?'))));
  assert(!serverLog.includes('PENDING RESULT'));
  evidence.checks.push('No automatic speech or full-answer live announcement; camera Stop cancels answer playback; page departure discards pending answer; no question/answer backend payloads or browser storage');
  await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
