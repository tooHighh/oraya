/* Real isolated HTTPS + WebRTC and dashboard. OCR, SQL, provider and speech are doubles.

   Separate browser contexts prove the viewer does not need the phone recovery cookie. */

'use strict';

const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE||'playwright'),{spawn}=require('node:child_process'),{once}=require('node:events'),fs=require('node:fs/promises'),path=require('node:path'),assert=require('node:assert/strict');

const base='https://127.0.0.1:31443',token='dashboard-offline-browser-test',delay=ms=>new Promise(r=>setTimeout(r,ms));

let server,browser,log='',release=null,p,v,pc,vc;const evidence={status:'running',transport:'real isolated HTTPS and WebRTC',camera:'synthetic Canvas video; foreground state emulated',ocr:'mocked',persistence:'existing memory/SQL flow with database double and temporary files',visualProvider:'deterministic test double, not real inference',speech:'mocked; no dashboard speech expected',physicalSamsung:'PENDING',TalkBack:'PENDING',liveMySQL:'PENDING',checks:[]};

async function inspectLayout(page){evidence.layout=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,overflow:[...document.body.querySelectorAll('*')].filter(n=>n.getBoundingClientRect().right>innerWidth+1).map(n=>({tag:n.tagName,id:n.id,right:n.getBoundingClientRect().right,width:n.getBoundingClientRect().width})).slice(0,15)}));await page.screenshot({path:path.join(__dirname,'test-output/dashboard-fr-narrow.png'),fullPage:true});assert(evidence.layout.scroll<=evidence.layout.width);}

