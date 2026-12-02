/* Real isolated HTTPS/UI; recognition, microphone service, OCR and synthesis
 * are controlled doubles. No audio capture/accuracy/phone compatibility claim. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:35443',token='oraya-question-isolated-test';
const output=path.join(__dirname,'test-output/gemini-browser-results.json');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,serverLog='';
const evidence={status:'running',recognition:'mocked; no real microphone or recognition accuracy verified',speech:'mocked',camera:'synthetic native canvas tracks',https:'real isolated server on 35443',checks:[]};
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
async function close(f){assert.deepEqual(f.errors,[]);assert.equal(await f.p.evaluate(()=>storageWrites),1);await f.context.close();await delay(8500);}
(async()=>{
 try{
  await mkdir(path.dirname(output),{recursive:true});
  server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'test_gemini_server.py'),token],{windowsHide:true,stdio:['pipe','pipe','pipe']});
  server.stdout.on('data',x=>serverLog+=x);server.stderr.on('data',x=>serverLog+=x);
  for(let i=0;i<100&&!serverLog.includes('Test ready');i++){if(server.exitCode!==null)throw Error('Offline hosted server failed');await delay(100);}
  assert(serverLog.includes('Test ready'));
  browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
  const f=await fixture(),p=f.p,box=p.getByRole('checkbox',{name:'Allow Google/Gemini visual answers',exact:true});
  await p.waitForFunction(()=>hostedControl.ready);assert.equal(await box.isChecked(),false);assert.equal(await p.locator('#remember-session').isChecked(),false);
  const notice=await p.locator('#visual-notice').innerText();for(const text of ['Google/Gemini','outside this network','human reviewers','Free quotas','cannot recall'])assert(notice.includes(text));
  const ask=async q=>{await f.field.fill(q);await f.b('Ask Oraya').click();await p.waitForFunction(()=>!ocrJob);};
  const count=()=>f.requests.filter(r=>r.url.endsWith('/api/visual-answer')).length;
  await f.b('Start camera').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  await ask('What is in this image?');assert.equal(count(),0);assert.equal(await p.evaluate(()=>captureCalls),0);assert((await p.locator('#answer-status').innerText()).includes('permission is off'));
  await p.evaluate(()=>liveMemory.enabled=true);await ask('What is in this image?');assert.equal(count(),0);await p.evaluate(()=>liveMemory.enabled=false);
  await box.focus();await p.keyboard.press('Space');await p.waitForFunction(()=>hostedControl.allowed);
  assert.equal(await p.evaluate(()=>document.activeElement.id),'allow-openai');assert.equal(count(),0);
  await ask('What is in this image?');assert.equal(count(),1);assert((await p.locator('#answer-text').innerText()).includes('A fixture cup'));assert.equal(await p.locator('#answer-text b').count(),0);
  assert((await p.locator('#answer-metadata').innerText()).includes('total_tokens: 135'));assert((await p.locator('#answer-metadata').innerText()).includes('TEST DOUBLE'));assert((await p.locator('#answer-metadata').innerText()).includes('Google/Gemini'));
  assert.equal(await p.evaluate(()=>spoken.length),0);assert.equal(await p.evaluate(()=>document.activeElement.id),'ask-oraya');
  await f.b('Read answer aloud').click();assert((await p.locator('#speech-source').innerText()).includes('generated visual answer'));await f.b('Stop speaking').click();
  evidence.checks.push('Real local consent endpoints and real adapter with mocked Gemini HTTP; separate off-by-default permission and prior privacy notice; memory permission cannot authorize hosted capture; keyboard focus stable; usage/ref/provenance/plain text and explicit speech verified');
  let malformedUsage=false;
  await p.route('**/api/visual-answer',route=>route.fulfill({status:502,contentType:'application/json',body:JSON.stringify({request_id:route.request().headers()['x-oraya-request'],status:'processing_error',usage:malformedUsage?{total_tokens:'invalid'}:{input_tokens:10,output_tokens:2,total_tokens:12},error:{code:'provider_auth',message:'OpenAI authentication failed. Check server configuration locally.'}})}));
  await ask('What is in this image?');assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'error');assert((await p.locator('#answer-metadata').innerText()).includes('total_tokens: 12'));assert((await p.locator('#answer-metadata').innerText()).includes('provider_auth'));await f.disabled('Read answer aloud');
  malformedUsage=true;await ask('What is in this image?');assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'error');assert((await p.locator('#answer-status').innerText()).includes('Invalid provider usage'));await f.disabled('Read answer aloud');
  await p.unroute('**/api/visual-answer');
  evidence.checks.push('Provider errors stay errors with returned usage and error code; malformed usage is rejected without an unhandled page error or scene playback');
  // Delay delivery of a completed LOCAL response, then withdraw. No external HTTP occurs.
  let release,pending=new Promise(r=>release=r),held=false;
  await p.route('**/api/visual-answer',async route=>{const response=await route.fetch();held=true;if(pending)await pending;await route.fulfill({response});});
  await p.evaluate(()=>{const native=fetch;window.fetch=(url,options)=>native(url,{...options,signal:undefined});});
  await f.field.fill('What is in this image?');await f.b('Ask Oraya').click();await p.waitForFunction(()=>!!ocrJob);
  for(let i=0;i<50&&!held;i++)await delay(20);assert(held);
  await box.uncheck();await p.waitForFunction(()=>!hostedControl.allowed);await p.evaluate(()=>hostedControl.queue);
  pending=null;release();await delay(100);assert.equal(await p.locator('#answer-output').isHidden(),true);assert.equal(await box.isChecked(),false);
  const requests=count();await ask('What is in this image?');assert.equal(count(),requests);assert((await p.locator('#hosted-status').innerText()).includes('cannot be recalled'));
  evidence.checks.push('Withdrawal cancels current visual state/speech and blocks future captures; late reply ignored even if AbortSignal is ignored; already-transmitted limitation remains visible');
  await p.unroute('**/api/visual-answer');await f.b('Read text').click();await p.waitForFunction(()=>!ocrJob);assert.equal(await p.locator('#ocr-result').innerText(),'ROOM 204');
  await ask('What was the last text you read?');assert.equal(count(),requests);assert.equal(await p.locator('#answer-status').getAttribute('data-state'),'history-error');
  await p.reload();await p.waitForFunction(()=>hostedControl.ready);assert.equal(await box.isChecked(),false);assert.equal(await p.evaluate(()=>hostedControl.allowed),false);
  await p.locator('#language').selectOption('fr');assert.equal(await p.getByRole('checkbox',{name:'Autoriser les réponses visuelles Google/Gemini',exact:true}).count(),1);assert((await p.locator('#visual-notice').innerText()).includes('évaluateurs humains'));assert.equal(await p.evaluate(()=>storageWrites),1);assert(!serverLog.includes('OFFLINE_TEST_SECRET_SENTINEL'));assert(!serverLog.includes('What is in this image'));assert(!serverLog.includes('fixture cup'));assert(f.requests.every(r=>r.url.startsWith(base)));
  evidence.checks.push('OCR/history remain separate after withdrawal; reload/rejoin resets hosted consent off; no question/answer/credential logs, browser storage or live API inference');
  assert.deepEqual(f.errors,[]);await close(f);evidence.status='passed';
 }catch(error){evidence.status='failed';evidence.error=String(error).replace(/room=[^\s]+/g,'room=[REDACTED]');console.error(evidence.error);process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.stdin.end('stop\n');await once(server,'exit');}await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();










