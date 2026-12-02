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

const port = process.env.ORAYA_JPEG_TEST_PORT || '18547';
const base = 'https://127.0.0.1:' + port;
const token = 'isolated-oraya-jpeg-frame-test';
const ca = new X509Certificate(readFileSync(path.join(__dirname, 'certs/oraya-local-ca.crt'))).toString();
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));

function request(route, { payload, client, share, authorized = true } = {}) {
  return new Promise((resolve, reject) => {
    const headers = {
      ...(authorized && { Authorization: 'Bearer ' + token }),
      'X-Oraya-Native': 'react-native',
      ...(client && { 'X-Oraya-Client': client }),
      ...(share && { 'X-Oraya-Share': share }),
    };
    const body = payload === undefined ? null : JSON.stringify(payload);
    if (body) { headers['Content-Type'] = 'application/json'; headers['Content-Length'] = Buffer.byteLength(body); }
    const req = https.request(base + route, { ca, headers, method: body ? 'POST' : 'GET', timeout: 5000 }, res => {
      const chunks = [];
      res.on('data', data => chunks.push(data));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks) }));
    });
    req.on('timeout', () => req.destroy(Error('Request timed out')));
    req.on('error', reject);
    req.end(body);
  });
}

async function main() {
  const publisherFirst = process.argv.includes('--publisher-first');
  const hold = Number(process.env.ORAYA_JPEG_TEST_SECONDS || 3);
  const server = spawn(pythonExecutable, ['-B', path.join(__dirname, 'server.py'), '--host', '127.0.0.1', '--lan-ip',
    '127.0.0.1', '--port', port, '--room', token], { windowsHide: true });
  let output = '', browser;
  for (const pipe of [server.stdout, server.stderr]) pipe.on('data', data => { output += data; });
  try {
    for (let i = 0; i < 100 && !output.includes('Laptop:') && server.exitCode === null; i++) await pause(100);
    assert.match(output, /Laptop:/);
    const joined = await request('/api/join', { payload: { role: 'phone' } });
    assert.equal(joined.status, 200);
    const client = JSON.parse(joined.body).clientId;
    let share = randomUUID(), sequence = 0;
    const signal = type => request('/api/signal', { client, payload: { clientId: client,
      message: { type, shareId: share, ...(type === 'camera-started' && { transport: 'jpeg' }) } } });
    const upload = (payload, options) => request('/api/camera/frame', { client, share, payload, ...options });
    const frame = jpeg => ({ sequence: ++sequence, timestamp: Date.now(), jpeg });
    const start = async () => {
      const result = await signal('camera-started');
      assert.equal(result.status, 200);
      return JSON.parse(result.body);
    };
    assert.equal((await upload(frame('invalid'))).status, 409);
    assert.equal((await upload(frame('invalid'), { authorized: false })).status, 403);
    if (publisherFirst) assert.deepEqual(await start(), { ok: true, viewerPresent: false, transport: 'jpeg' });
    browser = await chromium.launch({ executablePath: process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
      args: ['--disable-background-timer-throttling', '--disable-renderer-backgrounding'] });
    const context = await browser.newContext({ ignoreHTTPSErrors: true, serviceWorkers: 'block' });
    await context.route('**/*', route => route.request().url().startsWith(base) ? route.continue() : route.abort());
    const viewer = await context.newPage();
    let viewed = 0;
    viewer.on('response', res => { if (res.status() === 200 && res.url().includes('/api/camera/frame?')) viewed++; });
    await viewer.goto(base + '/viewer?room=' + token);
    await viewer.waitForFunction(() => document.querySelector('#publisher-status').textContent.includes('Camera sharing is'));
    if (!publisherFirst) assert.deepEqual(await start(), { ok: true, viewerPresent: true, transport: 'jpeg' });
    await viewer.waitForFunction(() => document.querySelector('#relay-status').textContent.startsWith('Connecting'));
    const events = await request('/api/events?client=' + encodeURIComponent(client), { client });
    assert.equal(events.status, 200);
    const dashboard = JSON.parse(events.body).dashboard;
    assert.equal(dashboard.viewer_present, true);
    assert.equal(typeof dashboard.viewer_reference, 'string');
    assert.equal((await request('/api/camera/frame?share=' + share + '&client=' + client)).status, 403);
    assert.equal((await upload(frame('invalid!'))).status, 400);
    assert.equal((await upload(frame('x'.repeat(240000)))).status, 413);
    const jpegs = await viewer.evaluate(() => {
      const canvas = document.createElement('canvas');
      canvas.width = 320; canvas.height = 240;
      const context = canvas.getContext('2d');
      return ['#0057b8', '#ffcf36'].map(color => {
        context.fillStyle = color; context.fillRect(0,0,320,240);
        return canvas.toDataURL('image/jpeg', .65).split(',')[1];
      });
    });
    const first = frame(jpegs[0]);
    assert.equal((await upload(first)).status, 200);
    assert.equal((await upload(first)).status, 409);
    await viewer.waitForFunction(() => !document.querySelector('#relay-metrics').hidden);
    assert.equal(await viewer.locator('#relay-frame').isVisible(), false);
    await pause(120);
    assert.equal((await upload(frame(jpegs[1]))).status, 200);
    await viewer.waitForFunction(() => document.querySelector('#relay-status').textContent === 'Live' &&
      document.querySelector('#relay-frame').naturalWidth === 320);
    await viewer.waitForFunction(() => document.querySelector('#dashboard-stream').textContent.includes('Receiving fresh video frames'));
    await pause(120);
    const before = viewed, started = Date.now();
    let uploaded = 0, acknowledged = false;
    while (Date.now() - started < hold * 1000) {
      const result = await upload(frame(jpegs[Math.floor(uploaded / 3) % 2]));
      assert.equal(result.status, 200);
      assert.equal(JSON.parse(result.body).accepted, true);
      uploaded++;
      if (uploaded % 8 === 0) {
        const events = await request('/api/events?client=' + encodeURIComponent(client), { client });
        assert.equal(events.status, 200);
        acknowledged ||= JSON.parse(events.body).events.some(event => event.type === 'frame-received' && event.session === share);
      }
      await pause(120);
    }
    assert.ok(viewed - before > hold * 3);
    assert.ok(acknowledged);
    assert.equal(await viewer.locator('#relay-status').innerText(), 'Live');
    await viewer.route('**/api/camera/frame?*', route => route.abort('connectionreset'), { times: 1 });
    await viewer.waitForEvent('requestfailed', req => req.url().includes('/api/camera/frame?'));
    for (const jpeg of jpegs) {
      assert.equal((await upload(frame(jpeg))).status, 200);
      await pause(140);
    }
    await viewer.waitForFunction(() => document.querySelector('#relay-status').textContent === 'Live');
    const stale = share;
    share = randomUUID(); sequence = 0;
    await start();
    assert.equal((await upload(frame(jpegs[0]), { share: stale })).status, 409);
    assert.equal((await signal('camera-stopped')).status, 200);
    await viewer.waitForFunction(() => document.querySelector('#relay-frame').hidden &&
      document.querySelector('#publisher-status').textContent.includes('Camera sharing is off'));
    await viewer.waitForFunction(() => !document.querySelector('#dashboard-stream').textContent.includes('Receiving fresh video frames'));
    await start();
    assert.equal((await upload(frame(jpegs[0]))).status, 200);
    await viewer.close();
    let expired = false;
    for (let i = 0; i < 45 && !expired; i++) {
      const state = await request('/api/events?client=' + encodeURIComponent(client), { client });
      expired = !JSON.parse(state.body).shareActive;
      if (!expired) await pause(250);
    }
    assert.ok(expired, 'viewer departure must revoke the publisher share');
    assert.equal((await upload(frame(jpegs[1]))).status, 409);
    console.log(JSON.stringify({ publisherFirst, hold, uploaded, viewerResponses: viewed - before,
      acknowledged, transientRecovery: true, authorization: true, latestOnly: true, staleRejected: true, viewerDeparture: true }));
  } finally {
    if (browser) await browser.close();
    if (server.exitCode === null) { server.kill(); await once(server, 'exit'); }
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
