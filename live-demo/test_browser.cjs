/* Isolated Chromium fake-camera checks. Never uses the user's real camera/profile.
 * Only this test context ignores local test-certificate trust. Real devices must
 * install the CA; this is not a physical certificate-trust verification.
 */
const {chromium} = require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {mkdir, writeFile} = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const base = 'https://127.0.0.1:18443';
const token = 'oraya-isolated-fake-camera-test';
const url = role => `${base}/${role}?room=${token}`;
const python = path.resolve(__dirname, '../.venv/Scripts/python.exe');
const evidence = [];
let browser, server;
const activePages=[];
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

async function startServer() {
  server = spawn(python, ['-B', path.join(__dirname, 'server.py'), '--host', '127.0.0.1', '--lan-ip', '127.0.0.1', '--port', '18443', '--room', token], {stdio: ['ignore','pipe','pipe'], windowsHide:true});
  let output = '';
  server.stdout.on('data', chunk => { output += chunk; });
  server.stderr.on('data', chunk => { output += chunk; });
  for (let i=0;i<100;i++) {
    if (output.includes('Laptop:')) return;
    if (server.exitCode !== null) throw new Error(output);
    await wait(100);
  }
  throw new Error('Test HTTPS server did not start: '+output);
}
async function stopServer() {
  if (server && server.exitCode === null) { server.kill(); await once(server, 'exit'); }
  server = null;
}
async function context(kind='phone') {
  const ctx = await browser.newContext({ignoreHTTPSErrors:true, permissions:['camera'], viewport:{width:1100,height:1000}});
  ctx.on('page',page=>activePages.push(page));
  await ctx.route('**/*', route => route.request().url().startsWith(base) ? route.continue() : route.abort());
  await ctx.addInitScript(() => {
    // Two test windows share one desktop. Emulate two separate foreground
    // devices; real mobile visibility/background behavior remains unverified.
    Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});
    Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});
    window.testCameraCalls = 0;
    window.testTracks = [];
    // Deterministic camera fixture: real native MediaStreamTrack from a canvas.
    // Acquisition/permission is stubbed; peer transport, video decoding,
    // requestVideoFrameCallback, pixel checks, and track release remain real.
    const original = async () => {
      const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;
      const ctx=canvas.getContext('2d');
      ctx.fillStyle='#073e8c';ctx.fillRect(0,0,640,480);
      const source=canvas.captureStream(0), track=source.getVideoTracks()[0];
      let frame=0;
      const timer=setInterval(()=>{
        if(track.readyState==='ended'){clearInterval(timer);return;}
        ctx.fillStyle=frame%20<10?'#073e8c':'#851622';ctx.fillRect(0,0,640,480);
        ctx.fillStyle='white';ctx.font='40px sans-serif';ctx.fillText('SYNTHETIC VIDEO '+frame,40,160);
        ctx.fillStyle='#ffbf00';ctx.fillRect((frame*23)%560,240,80,80);
        track.requestFrame();frame++;
      },100);
      return source;
    };
    navigator.mediaDevices.getUserMedia = async constraints => {
      window.testCameraCalls++;
      window.testConstraints = constraints;
      const stream = await original(constraints);
      window.testTracks.push(...stream.getTracks());
      return stream;
    };
    addEventListener('DOMContentLoaded', () => {
      window.testAnnouncements = [];
      new MutationObserver(() => window.testAnnouncements.push(document.querySelector('#status').textContent))
        .observe(document.querySelector('#status'), {childList:true,subtree:true,characterData:true});
    });
  });
  return ctx;
}
async function ready(page, role) {
  await page.goto(url(role));
  await page.waitForFunction(() => !!clientId);
}
async function live(phone, viewer) {
  await viewer.waitForFunction(() => document.querySelector('#video').dataset.live === 'true', null, {timeout:15000});
  await phone.locator('#status').filter({hasText:'Connected to viewer'}).waitFor({timeout:15000});
}
async function authorizeVideo(phone) {
  const permission=phone.locator('#share-live-video');
  await phone.waitForFunction(()=>!document.querySelector('#share-live-video').disabled);
  if(!await permission.isChecked())await permission.check();
}
async function receivedFrames(viewer) {
  return viewer.evaluate(async () => {
    const stats = await peer.getStats();
    return [...stats.values()].find(s=>s.type==='inbound-rtp' && s.kind==='video')?.framesDecoded || 0;
  });
}
async function fingerprint(viewer) {
  return viewer.evaluate(() => {
    const video = document.querySelector('video');
    const canvas = document.createElement('canvas'); canvas.width=160; canvas.height=90;
    const ctx=canvas.getContext('2d'); ctx.drawImage(video,0,0,160,90);
    return Array.from(ctx.getImageData(0,0,160,90).data).reduce((sum,value,index)=>(sum+value*(index%29+1))%1000000007,0);
  });
}
async function scenario(phoneFirst) {
  await startServer();
  const phoneContext=await context(), viewerContext=await context('viewer');
  const phone=await phoneContext.newPage(), viewer=await viewerContext.newPage();
  const errors=[];
  for(const page of [phone,viewer]) {
    page.on('pageerror',error=>errors.push(error.message));
    page.on('console', message=>{if(message.text().startsWith('Face-protected stream could not start')) console.error(message.text());});
  }
  if(phoneFirst) {
    await ready(phone,'phone');
    assert.equal(await phone.evaluate(()=>testCameraCalls),0);
    await phone.keyboard.press('Tab');
    assert.equal(await phone.evaluate(()=>document.activeElement.id),'language');
    await phone.keyboard.press('Tab');
    assert.equal(await phone.evaluate(()=>document.activeElement.id),'start');
    await phone.keyboard.press('Tab');
    assert.equal(await phone.evaluate(()=>document.activeElement.id),'stop');
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();
    await phone.locator('#status').filter({hasText:'Camera started on the phone. Live video stays off'}).waitFor();
    assert(!await phone.locator('#status').innerText().then(t=>t.includes('Connected to viewer')));
    await ready(viewer,'viewer');
  } else {
    await ready(viewer,'viewer'); await ready(phone,'phone');
    assert.equal(await phone.evaluate(()=>testCameraCalls),0);
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();
  }
  assert.equal(await phone.locator('#share-live-video').isChecked(),false,'camera access alone must not authorize streaming');
  assert.equal(await phone.evaluate(()=>peer),null,'no WebRTC peer should be created before explicit share consent');
  assert.equal(await viewer.evaluate(()=>document.querySelector('#video').srcObject),null);
  await authorizeVideo(phone);
  await live(phone,viewer);
  assert.deepEqual(await phone.evaluate(()=>({audio:testConstraints.audio,facing:testConstraints.video.facingMode.ideal})),{audio:false,facing:'environment'});
  const beforeFrames=await receivedFrames(viewer), beforePixels=await fingerprint(viewer);
  await wait(1800);
  const afterFrames=await receivedFrames(viewer), afterPixels=await fingerprint(viewer);
  assert(afterFrames>beforeFrames,'Decoded frame count must increase at receiver');
  assert.notEqual(beforePixels,afterPixels,'Synthetic live picture must change');
  if(phoneFirst) {
    await viewer.screenshot({path:path.join(__dirname,'test-output/viewer-simulated.png')});
    await phone.setViewportSize({width:390,height:844});
    await phone.screenshot({path:path.join(__dirname,'test-output/phone-mobile-layout.png')});
  }
  await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
  await viewer.waitForFunction(()=>document.querySelector('video').srcObject===null && document.querySelector('#cover').hidden===false);
  assert(await phone.evaluate(()=>testTracks.every(track=>track.readyState==='ended')));
  await phone.getByRole('button',{name:'Start camera',exact:true}).click();
  await authorizeVideo(phone);
  await live(phone,viewer);
  if(phoneFirst) {
    // Stop RTP without ending the receiver track: frozen-picture watchdog.
    await phone.evaluate(()=>peer.getSenders()[0].replaceTrack(null));
    await viewer.locator('#status').filter({hasText:'No fresh video received'}).waitFor({timeout:10000});
    assert.equal(await viewer.locator('#cover').isVisible(),true);
    assert.equal(await viewer.locator('video').getAttribute('data-live'),'false');
    await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
    await phone.getByRole('button',{name:'Start camera',exact:true}).click();
    await authorizeVideo(phone);
    await live(phone,viewer);
    // Losing viewer is announced once, then a new viewer reconnects.
    await phone.evaluate(()=>testAnnouncements=[]);
    await viewerContext.close();
    await phone.waitForFunction(()=>testAnnouncements.some(t=>/lost|disconnected/i.test(t)),null,{timeout:12000});
    await wait(1500);
    assert.equal(await phone.evaluate(()=>testAnnouncements.filter(t=>/lost|disconnected/i.test(t)).length),1);
    const replacementContext=await context('viewer'), replacement=await replacementContext.newPage();
    await ready(replacement,'viewer');
    assert.equal(await phone.locator('#share-live-video').isChecked(),false,'viewer reconnect must not restore video permission');
    assert.equal(await phone.evaluate(()=>peer),null,'viewer reconnect must not create a WebRTC peer without fresh authorization');
    await authorizeVideo(phone); await live(phone,replacement);
    await replacementContext.close();
  } else await viewerContext.close();
  await phone.getByRole('button',{name:'Stop camera',exact:true}).click();
  assert.deepEqual(errors,[]);
  await phoneContext.close(); await stopServer();
  evidence.push({scenario:phoneFirst?'phone first':'viewer first',framesDecodedBefore:beforeFrames,framesDecodedAfter:afterFrames,changedPixels:true,stopReleasedCamera:true,restartPassed:true,
    ...(phoneFirst?{stallCovered:true,viewerLossAnnouncedOnce:true,viewerRejoinPassed:true}:{})});
}
async function deniedPermission() {
  await startServer();
  const ctx=await context(), page=await ctx.newPage();
  await page.addInitScript(()=>{navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Test permission denial','NotAllowedError');};});
  await ready(page,'phone');
  await page.getByRole('button',{name:'Start camera',exact:true}).click();
  await page.locator('#status').filter({hasText:'Camera permission denied'}).waitFor();
  assert((await page.locator('#status').innerText()).includes('permissions'));
  assert.equal(await page.getByRole('button',{name:'Start camera',exact:true}).getAttribute('aria-disabled'),'false');
  await ctx.close(); await stopServer();
  evidence.push({scenario:'simulated permission denial',actionableMessage:true});
}
async function stopWhilePermissionPending() {
  await startServer();
  const ctx=await context(), page=await ctx.newPage();
  await page.addInitScript(()=>{
    const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia=async constraints=>{
      const result=await original(constraints);
      await new Promise(resolve=>setTimeout(resolve,500));
      return result;
    };
  });
  await ready(page,'phone');
  await page.getByRole('button',{name:'Start camera',exact:true}).click();
  await page.getByRole('button',{name:'Stop camera',exact:true}).click();
  await page.waitForFunction(()=>testTracks.length>0 && testTracks.every(track=>track.readyState==='ended'));
  assert.equal(await page.evaluate(()=>stream),null);
  await ctx.close(); await stopServer();
  evidence.push({scenario:'Stop while camera request pending',lateTracksReleased:true});
}
async function serverLost() {
  await startServer();
  const phoneContext=await context(), viewerContext=await context('viewer');
  const phone=await phoneContext.newPage(), viewer=await viewerContext.newPage();
  await ready(viewer,'viewer'); await ready(phone,'phone');
  await phone.getByRole('button',{name:'Start camera',exact:true}).click();
  await authorizeVideo(phone);
  await live(phone,viewer);
  await phone.evaluate(()=>testAnnouncements=[]);
  await stopServer();
  await phone.waitForFunction(()=>testTracks.every(track=>track.readyState==='ended'));
  await viewer.waitForFunction(()=>document.querySelector('video').srcObject===null);
  await wait(2500);
  assert.equal(await phone.evaluate(()=>testAnnouncements.filter(t=>/lost/i.test(t)).length),1);
  await phoneContext.close(); await viewerContext.close();
  evidence.push({scenario:'Signaling server stopped',cameraReleased:true,viewerCleared:true,lossAnnouncedOnce:true});
}
(async()=>{
  try {
    await mkdir(path.join(__dirname,'test-output'),{recursive:true});
    await writeFile(path.join(__dirname,'test-output/browser-results.json'),JSON.stringify({status:'running'}));
    const launchOptions={executablePath:process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
      args:['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--disable-background-networking',
        '--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']};
    browser=await chromium.launch(launchOptions);
    await scenario(true); await scenario(false); await deniedPermission(); await stopWhilePermissionPending(); await serverLost();
    await writeFile(path.join(__dirname,'test-output/browser-results.json'),JSON.stringify({status:'passed',browser:await browser.version(),syntheticCamera:'canvas.captureStream; acquisition stubbed',foregroundStateEmulated:true,physicalTrustNotTested:true,physicalPermissionNotTested:true,evidence},null,2));
    console.log(JSON.stringify(evidence,null,2));
  } catch(error) {
    const diagnostics=[];
    for(const page of activePages.filter(page=>!page.isClosed())) {
      diagnostics.push(await page.evaluate(()=>({role:document.body.dataset.role,hidden:document.hidden,status:document.querySelector('#status')?.textContent,
        connection:typeof peer!=='undefined'?peer?.connectionState:null,
        client:typeof clientId!=='undefined'?!!clientId:false,
        peerPresent:typeof peerPresent!=='undefined'?peerPresent:false,
        lostAnnounced:typeof lostAnnounced!=='undefined'?lostAnnounced:null,
        announcements:window.testAnnouncements})).catch(()=>({unavailable:true})));
    }
    console.error(error,diagnostics);
    await writeFile(path.join(__dirname,'test-output/browser-results.json'),JSON.stringify({status:'failed',error:String(error),diagnostics},null,2));
    process.exitCode=1;
  }
  finally {if(browser)await browser.close();await stopServer();}
})();
