/* Real HTTPS + real RapidOCR; camera is an in-memory printed-sign canvas.
 * Explicit doubles are used later for failure, plain-text, and stale-response UI.
 */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');
const path=require('node:path');
const assert=require('node:assert/strict');
const base='https://127.0.0.1:19443', token='oraya-read-text-browser-test';
const output=path.join(__dirname,'test-output/read-text-browser-results.json');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let browser,server,phone,viewer,workerId;
let serverLog='';
const evidence={status:'running',camera:'canvas.captureStream; acquisition stubbed',foregroundStateEmulated:true,
  httpsEndpoint:'real',ocrEngine:'real CPU RapidOCR via .venv-ocr',physicalTalkBackVerified:false,reads:[],checks:[]};

async function newContext(){
  const context=await browser.newContext({ignoreHTTPSErrors:true,permissions:['camera'],viewport:{width:1100,height:1000}});
  await context.route('**/*',route=>route.request().url().startsWith(base)?route.continue():route.abort());
  await context.addInitScript(()=>{
    Object.defineProperty(document,'hidden',{get:()=>false});
    Object.defineProperty(document,'visibilityState',{get:()=> 'visible'});
    window.signLines=['ORAYA LIBRARY','OPEN TODAY'];window.signVersion=0;window.cameraCalls=0;
    navigator.mediaDevices.getUserMedia=async()=>{
      window.cameraCalls++;
      const canvas=document.createElement('canvas');canvas.width=960;canvas.height=540;
      const context=canvas.getContext('2d');
      const source=canvas.captureStream(0),track=source.getVideoTracks()[0];
      const timer=setInterval(()=>{
        if(track.readyState==='ended'){clearInterval(timer);return;}
        // Small uniform background changes keep a constant printed sign (or
        // blank surface) producing video frames without adding OCR glyphs.
        context.fillStyle=`rgb(255,255,${230+(window.signVersion%25)})`;context.fillRect(0,0,960,540);
        context.fillStyle='black';context.font='72px Arial';
        window.signLines.forEach((line,index)=>context.fillText(line,50,170+index*140));
        track.requestFrame();window.signVersion++;
      },100);
      return source;
    };
    window.rtcSteps=[];
    for(const method of ['createOffer','createAnswer','setLocalDescription','setRemoteDescription']){
      const original=RTCPeerConnection.prototype[method];
      RTCPeerConnection.prototype[method]=function(...args){
        rtcSteps.push(method+':called');
        return original.apply(this,args).then(value=>{rtcSteps.push(method+':resolved');return value;},error=>{rtcSteps.push(method+':'+error.name);throw error;});
      };
    }
    addEventListener('DOMContentLoaded',()=>{
      window.createdPreviewURLs=[];window.revokedPreviewURLs=[];window.previewBlobs=new Map();
      const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
      URL.createObjectURL=blob=>{const url=create(blob);createdPreviewURLs.push(url);previewBlobs.set(url,blob);return url;};
      URL.revokeObjectURL=url=>{revokedPreviewURLs.push(url);previewBlobs.delete(url);return revoke(url);};
      window.ocrAnnouncements=[];
      const region=document.querySelector('#ocr-status');
      if(region)new MutationObserver(()=>ocrAnnouncements.push(region.textContent)).observe(region,{childList:true,subtree:true});
    });
  });
  return context;
}
async function frameReady(){
  await phone.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
}
async function setSign(lines){
  await phone.evaluate(lines=>{
    signLines=lines;
    const canvas=document.createElement('canvas');canvas.width=960;canvas.height=540;
    const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,960,540);
    ctx.fillStyle='black';ctx.font='72px Arial';lines.forEach((line,index)=>ctx.fillText(line,50,170+index*140));
    const pixels=ctx.getImageData(0,0,960,540).data;
    window.expectedMask=new Uint8Array(960*540);window.expectedDark=0;
    for(let i=0;i<expectedMask.length;i++){expectedMask[i]=pixels[i*4]<180?1:0;expectedDark+=expectedMask[i];}
  },lines);
  // Wait for the actual decoded phone preview, not an arbitrary timer: canvas
  // source painting and browser video presentation are separate asynchronous steps.
  await phone.waitForFunction(()=>{
    const video=document.querySelector('video');if(video.readyState<2)return false;
    const canvas=document.createElement('canvas');canvas.width=960;canvas.height=540;
    const ctx=canvas.getContext('2d');ctx.drawImage(video,0,0,960,540);
    const pixels=ctx.getImageData(0,0,960,540).data;let different=0;
    const tolerance=Math.max(40,expectedDark*.03);
    for(let i=0;i<expectedMask.length;i++){
      if((pixels[i*4]<180?1:0)!==expectedMask[i])different++;
      if(different>tolerance)return false;
    }
    return true;
  },null,{timeout:10000});
}
async function readReal(){
  const response=phone.waitForResponse(response=>response.url()===base+'/api/read-text');
  const start=Date.now();
  await phone.getByRole('button',{name:'Read text',exact:true}).click();
  const http=await response;
  const result=await http.json();
  await phone.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  const previewType=await phone.evaluate(()=>previewBlobs.get(document.querySelector('#diagnostic-preview').src).type);
  assert.equal(http.request().headers()['content-type'],previewType);
  evidence.reads.push({text:result.raw_text,status:result.status,inferenceSeconds:result.inference_seconds,
    endpointSeconds:result.request_seconds,browserMilliseconds:Date.now()-start,workerId:result.worker?.id});
  return result;
}
(async()=>{
  try{
    await mkdir(path.dirname(output),{recursive:true});await writeFile(output,JSON.stringify(evidence));
    server=spawn(path.resolve(__dirname,'../.venv/Scripts/python.exe'),['-B',path.join(__dirname,'server.py'),
      '--host','127.0.0.1','--lan-ip','127.0.0.1','--port','19443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
    server.stdout.on('data',chunk=>serverLog+=chunk);server.stderr.on('data',chunk=>serverLog+=chunk);
    for(let i=0;i<100&&!serverLog.includes('Laptop:');i++){
      if(server.exitCode!==null)throw Error('Server failed: '+serverLog);await delay(100);
    }
    assert(serverLog.includes('Laptop:'));
    browser=await chromium.launch({executablePath:process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
      args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
    const context=await newContext();phone=await context.newPage();
    const errors=[];phone.on('pageerror',error=>errors.push(error.message));
    let requests=0;phone.on('request',request=>{if(request.url()===base+'/api/read-text')requests++;});
    await phone.goto(base+'/phone?room='+token+'&diagnostics=1');await phone.waitForFunction(()=>!!clientId);
    assert.equal(await phone.getByRole('button',{name:'Read text',exact:true}).getAttribute('aria-disabled'),'true');
    assert.equal(requests,0);assert.equal(await phone.evaluate(()=>cameraCalls),0);
    await phone.getByRole('button',{name:'Read text',exact:true}).click({force:true});
    assert.equal(requests,0);
    assert((await phone.locator('#diagnostic-summary').innerText()).includes('no_current_frame'));
    assert.equal(await phone.locator('#diagnostics [aria-live]').count(),0);
    evidence.checks.push('Capture before usable frame blocked without HTTP request; technical diagnostics outside live region');
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();await frameReady();
    assert.equal(await phone.locator('#share-live-video').isChecked(),false);assert.equal(await phone.locator('#share-live-video').isDisabled(),true);
    assert.equal(requests,0);assert.equal(await phone.evaluate(()=>cameraCalls),1);
    const cameraStatus=await phone.locator('#status').innerText();

    // Phone only: close/no viewer must not prevent OCR. Repeated tap is ignored.
    const firstResponse=phone.waitForResponse(response=>response.url()===base+'/api/read-text');
    await phone.getByRole('button',{name:'Read text',exact:true}).click();
    await phone.getByRole('button',{name:'Read text',exact:true}).click({force:true});
    const firstHTTP=await firstResponse;
    const first=await firstHTTP.json();await frameReady();
    assert.equal(first.request_id,firstHTTP.request().headers()['x-oraya-request']);
    assert.deepEqual(first.decoded_image,{width:960,height:540});
    const previewBytes=await phone.evaluate(async()=>Array.from(new Uint8Array(await previewBlobs.get(document.querySelector('#diagnostic-preview').src).arrayBuffer())));
    assert.deepEqual(Buffer.from(previewBytes),firstHTTP.request().postDataBuffer());
    assert((await phone.locator('#diagnostic-summary').innerText()).includes('recognized text'));
    await phone.locator('#diagnostics').screenshot({path:path.join(__dirname,'test-output/snapshot-diagnostics.png')});
    const oldURL=await phone.locator('#diagnostic-preview').getAttribute('src');
    await phone.getByRole('button',{name:'Clear preview',exact:true}).click();
    assert.equal(await phone.locator('#diagnostic-preview').getAttribute('src'),null);
    assert(await phone.evaluate(url=>revokedPreviewURLs.includes(url),oldURL));
    await phone.evaluate(()=>document.querySelector('#read-text').focus());
    evidence.checks.push('Client/server request IDs match; server dimensions correct; preview bytes exactly match upload; Clear preview revokes URL');
    assert.equal(first.status,'ok');
    assert.equal(first.raw_text,'ORAYA LIBRARY\nOPEN TODAY');
    workerId=first.worker.id;
    assert.equal(requests,1);assert.equal(await phone.locator('#ocr-result').innerText(),first.raw_text);
    assert.equal(await phone.locator('#status').innerText(),cameraStatus);
    assert.equal(await phone.evaluate(()=>document.activeElement.id),'read-text');
    assert((await phone.locator('[aria-labelledby="ocr-heading"]').ariaSnapshot()).includes('ORAYA LIBRARY'));
    assert.equal(await phone.evaluate(()=>ocrAnnouncements.filter(text=>text.startsWith('Text read.')).length),1);
    assert(first.worker.models.every(model=>JSON.stringify(model.providers)==='["CPUExecutionProvider"]'));
    evidence.reads.push({text:first.raw_text,status:first.status,inferenceSeconds:first.inference_seconds,
      endpointSeconds:first.request_seconds,workerId});
    evidence.checks.push('No automatic OCR; local phone frame and no viewer required; duplicate tap ignored; no focus move; camera status independent; one success announcement');
    await phone.locator('[aria-labelledby="ocr-heading"]').screenshot({path:path.join(__dirname,'test-output/read-text-panel.png')});

    await setSign(['HELLO WORLD']);
    // A browser may fall back to PNG; the transmitted MIME must match its blob.
    await phone.evaluate(()=>{
      window.originalToBlob=HTMLCanvasElement.prototype.toBlob;
      HTMLCanvasElement.prototype.toBlob=function(callback){return originalToBlob.call(this,callback,'image/png');};
    });
    const second=await readReal();assert.equal(second.raw_text,'HELLO WORLD');assert.equal(second.worker.id,workerId);
    assert((await phone.locator('#diagnostic-summary').innerText()).includes('image/png'));
    await phone.evaluate(()=>{HTMLCanvasElement.prototype.toBlob=originalToBlob;});
    evidence.checks.push('A new tap captured changed current text; same CPU engine/worker reused');
    // Full Ask flow through the real endpoint/CPU engine; no native speech used.
    await setSign(['ROOM 204']);
    await phone.getByRole('textbox',{name:'Your question',exact:true}).fill('What does this say?');
    const answerResponse=phone.waitForResponse(response=>response.url()===base+'/api/read-text');
    await phone.getByRole('button',{name:'Ask Oraya',exact:true}).click();
    const answerHTTP=await answerResponse,answerResult=await answerHTTP.json();await frameReady();
    assert.equal(answerResult.raw_text,'ROOM 204');
    assert.equal(await phone.locator('#answer-text').textContent(),'The captured text reads:\n'+answerResult.raw_text);
    assert.equal(await phone.evaluate(()=>answerState.requestId),answerHTTP.request().headers()['x-oraya-request']);
    assert.equal(await phone.evaluate(()=>answerState.question),'What does this say?');
    assert(Number.isFinite(Date.parse(await phone.evaluate(()=>answerState.capturedAt))));
    await phone.getByRole('textbox',{name:'Your question',exact:true}).fill('A later edited question');
    assert.equal(await phone.locator('#submitted-question').textContent(),'What does this say?');
    evidence.checks.push('Ask Oraya fresh synthetic ROOM 204 capture through real CPU OCR; response raw text unchanged, request ID/time retained, submitted question frozen after edits');

    await setSign([]);
    const blank=await readReal();assert.equal(blank.status,'empty');assert.equal(blank.raw_text,'');
    assert.equal(await phone.locator('#ocr-status').innerText(),'I couldn’t read any text in this image.');
    assert.equal(await phone.locator('#ocr-output').isVisible(),false);
    assert((await phone.locator('#diagnostic-summary').innerText()).includes('successful empty OCR'));
    assert.equal(await phone.evaluate(()=>revokedPreviewURLs.length),3); // Includes the additional Ask snapshot.
    evidence.checks.push('Real blank-image OCR distinct from failure');

    // Original viewer still receives frames while OCR is available/running.
    await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
    assert.equal(await phone.locator('#diagnostic-preview').getAttribute('src'),null);
    assert.equal(await phone.locator('#diagnostic-summary').innerText(),'No diagnostic capture yet.');
    const viewerContext=await newContext();viewer=await viewerContext.newPage();
    await viewer.goto(base+'/viewer?room='+token);
    await viewer.waitForFunction(()=>!!clientId);
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();await frameReady();
    await phone.waitForFunction(()=>!document.querySelector('#share-live-video').disabled);
    await phone.locator('#share-live-video').check();
    await viewer.waitForFunction(()=>document.querySelector('video').dataset.live==='true');
    const frames=()=>viewer.evaluate(async()=>[...(await peer.getStats()).values()].find(stat=>stat.type==='inbound-rtp'&&stat.kind==='video').framesDecoded);
    const before=await frames();await setSign(['ROAD CLOSED']);
    assert.equal((await readReal()).raw_text,'ROAD CLOSED');
    assert((await frames())>before);evidence.checks.push('WebRTC viewer continues receiving decoded frames during real OCR');

    // Controlled HTTP failures and hostile recognized text are UI doubles only.
    await phone.route('**/api/read-text',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({request_id:route.request().headers()['x-oraya-request'],error:{code:'worker_unavailable',message:'OCR worker unavailable. Restart the laptop server.'}})}));
    await phone.getByRole('button',{name:'Read text',exact:true}).click();
    await phone.locator('#ocr-status').filter({hasText:'OCR worker unavailable'}).waitFor();await frameReady();
    const failedSummary=await phone.locator('#diagnostic-summary').innerText();
    assert(failedSummary.includes('503')&&failedSummary.includes('worker_unavailable')&&failedSummary.includes('request/worker'));
    await phone.unroute('**/api/read-text');
    const raw='<img src=x onerror="window.injected=true"> & "quotes"\nSECOND LINE';
    await phone.route('**/api/read-text',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:route.request().headers()['x-oraya-request'],status:'ok',raw_text:raw})}));
    await phone.getByRole('button',{name:'Read text',exact:true}).click();
    await phone.locator('#ocr-status').filter({hasText:'Text read.'}).waitFor();await frameReady();
    assert.equal(await phone.locator('#ocr-result').textContent(),raw);assert.equal(await phone.locator('#ocr-result img').count(),0);
    assert.equal(await phone.evaluate(()=>window.injected),undefined);await phone.unroute('**/api/read-text');
    evidence.checks.push('Controlled worker-failure message; raw text is not interpreted as HTML');

    await phone.route('**/api/read-text',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({request_id:'00000000-0000-0000-0000-000000000000',status:'ok',raw_text:'WRONG REQUEST'})}));
    await phone.getByRole('button',{name:'Read text',exact:true}).click();
    await phone.locator('#ocr-status').filter({hasText:'did not match'}).waitFor();await frameReady();
    assert.equal(await phone.locator('#ocr-output').isVisible(),false);
    assert((await phone.locator('#diagnostic-summary').innerText()).includes('request_mismatch'));
    await phone.unroute('**/api/read-text');
    evidence.checks.push('Mismatched request identifier rejected without displaying recognized text');

    // Deliberately ignore AbortSignal to ensure stale guards work even if a
    // delayed response arrives after Stop and a new camera session.
    await phone.evaluate(()=>{
      const original=window.fetch;window.delayedReads=0;window.ocrAnnouncements=[];
      window.fetch=(url,options)=>{
        if(url==='/api/read-text'){
          delayedReads++;
          return new Promise(resolve=>setTimeout(()=>resolve(new Response(JSON.stringify({status:'ok',raw_text:'STALE RESULT NEVER DISPLAY'}),{status:200,headers:{'Content-Type':'application/json'}})),2500));
        }
        return original(url,options);
      };
    });
    await phone.getByRole('button',{name:'Read text',exact:true}).click();
    await phone.waitForFunction(()=>delayedReads===1);
    await phone.getByRole('button',{name:'Read text',exact:true}).click({force:true});assert.equal(await phone.evaluate(()=>delayedReads),1);
    assert.equal(await phone.getByRole('button',{name:'Stop camera',exact:true}).getAttribute('aria-disabled'),'false');
    await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
    await phone.locator('#ocr-status').filter({hasText:'Reading cancelled'}).waitFor();
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();await frameReady();await delay(2700);
    assert.equal(await phone.locator('#diagnostic-preview').getAttribute('src'),null);
    assert.equal(await phone.locator('#diagnostic-summary').innerText(),'No diagnostic capture yet.');
    assert.equal(await phone.evaluate(()=>createdPreviewURLs.length===revokedPreviewURLs.length),true);
    assert.equal(await phone.locator('#ocr-result').textContent(),'');
    assert.equal(await phone.evaluate(()=>ocrAnnouncements.some(text=>text.includes('STALE'))),false);
    assert.equal(await phone.evaluate(()=>document.activeElement.id),'start');
    evidence.checks.push('Stop remains usable; delayed response ignored after Stop/restart; no stale announcement or focus change');
    await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
    await viewer.waitForFunction(()=>document.querySelector('video').srcObject===null);
    assert.deepEqual(errors,[]);
    assert(!serverLog.includes('ORAYA LIBRARY')&&!serverLog.includes('HELLO WORLD'));
    evidence.checks.push('Recognized text absent from server logs');
    evidence.status='passed';
  }catch(error){
    evidence.status='failed';evidence.error=String(error);
    if(phone&&!phone.isClosed())evidence.ui=await phone.evaluate(()=>({camera:document.querySelector('#status').textContent,ocr:document.querySelector('#ocr-status').textContent,result:document.querySelector('#ocr-result').textContent,
      rtc:rtcSteps,signaling:peer?.signalingState,gathering:peer?.iceGatheringState,
      localCandidates:(peer?.localDescription?.sdp.match(/a=candidate/g)||[]).length,
      remoteCandidates:(peer?.remoteDescription?.sdp.match(/a=candidate/g)||[]).length})).catch(()=>null);
    if(viewer&&!viewer.isClosed())evidence.viewer=await viewer.evaluate(()=>({status:document.querySelector('#status').textContent,
      connection:peer?.connectionState,ice:peer?.iceConnectionState,videoReady:document.querySelector('video').readyState,rtc:rtcSteps,
      signaling:peer?.signalingState,gathering:peer?.iceGatheringState,
      localCandidates:(peer?.localDescription?.sdp.match(/a=candidate/g)||[]).length,
      remoteCandidates:(peer?.remoteDescription?.sdp.match(/a=candidate/g)||[]).length})).catch(()=>null);
    console.error(error,evidence.ui,evidence.viewer);process.exitCode=1;
  }finally{
    if(browser)await browser.close();
    if(server&&server.exitCode===null){server.kill();await once(server,'exit');}
    if(workerId){
      let alive=true;
      for(let i=0;i<50;i++){
        try{process.kill(workerId,0);}catch{alive=false;break;}
        await delay(100);
      }
      evidence.workerExitedAfterServer= !alive;
      if(alive){evidence.status='failed';process.exitCode=1;}
    }
    await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));
  }
})();
