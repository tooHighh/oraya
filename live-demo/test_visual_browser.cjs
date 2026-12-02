/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:26443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/visual-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 26443',checks:[]};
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
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','26443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}
  assert(serverLog.includes('Laptop:'));
  browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const f=await fixture(),p=f.p;f.state=async s=>assert.equal(await p.locator('#answer-status').getAttribute('data-state'),s);const ready=()=>p.waitForFunction(()=>!ocrJob);
  const ask=async q=>{await f.field.fill(q);await f.b('Ask Oraya').click();await ready();};
  const visionCount=()=>f.requests.filter(r=>r.url.endsWith('/api/visual-answer')).length;
  const ocrCount=()=>f.requests.filter(r=>r.url.endsWith('/api/read-text')).length;
  for(const q of ['What was on the door?','What did you see yesterday?','Who is this person?','Is this safe?','What is the safe route here?','Read the text and translate it']){
   await ask(q);await f.state('unsupported');
  }
  assert.equal(visionCount(),0);assert.equal(ocrCount(),0);assert.equal(await p.evaluate(()=>captureCalls),0);
  await ask('What is in front of me?');await f.state('camera-unavailable');assert.equal(visionCount(),0);
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await ask('What is in front of me?');await f.state('provider_unavailable');assert.equal(visionCount(),1);assert.equal(ocrCount(),0);
  assert((await p.locator('#answer-metadata').innerText()).includes('No real visual inference performed'));
  assert((await p.locator('#answer-text').innerText()).includes('not configured'));await f.disabled('Read answer aloud');
  assert.equal(await p.evaluate(()=>spoken.length),0);assert.equal(await p.evaluate(()=>document.activeElement.id),'ask-oraya');
  evidence.checks.push('Real local endpoint returns provider unavailable with fresh capture reference and no OCR/model call; camera required; historical/safety/identity requests never capture; no automatic speech/focus move');
  await f.b('Read text').click();await ready();assert.equal(ocrCount(),1);assert.equal(await p.locator('#ocr-result').innerText(),'ROOM 204');
  const before=visionCount();await ask('What was the last text you read?');assert.equal(visionCount(),before);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'history-error');
  evidence.checks.push('Unavailable visual backend leaves OCR usable; exact history routing remains separate and never falls back to camera inference');
  let responseStatus='answered',answer='<b>A fixture cup</b> & spoon',bad=false,http=200,pending=null,calls=0;
  const bodies=[];let release;
  await p.route('**/api/visual-answer',async route=>{
   calls++;const req=route.request(),headers=req.headers(),body=req.postDataBuffer();bodies.push(body);
   const id=headers['x-oraya-request'],at=headers['x-oraya-captured-at'];
   if(pending)await pending;
   const result={request_id:id,status:responseStatus,answer:responseStatus==='answered'?answer:'',limitations:['Deterministic test fixture; not real visual inference.'],capture_reference:{request_id:id,captured_at:at,image_sha256:require('node:crypto').createHash('sha256').update(body).digest('hex'),width:640,height:480},provenance:{provider:'deterministic-test',model:'fixture-only',real_inference:false,test_double:true,external:false}};
   if(bad)result.capture_reference.request_id='mismatch';
   return route.fulfill({status:http,contentType:'application/json',body:JSON.stringify(result)});
  });
  await ask('What color is this cup?');await f.state('answered');assert.equal(await p.locator('#answer-text b').count(),0);assert((await p.locator('#answer-text').innerText()).includes(answer));
  assert((await p.locator('#answer-metadata').innerText()).includes('TEST DOUBLE'));
  assert.equal(await p.evaluate(()=>spoken.length),0);await f.b('Read answer aloud').click();assert((await p.evaluate(()=>spoken.at(-1).text)).includes('Generated visual answer'));
  assert((await p.locator('#speech-source').innerText()).includes('generated visual answer'));await f.b('Stop speaking').click();await f.b('Repeat').click();await f.b('Stop speaking').click();
  responseStatus='insufficient_evidence';await ask('What is in this image?');await f.state('insufficient_evidence');assert((await p.locator('#answer-text').innerText()).includes('insufficient visual evidence'));await f.enabled('Read answer aloud');
  responseStatus='provider_unavailable';await ask('What is in this image?');await f.state('provider_unavailable');await f.disabled('Read answer aloud');
  responseStatus='processing_error';await ask('What is in this image?');await f.state('processing_error');await f.disabled('Read answer aloud');
  responseStatus='answered';bad=true;await ask('What is in this image?');await f.state('error');await f.disabled('Read answer aloud');bad=false;
  evidence.checks.push('Provider doubles: answered vs insufficient/unavailable/error; strict capture association, safe HTML-like text, explicit generated-answer speech target, Stop/Repeat, malformed-response rejection');
  await p.evaluate(()=>{window.originalFetch=fetch;const native=fetch;window.fetch=(url,options)=>native(url,{...options,signal:undefined});window.frameColor='rgb(0,0,255)';});
  await p.waitForFunction(()=>{
    const probe=document.createElement('canvas');probe.width=1;probe.height=1;const context=probe.getContext('2d');
    context.drawImage(video,0,0,1,1);const pixel=context.getImageData(0,0,1,1).data;return pixel[2]>200 && pixel[0]<30;
  });
  pending=new Promise(r=>release=r);await f.field.fill('Describe this image.');await f.b('Ask Oraya').click();await p.waitForFunction(()=>!!ocrJob);await delay(100);
  await f.field.fill('Edited later');await p.evaluate(()=>{document.querySelector('#ask-oraya').click();document.querySelector('#read-text').click();});
  const count=calls;pending=null;release();await ready();assert.equal(calls,count);assert.equal(await p.locator('#submitted-question').innerText(),'Describe this image.');assert.equal(await f.field.inputValue(),'Edited later');
  assert(!bodies.at(-1).equals(bodies[0]));
  pending=new Promise(r=>release=r);await f.field.fill('What is in this image?');await f.b('Ask Oraya').click();await delay(100);
  await f.b('Stop camera').click();pending=null;release();await delay(100);assert.equal(await p.locator('#answer-output').isHidden(),true);
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await ask('What is in this image?');await f.state('answered');
  pending=new Promise(r=>release=r);await f.field.fill('Describe this image.');await f.b('Ask Oraya').click();await delay(100);await f.b('Cancel request').click();pending=null;release();
  await ask('What color is this cup?');await f.state('answered');assert.equal(await p.locator('#submitted-question').innerText(),'What color is this cup?');
  evidence.checks.push('Fresh changed camera bytes, single shared job, immutable question after edits, repeated taps, Stop/restart and Cancel/new request discard stale replies even if abort is ignored');
  await f.b('Read answer aloud').click();await f.b('Ask by voice').click();await f.disabled('Read answer aloud');await f.b('Cancel listening').click();await p.evaluate(()=>attempts.at(-1).end());
  await p.evaluate(()=>window.fetch=window.originalFetch);await p.clock.install();
  pending=new Promise(r=>release=r);await f.field.fill('What is in this image?');await f.b('Ask Oraya').click();await p.waitForFunction(()=>!!ocrJob);await delay(100);
  await p.clock.fastForward(35001);await ready();await f.state('error');
  assert((await p.locator('#answer-status').innerText()).includes('Visual answering timed out'));
  pending=null;release();await p.clock.resume();await delay(100);await f.disabled('Read answer aloud');
  evidence.checks.push('Unchanged 35-second client deadline verified with virtual browser time and native AbortSignal; late timeout response cannot become an answer');
  assert.equal(await p.evaluate(()=>storageWrites),0);assert(!serverLog.includes('What is in front of me'));assert(!serverLog.includes('fixture cup'));
  assert(f.requests.every(r=>r.url.startsWith(base)));
  evidence.checks.push('Listening cancels/blocks playback; no question storage, content logs, external request, package or real provider inference in this suite');
  assert.deepEqual(f.errors,[]);await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill();await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