(async()=>{try{

 await fs.mkdir(path.join(__dirname,'test-output'),{recursive:true});server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'test_dashboard_server.py'),token],{windowsHide:true,stdio:['pipe','pipe','pipe'],env:{...process.env,ORAYA_OPENAI_ENABLED:'0'}});server.stdout.on('data',x=>log+=x);server.stderr.on('data',x=>log+=x);

 for(let i=0;i<100&&!log.includes('Dashboard test ready');i++){if(server.exitCode!==null)throw Error('Test server failed');await delay(100);}assert(log.includes('Dashboard test ready'));

 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});

 async function context(phone){const c=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:phone?390:1200,height:1000}});await c.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());await c.addInitScript(()=>{

  Object.defineProperty(document,'hidden',{get:()=>false});Object.defineProperty(document,'visibilityState',{get:()=> 'visible'});window.spoken=[];window.createdURLs=[];window.revokedURLs=[];window.bg='white';

  const synth=new EventTarget();synth.getVoices=()=>[{name:'Test fixture',lang:'en-US'}];synth.cancel=()=>{};synth.speak=u=>spoken.push(u);Object.defineProperty(window,'speechSynthesis',{value:synth});Object.defineProperty(window,'SpeechSynthesisUtterance',{value:class{constructor(text){this.text=text;}}});

  const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);URL.createObjectURL=b=>{const url=create(b);createdURLs.push(url);return url;};URL.revokeObjectURL=url=>{revokedURLs.push(url);revoke(url);};

  navigator.mediaDevices.getUserMedia=async options=>{if(options.audio!==false)throw Error('Unexpected microphone');const c=document.createElement('canvas');c.width=640;c.height=480;const x=c.getContext('2d'),s=c.captureStream(0),t=s.getVideoTracks()[0];let tick=0;const timer=setInterval(()=>{if(t.readyState==='ended'){clearInterval(timer);return;}x.fillStyle=bg;x.fillRect(0,0,640,480);x.fillStyle='black';x.font='bold 70px Arial';x.fillText('ROOM 204',50,150);x.fillStyle=(++tick%2)?'#e60000':'#00e600';x.fillRect(0,0,32,32);t.requestFrame();},80);return s;};

 });return c;}

 pc=await context(true);vc=await context(false);p=await pc.newPage();v=await vc.newPage();const errors=[];p.on('pageerror',e=>errors.push('phone:'+e.message));v.on('pageerror',e=>errors.push('viewer:'+e.message));

 await v.goto(base+'/viewer?room='+token);await v.waitForFunction(()=>typeof clientId!=='undefined'&&!!clientId);await p.goto(base+'/phone?room='+token+'&simple=1');await p.waitForFunction(()=>typeof clientId!=='undefined'&&!!clientId&&liveMemory.generation!==null).catch(async error=>{evidence.startup={pageErrors:errors,memoryStatus:await p.locator('#memory-status').textContent()};throw error;});await p.waitForFunction(()=>dashboardBridge?.state?.viewer_reference);await v.waitForFunction(()=>dashboardBridge?.state?.viewer_reference);

 assert.equal(await vc.cookies().then(c=>c.some(v=>v.name==='__Host-OrayaMemory')),false);assert.equal(await v.locator('#dashboard-refresh').isDisabled(),true);assert.equal(await p.locator('#dashboard-history-share').isChecked(),false);

 const unauthorized=await v.evaluate(async()=>{const response=await fetch('/api/dashboard/history',{method:'POST',headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify({revision:dashboardBridge?.state.revision,keyword:'',start:null,end:null,anchor:null,cursor:null})});return response.status;});assert.equal(unauthorized,403);

 await p.locator('#start').click();assert.equal(await p.locator('#share-live-video').isChecked(),false);await p.waitForFunction(()=>!document.querySelector('#share-live-video').disabled);await p.locator('#share-live-video').check();await v.waitForFunction(()=>document.querySelector('#video').dataset.live==='true',null,{timeout:30000});await v.waitForFunction(()=>document.querySelector('#dashboard-stream').textContent.includes('fresh'));

 const pixels=()=>v.evaluate(()=>{const c=document.createElement('canvas');c.width=10;c.height=10;const x=c.getContext('2d');x.drawImage(video,0,0,10,10);return [...x.getImageData(8,8,1,1).data].slice(0,3);});const white=await pixels();await p.evaluate(()=>{bg='#0055ee';});await delay(1000);assert.notDeepEqual(await pixels(),white);

 evidence.checks.push('Viewer can open first; real decoded WebRTC frames change; room link alone cannot read history; no phone recovery cookie in viewer context');

 await p.locator('#advanced-options > summary').click();await p.locator('#dashboard-history-share').check();
 await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length===12);
 const timeline=v.locator('#dashboard-timeline');
 const ids=await timeline.locator('li').evaluateAll(rows=>rows.map(row=>row.dataset.observation));
 assert.equal(ids.length,12);assert.equal(new Set(ids).size,12);assert.equal(await v.locator('#dashboard-more').count(),0);
 assert((await timeline.textContent()).includes('Successful OCR: no text'));assert((await timeline.textContent()).includes('Automatic capture'));assert.equal(await timeline.locator('b').count(),0);
 const sceneRow=v.locator('#dashboard-timeline li').filter({hasText:'A <b>red cup</b> stands by a window.'});assert.equal(await sceneRow.count(),1);assert((await sceneRow.textContent()).includes('Detected objects: cup — by a window'));assert.equal(await sceneRow.locator('b').count(),0);assert.equal(await sceneRow.locator('button[data-kind="full"]').count(),1);const citedObservation=await sceneRow.getAttribute('data-observation');

 if(process.env.ORAYA_DASHBOARD_LAYOUT_ONLY==='1'){evidence.mode='focused layout only';await v.locator('#language').selectOption('fr');await v.setViewportSize({width:360,height:900});await inspectLayout(v);evidence.status='passed';return;}



 await v.locator('button[data-kind="thumbnail"]').first().click();await v.waitForFunction(()=>!!document.querySelector('#dashboard-timeline img[src]'));const firstImage=await v.locator('#dashboard-timeline img[src]').first().getAttribute('src');assert(firstImage.startsWith('blob:'));

 await v.locator('button[data-kind="full"]').first().click();await v.waitForFunction(old=>document.querySelector('#dashboard-timeline img[src]').src!==old,firstImage);assert(await v.evaluate(url=>revokedURLs.includes(url),firstImage));

 await v.locator('#dashboard-keyword').fill('  ENTRÉE  ');await v.waitForFunction(()=>!dashboardBridge.imageBusy);await v.locator('#dashboard-keyword').press('Enter');await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length===8);assert((await v.locator('#dashboard-timeline').textContent()).includes('<b>ROOM 204</b>'));

 const stamp=await v.evaluate(()=>dashboardBridge.entries[0].server_received_at_utc);await v.evaluate(stamp=>{const value=new Date(stamp);const local=new Date(value.getTime()-value.getTimezoneOffset()*60000).toISOString().slice(0,19);document.getElementById('dashboard-from').value=local;document.getElementById('dashboard-to').value=new Date(value.getTime()-value.getTimezoneOffset()*60000+1000).toISOString().slice(0,19);},stamp);await v.locator('#dashboard-refresh').click();await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length===1);await v.locator('#dashboard-from').fill('');await v.locator('#dashboard-to').fill('');

 evidence.checks.push('Authorized read-only timeline automatically loads 12 unique observations; automatic/manual source, successful empty OCR, literal accented keyword and inclusive time filter, safe HTML-like text; thumbnail/full fetches authorized without cookie and URLs revoked');

 // Without activity approval, submitted questions never enter publish payloads.

 let leaked=false;const onPublish=r=>{if(r.url().endsWith('/api/dashboard/publish')&&r.postDataJSON()?.activity)leaked=true;};p.on('request',onPublish);await p.locator('#question').fill('What does this say?');await p.locator('#ask-oraya').click();await p.waitForFunction(()=>!ocrJob&&answerState?.rawText);await delay(1500);assert.equal(leaked,false);p.off('request',onPublish);assert.equal(await v.locator('#dashboard-question').textContent(),'');

 await p.locator('#dashboard-activity-share').check();await v.waitForFunction(()=>!!dashboardBridge?.state?.activity?.question);assert.equal(await v.locator('#dashboard-question').textContent(),'What does this say?');assert((await v.locator('#dashboard-activity-text').textContent()).includes('<b>ROOM 204</b>'));assert.equal(await v.locator('#dashboard-activity-text b').count(),0);

 await v.screenshot({path:path.join(__dirname,'test-output/dashboard-en-laptop.png'),fullPage:true});await p.locator('#question').fill('DRAFT_NOT_SHARED');await delay(1400);assert.equal(await v.locator('#dashboard-question').textContent(),'What does this say?');

 await p.locator('#question').fill('<b>Which room?</b> & café');await p.locator('#ask-oraya').click();await v.waitForFunction(()=>dashboardBridge?.state?.activity?.question==='<b>Which room?</b> & café');assert.equal(await v.locator('#dashboard-question b').count(),0);assert.equal(await v.locator('#dashboard-question').textContent(),'<b>Which room?</b> & café');

 await p.locator('#question').fill('Describe this image.');await p.locator('#ask-oraya').click();await v.waitForFunction(()=>dashboardBridge?.state?.activity?.kind==='visual'&&dashboardBridge?.state.activity.status==='completed');assert((await v.locator('#dashboard-activity-meta').textContent()).includes('Test double'));assert((await v.locator('#dashboard-activity-text').textContent()).includes('<b>A test cup</b>'));assert.equal(await v.locator('#dashboard-activity-text b').count(),0);

 await p.locator('#question').fill('Describe this image.');await p.locator('#ask-oraya').click();
 await v.waitForFunction(()=>document.querySelectorAll('#dashboard-questions li').length===1&&dashboardBridge?.state?.questions?.length===2&&dashboardBridge?.state?.activity?.request_id===dashboardBridge?.state?.questions?.[0].request_id);
 assert((await v.locator('#dashboard-questions li').first().textContent()).includes('<b>A test cup</b>'));assert.equal(await v.locator('#dashboard-questions li b').count(),0);
 evidence.checks.push('Question drafts/results withheld before separate activity approval; current OCR shared verbatim; local visual test double clearly labelled, not real inference; plain-text rendering');
 // The historical answer carries a cited observation from the approved SQL fixture.
 const evidencePolling='**/api/events?*',citationTime=new Date().toISOString();
 await v.route(evidencePolling,async route=>{
  const response=await route.fetch(),body=await response.json();
  if(body.dashboard?.history_allowed&&body.dashboard.activity_allowed){
   const answer={kind:'history_generated',status:'completed',request_id:'fixture-cited-answer',question:'What did I read?',answer:'ROOM 204',receipt_at:citationTime,
    citations:[citedObservation],references:[{observation:citedObservation,captured_at:citationTime}]};
   body.dashboard.activity=answer;
  }
  await route.fulfill({response,json:body});
 });
 await v.locator('#dashboard-latest-evidence button').click();
 const citedImage=v.locator('#dashboard-latest-evidence img');
 await v.waitForFunction(()=>document.querySelector('#dashboard-latest-evidence img')?.naturalWidth>0);
 const citedUrl=await citedImage.getAttribute('src');
 assert(citedUrl.startsWith('blob:'));
 assert((await v.locator('#dashboard-latest-evidence').textContent()).includes('Saved capture'));
 await v.unroute(evidencePolling);
 await v.waitForFunction(url=>revokedURLs.includes(url),citedUrl);
 evidence.checks.push('A cited answer reveals its authorized saved frame and revokes the browser image when the answer changes.');


 await p.locator('#automatic-capture').check();await v.waitForFunction(()=>dashboardBridge?.state?.application?.processed>=1,null,{timeout:30000});assert((await v.locator('#dashboard-automatic').textContent()).includes('Completed'));await p.locator('#read-text').click();await p.waitForFunction(()=>!ocrJob&&document.querySelector('#ocr-result').textContent.includes('ROOM'));await p.locator('#automatic-capture').uncheck();evidence.checks.push('Actual automatic selection → mocked local OCR updates dashboard counts/state; manual Read text still succeeds with automatic work enabled');

 // Delayed page and image responses after revocation must never restore protected content.

 const wait=new Promise(r=>release=r);
 let pageReady,imageReady;
 const heldPage=new Promise(ready=>pageReady=ready),heldImage=new Promise(ready=>imageReady=ready);
 await v.route('**/api/dashboard/history',async route=>{
  if(!route.request().postDataJSON().cursor)return route.continue();
  const response=await route.fetch();pageReady(response.status());await wait;await route.fulfill({response}).catch(()=>{});
 });
 await v.route('**/api/dashboard/image',async route=>{
  imageReady();await wait;await route.fulfill({status:200,contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j5DkAAAAASUVORK5CYII=','base64')}).catch(()=>{});
 });
 await v.locator('#dashboard-keyword').fill('');await v.locator('#dashboard-refresh').click();await v.waitForFunction(()=>dashboardBridge.entries.length===10);
 await v.locator('button[data-kind="thumbnail"]').first().click();
 const delivered=await Promise.race([Promise.all([heldPage,heldImage]),delay(5000).then(()=>[])]);assert.equal(delivered[0],200);
 await p.locator('#dashboard-history-share').uncheck();await v.waitForFunction(()=>!dashboardBridge?.state?.history_allowed);release();release=null;
 await v.unroute('**/api/dashboard/history');await v.unroute('**/api/dashboard/image');
 assert.equal(await timeline.locator('li').count(),0);assert.equal(await timeline.locator('img').count(),0);

 await p.locator('#dashboard-activity-share').uncheck();await v.waitForFunction(()=>!dashboardBridge?.state.activity_allowed);assert.equal(await v.locator('#dashboard-question').textContent(),'');assert.equal(await v.locator('#dashboard-activity-text').textContent(),'');assert.equal(await v.locator('#dashboard-questions li').count(),0);

 evidence.checks.push('Separate withdrawal wipes protected history/images/activity; late page and image responses cannot restore content');

 await v.close();await p.waitForFunction(()=>!dashboardBridge?.state?.viewer_reference,null,{timeout:15000});v=await vc.newPage();v.on('pageerror',e=>errors.push('viewer:'+e.message));await v.goto(base+'/viewer?room='+token);await v.waitForFunction(()=>typeof clientId!=='undefined'&&!!clientId);await p.waitForFunction(()=>!!dashboardBridge?.state?.viewer_reference);assert(!await p.locator('#dashboard-history-share').isChecked());assert(!await p.locator('#dashboard-activity-share').isChecked());assert.equal(await p.locator('#share-live-video').isChecked(),false,'viewer reconnect must revoke video sharing');await p.waitForFunction(()=>!document.querySelector('#share-live-video').disabled);await p.locator('#share-live-video').check();await v.waitForFunction(()=>document.querySelector('#video').dataset.live==='true');await p.locator('#dashboard-history-share').check();await v.waitForFunction(()=>dashboardBridge?.state?.history_allowed);

 await vc.request.post(base+'/fixture',{data:{database_failed:true}});await v.locator('#dashboard-refresh').click();await v.waitForFunction(()=>!dashboardBridge.loading&&document.querySelector('#dashboard-history-status').textContent.includes('unavailable'));assert.equal(await v.locator('#dashboard-timeline li').count(),0);evidence.recoveryState=await p.evaluate(()=>({joined:!!clientId,camera:!!stream,frame:hasCameraFrame(),paused:video.paused,readyState:video.readyState,ocrBusy:!!ocrJob,button:document.querySelector('#read-text').getAttribute('aria-disabled'),status:document.querySelector('#status').textContent}));await p.locator('#read-text').click();await p.waitForFunction(()=>!ocrJob&&document.querySelector('#ocr-result').textContent.includes('ROOM'));await vc.request.post(base+'/fixture',{data:{database_failed:false}});await v.locator('#dashboard-refresh').click();await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length>10);

 // Stalled video is covered and sharing revoked, independent of OCR/database state.

 await p.evaluate(()=>peer.getSenders().find(sender=>sender.track?.kind==='video').replaceTrack(null));await v.locator('#status').filter({hasText:'No fresh video received'}).waitFor({timeout:10000});await p.waitForFunction(()=>!dashboardBridge?.state?.history_allowed);assert.equal(await v.locator('#dashboard-timeline li').count(),0);await p.locator('#stop').click();await p.locator('#start').click();await p.waitForFunction(()=>!document.querySelector('#share-live-video').disabled);assert.equal(await p.locator('#share-live-video').isChecked(),false);await p.locator('#share-live-video').check();await p.waitForFunction(()=>streamAuthorized&&!!peer,null,{timeout:5000});await v.waitForFunction(()=>document.querySelector('#video').dataset.live==='true',null,{timeout:30000});assert(!await p.locator('#dashboard-history-share').isChecked());

 evidence.checks.push('Viewer reconnect requires new approval; database failure clears history without breaking manual OCR; stalled video is covered, permissions revoked and protected content cleared; camera restart does not regrant sharing');

 await p.locator('#dashboard-history-share').check();await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length>10);

 await v.locator('#language').focus();await v.locator('#language').selectOption('fr');assert.equal(await v.evaluate(()=>document.documentElement.lang),'fr');assert.equal(await v.evaluate(()=>document.activeElement.id),'language');assert(!(await v.locator('#dashboard-history-status').textContent()).includes('autorisation'));assert((await v.locator('#dashboard-history-heading').textContent()).includes('Chronologie'));assert((await v.locator('#dashboard-timeline').textContent()).includes('<b>ROOM 204</b>'));await v.setViewportSize({width:360,height:900});await inspectLayout(v);await v.locator('#dashboard-keyword').focus();await v.keyboard.type('ROOM');assert.equal(await v.locator('#dashboard-keyword').inputValue(),'ROOM');await v.waitForFunction(()=>document.getElementById('dashboard-refresh').getAttribute('aria-disabled')==='false');await v.locator('#dashboard-refresh').focus();await v.keyboard.press('Enter');await v.waitForFunction(()=>!dashboardBridge.loading&&dashboardBridge.entries.length===8);

 await v.screenshot({path:path.join(__dirname,'test-output/dashboard-fr-narrow.png'),fullPage:true});

 // Clear only fixture data via authorized phone flow, then verify revocation of recalled data.

 await p.locator('#clear-memory').click();await p.locator('#delete-memory').click();await v.waitForFunction(()=>dashboardBridge.entries.length===0);if(await v.locator('#dashboard-refresh').isEnabled()){await delay(1100);await v.locator('#dashboard-refresh').click();await v.waitForFunction(()=>!dashboardBridge.loading);}assert.equal(await v.locator('#dashboard-timeline li').count(),0);

 await vc.request.post(base+'/fixture',{data:{expire:true}});await v.waitForFunction(()=>!dashboardBridge?.state?.history_allowed);assert.equal(await v.locator('#dashboard-timeline li').count(),0);assert.equal(await p.evaluate(()=>spoken.length),0);assert.equal(await v.evaluate(()=>spoken.length),0);assert.deepEqual(errors,[]);

 evidence.checks.push('French interface, retained evidence, 360px layout, visible keyboard controls and stable language focus; clear/expiry remove fixture history; no automatic speech');

 await p.locator('#stop').click();await pc.close();await vc.close();evidence.status='passed';

}catch(error){evidence.status='failed';evidence.error={message:error.message,stack:error.stack};if(p&&!p.isClosed()&&v&&!v.isClosed())evidence.rtcDiagnostics=await Promise.all([p.evaluate(()=>({share:document.querySelector('#share-live-video')?.checked,enabled:document.querySelector('#share-live-video')?.disabled,authorized:streamAuthorized,peer:peer?.connectionState,signaling:peer?.signalingState,peerPresent,status:document.querySelector('#status')?.textContent})),v.evaluate(()=>({peer:peer?.connectionState,signaling:peer?.signalingState,video:document.querySelector('#video')?.dataset.live,status:document.querySelector('#status')?.textContent}))]);process.exitCode=1;}

finally{release?.();if(browser)await browser.close();if(server&&server.exitCode===null){server.stdin.write('\n');await Promise.race([once(server,'exit'),delay(10000)]);if(server.exitCode===null)server.kill();}await fs.writeFile(path.join(__dirname,'test-output/dashboard-browser-results.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}

})();

