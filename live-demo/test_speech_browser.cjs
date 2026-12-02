/* Real local HTTPS/phone UI. Camera, OCR responses and all speech are doubles.
 * No audible output or physical screen-reader claim is made by this test. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE || 'playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {mkdir,writeFile}=require('node:fs/promises');
const path=require('node:path');
const assert=require('node:assert/strict');
const base='https://127.0.0.1:20443',token='oraya-speech-browser-test';
const output=path.join(__dirname,process.env.ORAYA_SIMPLE_MODE==='1'?'test-output/speech-simple-browser-results.json':'test-output/speech-browser-results.json');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
let browser,server,log='';
const evidence={status:'running',speech:'mocked; no audible playback verified',camera:'synthetic canvas capture',
  ocr:'controlled HTTP responses; no inference in this suite',https:'real local server',physicalSamsungTalkBack:false,physicalSafariVoiceOver:false,checks:[]};
async function fixture(mode='ready') {
  const context=await browser.newContext({ignoreHTTPSErrors:true,permissions:['camera'],viewport:{width:420,height:1000}});
  await context.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
  await context.addInitScript(mode=>{
    Object.defineProperty(document,'hidden',{get:()=>false});
    Object.defineProperty(document,'visibilityState',{get:()=> 'visible'});
    window.speechCalls=[];window.speechCancels=0;window.speechActive=[];window.speechEvents=[];window.forceSpeakError=false;window.forceCancelError=false;
    window.browserVoices=mode==='no-voices'?[]:[{name:'Test voice',lang:'en-US',localService:true}];
    if(mode==='unsupported') {
      Object.defineProperty(window,'speechSynthesis',{value:undefined,configurable:true});
    } else {
      const synth=new EventTarget();
      synth.getVoices=()=>browserVoices;
      synth.cancel=()=>{speechCancels++;if(forceCancelError)throw new Error('controlled cancellation failure');speechActive=[];};
      synth.speak=utterance=>{
        if(forceSpeakError)throw new Error('controlled synthesis failure');
        speechCalls.push(utterance);speechActive.push(utterance);
      };
      Object.defineProperty(window,'speechSynthesis',{value:synth,configurable:true});
      Object.defineProperty(window,'SpeechSynthesisUtterance',{value:class {constructor(text){this.text=text;}},configurable:true});
    }
    window.endSpeech=()=>{
      const utterance=speechActive.shift();if(!utterance)throw new Error('No active mocked utterance');
      utterance.onend?.();
    };
    navigator.mediaDevices.getUserMedia=async()=>{
      const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;
      const ctx=canvas.getContext('2d'),stream=canvas.captureStream(0),track=stream.getVideoTracks()[0];
      const timer=setInterval(()=>{
        if(track.readyState==='ended'){clearInterval(timer);return;}
        ctx.fillStyle='white';ctx.fillRect(0,0,640,480);ctx.fillStyle='black';ctx.font='50px Arial';ctx.fillText('ROOM 204',50,150);track.requestFrame();
      },80);
      return stream;
    };
    addEventListener('DOMContentLoaded',()=>{
      new MutationObserver(()=>speechEvents.push(document.querySelector('#speech-status').textContent))
        .observe(document.querySelector('#speech-status'),{childList:true,subtree:true});
    });
  },mode);
  const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let response={status:'ok',raw_text:'ROOM 204'},pending=null;
  await page.route('**/api/read-text',async route=>{
    const chosen=response;
    if(pending)await pending;
    await route.fulfill({status:chosen.httpStatus || 200,contentType:'application/json',body:JSON.stringify({
      ...chosen,request_id:route.request().headers()['x-oraya-request']})});
  });
  if(process.env.ORAYA_SIMPLE_MODE==='1' && mode==='ready'){
    await page.goto(base+'/phone?room=');
    assert.equal(await page.locator('#start').getAttribute('aria-disabled'),'true');
    assert((await page.locator('#status').innerText()).includes('/pair'),'Pairing status: '+await page.locator('#status').innerText()+'; page errors: '+JSON.stringify(errors));
    assert.equal(await page.evaluate(()=>speechCalls.length),0);
    const setup=await page.request.get(base+'/pair');assert.equal(setup.status(),200);
    const setupText=await setup.text();assert(setupText.includes('&amp;simple=1'));assert(setupText.includes('id="phone-link"'));
  }
  await page.goto(base+'/phone?room='+token+(process.env.ORAYA_SIMPLE_MODE==='1'?'&simple=1':''));await page.waitForFunction(()=>!!clientId);
  if(process.env.ORAYA_SIMPLE_MODE==='1'){
    assert.equal(await page.locator('#advanced-options').getAttribute('open'),null);
    assert.equal(await page.locator('#question').isVisible(),false);
    assert.equal(await page.locator('#simple-instructions').isVisible(),true);
    await page.locator('#advanced-options > summary').click();assert.equal(await page.locator('#question').isVisible(),true);
    await page.locator('#advanced-options > summary').click();
    if(mode==='ready'){
      await page.locator('#language').selectOption('fr');assert((await page.locator('#simple-instructions').innerText()).includes('Démarrez'));
      await page.locator('#language').selectOption('en');
      await page.screenshot({path:path.join(__dirname,'test-output/simple-phone.png'),fullPage:true});
    }
  }
  const button=name=>page.getByRole('button',{name,exact:true});
  const disabled=async name=>assert.equal(await button(name).getAttribute('aria-disabled'),'true');
  const enabled=async name=>assert.equal(await button(name).getAttribute('aria-disabled'),'false');
  const state=async value=>assert.equal(await page.locator('#speech-status').getAttribute('data-state'),value);
  const start=async()=>{await button('Start camera').click();await page.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');};
  const read=async chosen=>{
    response=chosen || {status:'ok',raw_text:'ROOM 204'};
    await button('Read text').click();
    await page.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');
  };
  return {page,context,button,disabled,enabled,state,start,read,errors,
    setResponse:chosen=>{response=chosen;},hold:()=>{let release;pending=new Promise(r=>release=r);return ()=>{pending=null;release();};}};
}
async function close(f){assert.deepEqual(f.errors,[]);await f.context.close();await delay(8500);}
(async()=>{
  try {
    await mkdir(path.dirname(output),{recursive:true});
    server=spawn(path.resolve(__dirname,'../.venv/Scripts/python.exe'),['-B',path.join(__dirname,'server.py'),
      '--host','127.0.0.1','--lan-ip','127.0.0.1','--port','20443','--room',token],{windowsHide:true,stdio:['ignore','pipe','pipe']});
    server.stdout.on('data',s=>log+=s);server.stderr.on('data',s=>log+=s);
    for(let i=0;i<100&&!log.includes('Laptop:');i++){if(server.exitCode!==null)throw Error(log);await delay(100);}
    assert(log.includes('Laptop:'));
    browser=await chromium.launch({executablePath:process.env.ORAYA_BROWSER || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,
      args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
    let f=await fixture();const p=f.page;
    assert.equal(await p.locator('#diagnostics').isVisible(),false);
    for(const name of ['Read aloud','Stop speaking','Repeat'])await f.disabled(name);
    await f.start();await f.read();await f.enabled('Read aloud');await f.disabled('Repeat');
    assert.equal(await p.evaluate(()=>speechCalls.length),0);await f.state('idle');
    assert.equal(await p.locator('#ocr-result').textContent(),'ROOM 204');
    const camera=await p.locator('#status').innerText(),ocr=await p.locator('#ocr-status').innerText();
    await f.button('Read aloud').focus();await p.keyboard.press('Enter');
    await f.state('speaking');await f.disabled('Read aloud');await f.enabled('Stop speaking');await f.enabled('Repeat');
    await f.button('Read aloud').click({force:true});
    assert.equal(await p.evaluate(()=>speechCalls.length),1);
    await p.evaluate(()=>speechCalls.at(-1).onstart());
    assert.equal(await p.locator('#speech-status').innerText(),'Reading recognized text aloud.');
    assert.equal(await p.locator('#status').innerText(),camera);assert.equal(await p.locator('#ocr-status').innerText(),ocr);
    assert.equal(await p.evaluate(()=>document.activeElement.id),'read-aloud');
    await p.evaluate(()=>{window.firstUtterance=speechCalls[0];endSpeech();});
    await f.state('completed');await f.disabled('Stop speaking');
    await p.evaluate(()=>firstUtterance.onend());await f.state('completed');
    await f.button('Repeat').focus();await p.keyboard.press('Space');await f.state('speaking');
    assert.equal(await p.evaluate(()=>speechCalls.at(-1).text),'ROOM 204');
    for(let i=0;i<3;i++)await f.button('Repeat').click();
    assert.equal(await p.evaluate(()=>speechActive.length),1);
    await p.evaluate(()=>{firstUtterance.onerror({error:'network'});firstUtterance.onstart();});
    await f.state('speaking');
    await f.button('Stop speaking').click();await f.state('stopped');
    assert.equal(await p.evaluate(()=>speechActive.length),0);await f.enabled('Read aloud');
    evidence.checks.push('No automatic playback; native labels, Enter/Space, stable focus; repeat restarts; repeated taps cannot queue/overlap; completion/stopped states; stale callbacks ignored');

    const raw='<tag attr="x"> & 1 < 2; “Hello!”\nSecond line: A/B? 😀';
    await f.read({status:'ok',raw_text:raw});await f.button('Read aloud').click();
    assert.equal(await p.evaluate(()=>speechCalls.at(-1).text),raw);
    assert.equal(await p.locator('#ocr-result').textContent(),raw);assert.equal(await p.locator('#ocr-result tag').count(),0);
    for(const text of await p.locator('[aria-live]').allTextContents())assert(!text.includes(raw));
    assert.equal(await p.locator('#ocr-result[aria-live], [aria-live] #ocr-result').count(),0);
    const release=f.hold();f.setResponse({status:'ok',raw_text:'NEW RESULT'});
    await f.button('Read text').click();await p.waitForFunction(()=>!!ocrJob);
    await f.disabled('Read aloud');await f.disabled('Repeat');assert.equal(await p.locator('#ocr-result').textContent(),'');
    assert.equal(await p.evaluate(()=>speechActive.length),0);
    await p.evaluate(()=>speechCalls.at(-1).onend());await f.state('idle');release();
    await p.locator('#ocr-result').filter({hasText:'NEW RESULT'}).waitFor();await f.enabled('Read aloud');
    assert.equal(await p.evaluate(()=>speechActive.length),0);
    await f.button('Read aloud').click();await p.evaluate(()=>{window.oldSessionUtterance=speechCalls.at(-1);});
    await f.button('Stop camera').click();await f.disabled('Read aloud');await f.disabled('Repeat');await f.state('stopped');
    assert.equal(await p.locator('#ocr-result').textContent(),'NEW RESULT');
    await f.start();await p.evaluate(()=>{oldSessionUtterance.onend();oldSessionUtterance.onerror({error:'network'});oldSessionUtterance.onstart();});
    await f.state('idle');assert.equal(await p.locator('#ocr-result').textContent(),'');
    evidence.checks.push('Punctuation/HTML-like text/emoji retained as plain text; new OCR cancels speech and clears old result; camera Stop disables playback, restart invalidates old callbacks');

    const long=('First sentence! <b>raw</b> & punctuation? 😀\n').repeat(180)+'Z'.repeat(730)+'\nTHE END';
    await f.read({status:'ok',raw_text:long});const before=await p.evaluate(()=>speechCalls.length);
    await f.button('Read aloud').click();
    const chunks=await p.evaluate(()=>{
      const text=[];let maximum=0;
      while(speechActive.length){maximum=Math.max(maximum,speechActive.length);text.push(speechActive[0].text);endSpeech();if(text.length>1000)throw Error('Unexpected speech loop');}
      return {text,maximum};
    });
    assert.equal(chunks.text.join(''),long);assert(chunks.text.length>30);assert.equal(chunks.maximum,1);
    assert(chunks.text.every(s=>Array.from(s).length<=200));await f.state('completed');
    assert.equal(await p.evaluate(()=>speechCalls.length),before+chunks.text.length);
    evidence.checks.push(`Long text (${long.length} UTF-16 units) delivered completely in ${chunks.text.length} bounded chunks, maximum one utterance submitted at a time`);

    for(const [code,word] of [['network','network'],['not-allowed','blocked'],['synthesis-failed','failed']]){
      await f.button('Read aloud').click();await p.evaluate(code=>speechCalls.at(-1).onerror({error:code}),code);
      await f.state('error');assert((await p.locator('#speech-status').innerText()).includes(word));await f.disabled('Stop speaking');await f.enabled('Read aloud');
    }
    await p.evaluate(()=>forceSpeakError=true);await f.button('Read aloud').click();await f.state('error');
    await p.evaluate(()=>forceSpeakError=false);
    await f.button('Read aloud').click();await p.evaluate(()=>forceCancelError=true);
    await f.button('Stop speaking').click();await f.state('error');
    await f.disabled('Read aloud');await f.disabled('Repeat');
    assert((await p.locator('#speech-status').innerText()).includes('Close this page'));
    const blockedCount=await p.evaluate(()=>speechCalls.length);
    await f.button('Read aloud').click({force:true});assert.equal(await p.evaluate(()=>speechCalls.length),blockedCount);
    await p.evaluate(()=>forceCancelError=false);
    await f.read({status:'empty',raw_text:''});await f.disabled('Read aloud');await f.disabled('Repeat');
    await f.read({httpStatus:503,error:{code:'worker_unavailable',message:'Worker unavailable.'}});await f.disabled('Read aloud');
    await f.read({status:'ok',raw_text:'ROOM 204'});
    await f.button('Read aloud').click();
    await p.locator('.speech-panel').screenshot({path:path.join(__dirname,'test-output/speech-controls.png')});
    assert((await p.locator('.speech-panel').ariaSnapshot()).includes('Stop speaking'));
    await p.evaluate(()=>dispatchEvent(new Event('pagehide')));
    assert.equal(await p.evaluate(()=>speechActive.length),0);
    const cancels=await p.evaluate(()=>speechCancels);
    await p.evaluate(()=>speechCalls.at(-1).onend());assert.equal(await p.evaluate(()=>speechCancels),cancels);
    evidence.checks.push('Network, permission and synthesis errors; thrown playback error; empty/error OCR disables playback; pagehide cancels; text never automatically put in live region');
    await close(f);

    f=await fixture('no-voices');await f.start();await f.read();await f.disabled('Read aloud');
    assert((await f.page.locator('#speech-status').innerText()).includes('No browser voices'));
    await f.page.evaluate(()=>{browserVoices=[{name:'Any available voice',lang:'en-US'}];speechSynthesis.dispatchEvent(new Event('voiceschanged'));});
    await f.enabled('Read aloud');assert.equal(await f.page.evaluate(()=>speechCalls.length),0);
    await f.button('Read aloud').click();await f.state('speaking');await f.button('Stop speaking').click();
    evidence.checks.push('No voices gives actionable message; asynchronous voiceschanged enables controls without automatic speech or requiring a particular voice');
    await close(f);
    f=await fixture('unsupported');await f.start();await f.read();await f.disabled('Read aloud');await f.disabled('Stop speaking');await f.disabled('Repeat');
    await f.state('error');assert((await f.page.locator('#speech-status').innerText()).includes('unavailable'));
    assert.equal(await f.page.locator('#ocr-result').textContent(),'ROOM 204');
    evidence.checks.push('Unsupported speech leaves OCR result available and all playback actions disabled');
    await close(f);
    evidence.status='passed';
  } catch(error){evidence.status='failed';evidence.error=String(error);console.error(error);process.exitCode=1;}
  finally {
    if(browser)await browser.close();
    if(server&&server.exitCode===null){server.kill();await once(server,'exit');}
    await writeFile(output,JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));
  }
})();
