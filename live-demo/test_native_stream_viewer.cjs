/* Plays real WebRTC through the unchanged viewer role with a native-contract sender double. */
'use strict';
const assert = require('node:assert/strict');
const { chromium } = require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const { spawn } = require('node:child_process');
const { randomUUID, X509Certificate } = require('node:crypto');
const { once } = require('node:events');
const { readFileSync } = require('node:fs');
const https = require('node:https');
const path = require('node:path');
const { pythonExecutable } = require('./test_support.cjs');
const base = 'https://127.0.0.1:18546';
const token = 'oraya-isolated-native-signaling-video';
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const ca = new X509Certificate(readFileSync(path.join(__dirname, 'certs/oraya-local-ca.crt'))).toString();

function request(url, payload, client) {
  return new Promise((resolve, reject) => {
    const body = payload === undefined ? null : JSON.stringify(payload);
    const headers = {Authorization: 'Bearer ' + token, 'X-Oraya-Native': 'react-native'};
    if (client) headers['X-Oraya-Client'] = client;
    if (body) {
      headers['Content-Type'] = 'application/json';
      headers['Content-Length'] = Buffer.byteLength(body);
    }
    const req = https.request(base + url, {ca, method: body ? 'POST' : 'GET', headers, timeout: 5000}, response => {
      let text = '';
      response.setEncoding('utf8');
      response.on('data', value => { text += value; });
      response.on('end', () => {
        if (response.statusCode !== 200) { reject(Error('HTTP ' + response.statusCode)); return; }
        try { resolve(JSON.parse(text)); } catch (error) { reject(error); }
      });
    });
    req.on('timeout', () => req.destroy(Error('timed out')));
    req.on('error', reject);
    req.end(body);
  });
}

