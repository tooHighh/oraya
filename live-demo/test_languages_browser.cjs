/* OFFLINE real local HTTPS/UI, synthetic camera, mocked recognition/speech/OCR/history/provider. */
const {chromium}=require(process.env.ORAYA_PLAYWRIGHT_PACKAGE||'playwright');
const {spawn}=require('node:child_process');const {once}=require('node:events');
const {mkdir,writeFile,readFile}=require('node:fs/promises');const path=require('node:path');const assert=require('node:assert/strict');
const base='https://127.0.0.1:28443',room='bilingual-offline-test';const delay=ms=>new Promise(r=>setTimeout(r,ms));
let browser,server,log='';const evidence={status:'running',camera:'synthetic canvas',ocr:'mock HTTP; separate check_bilingual_ocr.py uses real cached OCR',recognition:'mocked',speech:'mocked, not audible',history:'mocked, no database',provider:'mocked, no external requests',checks:[]};
(async()=>{try{
 server=spawn(require('./test_support.cjs').pythonExecutable,['-B',path.join(__dirname,'server.py'),'--host','127.0.0.1','--lan-ip','127.0.0.1','--port','28443','--room',room],{windowsHide:true,stdio:['ignore','pipe','pipe'],env:{...process.env,ORAYA_OPENAI_ENABLED:'0'}});
 server.stdout.on('data',x=>log+=x);server.stderr.on('data',x=>log+=x);
 for(let i=0;i<100&&!log.includes('Laptop:');i++){if(server.exitCode!==null)throw Error('Isolated server failed');await delay(100);}assert(log.includes('Laptop:'));
 browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true,args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
 const context=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:360,height:900}});
 await context.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await context.addInitScript(()=>{
   Object.defineProperty(document,'hidden',{get:()=>false});Object.defineProperty(document,'visibilityState',{get:()=> 'visible'});
   window.spoken=[];window.cancelCount=0;window.attempts=[];window.voices=[{name:'English fixture',lang:'en-GB'},{name:'French fixture',lang:'fr-CA'}];window.captureCount=0;
   window.speechMock=new EventTarget();speechMock.getVoices=()=>voices;speechMock.cancel=()=>cancelCount++;speechMock.speak=u=>spoken.push(u);
   Object.defineProperty(window,'speechSynthesis',{value:speechMock});Object.defineProperty(window,'SpeechSynthesisUtterance',{value:class{constructor(text){this.text=text;}}});
   class Recognition{start(){attempts.push(this);}stop(){}abort(){this.aborted=true;this.onend?.();}result(text){const r=[{transcript:text}];r.isFinal=true;this.onresult?.({resultIndex:0,results:[r]});}end(){this.onend?.();}}
   Object.defineProperty(window,'SpeechRecognition',{value:Recognition});Object.defineProperty(window,'webkitSpeechRecognition',{value:undefined});
   const original=CanvasRenderingContext2D.prototype.drawImage;CanvasRenderingContext2D.prototype.drawImage=function(...args){if(args[0] instanceof HTMLVideoElement)captureCount++;return original.apply(this,args);};
   navigator.mediaDevices.getUserMedia=async constraints=>{if(constraints.audio!==false)throw Error('Unexpected microphone');const c=document.createElement('canvas');c.width=640;c.height=480;const s=c.captureStream(0),t=s.getVideoTracks()[0],x=c.getContext('2d');const timer=setInterval(()=>{if(t.readyState==='ended'){clearInterval(timer);return;}x.fillStyle='white';x.fillRect(0,0,640,480);t.requestFrame();},80);return s;};
 });
 const p=await context.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));evidence.pageErrors=errors;
 p.on('requestfailed',r=>{(evidence.failedPaths??=[]).push({path:new URL(r.url()).pathname,error:r.failure()?.errorText});});
 const raw='<b>CAFÉ ÉCOLE</b> & ROOM 204';let pending=null,requests=0,history=[];
 const reply=(r,status,body)=>r.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
 await p.route('**/api/read-text',async r=>{requests++;if(pending)await pending;await reply(r,200,{request_id:r.request().headers()['x-oraya-request'],status:'ok',raw_text:raw});});
 await p.route('**/api/memory/retrieve',async r=>{history.push(JSON.parse(r.request().postData()));await reply(r,200,{status:'no_match',entries:[],anchor:'2026-11-24T10:00:00Z',next_cursor:null});});
 await p.goto(base+'/phone?room='+room+'&diagnostics=1');await p.waitForFunction(()=>!!clientId);
 assert.equal(await p.locator('html').getAttribute('lang'),'en');
 await p.evaluate(()=>{liveMemory.sessionMetadata={session_identity:'offline-session',expires_at_utc:'2026-11-25T10:00:00Z',retention_hours:24};liveMemory.renderSessionDetails();});
 await p.locator('#question').fill('ÉCOLE <script>literal</script>');await p.locator('#language').focus();await p.locator('#language').selectOption('fr');
 assert.equal(await p.locator('html').getAttribute('lang'),'fr');assert.equal(await p.evaluate(()=>document.activeElement.id),'language');assert((await p.locator('#memory-retention').innerText()).startsWith('Les captures et images expirent'));assert((await p.locator('#memory-session').innerText()).startsWith('Session de mémoire'));
 assert.equal(await p.getByRole('button',{name:'Démarrer la caméra',exact:true}).count(),1);
 assert.equal(await p.locator('#question').inputValue(),'ÉCOLE <script>literal</script>');
 assert.deepEqual(await p.evaluate(()=>Object.keys(localStorage)),['oraya.language']);assert.equal(await p.evaluate(()=>localStorage.getItem('oraya.language')),'fr');
 for(const phrase of ['Google/Gemini','évaluateurs humains','données transmises'])assert((await p.locator('#visual-notice').innerText()).includes(phrase));
 assert((await p.locator('#question-privacy').innerText()).includes('fr-FR'));assert.equal(await p.locator('#allow-openai').isChecked(),false);
 const coverage=await p.evaluate(()=>{const {en,fr}=ORAYA_TRANSLATIONS;return {missing:Object.keys(en).filter(k=>!fr[k]),extra:Object.keys(fr).filter(k=>!en[k]),placeholders:Object.keys(en).filter(k=>JSON.stringify((en[k].match(/\{\d+\}/gu)||[]).sort())!==JSON.stringify((fr[k].match(/\{\d+\}/gu)||[]).sort()))};});assert.deepEqual(coverage,{missing:[],extra:[],placeholders:[]});
 await p.evaluate(()=>{ORAYA_TRANSLATIONS.en.test_fallback='Fallback {0}';});assert.equal(await p.evaluate(()=>L.t('test_fallback',['<x>'])),'Fallback <x>');assert.equal(await p.evaluate(()=>L.t('unknown-key')),'unknown-key');
 evidence.checks.push('Translation keys/placeholders complete; fallback safe; default EN, explicit preference only, document FR, native selector and focus stable; French privacy and separate disabled consent');
 const routing=await p.evaluate(()=>({ocr:isTextReadingRequest('  QU’EST-CE QUI EST E\u0301CRIT ICI ? '),last:historyIntent('Quel est le dernier texte que tu as lu ?'),previous:historyIntent('LIS LA CAPTURE PRÉCÉDENTE !'),window:historyIntent('Quel texte as-tu lu au cours des cinq dernières minutes ?'),keyword:historyIntent('Trouve du texte contenant ÉCOLE.'),phrase:historyIntent('Cherche du texte contenant «L’école, à droite!» ?'),decomposed:historyIntent('Trouve du texte contenant E\u0301COLE.'),prefix:historyIntent('TROUVE  UN TEXTE ANTE\u0301RIEUR CONTENANT ÉCOLE.'),denied:['Décris cette image d’hier.','Que vois-tu ici avant ?','Décris cette image de la veille.','Décris cette image de lundi.','Lis la capture précédente et traduis.'].map(visualIntent)}));
 assert.equal(await p.evaluate(()=>OrayaIntents.history(' FIND  EARLIER TEXT CONTAINING ÉCOLE.','en').keyword),'ÉCOLE');
 assert.equal(routing.ocr,true);assert.equal(routing.last.mode,'last');assert.equal(routing.previous.mode,'previous');assert.equal(routing.window.mode,'window');assert.equal(routing.keyword.keyword,'ÉCOLE');assert.equal(routing.phrase.keyword,'L’école, à droite!');assert.equal(routing.decomposed.keyword,'E\u0301COLE');assert.equal(routing.prefix.keyword,'ÉCOLE');assert(routing.denied.every(x=>x===false));
 const ask=async q=>{await p.locator('#question').fill(q);await p.locator('#ask-oraya').click();await p.waitForFunction(()=>!ocrJob);};
 await ask('Trouve du texte contenant ÉCOLE.');assert.equal(history.at(-1).keyword,'ÉCOLE');await ask('Quel texte as-tu lu au cours des cinq dernières minutes ?');assert.equal(history.at(-1).mode,'window');assert.equal(requests,0);assert.equal(await p.evaluate(()=>captureCount),0);
 await ask('Décris cette image d’hier.');assert.equal(requests,0);assert.equal(await p.evaluate(()=>captureCount),0);
 evidence.checks.push('French accents/case/apostrophes/punctuation; literal composed/decomposed keywords and quoted punctuation preserved; French history keyword/window endpoint routing uses no camera');
 await p.locator('#ask-voice').click();assert.equal(await p.evaluate(()=>attempts.at(-1).lang),'fr-FR');await p.evaluate(()=>{attempts.at(-1).result('Que dit ceci ?');attempts.at(-1).end();});
 assert.equal(await p.locator('#question').inputValue(),'Que dit ceci ?');assert.equal(requests,0);
 await p.locator('#start').click();await p.waitForFunction(()=>document.querySelector('#read-text').getAttribute('aria-disabled')==='false');await p.locator('#read-text').click();await p.waitForFunction(()=>!ocrJob);
 assert.equal(await p.locator('#ocr-result').innerText(),raw);assert.equal(await p.locator('#ocr-result b, #ocr-result script').count(),0);
 await p.locator('#read-aloud').focus();await p.keyboard.press('Enter');assert.equal(await p.evaluate(()=>spoken.at(-1).lang),'fr-FR');assert.equal(await p.evaluate(()=>spoken.at(-1).voice.lang),'fr-CA');assert.equal(await p.evaluate(()=>spoken.at(-1).text),raw);
 await p.evaluate(()=>window.staleUtterance=spoken.at(-1));const cancels=await p.evaluate(()=>cancelCount);await p.locator('#language').selectOption('en');assert((await p.evaluate(()=>cancelCount))>cancels);await p.evaluate(()=>staleUtterance.onend?.());assert.notEqual(await p.locator('#speech-status').getAttribute('data-state'),'completed');
 assert.equal(await p.locator('#ocr-result').innerText(),raw);assert.equal(await p.evaluate(()=>stream.getVideoTracks()[0].readyState),'live');await p.locator('#read-aloud').click();assert.equal(await p.evaluate(()=>spoken.at(-1).voice.lang),'en-GB');
 await p.locator('#language').selectOption('fr');await p.evaluate(()=>{voices=[{name:'English only',lang:'en-US'}];speechMock.dispatchEvent(new Event('voiceschanged'));});assert.equal(await p.locator('#read-aloud').getAttribute('aria-disabled'),'true');assert((await p.locator('#speech-status').innerText()).includes('Aucune voix française'));
 const count=await p.evaluate(()=>spoken.length);await p.evaluate(()=>{voices.push({name:'Delayed French',lang:'fr-FR'});speechMock.dispatchEvent(new Event('voiceschanged'));});assert.equal(await p.locator('#read-aloud').getAttribute('aria-disabled'),'false');assert.equal(await p.evaluate(()=>spoken.length),count);
 await p.locator('#read-aloud').click();const firstFrench=await p.evaluate(()=>spoken.length);await p.locator('#read-aloud').dispatchEvent('click');assert.equal(await p.evaluate(()=>spoken.length),firstFrench);
 await p.locator('#stop-speaking').click();assert.equal(await p.locator('#speech-status').getAttribute('data-state'),'stopped');
 await p.locator('#repeat-speech').click();assert.equal(await p.evaluate(()=>spoken.at(-1).text),raw);await p.evaluate(()=>spoken.at(-1).onend());assert.equal(await p.locator('#speech-status').getAttribute('data-state'),'completed');

 evidence.checks.push('Mocked recognition uses fr-FR; reviewed transcript not auto-submitted; raw HTML-like OCR remains text; explicit matching FR/EN voices, missing/delayed voice handling, cancellation/stale speech, camera remains running');
 let visualHeaders=null,visualRelease=null;
 await p.route('**/api/visual-answer',async r=>{
   const h=r.request().headers();visualHeaders=h;if(visualRelease)await visualRelease;
   await reply(r,200,{request_id:h['x-oraya-request'],response_language:h['x-oraya-language'],status:'answered',answer:'Une tasse <b>bleue</b>.',limitations:['Image de test.'],capture_reference:{request_id:h['x-oraya-request'],captured_at:h['x-oraya-captured-at'],image_sha256:'a'.repeat(64),width:640,height:480},provenance:{provider:'offline-fixture',model:'none',external:false,test_double:true,real_inference:false}});
 });
 await ask('Décris cette image.');assert.equal(visualHeaders['x-oraya-language'],'fr');assert.equal(decodeURIComponent(visualHeaders['x-oraya-question']),'Décris cette image.');assert((await p.locator('#answer-text').innerText()).startsWith('Réponse visuelle générée'));assert.equal(await p.locator('#answer-text b').count(),0);
 let releaseVisual;visualRelease=new Promise(r=>releaseVisual=r);await p.locator('#ask-oraya').click();await p.waitForFunction(()=>!!ocrJob);await p.locator('#language').selectOption('en');releaseVisual();visualRelease=null;await delay(200);assert.equal(await p.locator('#answer-output').isVisible(),false);await p.locator('#language').selectOption('fr');
 evidence.checks.push('French response-language header and unchanged question reach mocked provider endpoint; generated French surrounding text is safe; language switch discards delayed visual response');
 let release;pending=new Promise(r=>release=r);await p.locator('#question').fill('Que dit ceci ?');await p.locator('#ask-oraya').click();await p.waitForFunction(()=>!!ocrJob);const oldRequests=requests;await p.locator('#language').selectOption('en');release();pending=null;await delay(300);assert.equal(await p.locator('#answer-output').isVisible(),false);assert.equal(await p.locator('#question').inputValue(),'Que dit ceci ?');assert.equal(await p.evaluate(()=>stream.getVideoTracks()[0].readyState),'live');
 await p.locator('#ask-voice').click();assert.equal(await p.evaluate(()=>attempts.at(-1).lang),'en-US');await p.locator('#language').selectOption('fr');assert.equal(await p.evaluate(()=>attempts.at(-1).aborted),true);await p.evaluate(()=>attempts.at(-1).result('STALE TRANSCRIPT'));assert.equal(await p.locator('#question').inputValue(),'Que dit ceci ?');
 await p.locator('#stop').click();await p.locator('#start').click();await p.waitForFunction(()=>!!stream);assert.equal(await p.locator('html').getAttribute('lang'),'fr');
 await p.locator('#question').fill('ÉCOLE <script>alert(1)</script>');assert.equal(await p.locator('#question script').count(),0);
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 await p.screenshot({path:path.join(__dirname,'test-output/bilingual-fr-360.png'),fullPage:true});
 await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(__dirname,'test-output/bilingual-fr-top.png')});
 evidence.checks.push('Language switch cancels pending OCR and recognition; late callbacks discarded, original question kept; camera Stop/restart; safe text; no horizontal overflow at 360px');
 await p.reload();await p.waitForFunction(()=>!!clientId);assert.equal(await p.locator('html').getAttribute('lang'),'fr');assert.equal(await p.locator('#question').inputValue(),'');assert.equal(await p.locator('#remember-session').isChecked(),false);assert.equal(await p.locator('#allow-openai').isChecked(),false);assert.deepEqual(await p.evaluate(()=>Object.keys(localStorage)),['oraya.language']);
 assert.deepEqual(errors,[]);await context.close();
 const fallback=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:320,height:800}});
 await fallback.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
 await fallback.addInitScript(()=>{
   localStorage.setItem('oraya.language','fr');
   Object.defineProperty(window,'SpeechRecognition',{value:undefined,configurable:true});Object.defineProperty(window,'webkitSpeechRecognition',{value:undefined,configurable:true});
   Storage.prototype.setItem=function(){throw Error('Preference storage blocked');};
 });
 const fp=await fallback.newPage();await fp.goto(base+'/phone?room='+room);assert.equal(await fp.locator('#question-status').getAttribute('data-state'),'unsupported');
 await fp.getByLabel('Votre question',{exact:true}).fill('Question saisie');assert.equal(await fp.locator('#question').inputValue(),'Question saisie');assert.equal(await fp.locator('#ask-voice').getAttribute('aria-disabled'),'true');
 await fp.locator('#language').selectOption('en');assert.equal(await fp.locator('html').getAttribute('lang'),'en');assert((await fp.locator('#language-status').innerText()).includes('could not save'));
 assert.equal(await fp.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
 evidence.checks.push('French Stop/Repeat/completion and repeated taps; persisted French reload keeps question/consents empty; unsupported French recognition leaves typing usable; blocked preference storage remains usable; 320px layout');
 await fallback.close();evidence.status='passed';
} catch(error){evidence.status='failed';evidence.error={name:error.name,message:error.message,stack:error.stack};process.exitCode=1;}
 finally{if(browser)await browser.close();if(server&&server.exitCode===null){server.kill('SIGINT');await Promise.race([once(server,'exit'),delay(10000)]);}await mkdir(path.join(__dirname,'test-output'),{recursive:true});await writeFile(path.join(__dirname,'test-output/bilingual-browser-results.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify(evidence,null,2));}
})();
