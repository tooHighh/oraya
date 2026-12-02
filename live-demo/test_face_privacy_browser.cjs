/* Isolated web privacy test with a supplied public/consented portrait and real WebRTC. */
'use strict';
const { chromium } = require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { readFile } = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const { pythonExecutable } = require('./test_support.cjs');

const base = 'https://127.0.0.1:18545';
const room = 'oraya-isolated-portrait-privacy';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const edge = process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

async function start() {
  const portrait = await readFile(process.env.ORAYA_FACE_TEST_IMAGE);
  const server = spawn(pythonExecutable, ['-B', path.join(__dirname, 'server.py'), '--host', '127.0.0.1', '--lan-ip', '127.0.0.1', '--port', '18545', '--room', room], {windowsHide: true});
  let output = '';
  for (const pipe of [server.stdout, server.stderr]) pipe.on('data', chunk => { output += chunk; });
  let browser;
  try {
    for (let i = 0; i < 100 && !output.includes('Laptop:') && server.exitCode === null; i++) await wait(100);
    assert.match(output, /Laptop:/, 'isolated server started');
    browser = await chromium.launch({executablePath: edge, args: ['--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding']});
    for (const blocked of [false, true]) {
      const settings = {ignoreHTTPSErrors: true, serviceWorkers: 'block'};
      const sender = await browser.newContext(settings);
      const receiver = await browser.newContext(settings);
      let upload = null;
      try {
        await sender.route('**/*', async route => {
          const request = route.request();
          const url = new URL(request.url());
          if (url.origin !== base) return route.abort();
          if (url.pathname === '/test-portrait.jpg') return route.fulfill({contentType: 'image/jpeg', body: portrait});
          if (blocked && url.pathname.startsWith('/face-privacy-assets/')) return route.abort();
          if (url.pathname === '/api/read-text') {
            upload = request.postDataBuffer();
            return route.fulfill({json: {request_id: request.headers()['x-oraya-request'], status: 'empty', raw_text: ''}});
          }
          return route.continue();
        });
        await receiver.route('**/*', route => route.request().url().startsWith(base) ? route.continue() : route.abort());
        await sender.addInitScript(() => {
          Object.defineProperty(document, 'hidden', {get: () => false});
          navigator.mediaDevices.getUserMedia = async () => {
            const portrait = new Image();
            portrait.src = '/test-portrait.jpg';
            await portrait.decode();
            const canvas = document.createElement('canvas');
            canvas.width = portrait.naturalWidth; canvas.height = portrait.naturalHeight;
            const context = canvas.getContext('2d');
            const camera = canvas.captureStream(0);
            const track = camera.getVideoTracks()[0];
            const timer = setInterval(() => {
              if (track.readyState !== 'live') { clearInterval(timer); return; }
              context.drawImage(portrait, 0, 0);
              track.requestFrame();
            }, 100);
            window.privacyTestCameraTrack = track;
            return camera;
          };
        });
        await receiver.addInitScript(() => Object.defineProperty(document, 'hidden', {get: () => false}));
        const phone = await sender.newPage(), viewer = await receiver.newPage();
        await phone.goto(base + '/phone?room=' + room);
        await viewer.goto(base + '/viewer?room=' + room);
        await phone.waitForFunction(() => !!clientId && peerPresent);
        await phone.getByRole('button', {name: 'Start camera', exact: true}).click();
        const share = phone.locator('#share-live-video');
        await phone.waitForFunction(() => !document.querySelector('#share-live-video').disabled);
        await share.click();
        if (blocked) {
          await phone.waitForFunction(() => !document.querySelector('#share-live-video').checked && !peer);
          assert.equal(await viewer.evaluate(() => !!peer), false, 'model failure prevents a raw offer');
          await phone.getByRole('button', {name: 'Read text', exact: true}).click();
          await phone.waitForFunction(() => !ocrJob);
          assert.equal(upload, null, 'model failure prevents photo upload');
          continue;
        }

        await viewer.waitForFunction(() => video.dataset.live === 'true', null, {timeout: 20000});
        await phone.waitForFunction(() => protectedFeed?.stats.masks > 0);
        const trackState = await phone.evaluate(() => ({
          different: peer.getSenders()[0].track !== window.privacyTestCameraTrack,
          label: peer.getSenders()[0].track.label,
          ...protectedFeed.stats,
        }));
        assert.ok(trackState.different && trackState.masks >= 1, JSON.stringify(trackState));
        const comparison = await phone.evaluate(async () => {
          const original = document.createElement('canvas');
          original.width = video.videoWidth; original.height = video.videoHeight;
          const drawing = original.getContext('2d');
          drawing.drawImage(video, 0, 0, original.width, original.height);
          const detector = await OrayaFacePrivacy.prepare();
          const {boundingBox} = detector.detect(original).detections[0];
          const {originX: x, originY: y, width: w, height: h} = boundingBox;
          const sample = context => {
            const colors = [];
            for (let row = 0; row < 16; row++) {
              for (let column = 0; column < 16; column++) {
                const rgba = context.getImageData(x + Math.floor(w * (column + 0.5) / 16), y + Math.floor(h * (row + 0.5) / 16), 1, 1).data;
                colors.push(rgba[0]);
              }
            }
            return colors;
          };
          const raw = sample(drawing);
          const manual = await OrayaFacePrivacy.protect(original);
          const masked = sample(drawing);
          const adapter = new OrayaFrameSelection.CanvasCapture(video, canvas => OrayaFacePrivacy.protect(canvas));
          const selected = await adapter.capture();
          const bitmap = await createImageBitmap(selected.image);
          const automatic = document.createElement('canvas');
          automatic.width = original.width; automatic.height = original.height;
          const selectedPixels = automatic.getContext('2d');
          selectedPixels.drawImage(bitmap, 0, 0, automatic.width, automatic.height);
          bitmap.close(); adapter.release();
          return {width: original.width, height: original.height, x, y, w, h, raw, masked, automatic: sample(selectedPixels), manual};
        });
        const viewerPixels = await viewer.evaluate(({width, height, x, y, w, h}) => {
          const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
          const drawing = canvas.getContext('2d');
          drawing.drawImage(video, 0, 0, width, height);
          const red = [];
          for (let row = 0; row < 16; row++) for (let column = 0; column < 16; column++) {
            red.push(drawing.getImageData(x + Math.floor(w * (column + 0.5) / 16), y + Math.floor(h * (row + 0.5) / 16), 1, 1).data[0]);
          }
          return red;
        }, comparison);
        const error = (a, b) => a.reduce((sum, value, i) => sum + Math.abs(value - b[i]), 0) / a.length;
        const rawDifference = error(comparison.raw, comparison.masked);
        assert.ok(rawDifference > 10, 'portrait must have materially changed face pixels');
        assert.ok(error(comparison.automatic, comparison.masked) < error(comparison.automatic, comparison.raw), 'selected JPEG matches the mask');
        assert.ok(error(viewerPixels, comparison.masked) < error(viewerPixels, comparison.raw), 'received video pixels match the mask');
        await phone.getByRole('button', {name: 'Read text', exact: true}).click();
        await phone.waitForFunction(() => !ocrJob);
        assert.ok(upload?.length, 'the manual endpoint received a processed JPEG');
        const uploadedPixels = await phone.evaluate(async ({width, height, x, y, w, h, encoded}) => {
          const bitmap = await createImageBitmap(new Blob([Uint8Array.from(atob(encoded), char => char.charCodeAt(0))], {type: 'image/jpeg'}));
          const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
          const drawing = canvas.getContext('2d'); drawing.drawImage(bitmap, 0, 0, width, height); bitmap.close();
          const red = [];
          for (let row = 0; row < 16; row++) for (let column = 0; column < 16; column++) {
            red.push(drawing.getImageData(x + Math.floor(w * (column + 0.5) / 16), y + Math.floor(h * (row + 0.5) / 16), 1, 1).data[0]);
          }
          return red;
        }, {...comparison, encoded: upload.toString('base64')});
        assert.ok(error(uploadedPixels, comparison.masked) < error(uploadedPixels, comparison.raw), 'uploaded JPEG matches the mask');
        console.log(JSON.stringify({processedFrames: trackState.processed, slowDrops: trackState.dropped, trackInferenceMs: trackState.ms,
          stillMasks: comparison.manual.masks, stillPrivacyMs: comparison.manual.ms, meanFacePixelChange: rawDifference}));
      } finally {
        await sender.close(); await receiver.close();
      }
      // Let the paired room expire after isolated contexts leave.
      if (!blocked) await wait(500);
    }
    console.log('Face masking checked on received WebRTC, automatic JPEG, manual upload, and blocked failure paths.');
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null) { server.kill(); await once(server, 'exit'); }
  }
}

start().catch(error => { console.error(error); process.exitCode = 1; });
