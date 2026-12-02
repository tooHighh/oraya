/* Real local HTTPS + Edge service worker. No real camera, microphone, speech,
 * MySQL, Gemini or physical Android/iOS device is exercised. */
const { chromium } = require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const { spawn } = require('node:child_process');
const { mkdir, writeFile } = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');

const base = 'https://127.0.0.1:20445';
const token = 'synthetic-pwa-browser-test-token';
const output = path.join(__dirname, 'test-output/pwa-browser-results.json');
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
let browser, context, server, log = '';
const result = { status: 'running', scope: 'Real local HTTPS + desktop Edge; synthetic install/offline checks', physicalAndroid: false, physicalSamsung: false, physicalIPhoneSafari: false, checks: [] };

(async () => {
  try {
    await mkdir(path.dirname(output), { recursive: true });
    if (process.env.ORAYA_PWA_USE_EXISTING !== '1') {
      server = spawn(path.resolve(__dirname, '../.venv/Scripts/python.exe'), ['-B', path.join(__dirname, 'server.py'), '--host', '127.0.0.1', '--lan-ip', '127.0.0.1', '--port', '20445', '--room', token], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
      server.stdout.on('data', chunk => { log += chunk; }); server.stderr.on('data', chunk => { log += chunk; });
      for (let i = 0; i < 120 && !log.includes('Laptop:'); i++) { if (server.exitCode !== null) throw Error(log); await delay(100); }
      assert(log.includes('Laptop:'));
    }
    browser = await chromium.launch({ executablePath: process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true, args: ['--disable-background-networking', '--ignore-certificate-errors'] });
    context = await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 390, height: 844 } });
    await context.addInitScript(() => {
      Object.defineProperty(window, 'SpeechRecognition', { value: undefined, configurable: true });
      Object.defineProperty(window, 'webkitSpeechRecognition', { value: undefined, configurable: true });
    });
    const page = await context.newPage(); const errors = []; page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error' && !message.text().includes('503 (Service Unavailable)') && !message.text().includes('ERR_INTERNET_DISCONNECTED')) errors.push('console: ' + message.text()); });
    page.on('response', response => { const url=response.url();if(response.status()>=400&&url.startsWith(base+'/')&&!new URL(url).pathname.startsWith('/api/'))errors.push(`http ${response.status()} ${url.replace(token,'[pairing]')}`); });
    await page.goto(`${base}/phone?room=${token}&simple=1`);
    await page.waitForFunction(() => !!navigator.serviceWorker?.controller, null, { timeout: 15000 }).catch(async error => {
      const state = await page.evaluate(async () => { const reg=await navigator.serviceWorker?.getRegistration(); return { secure:isSecureContext, serviceWorker:'serviceWorker' in navigator, registration:!!reg, installing:reg?.installing?.state, waiting:reg?.waiting?.state, active:reg?.active?.state }; });
      throw Error(error.message + ' state=' + JSON.stringify(state) + ' pageErrors=' + JSON.stringify(errors));
    });
    const manifestResponse = await page.request.get(`${base}/manifest.webmanifest?room=${token}`);
    assert.equal(manifestResponse.status(), 200);
    assert.equal(manifestResponse.headers()['cache-control'], 'no-store');
    const manifest = await manifestResponse.json();
    assert.equal(manifest.display, 'standalone');
    assert(manifest.start_url.includes(encodeURIComponent(token)));
    assert.equal((await page.request.get(`${base}/manifest.webmanifest?room=wrong-token`)).status(), 403);
    const icons = await Promise.all(['/icons/oraya-180.png', '/icons/oraya-192.png', '/icons/oraya-512.png'].map(url => page.request.get(base + url)));
    assert(icons.every(response => response.status() === 200 && response.headers()['content-type'].startsWith('image/png')));
    const before = await page.evaluate(async () => (await (await caches.open('oraya-phone-static-v1')).keys()).map(request => new URL(request.url).pathname));
    assert(before.includes('/phone') && before.includes('/app.js'));
    assert(!before.some(url => url.startsWith('/api/') || url.includes('manifest')));
    assert.equal(await page.locator('#ask-voice').getAttribute('aria-disabled'), 'true');
    assert.equal(await page.locator('#ask-oraya').getAttribute('aria-disabled'), 'false', 'typed questions remain available when speech recognition is missing');
    await page.setViewportSize({ width: 320, height: 740 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), true, 'phone layout should fit the viewport');
    assert.deepEqual(errors, []);
    result.checks.push('Paired dynamic manifest is no-store and token-protected; standalone start URL retains the pairing link; app icons served; static shell installed into an explicit cache allowlist; manifest and API routes are excluded.');

    await context.setOffline(true);
    await page.reload();
    assert.equal(await page.locator('h1').innerText(), 'Oraya phone camera');
    assert(await page.locator('#read-text').isVisible());
    assert.deepEqual(errors, []);
    result.checks.push('After initial install, the generic phone shell and static assets reopen from cache offline; no private API response was cached. OCR/history/Gemini remain server-dependent.');
    await context.setOffline(false);
    result.status = 'passed';
    await writeFile(output, JSON.stringify(result, null, 2));
    process.stdout.write(JSON.stringify(result, null, 2) + '\n');
  } catch (error) {
    result.status = 'failed'; result.error = error.stack || error.message; result.server = log.slice(-3000);
    await mkdir(path.dirname(output), { recursive: true }); await writeFile(output, JSON.stringify(result, null, 2));
    process.stderr.write(JSON.stringify(result, null, 2) + '\n'); process.exitCode = 1;
  } finally {
    await context?.close().catch(() => {}); await browser?.close().catch(() => {});
    if (server && server.exitCode === null) { server.kill(); await new Promise(resolve => server.once('exit', resolve)); }
  }
})();