async function run() {
  const server = spawn(pythonExecutable, ['-B', path.join(__dirname, 'server.py'), '--host', '127.0.0.1', '--lan-ip', '127.0.0.1', '--port', '18546', '--room', token], {windowsHide:true});
  let output = '', browser;
  for (const pipe of [server.stdout, server.stderr]) pipe.on('data', data => { output += data; });
  try {
    for (let i = 0; i < 100 && !output.includes('Laptop:') && server.exitCode === null; i++) await pause(100);
    assert.match(output, /Laptop:/);
    const {clientId} = await request('/api/join', {role:'phone'});
    browser = await chromium.launch({executablePath: process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
      args:['--disable-background-timer-throttling','--disable-renderer-backgrounding']});
    const ctx = await browser.newContext({ignoreHTTPSErrors:true, serviceWorkers:'block'});
    await ctx.route('**/*', route => route.request().url().startsWith(base) ? route.continue() : route.abort());
    const viewer = await ctx.newPage(), producer = await ctx.newPage();
    await viewer.addInitScript(() => {
      const NativePeer = window.RTCPeerConnection;
      window.RTCPeerConnection = class extends NativePeer {
        constructor(...args) {
          super(...args);
          window.testViewerPeer = this;
        }
      };
    });
    const shareId = randomUUID(), session = randomUUID();
    const signal = message => request('/api/signal', {clientId, message:{shareId,...message}}, clientId);
    const publisherFirst = process.argv.includes('--publisher-first');
    if (!publisherFirst) {
      await viewer.goto(base + '/viewer?room=' + token);
      await viewer.waitForFunction(() => document.querySelector('#publisher-status').textContent.includes('Camera sharing is off'));
    }
    const started = await signal({type:'camera-started'});
    assert.equal(started.viewerPresent, !publisherFirst);
    if (publisherFirst) {
      await viewer.goto(base + '/viewer?room=' + token);
      await viewer.waitForFunction(() => document.querySelector('#publisher-status').textContent.includes('Camera sharing is enabled'));
    }
    await producer.goto(base + '/health');
    const startTime = Date.now();
    const description = await producer.evaluate(async () => {
      const canvas = document.createElement('canvas');
      canvas.width = 320;
      canvas.height = 240;
      const draw = canvas.getContext('2d');
      const stream = canvas.captureStream(10);
      const peer = new RTCPeerConnection({iceServers:[]});
      window.nativeTestPeer = peer;
      window.nativeTestIce = [];
      peer.onicecandidate = event => { if (event.candidate) window.nativeTestIce.push(event.candidate.toJSON()); };
      const track = stream.getVideoTracks()[0];
      peer.addTransceiver(track, {direction:'sendonly', streams:[stream]});
      let i=0;
      setInterval(() => {
        draw.fillStyle = ++i % 4 < 2 ? '#0057b8' : '#ffcf36';
        draw.fillRect(0,0,320,240);
      },100);
      await peer.setLocalDescription(await peer.createOffer());
      return {type:'offer', sdp:peer.localDescription.sdp};
    });
    assert.match(description.sdp, /^m=video /m);
    assert.doesNotMatch(description.sdp, /^m=audio /m);
    await signal({type:'offer', session, description});
    let answered = false, acknowledged = false;
    const pending = [];
    for (let i=0;i<65 && !acknowledged;i++) {
      const candidates = await producer.evaluate(() => window.nativeTestIce.splice(0));
      for (const candidate of candidates) await signal({type:'candidate',session,candidate});
      const data = await request('/api/events?client='+encodeURIComponent(clientId), undefined, clientId);
      assert.equal(data.dashboard.history_allowed, false);
      for (const event of data.events) {
        if (event.session !== session) continue;
        if (event.type === 'answer') {
          await producer.evaluate(answer => window.nativeTestPeer.setRemoteDescription(answer),event.description);
          answered = true;
        } else if (event.type === 'candidate') pending.push(event.candidate);
        else if (event.type === 'frame-received') acknowledged = true;
      }
      if (answered) for (const candidate of pending.splice(0)) await producer.evaluate(ice => window.nativeTestPeer.addIceCandidate(ice),candidate);
      await pause(120);
    }
    assert.ok(answered && acknowledged, 'viewer returned an SDP answer and acknowledged a decoded frame');
    await viewer.waitForFunction(() => video.dataset.live === 'true');
    const connectMs = Date.now()-startTime;
    const sample = () => viewer.evaluate(() => {
      const c=document.createElement('canvas');c.width=c.height=8;
      const g=c.getContext('2d');g.drawImage(video,0,0,8,8);
      return {red:g.getImageData(3,3,1,1).data[0],tracks:video.srcObject.getTracks().map(track=>track.kind)};
    });
    const first=await sample();
    assert.deepEqual(first.tracks,['video']);
    let changed=false;
    for(let i=0;i<8&&!changed;i++){await pause(90);changed=Math.abs(first.red-(await sample()).red)>90;}
    assert.ok(changed,'viewer decoded changing video pixels');
    const hold = Number(process.env.ORAYA_TRACE_HOLD_SECONDS || 0);
    const count = () => viewer.evaluate(() => video.getVideoPlaybackQuality().totalVideoFrames);
    let recoveredAfterDisconnect = false, recoveredAfterPollFailure = false;
    if (process.argv.includes('--recover')) {
      const beforeDisconnect = await count();
      await viewer.evaluate(() => {
        window.originalReceiver = window.testViewerPeer;
        window.originalVideoStream = video.srcObject;
        Object.defineProperty(window.originalReceiver, 'connectionState', {configurable:true, value:'disconnected'});
        window.originalReceiver.dispatchEvent(new Event('connectionstatechange'));
        if (video.dataset.live !== 'false' || video.srcObject !== window.originalVideoStream) {
          throw Error('temporary disconnect must cover the video and retain the track');
        }
      });
      await viewer.evaluate(() => {
        delete window.originalReceiver.connectionState;
        window.originalReceiver.dispatchEvent(new Event('connectionstatechange'));
      });
      await viewer.waitForFunction(before => video.dataset.live === 'true' &&
        video.getVideoPlaybackQuality().totalVideoFrames > before, beforeDisconnect);
      recoveredAfterDisconnect = true;

      const beforePollFailure = await count();
      await viewer.route('**/api/events?*', route => route.abort('connectionreset'), {times:1});
      await viewer.waitForEvent('requestfailed', req => req.url().includes('/api/events?'));
      await viewer.waitForResponse(res => res.ok() && res.url().includes('/api/events?'));
      await viewer.waitForFunction(before => video.dataset.live === 'true' &&
        video.getVideoPlaybackQuality().totalVideoFrames > before, beforePollFailure);
      assert.ok(await viewer.evaluate(() => window.originalReceiver === window.testViewerPeer &&
        video.srcObject === window.originalVideoStream && video.srcObject.getVideoTracks()[0].readyState === 'live'));
      recoveredAfterPollFailure = true;
    }
    const beforeIdle = await count();
    const until = Date.now() + hold * 1000;
    while (Date.now() < until) {
      await pause(2000);
      const data = await request('/api/events?client='+encodeURIComponent(clientId), undefined, clientId);
      assert.equal(data.shareActive, true);
    }
    const decodedDuringHold = (await count()) - beforeIdle;
    if (hold) assert.ok(decodedDuringHold > hold, 'viewer must keep decoding while idle');
    await signal({type:'camera-stopped'});
    await viewer.waitForFunction(() => video.srcObject === null && video.dataset.live !== 'true' && document.querySelector('#publisher-status').textContent.includes('Camera sharing is off'));
    await viewer.locator('details').filter({ has: viewer.locator('#stream-trace') }).locator('summary').click();
    await viewer.waitForFunction(() => document.querySelector('#stream-trace').textContent.includes('phone_camera_stopped'));
    const trace = (await viewer.locator('#stream-trace').innerText()).trim();
    const rows = trace.split('\n').map(JSON.parse);
    assert.ok(rows.some(row => row.stream === shareId && row.side === 'server' && row.reason === 'phone_camera_stopped'));
    assert.ok(rows.some(row => row.stream === shareId && row.peer === session && row.side === 'viewer' && row.event === 'first_video_frame_received'));
    assert.ok(!trace.includes('a=ice-') && !trace.includes('m=video'));
    console.log(JSON.stringify({publisherFirst,hold,decodedDuringHold,recoveredAfterDisconnect,recoveredAfterPollFailure,correlatedTrace:true,viewerAcknowledged:true,changingVideo:true,trackKinds:first.tracks,loopbackConnectMs:connectMs,viewerClearedOnStop:true}));
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null) { server.kill(); await once(server,'exit'); }
  }
}
run().catch(error=>{ console.error(error); process.exitCode=1; });
