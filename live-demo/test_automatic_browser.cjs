/* Isolated local HTTPS. Synthetic camera; controlled manual OCR. No physical claims. */
'use strict';
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE||'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');const fs=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:29443',token='automatic-capture-offline-test',delay=ms=>new Promise(r=>setTimeout(r,ms));
let server,browser,log='';const evidence={status:'running',camera:'synthetic canvas video tracks',quality:'real browser Canvas/Float64 measurements',manualOCR:'mocked endpoint',automaticOCR:'consumer stubbed: selection-only regression',physicalSamsungPerformance:'PENDING',TalkBack:'PENDING',checks:[]};
(async()=>{try{
 server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','29443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe'],env:{...process.env,ORAYA_OPENAI_ENABLED:'0'}});
 server.stdout.on('data',x=>log+=x);server.stderr.on('data',x=>log+=x);
 for(let i=0;i<100&&!log.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}assert(log.includes('Laptop:'));
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
 const context=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:360,height:900}});
 await context.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await context.addInitScript(()=>{
  window.fixtureHidden=false;Object.defineProperty(document,'hidden',{get:()=>fixtureHidden});Object.defineProperty(document,'visibilityState',{get:()=>fixtureHidden?'hidden':'visible'});
  window.cameraCalls=0;window.storageKeys=[];const originalSet=Storage.prototype.setItem;Storage.prototype.setItem=function(key,value){storageKeys.push(key);if(key!=='oraya.language')throw Error('Unexpected persistence');return originalSet.call(this,key,value);};
  Object.defineProperty(window,'SpeechRecognition',{value:undefined});Object.defineProperty(window,'webkitSpeechRecognition',{value:undefined});
  navigator.mediaDevices.getUserMedia=async constraints=>{
   cameraCalls++;if(constraints.audio!==false)throw Error('Unexpected microphone');
   const c=document.createElement('canvas');c.width=960;c.height=540;const x=c.getContext('2d'),s=c.captureStream(0),t=s.getVideoTracks()[0];let n=0;
   const timer=setInterval(()=>{if(t.readyState==='ended'){clearInterval(timer);return;}x.fillStyle='white';x.fillRect(0,0,960,540);x.fillStyle=n++%4<2?'black':'#bbb';x.font='64px Arial';x.fillText('ROOM 204',55,160);t.requestFrame();},80);return s;
  };
 });
 const p=await context.newPage(),errors=[],snapshots=[];let manualCalls=0,resolveManual=null,pendingManual=null;
 p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/\/api\/(read-text|visual-answer|memory\/save)/u.test(r.url()))snapshots.push(new URL(r.url()).pathname);});
 await p.route('**/api/read-text',async r=>{manualCalls++;if(pendingManual)await pendingManual;await r.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:r.request().headers()['x-oraya-request'],status:'ok',raw_text:'ROOM 204'})});});
 await p.goto(base+'/phone?room='+token+'&simple=1');await p.waitForFunction(()=>!!clientId);await p.evaluate(()=>{automaticOCR.consume=()=>false;});
 const box=p.getByRole('checkbox',{name:'Automatic capture',exact:true});assert.equal(await box.isChecked(),false);assert.equal(await box.isDisabled(),true);assert.equal(await p.locator('#question').isVisible(),false);
 const measurements=await p.evaluate(async()=>{
  const sharp=document.createElement('canvas');sharp.width=320;sharp.height=180;const x=sharp.getContext('2d');x.fillStyle='white';x.fillRect(0,0,320,180);x.fillStyle='black';x.font='bold 30px Arial';x.fillText('SHARP ROOM 204',8,64);for(let i=0;i<320;i+=8)x.fillRect(i,100,4,70);
  const soft=document.createElement('canvas');soft.width=320;soft.height=180;const sx=soft.getContext('2d');sx.filter='blur(5px)';sx.drawImage(sharp,0,0);
  const read=async canvas=>{Object.defineProperties(canvas,{videoWidth:{value:canvas.width},videoHeight:{value:canvas.height}});const adapter=new OrayaFrameSelection.CanvasCapture(canvas, frame=>OrayaFacePrivacy.protect(frame)),start=performance.now();const result=await adapter.capture();const ms=performance.now()-start;adapter.release();return {sharpness:result.sharpness,brightness:result.brightness,dhash:result.dhash,width:result.width,height:result.height,bytes:result.image.size,milliseconds:ms,released:adapter.full===null&&adapter.measurement===null&&adapter.hash===null};};
  const scores={sharp:await read(sharp),soft:await read(soft)};
  const fixture=document.createElement('div');fixture.id='quality-fixtures';fixture.style='background:white;display:flex;flex-wrap:wrap';fixture.append(sharp,soft);document.body.append(fixture);return scores;
 });
 assert(measurements.sharp.sharpness>measurements.soft.sharpness);assert(measurements.sharp.released&&measurements.soft.released);assert.match(measurements.sharp.dhash,/^[0-9a-f]{16}$/u);evidence.measurements=measurements;
 await p.locator('#quality-fixtures').screenshot({path:path.join(__dirname,'test-output/automatic-quality-fixtures.png')});await p.evaluate(()=>document.querySelector('#quality-fixtures').remove());
 await p.locator('#start').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');assert.equal(await box.isDisabled(),false);
 await p.evaluate(()=>{window.selectedEvents=0;window.lastSelected=null;window.automaticAnnouncements=[];addEventListener('oraya:selected-frame',event=>{selectedEvents++;lastSelected=event.detail;});new MutationObserver(()=>automaticAnnouncements.push(document.querySelector('#automatic-status').textContent)).observe(document.querySelector('#automatic-status'),{childList:true});});
 await box.check();await p.waitForFunction(()=>automaticCapture.samples>=5 && !!automaticCapture.latest);
 const stats=await p.evaluate(()=>({samples:automaticCapture.samples,selected:selectedEvents,metadata:{...lastSelected,image:{size:lastSelected.image.size,type:lastSelected.image.type}},announcements:automaticAnnouncements,stored:Object.keys(localStorage)}));
 assert(stats.selected>=1);assert(stats.metadata.width<=1600&&stats.metadata.height<=1600);assert(stats.metadata.image.size<=2097152);assert.match(stats.metadata.dhash,/^[0-9a-f]{16}$/u);assert.equal(stats.metadata.captureTimeSource,'browser_clock_untrusted');assert.equal(await p.locator('#automatic-count').getAttribute('aria-live'),'off');assert.equal(stats.announcements.filter(x=>x.includes('Selecting frames')).length,1);assert.equal(manualCalls,0);assert.deepEqual(snapshots,[]);assert.equal(await p.evaluate(()=>cameraCalls),1);evidence.selection=stats.metadata;
 evidence.checks.push('Off default and ready-camera gate; real browser sharp/soft measurements; bounded color JPEG/event metadata; one state announcement rather than per-sample announcements; no automatic uploads/OCR/storage/second camera');
 pendingManual=new Promise(r=>resolveManual=r);await p.locator('#read-text').click();await p.waitForFunction(()=>automaticCapture.state==='manual');const paused=await p.evaluate(()=>automaticCapture.samples);await delay(1100);assert.equal(await p.evaluate(()=>automaticCapture.samples),paused);assert.equal(await p.evaluate(()=>automaticCapture.selection.current),null);resolveManual();pendingManual=null;await p.waitForFunction(old=>automaticCapture.samples>old,paused);
 await p.locator('#advanced-options > summary').click();await p.locator('#question').fill('What does this say?');pendingManual=new Promise(r=>resolveManual=r);await p.locator('#ask-oraya').click();await p.waitForFunction(()=>automaticCapture.state==='manual');resolveManual();pendingManual=null;await p.waitForFunction(()=>automaticCapture.state==='selecting');await p.locator('#advanced-options > summary').click();assert.equal(manualCalls,2);
 evidence.checks.push('Manual Read text and Ask share priority: pending work pauses selection, partial candidate is dropped, selection resumes without a new camera or automatic OCR');
 await p.locator('#language').focus();await p.locator('#language').selectOption('fr');assert.equal(await p.getByRole('checkbox',{name:'Capture automatique',exact:true}).isChecked(),true);assert((await p.locator('#automatic-status').innerText()).includes('Sélection'));assert.equal(await p.evaluate(()=>document.activeElement.id),'language');await p.locator('#language').selectOption('en');
 await p.evaluate(()=>{fixtureHidden=true;document.dispatchEvent(new Event('visibilitychange'));});assert.equal(await box.isChecked(),false);assert.equal(await p.evaluate(()=>automaticCapture.latest),null);assert.equal(await p.evaluate(()=>automaticCapture.selection.current),null);
 await p.evaluate(()=>{fixtureHidden=false;document.dispatchEvent(new Event('visibilitychange'));});assert.equal(await box.isChecked(),false);assert.equal(await p.evaluate(()=>stream),null);
 await p.locator('#start').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');assert.equal(await box.isChecked(),false);
 await box.check();await p.waitForFunction(()=>automaticCapture.samples>=1);await p.locator('#stop').click();assert.equal(await box.isChecked(),false);assert.equal(await p.evaluate(()=>automaticCapture.latest),null);await delay(650);assert.equal(await p.evaluate(()=>automaticCapture.samples),0);
 await p.locator('#start').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');await p.getByText('Capture settings',{exact:true}).click();await p.locator('#automatic-interval').selectOption('1');assert.equal(await p.evaluate(()=>automaticCapture.selection.intervalSeconds),1);await box.check();assert.equal(await p.locator('#automatic-interval').isDisabled(),true);
 for(let i=0;i<4;i++){await box.uncheck();await box.check();}await p.waitForFunction(()=>automaticCapture.samples>0);await box.uncheck();assert.equal(await p.evaluate(()=>automaticCapture.latest),null);assert.equal(await p.evaluate(()=>automaticCapture.selection.current),null);
 assert((await p.evaluate(()=>storageKeys)).every(key=>key==='oraya.language'));assert.equal(snapshots.length,2);assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 evidence.checks.push('English/French names/status and stable focus; hidden page stops existing camera and clears selection; return/restart do not opt in automatically; repeated toggles and 1-second configuration; buffers/results clear; 360px layout');
 await p.locator('#stop').click();assert.deepEqual(errors,[]);await context.close();evidence.status='passed';
}catch(e){evidence.status='failed';evidence.error={name:e.name,message:e.message,stack:e.stack};process.exitCode=1;}
finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill('SIGINT');await Promise.race([once(server,'exit'),delay(10000)]);}await fs.writeFile(path.join(__dirname,'test-output/automatic-browser-results.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
