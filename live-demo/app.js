/* One sender and one receiver. HTTPS polling is signaling only; video is WebRTC. */
"use strict";
/* Browser recognition only: questions stay in DOM/memory; no answer/submission. */
let historyAnswers=null;
const MAX_QUESTION_LENGTH = 500;
function isTextReadingRequest(question){return OrayaIntents.ocr(question);}
function historyIntent(question){return OrayaIntents.history(question);}
function visualIntent(question){return OrayaIntents.visual(question);}

class OrayaHosted {
  constructor(){
    this.box=document.querySelector('#allow-openai');this.status=document.querySelector('#hosted-status');
    this.provider='Gemini';this.enabled=false;this.configured=false;this.ready=false;this.allowed=false;this.generation=null;this.version=0;this.token=0;this.queue=Promise.resolve();this.renderProvider();
    this.box.addEventListener('change',()=>this.toggle());
  }
  key(oldKey,geminiKey){return this.provider==='Gemini'?geminiKey:oldKey;}
  renderProvider(){
    for(const [selector,key] of [['#visual-notice span',this.key('s_0ef422166a','gemini_notice')],['label.remember-control:has(#allow-openai) span',this.key('s_e3af0fb5aa','gemini_allow')]]){
      const node=document.querySelector(selector);if(node){node.dataset.i18n=key;node.textContent=L.t(key);}
    }
  }
  say(text){if(this.status.textContent!==text)this.status.textContent=text;}
  async request(path,data,keepalive=false){
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    try{
      const response=await fetch('/api/visual-'+path,{method:'POST',cache:'no-store',keepalive,signal:controller.signal,headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify(data)});
      const result=await response.json();if(!response.ok)throw Error(L.message(result.error?.message) || L.t("s_c6544069c8"));return result;
    }finally{clearTimeout(timer);}
  }
  joined(id){
    if(this.client===id)return;
    if(this.client && ocrJob?.kind==='visual')cancelReading(L.t("s_c86a15073d"));
    if(this.client && answerState?.kind==='visual')clearAnswer();
    this.client=id;++this.version;const token=++this.token;
    this.allowed=false;this.ready=false;this.generation=null;this.box.checked=false;this.box.disabled=true;
    this.queue=this.queue.catch(()=>{}).then(()=>token===this.token?this.request('config',{}):null).then(result=>{
      if(token!==this.token || !result)return;
      this.provider=result.provider==='OpenAI'?'OpenAI':'Gemini';this.renderProvider();this.enabled=result.enabled===true;this.configured=result.configured===true;this.ready=true;this.generation=result.generation;
      this.box.disabled=!this.configured;
      this.say(this.configured?L.t(this.key('s_c59226688b','gemini_configured'),[result.model]):L.t("s_e5bdf0b3d6"));
    }).catch(()=>{if(token===this.token){this.ready=true;this.enabled=false;this.configured=false;this.say(L.t("s_8fcd93460e"));}});
  }
  toggle(){
    const desired=this.box.checked,token=++this.token;++this.version;this.allowed=false;
    if(ocrJob?.kind==='visual')cancelReading(L.t("s_3019dc347c"));
    if(answerState?.kind==='visual'){clearAnswer();spokenPlayback.cancel();}
    this.say(desired?L.t("s_11c43dfb32"):L.t(this.key('s_88cd6a99dc','gemini_withdrawn')));
    this.queue=this.queue.catch(()=>{}).then(()=>token===this.token?this.request('consent',{enabled:desired,provider:this.provider}):null).then(result=>{
      if(token!==this.token || !result)return;this.allowed=desired && result.consent===true;this.generation=result.generation;this.box.checked=this.allowed;
      this.say(this.allowed?L.t(this.key('s_743992630c','gemini_on')):L.t(this.key('s_5d860bc17c','gemini_off')));
    }).catch(error=>{if(token===this.token){this.box.checked=false;this.allowed=false;this.say(L.message(error.message));}});
  }
  leave(){++this.version;++this.token;this.allowed=false;this.box.checked=false;this.request('consent',{enabled:false},true).catch(()=>{});}
}

class OrayaMemory {
  constructor(speech) {
    this.available=false;this.lastError=null;this.speech=speech;this.enabled=false;this.generation=null;this.version=0;this.controlToken=0;
    this.queue=Promise.resolve();this.last=null;this.historyEpoch=0;this.clearing=false;
    this.box=document.querySelector('#remember-session');this.status=document.querySelector('#memory-status');
    this.items=document.querySelector('#history-items');this.recalled=document.querySelector('#recalled-text');
    this.recalledTime=document.querySelector('#recalled-time');this.confirm=document.querySelector('#clear-confirmation');
    this.box.addEventListener('change',()=>this.toggle());
    document.querySelector('#recent-captures').addEventListener('click',()=>this.load());
    document.querySelector('#retry-save').addEventListener('click',()=>{if(this.last)this.save(this.last);});
    this.items.addEventListener('change',()=>this.select());
    document.querySelector('#clear-memory').addEventListener('click',()=>{
      this.confirm.hidden=false;document.querySelector('#clear-memory').setAttribute('aria-expanded','true');
      this.say(L.t("s_194924eb23"));
    });
    document.querySelector('#keep-memory').addEventListener('click',()=>{
      if(this.clearing)return;
      this.confirm.hidden=true;document.querySelector('#clear-memory').setAttribute('aria-expanded','false');
      document.querySelector('#clear-memory').focus();this.say(L.t("s_22f155eb0b"));
    });
    document.querySelector('#delete-memory').addEventListener('click',()=>{if(!this.clearing)this.clear();});
  }
  joined(id){
    if(this.client===id)return;
    invalidateRecall(L.t("s_3bae7d88f7"));
    ++this.version;++this.controlToken;++this.historyEpoch;this.enabled=false;this.generation=null;this.last=null;
    this.client=id;this.box.checked=false;this.box.disabled=true;this.clearing=false;
    this.clearSelection();this.items.replaceChildren();this.entries=[];
    this.sessionMetadata=null;document.querySelector('#memory-session').textContent='';
    document.querySelector('#retry-save').setAttribute('aria-disabled','true');
    document.querySelector('#delete-memory').setAttribute('aria-disabled','false');
    const token=this.controlToken;
    this.say(L.t("s_54e86d1623"));
    this.queue=this.queue.catch(()=>{}).then(()=>token===this.controlToken?this.request('recover',{}):null).then(result=>{
      if(token!==this.controlToken || !result)return;
      this.generation=result.generation;
      this.sessionMetadata=result;this.renderSessionDetails();
      this.say(result.status==='restored'?L.t("s_22970b57e0"):
        result.status==='expired'?L.t("s_8c0cf417fd"):
        L.t("s_bfd734e379"));
      if(result.cleanup_warning)this.say(L.t("s_8d8b69162a"));
    }).catch(error=>{if(token===this.controlToken)this.say(L.message(error.message));}).finally(()=>{if(token===this.controlToken)this.box.disabled=false;});
  }
  renderSessionDetails(){
    const result=this.sessionMetadata;if(!result)return;
    document.querySelector('#memory-session').textContent=L.t("s_dfcac90b96")+result.session_identity;
    document.querySelector('#memory-retention').textContent=L.t("s_987cef9251",[result.expires_at_utc || L.t("s_d390393c4f"),result.retention_hours]);
  }
  say(text){if(this.status.textContent!==text)this.status.textContent=text;}
  async request(action,data,signal=null,keepalive=false){
    if(!clientId)throw Error(L.t("s_2162308444"));
    const controller=new AbortController(),abort=()=>controller.abort();
    if(signal?.aborted)throw new DOMException('Cancelled','AbortError');
    signal?.addEventListener('abort',abort,{once:true});
    const timer=setTimeout(abort,15000);
    try{
      const response=await fetch('/api/memory/'+action,{method:'POST',cache:'no-store',keepalive,signal:controller.signal,
        headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify(data)});
      let result;try{result=await response.json();}catch{throw Error(L.t("s_1a3ef541ee"));}
      if(!response.ok){
        this.lastError=result.error?.code||'unavailable';
        if(['expired','credential'].includes(result.error?.code)){
          invalidateRecall(L.t("s_6fe83151cb"));
          ++this.version;++this.controlToken;++this.historyEpoch;this.enabled=false;this.generation=null;this.last=null;this.box.checked=false;
          this.clearSelection();this.items.replaceChildren();this.entries=[];
          document.querySelector('#retry-save').setAttribute('aria-disabled','true');
          this.say(L.t("s_0fd7797220"));
        }
        const error=Error(L.message(result.error?.message) || L.t("s_55eb323cb9"));error.code=result.error?.code;throw error;
      }
      this.available=true;this.lastError=null;return result;
    }finally{clearTimeout(timer);signal?.removeEventListener('abort',abort);}
  }
  toggle(){
    const desired=this.box.checked,token=++this.controlToken;++this.version;this.enabled=false;this.last=null;
    document.querySelector('#retry-save').setAttribute('aria-disabled','true');
    this.say(desired?L.t("s_f7a093c95f"):L.t("s_108a2582c4"));
    this.queue=this.queue.catch(()=>{}).then(()=>token===this.controlToken?this.request('control',{enabled:desired}):null).then(result=>{
      if(token!==this.controlToken)return;
      this.enabled=desired && result.enabled===true;this.generation=result.generation;
      this.box.checked=this.enabled;
      if(result.session_identity)document.querySelector('#memory-session').textContent=L.t("s_dfcac90b96")+result.session_identity;
      this.say(this.enabled?L.t("s_dc6b6ecf1d"):L.t("s_ef2971f091"));
    }).catch(error=>{if(token!==this.controlToken)return;this.box.checked=false;this.enabled=false;this.say(L.message(error.message));});
  }
  begin(){return this.enabled?{version:this.version,generation:this.generation}:null;}
  valid(context){return !!context && this.enabled && !this.clearing && context.version===this.version && context.generation===this.generation;}
  async finish(job,result){
    if(!job.memory)return;
    if(!this.valid(job.memory)){this.say(L.t("s_d9e6433bc0"));return;}
    const ticket=result.memory;
    if(ticket?.status!=='ready' || ticket.generation!==job.memory.generation){
      this.say(L.t("s_8cacc26ab7")+(ticket?.message || L.t("s_2890244292")));return;
    }
    this.last={observation:ticket.observation,generation:ticket.generation,context:job.memory,signal:job.controller.signal};
    await this.save(this.last);
  }
  async save(ticket){
    if(!this.valid(ticket.context))return;
    if(this.saving){this.say(L.t("s_36b9cf7622"));return;}
    this.saving=true;
    document.querySelector('#retry-save').setAttribute('aria-disabled','true');this.say(L.t("s_43f92e424a"));
    try{
      const result=await this.request('save',{observation:ticket.observation,generation:ticket.generation},ticket.signal);
      if(!this.valid(ticket.context) || ticket.signal?.aborted)return;
      if(result.status!=='saved')throw Error(L.t("s_ab2a633623"));
      if(this.last===ticket){this.say(L.t("s_c5c0d912a7"));this.last=null;}
    }catch(error){
      if(!this.valid(ticket.context) || ticket.signal?.aborted)return;
      this.say(L.t("s_549a9e1b58")+L.message(error.message));
      document.querySelector('#retry-save').setAttribute('aria-disabled','false');
    }finally{
      this.saving=false;
      if(this.last && this.last!==ticket && this.valid(this.last.context))document.querySelector('#retry-save').setAttribute('aria-disabled','false');
    }
  }
  async saveAutomatic(job,result){
    if(!this.valid(job.memory) || job.preempted)return {status:'cancelled'};
    const ticket=result.memory;
    if(ticket?.status!=='ready' || ticket.generation!==job.memory.generation || ticket.observation!==job.requestId)return {status:'not-saved',code:ticket?.code||'storage',message:ticket?.message||''};
    try{
      await this.queue.catch(()=>{});
      if(!this.valid(job.memory) || job.preempted)return {status:'cancelled'};
      const saved=await this.request('save',{observation:ticket.observation,generation:ticket.generation},job.controller.signal);
      if(!this.valid(job.memory)||job.preempted)return {status:'cancelled'};
      return {status:saved.status==='saved'?'saved':'not-saved'};
    }catch(error){if(!this.valid(job.memory)||job.preempted)return {status:'cancelled'};return {status:'not-saved',code:error.code||'storage',message:error.message};}
  }
  cancelPending(job){
    if(!job?.memory || job.memory.version!==this.version)return;
    if(this.last?.observation===job.requestId)this.last=null;
    document.querySelector('#retry-save').setAttribute('aria-disabled','true');
    this.request('cancel',{observation:job.requestId},null,true).catch(()=>{});
    this.say(L.t("s_6fbabad238"));
  }
  clearSelection(){this.selectionEpoch=(this.selectionEpoch||0)+1;this.selectedEvidence=null;this.recalled.textContent='';this.recalledTime.textContent='';this.speech.setHistory('');}
  async load(){
    const epoch=++this.historyEpoch;this.say(L.t("s_50b61f8726"));
    try{
      const convert=id=>{const value=document.querySelector(id).value;return value?new Date(value).toISOString():null;};
      const result=await this.request('history',{keyword:document.querySelector('#history-keyword').value,start:convert('#history-from'),end:convert('#history-to')});
      if(epoch!==this.historyEpoch || this.clearing)return;
      this.entries=result.entries;this.items.replaceChildren();this.clearSelection();
      const blank=document.createElement('option');blank.value='';blank.textContent=L.t("s_ce06639834");this.items.append(blank);
      for(const entry of this.entries){const option=document.createElement('option');option.value=entry.observation_identity;
        option.textContent=L.t("s_e32c21707a",[entry.browser_capture_at_utc,entry.ocr_status==='empty'?L.t("s_8d7f7a2977"):entry.raw_ocr_text.replace(/\s+/g,' ').slice(0,60)]);this.items.append(option);}
      this.say(L.t("s_95e7ce03c2",[this.entries.length]));
    }catch(error){if(epoch===this.historyEpoch)this.say(L.message(error.message));}
  }
  async select(){
    const observation=this.items.value;this.clearSelection();if(!observation)return;
    const epoch=this.selectionEpoch,version=this.version;
    this.say(L.t("s_5ca397d738"));
    try{
      const result=await this.request('observation',{observation});
      if(epoch!==this.selectionEpoch || version!==this.version || this.items.value!==observation || this.clearing)return;
      const entry=result.entry,text=entry.ocr_status==='empty'?L.t("s_4e30cadc3e"):entry.raw_ocr_text;
      this.selectedEvidence=entry;this.recalled.textContent=text;
      this.recalledTime.textContent=L.t("s_53c66b2531",[entry.browser_capture_at_utc,entry.server_received_at_utc,entry.observation_identity]);
      this.speech.setHistory(L.t("s_dec9862d28",[L.time(entry.browser_capture_at_utc)])+text);
      this.say(L.t("s_2b0c84b209"));
    }catch(error){if(epoch===this.selectionEpoch && version===this.version){this.clearSelection();this.say(L.t("s_f7a5099e04")+L.message(error.message));}}
  }
  async clear(){
    invalidateRecall(L.t("s_fa7781a628"));
    this.clearing=true;this.enabled=false;this.box.checked=false;this.box.disabled=true;
    ++this.controlToken;++this.version;++this.historyEpoch;this.last=null;this.clearSelection();
    const epoch=this.version;
    document.querySelector('#retry-save').setAttribute('aria-disabled','true');
    document.querySelector('#delete-memory').setAttribute('aria-disabled','true');this.say(L.t("s_d329075a25"));
    try{
      await this.queue.catch(()=>{});if(epoch!==this.version)return;
      const result=await this.request('clear',{});if(epoch!==this.version)return;this.generation=result.generation;
      this.items.replaceChildren();this.entries=[];this.say(L.t("s_26fed6a5b4"));
      document.querySelector('#keep-memory').textContent=L.t("s_5c461d1518");
    }catch(error){if(epoch!==this.version)return;this.say(L.t("s_9a76974c7f")+L.message(error.message));}
    finally{if(epoch===this.version){this.clearing=false;this.box.disabled=false;document.querySelector('#delete-memory').setAttribute('aria-disabled','false');}}
  }
  leave(){
    invalidateRecall(L.t("s_a8b8f3595a"));
    ++this.version;++this.controlToken;++this.historyEpoch;this.enabled=false;this.clearSelection();
    if(this.generation!==null)this.request('control',{enabled:false},null,true).catch(()=>{});
  }
}

class OrayaQuestion {
  constructor({field, ask, stop, cancel, use, status, draft, review, beforeListen, onBusy}) {
    Object.assign(this, {field, ask, stop, cancelButton: cancel, use, status, draft, review, beforeListen, onBusy});
    this.Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.state = typeof this.Recognition === "function" ? "idle" : "unsupported";
    this.job = null; this.retiring = null; this.locked = false; this.revision = 0;
    this.transcript = ""; this.closed = false;
    field.addEventListener("input", () => { ++this.revision; });
    ask.addEventListener("click", () => { if (ask.getAttribute("aria-disabled") !== "true") this.start(); });
    stop.addEventListener("click", () => { if (stop.getAttribute("aria-disabled") !== "true") this.finish(); });
    cancel.addEventListener("click", () => { if (cancel.getAttribute("aria-disabled") !== "true") this.cancel(); });
    use.addEventListener("click", () => {
      if (this.busy() || !this.transcript) return;
      field.value = this.transcript; ++this.revision;
      this.say("completed", L.t("s_a2f7b7553d"));
    });
    this.say(this.state, this.state === "unsupported"
      ? L.t("s_b43e47614e")
      : L.t("s_d32ccb239e"));
  }
  busy() { return !!this.job || !!this.retiring || this.locked; }
  controls() {
    this.ask.setAttribute("aria-disabled", String(this.closed || this.state === "unsupported" || this.busy()));
    this.stop.setAttribute("aria-disabled", String(!this.job || this.state === "processing"));
    this.cancelButton.setAttribute("aria-disabled", String(!this.job));
    this.use.setAttribute("aria-disabled", String(this.busy() || !this.transcript));
    this.onBusy(this.busy());
  }
  say(state, message) {
    this.state = state; this.status.dataset.state = state;
    if (this.status.textContent !== message) this.status.textContent = message;
    this.controls();
  }
  resetPreview() {
    this.transcript = ""; this.draft.textContent = ""; this.review.textContent = ""; this.use.hidden = true;
  }
  current(job) { return this.job === job && !this.closed; }
  clearTimer(job) { clearTimeout(job.timer); }
  start() {
    if (this.closed || this.busy() || this.state === "unsupported") return;
    if (!this.beforeListen()) {
      this.say("error", L.t("s_0e0397bf05")); return;
    }
    this.resetPreview();
    const job = {recognizer: null, previous: this.field.value, revision: this.revision, final: "", timer: null};
    this.job = job;
    this.say("listening", L.t("s_fa8eef074a"));
    try {
      const recognizer = new this.Recognition(); job.recognizer = recognizer;
      recognizer.lang = L.locale; recognizer.continuous = false; recognizer.interimResults = true; recognizer.maxAlternatives = 1;
      recognizer.onstart = () => {
        if (!this.current(job) || this.state === "processing") return;
        this.say("listening", L.t("s_4aaba2d56c"));
      };
      recognizer.onresult = event => {
        if (!this.current(job)) return;
        // Results is the complete session list, not only the changed suffix.
        const finals = [], interim = [];
        for (const result of Array.from(event.results)) {
          const text = result[0]?.transcript;
          if (typeof text === "string") (result.isFinal ? finals : interim).push(text);
        }
        job.final = finals.join(" ").trim();
        this.draft.textContent = [...finals, ...interim].join(" "); // Never HTML or a live region.
      };
      recognizer.onspeechend = () => { if (this.current(job)) this.finish(); };
      recognizer.onnomatch = () => { if (this.current(job)) this.fail(job, "empty", L.t("s_a00573e11e")); };
      recognizer.onerror = event => {
        if (!this.current(job)) return;
        const code = event.error;
        if (code === "no-speech") this.fail(job, "empty", L.t("s_47d009d69f"));
        else if (code === "not-allowed" || code === "service-not-allowed") this.fail(job, "permission-denied", L.t("s_3bce67a7a0"));
        else if (code === "network") this.fail(job, "error", L.t("s_97373a702d"));
        else if (code === "audio-capture") this.fail(job, "error", L.t("s_fb38b12a60"));
        else this.fail(job, "error", L.t("s_49c5804d98"));
      };
      recognizer.onend = () => {
        if (this.retiring === job) {
          this.clearTimer(job); this.retiring = null; this.controls(); return;
        }
        if (!this.current(job)) return;
        this.clearTimer(job); this.job = null;
        this.draft.textContent = "";
        if (!job.final) { this.say("empty", L.t("s_d869afbde8")); return; }
        this.transcript = job.final; this.review.textContent = job.final; this.use.hidden = false;
        const edited = this.revision !== job.revision || this.field.value !== job.previous;
        if (!edited) { this.field.value = job.final; ++this.revision; }
        this.say("completed", edited
          ? L.t("s_dec9e62a79")
          : L.t("s_701c622350"));
      };
      // Hard limit includes permission/service startup; no activity extends it.
      job.timer = setTimeout(() => { if (this.current(job)) this.finish(); }, 30000);
      recognizer.start(); // Only this explicit button activation requests listening.
    } catch (error) {
      this.clearTimer(job); this.job = null;
      this.say(error.name === "NotAllowedError" || error.name === "SecurityError" ? "permission-denied" : "error",
        L.t("s_201ccdd150"));
    }
  }
  finish() {
    const job = this.job;
    if (!job || this.state === "processing") return;
    this.clearTimer(job);
    this.say("processing", L.t("s_d972f012c7"));
    job.timer = setTimeout(() => {
      if (this.current(job)) this.fail(job, "error", L.t("s_fc627d54b3"));
    }, 8000);
    try { job.recognizer.stop(); }
    catch { this.fail(job, "error", L.t("s_585a16a9b9")); }
  }
  retire(job) {
    this.clearTimer(job); this.job = null;
    if (!job.recognizer) { this.controls(); return; }
    this.retiring = job;
    job.timer = setTimeout(() => {
      if (this.retiring !== job) return;
      this.retiring = null; this.locked = true;
      this.say("error", L.t("s_8c0d0cde69"));
    }, 8000);
    // Set retiring first: abort() may synchronously trigger onend/onerror.
    try { job.recognizer.abort(); } catch { /* Keep bounded shutdown guard. */ }
    this.controls();
  }
  fail(job, state, message) {
    if (!this.current(job)) return;
    this.resetPreview(); this.retire(job); this.say(state, message);
  }
  cancel(message = L.t("s_3076333e7e")) {
    if (!this.job) return;
    const job = this.job;
    this.resetPreview(); this.retire(job); this.say("cancelled", message);
  }
  dispose() {
    this.cancel(L.t("s_d91fc1429d"));
    this.closed = true; this.controls();
  }
}

const role = document.body.dataset.role;
const room = new URLSearchParams(location.search).get("room");
const simpleMode = role==='phone' && new URLSearchParams(location.search).get('simple')==='1';
if(role==='phone'){
 const installStatus=document.getElementById('install-status'),installButton=document.getElementById('install-app'),installHelp=document.getElementById('install-help');
 let installPrompt=null,installMessage='';
 const standalone=()=>matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
 const iphoneSafari=()=>/iphone|ipad|ipod/i.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 const updateInstallMessage=()=>{
  if(!navigator.onLine)installMessage=L.t('pwa_offline');
  else if(!room)installMessage=L.t('pwa_pair_required');
  else if(standalone())installMessage=L.t('pwa_ready');
  else if(installPrompt)installMessage=L.t('pwa_ready');
  else if(iphoneSafari())installMessage=L.t('pwa_ios_steps');
  else if(/android/i.test(navigator.userAgent))installMessage=L.t('pwa_android_steps');
  else installMessage=L.t('pwa_ready');
  installStatus.textContent=installMessage;
 };
  if(room){const link=document.createElement('link');link.rel='manifest';link.href='/manifest.webmanifest?room='+encodeURIComponent(room);document.head.append(link);}
 updateInstallMessage();
  if(!navigator.onLine){const status=document.getElementById('status');if(status)status.textContent=L.t('pwa_offline');}
 if(room&&window.isSecureContext&&'serviceWorker' in navigator){
  navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).then(()=>{if(!installPrompt&&!standalone())updateInstallMessage();}).catch(()=>{installStatus.textContent=L.t('pwa_ready');});
 }else if(room&&!window.isSecureContext){installStatus.textContent=L.t('s_7c60a79453');}
 window.addEventListener('beforeinstallprompt',event=>{if(!room)return;event.preventDefault();installPrompt=event;installButton.hidden=false;updateInstallMessage();});
 installButton.addEventListener('click',async()=>{
  if(!installPrompt)return;
  const prompt=installPrompt;installPrompt=null;installButton.hidden=true;
  try{await prompt.prompt();const result=await prompt.userChoice;installStatus.textContent=result.outcome==='accepted'?L.t('pwa_installed'):L.t('pwa_ready');}
  catch{updateInstallMessage();}
 });
 window.addEventListener('appinstalled',()=>{installPrompt=null;installButton.hidden=true;installStatus.textContent=L.t('pwa_installed');});
 window.addEventListener('oraya-language',updateInstallMessage);
 window.addEventListener('offline',()=>{installStatus.textContent=L.t('pwa_offline');const status=document.getElementById('status');if(status)status.textContent=L.t('pwa_offline');});
 window.addEventListener('online',()=>{installStatus.textContent=L.t('pwa_online');});
}
if(simpleMode){
  document.body.classList.add('simple-mode');
  document.querySelector('#advanced-options').open=false;
  document.querySelector('#start').setAttribute('aria-describedby','simple-instructions');
  document.querySelector('#read-text').setAttribute('aria-describedby','simple-instructions');
  for(const id of ['read-aloud','stop-speaking','repeat-speech'])document.getElementById(id).setAttribute('aria-describedby','simple-speech-help');
}
const video = document.querySelector("#video");
const status = document.querySelector("#status");
const cover = document.querySelector("#cover");
const startButton = document.querySelector("#start");
const stopButton = document.querySelector("#stop");
const playButton = document.querySelector("#play");
const readButton = document.querySelector("#read-text");
const ocrStatus = document.querySelector("#ocr-status");
const ocrOutput = document.querySelector("#ocr-output");
const ocrResult = document.querySelector("#ocr-result");
let clientId = null, peerPresent = false, peer = null, session = null;
let stream = null, starting = false, startEpoch = 0, ended = false, streamAuthorized = false;
let protectedFeed = null, feedGeneration = 0;
let lastCameraStop = -10000;
let retryTimer = null, lostAnnounced = false, localCandidates = [], descriptionSent = false;
let remoteCandidates = [], lastFrameAt = 0, receiving = false, frameAckSent = false;
let frameCallback = null, previousVideoTime = -1;
let sendChain = Promise.resolve();
let ocrJob = null;
let automaticCapture = null;
let automaticOCR = null;
let dashboardBridge = null;
let semanticUI = null;
let dashboardSubmission = null;
let dashboardManual = {state:"idle",captured_at:null,result_at:null};
const spokenPlayback = role === "phone" ? new OrayaSpeech({
  read: document.querySelector("#read-aloud"), stop: document.querySelector("#stop-speaking"),
  repeat: document.querySelector("#repeat-speech"), status: document.querySelector("#speech-status"),
  answer: document.querySelector("#read-answer"), history: document.querySelector("#read-stored"), source: document.querySelector("#speech-source")
}) : null;
const liveMemory = role === "phone" ? new OrayaMemory(spokenPlayback) : null;
const hostedControl = role === "phone" ? new OrayaHosted() : null;
const questionInput = role === "phone" ? new OrayaQuestion({
  field: document.querySelector("#question"), ask: document.querySelector("#ask-voice"),
  stop: document.querySelector("#stop-listening"), cancel: document.querySelector("#cancel-listening"),
  use: document.querySelector("#use-transcript"), status: document.querySelector("#question-status"),
  draft: document.querySelector("#question-draft"), review: document.querySelector("#question-transcript"),
  beforeListen: () => spokenPlayback.cancel(), onBusy: busy => spokenPlayback.setInputBusy(busy)
}) : null;
const askOrayaButton = document.querySelector("#ask-oraya");
const cancelRequestButton = document.querySelector("#cancel-request");
const answerStatus = document.querySelector("#answer-status");
const answerOutput = document.querySelector("#answer-output");
const submittedQuestion = document.querySelector("#submitted-question");
const answerText = document.querySelector("#answer-text");
const answerMetadata = document.querySelector("#answer-metadata");
let answerState = null, recallContext = null, recallEpoch = 0;
function announceAnswer(state, message) {
  if (!answerStatus) return;
  answerStatus.dataset.state = state;
  if (answerStatus.textContent !== message) answerStatus.textContent = message;
}
function clearAnswer() {
  if(historyAnswers)historyAnswers.result=null;
  if (role !== "phone") return;
  ++recallEpoch;recallContext=null;
  if(ocrJob?.kind==='history'){ocrJob.controller.abort();ocrJob=null;controls();}
  document.querySelector('#recall-matches').replaceChildren();document.querySelector('#recall-list').hidden=true;
  document.querySelector('#more-recalled').setAttribute('aria-disabled','true');
  document.getElementById('semantic-evidence').hidden=true;document.getElementById('semantic-match-text').textContent='';document.getElementById('semantic-search-coverage').textContent='';
  dashboardSubmission=null;answerState = null; answerOutput.hidden = true;
  document.querySelector('#answer-heading').textContent=L.t("s_0d9afafe47");
  submittedQuestion.textContent = ""; answerText.textContent = ""; answerMetadata.textContent = "";
  spokenPlayback.setAnswer("");
}
function renderAnswer(job, result) {
  const empty = result.status === "empty";
  const text = empty ? L.t("s_4b611f612e") : L.t("s_6cc5a0ab26") + result.raw_text;
  answerState = {question: job.question, requestId: job.requestId, capturedAt: job.capturedAt,
    status: empty ? "empty" : "ok", rawText: result.raw_text};
  submittedQuestion.textContent = job.question;
  answerText.textContent = text;
  answerMetadata.textContent = L.t("s_e2a38bc520",[job.requestId,job.capturedAt]);
  answerOutput.hidden = false;
  spokenPlayback.setAnswer(text);
  announceAnswer(empty ? "empty" : "completed", empty
    ? L.t("s_4b611f612e")
    : L.t("s_a9ea687758"));
}
function usageText(usage){
  if(!usage || typeof usage!=='object' || Array.isArray(usage))throw Error(L.t("s_5eeae17a92"));
  const keys=['input_tokens','output_tokens','total_tokens'];
  if(Object.keys(usage).some(k=>!keys.includes(k) || !Number.isSafeInteger(usage[k]) || usage[k]<0 || usage[k]>1e9))throw Error(L.t("s_5eeae17a92"));
  if(!Object.keys(usage).length)return L.t("s_61e99045d8");
  return L.t("s_190a431e33")+Object.entries(usage).map(([key,value])=>`${key}: ${value}`).join(', ')+L.t("s_d376720851");
}

function renderVisualAnswer(job,result){
  const statuses=['answered','insufficient_evidence','unsupported_request','provider_unavailable','processing_error'];
  const ref=result.capture_reference,provider=result.provenance;
  if((result.response_language!==undefined && result.response_language!==job.language) || !statuses.includes(result.status) || typeof result.answer!=='string' || result.answer.length>2400 || !Array.isArray(result.limitations) || result.limitations.length>5 || !result.limitations.every(x=>typeof x==='string' && x.length<=600)
    || !ref || ref.request_id!==job.requestId || ref.captured_at!==job.capturedAt || !/^[a-f0-9]{64}$/u.test(ref.image_sha256||'')
    || !Number.isInteger(ref.width) || !Number.isInteger(ref.height) || ref.width<1 || ref.height<1 || ref.width>4096 || ref.height>4096 || ref.width*ref.height>4000000
    || !provider || typeof provider.provider!=='string' || provider.provider.length>100 || !(provider.model===null || typeof provider.model==='string' && provider.model.length<=100) || typeof provider.real_inference!=='boolean' || typeof provider.test_double!=='boolean' || typeof provider.external!=='boolean' || (provider.external && (job.hostedGeneration===null || !hostedControl.allowed || job.hostedGeneration!==hostedControl.generation))
    || (result.status==='answered'?!result.answer.trim():!!result.answer))throw Error(L.t("s_c403f6c20d"));
  const messages={answered:L.t("s_a1dc8c779b"),insufficient_evidence:L.t("s_5011ecc1e0"),unsupported_request:L.t("s_a497de65ff"),provider_unavailable:L.t("s_c0872db46c"),processing_error:L.t("s_9b22ece7de")};
  const text=messages[result.status]+(result.answer?'\n'+result.answer:'')+(result.limitations.length?'\n'+L.t('limitations')+result.limitations.map(L.message).join(' '):'');
  answerState={kind:'visual',question:job.question,requestId:job.requestId,capturedAt:job.capturedAt,status:result.status,dashboardAnswer:result.answer,provenance:provider};
  document.querySelector('#answer-heading').textContent=L.t("s_93d6744e56");
  submittedQuestion.textContent=job.question;answerText.textContent=text;
  answerMetadata.textContent=L.t("s_2f14e886f3",[job.requestId,job.capturedAt,ref.image_sha256,provider.provider,provider.model || L.t('none'),provider.test_double?L.t("s_9cbc9230a1"):provider.real_inference?L.t("s_e02422654c"):L.t("s_abc439f45e")]);
  if(result.usage)answerMetadata.textContent+=' '+usageText(result.usage);
  if(result.provider_outcome==='refusal')answerMetadata.textContent+=L.t(provider.provider.includes('Gemini')?'gemini_refusal':'s_bd017edbda');
  answerOutput.hidden=false;
  spokenPlayback.setAnswer(['answered','insufficient_evidence'].includes(result.status)?text:'',{visual:true});
  announceAnswer(result.status,result.status==='answered'?L.t("s_52d5629129"):messages[result.status]);
}

function askOraya() {
  if (ocrJob || ended) return;
  clearAnswer();
  if (!spokenPlayback.cancel()) {
    announceAnswer("error", L.t("s_3ee4a8007e")); return;
  }
  if (questionInput.busy()) {
    announceAnswer("listening", L.t("s_44adb5bf54")); return;
  }
  const question = questionInput.field.value; // Never the unconfirmed listening draft.
  if (!question.trim()) { announceAnswer("invalid", L.t("s_7010861ef0")); return; }
  if (Array.from(question).length > MAX_QUESTION_LENGTH) {
    announceAnswer("invalid", L.t("s_4bc75acb38")); return;
  }
  dashboardSubmission={question,submitted_at:new Date().toISOString()};
  const recall=historyIntent(question);
  if(recall){startRecall(question,recall);return;}
  if (!isTextReadingRequest(question)) {
    if(visualIntent(question)){readText(question,true);return;}
    announceAnswer("unsupported", L.t("s_8519446305")); return;
  }
  readText(question);
}

function invalidateRecall(message){
  historyAnswers?.invalidate();
  if(answerState?.kind==='history' || recallContext || ocrJob?.kind==='history'){
    clearAnswer();announceAnswer('history-unavailable',message);
  }
}
function recallParameters(params){if(params.mode==='semantic')return {mode:'semantic',query:params.query,start:params.start||null,end:params.end||null};return {mode:params.mode,keyword:params.keyword||'',start:params.start||null,end:params.end||null,anchor:null,cursor:null};}
function startRecall(question,params){
  if(ocrJob || ended)return;
  clearAnswer();
  const context={question,params:recallParameters(params),entries:[],next:null,anchor:null};
  recallContext=context;runRecall(context,'search');
}
function showRecall(entry,question){
  const empty=entry.ocr_status==='empty';const visual=[entry.scene_description||'',...(entry.visual_objects||[]).map(o=>[o.object,o.location,o.evidence].filter(Boolean).join(' — '))].filter(Boolean).join('\n');const recalled=[visual,empty?'':entry.raw_ocr_text].filter(Boolean).join('\n');
  document.getElementById('semantic-evidence').hidden=!entry.semantic;
  if(entry.semantic){document.getElementById('semantic-match-text').textContent=entry.semantic.matching_text;document.getElementById('semantic-score').textContent=L.t('sem_similarity',[entry.semantic.similarity.toFixed(4),L.t('dash_source_'+entry.capture_source)])+(entry.semantic.test_double?' '+L.t('sem_test_double'):'');}
  answerState={kind:'history',question,observation:entry.observation_identity,entry,rawText:entry.raw_ocr_text};
  submittedQuestion.textContent=question;
  answerMetadata.textContent=L.t("s_c2a756f090",[entry.browser_capture_at_utc,entry.server_received_at_utc,entry.observation_identity]);
  answerText.textContent=recalled||L.t("s_5219fa5762");
  answerOutput.hidden=false;
  document.querySelector('#recall-matches').value=entry.observation_identity;
  spokenPlayback.setAnswer(L.t("s_dec9862d28",[L.time(entry.browser_capture_at_utc)])+(recalled||L.t("s_4e30cadc3e")),{recalled:true});
  announceAnswer(recalled?'completed':'empty',recalled?L.t("s_050c33dd1b"):L.t("s_7a728751ee"));
}
async function runRecall(context,action,observation=null){
  if(ocrJob || ended)return;
  if(questionInput.busy()){announceAnswer('listening',L.t("s_19be6946c3"));return;}
  if(!spokenPlayback.cancel()){announceAnswer('error',L.t("s_bc6bf9a01e"));return;}
  const epoch=++recallEpoch,version=liveMemory.version;
  const job={kind:'history',question:context.question,controller:new AbortController()};
  const current=()=>ocrJob===job && recallEpoch===epoch && version===liveMemory.version && !ended;
  dashboardSubmission={question:context.question,submitted_at:new Date().toISOString()};
  ocrJob=job;spokenPlayback.setAnswer('');
  answerState={kind:'history',question:context.question};submittedQuestion.textContent=context.question;
  answerText.textContent='';answerMetadata.textContent=L.t("s_8058220fe6");answerOutput.hidden=false;
  document.querySelector('#answer-heading').textContent=L.t("s_4a01a79075");
  announceAnswer('processing',L.t("s_8c8cf1409c"));controls();
  try{
    await liveMemory.queue.catch(()=>{}); // Recovery/consent acknowledgement must finish first.
    if(!current())return;
    let entry=null;
    if(action==='select'){
      const result=await liveMemory.request('observation',{observation},job.controller.signal);
      if(!current())return;const ranked=context.entries.find(item=>item.observation_identity===observation);entry={...result.entry,...(ranked?.semantic?{semantic:ranked.semantic,capture_source:ranked.capture_source}:{})};
    }else{
      const semantic=context.params.mode==='semantic';
      const {mode,...semanticParams}=context.params;
      const result=semantic?await semanticRequest('search',{...semanticParams,anchor:context.anchor,cursor:action==='more'?context.next:null},job.controller.signal):await liveMemory.request('retrieve',{...context.params,anchor:context.anchor,cursor:action==='more'?context.next:null},job.controller.signal);
      if(!current())return;
      if(!['ok','no_history','no_match','index_incomplete'].includes(result.status) || !Array.isArray(result.entries))throw Error(L.t("s_9629384353"));
      if(semantic)document.getElementById('semantic-search-coverage').textContent=OrayaSemantic.coverage(result.coverage,result.model);
      context.anchor=result.anchor;context.next=result.next_cursor;
      context.entries=action==='more'?[...context.entries,...result.entries]:result.entries;
      if(semantic)historyAnswers?.review(context.entries,result.coverage);
      const list=document.querySelector('#recall-matches');list.replaceChildren();
      const blank=document.createElement('option');blank.value='';blank.textContent=L.t("s_e9ac852fa7");list.append(blank);
      for(const item of context.entries){const option=document.createElement('option');option.value=item.observation_identity;option.textContent=L.t("s_b591e638b0",[item.browser_capture_at_utc,item.ocr_status==='empty'?L.t("s_081331d3fe"):L.t("s_d962880e4b"),item.observation_identity]);list.append(option);}
      document.querySelector('#recall-list').hidden=!context.entries.length;
      document.querySelector('#more-recalled').setAttribute('aria-disabled',String(!context.next));
      if(result.status==='index_incomplete'){answerText.textContent=L.t('sem_no_index');announceAnswer('index_incomplete',L.t('sem_no_index'));return;}
      if(result.status==='no_history' || result.status==='no_match'){
        const message=result.status==='no_history'?L.t("s_b2dd7276ba"):context.params.mode==='previous'?L.t("s_26c56bec9d"):L.t("s_ddd73feab3");
        answerText.textContent=message;announceAnswer(result.status,message);return;
      }
      if(['last','previous'].includes(context.params.mode)){
        const checked=await liveMemory.request('observation',{observation:context.entries[0].observation_identity},job.controller.signal);
        if(!current())return;entry=checked.entry;
      }else announceAnswer('matches',L.t("s_3e1376569b",[context.entries.length,context.next?L.t("s_2cd8dd8cf1"):L.t("s_1a6f3dc19e")]));
    }
    if(!current())return;
    if(entry)showRecall(entry,context.question);
  }catch(error){
    if(!current())return;
    answerText.textContent='';spokenPlayback.setAnswer('');
    announceAnswer(error.code==='deleted'?'deleted':'history-error',error.code?.startsWith('semantic_')?L.t(OrayaSemantic.errorKey(error.code)):error.name==='AbortError'?L.t("s_670739d7c7"):L.message(error.message));
  }finally{
    if(ocrJob===job){ocrJob=null;controls();if(version!==liveMemory.version && recallEpoch===epoch)invalidateRecall(L.t("s_7dac5bea9e"));}
  }
}
async function verifyRecalledPlayback(source){
  const state=source==='history'?liveMemory.selectedEvidence:answerState;
  if(!state)return;
  const entry=source==='history'?state:state.entry;
  const version=liveMemory.version;
  const valid=()=>source==='history'?liveMemory.selectedEvidence===state:answerState===state;
  try{
    const checked=await liveMemory.request('observation',{observation:entry.observation_identity});
    if(!valid() || liveMemory.version!==version)throw Error(L.t("s_463fe7bb84"));
    if(checked.entry.raw_ocr_text!==entry.raw_ocr_text || checked.entry.ocr_status!==entry.ocr_status || checked.entry.scene_description!==entry.scene_description || checked.entry.visual_sha256!==entry.visual_sha256 || checked.entry.browser_capture_at_utc!==entry.browser_capture_at_utc || checked.entry.server_received_at_utc!==entry.server_received_at_utc)throw Error(L.t("s_08d035f552"));
  }catch(error){
    if(valid()){
      if(source==='history'){liveMemory.clearSelection();liveMemory.say(L.t("s_91295cd830")+L.message(error.message));}
      else invalidateRecall(L.t("s_903a441bf9")+L.message(error.message));
    }
    throw error;
  }
}
if(role==='phone'){
  spokenPlayback.verifyPlayback=source=>source==='answer'&&answerState?.kind==='history_generated'?historyAnswers.verify():(source==='answer' && answerState?.kind==='history' && answerState.entry) || (source==='history' && liveMemory.selectedEvidence)?verifyRecalledPlayback(source):null;
  document.querySelector('#recall-matches').addEventListener('change',()=>{const value=document.querySelector('#recall-matches').value;if(value && recallContext)runRecall(recallContext,'select',value);});
  document.querySelector('#more-recalled').addEventListener('click',()=>{if(recallContext?.next)runRecall(recallContext,'more');});
  document.querySelector('#find-saved-text').addEventListener('click',()=>{
    if(ocrJob || ended)return;
    const convert=id=>{const value=document.querySelector(id).value;return value?new Date(value).toISOString():null;};
    try{
      const mode=document.querySelector('#recall-mode').value,keyword=document.querySelector('#recall-keyword').value;
      const start=convert('#recall-from'),end=convert('#recall-to');
      startRecall(L.t("s_fd3c0fcff0",[document.querySelector('#recall-mode').selectedOptions[0].textContent])+(mode==='search'?L.t("s_269fbfb9bb",[keyword || L.t('any'),start || L.t('any'),end || L.t("s_b139b101f6")]):''),{mode,...(mode==='search'?{keyword,start,end}:{})});
    }catch{clearAnswer();announceAnswer('invalid',L.t("s_574fb23ce2"));}
  });
}

const diagnosticMode = role === "phone" && new URLSearchParams(location.search).get("diagnostics") === "1";
const diagnosticPanel = document.querySelector("#diagnostics");
const diagnosticPreview = document.querySelector("#diagnostic-preview");
const diagnosticSummary = document.querySelector("#diagnostic-summary");
let previewURL = null, diagnosticData = null;
function clearPreview() {
  if (previewURL) URL.revokeObjectURL(previewURL);
  previewURL = null;
  if (diagnosticPreview) { diagnosticPreview.removeAttribute("src"); diagnosticPreview.hidden = true; }
}
function clearDiagnostics() {
  clearPreview(); diagnosticData = null;
  if (diagnosticSummary) diagnosticSummary.textContent = "No diagnostic capture yet.";
}
function diagnostics(fields) {
  if (!diagnosticMode) return;
  diagnosticData = {...diagnosticData, ...fields};
  diagnosticSummary.textContent = Object.entries(diagnosticData).map(([key, value]) => `${key}: ${value ?? "not available"}`).join("\n");
}
if (diagnosticMode) {
  diagnosticPanel.hidden = false;
  document.querySelector("#clear-preview").addEventListener("click", clearPreview);
}

function hasCameraFrame() {
  return !!stream && video.srcObject === stream && !video.paused && video.readyState >= 2
    && video.videoWidth > 0 && video.videoHeight > 0
    && stream.getVideoTracks().some(track => track.readyState === "live");
}
function announceOCR(text) {
  if (ocrStatus.textContent !== text) ocrStatus.textContent = text;
}
function cancelReading(message = L.t("s_81067a091b")) {
  historyAnswers?.cancel();
  const hadRecall=answerState?.kind==='history' || ocrJob?.kind==='history';
  const hadAnswer = !!answerState || ocrJob?.question !== undefined;
  clearAnswer();
  if (hadAnswer) announceAnswer("cancelled", hadRecall?L.t("s_5d4755a7c2"):L.t("s_2a55af916b"));
  clearDiagnostics();
  if (!ocrJob) return;
  liveMemory.cancelPending(ocrJob);
  ocrJob.controller.abort();
  dashboardManual.state="cancelled";ocrJob = null;
  announceOCR(message);
  spokenPlayback.clear();
  controls();
}
function resetReading() {
  spokenPlayback?.clear();
  cancelReading();
  ocrResult.textContent = "";
  ocrOutput.hidden = true;
  announceOCR(L.t("s_3fb4c8e04a"));
  announceAnswer("idle", L.t("s_db04016d34"));
}
async function readText(question = undefined, visual = false) {
  if (ocrJob || ended) return; // Repeated taps never launch concurrent work.
  const isAnswer = typeof question === "string";
  clearAnswer();
  if(isAnswer)dashboardSubmission={question,submitted_at:new Date().toISOString()};
  if(visual && (!hostedControl.ready || (hostedControl.enabled && (!hostedControl.configured || !hostedControl.allowed)))){
    announceAnswer('provider_unavailable',!hostedControl.ready?L.t("s_9bdef7c802"):!hostedControl.configured?L.t("s_fafaa208d2"):L.t(hostedControl.key('s_089f548563','gemini_permission_off')));return;
  }
  if (!isAnswer) announceAnswer("idle", L.t("s_db04016d34"));
  if (!spokenPlayback.cancel()) {
    const message = L.t("s_3ee4a8007e");
    if (isAnswer) announceAnswer("error", message); else announceOCR(message);
    return;
  }
  clearDiagnostics();
  const requestId = crypto.randomUUID();
  diagnostics({"Request identifier": requestId, "HTTP status": "not sent"});
  if (!clientId || !hasCameraFrame()) {
    diagnostics({Outcome: "capture unavailable", "Error code": "no_current_frame"});
    if (isAnswer) announceAnswer("camera-unavailable", L.t("s_683dad2766"));
    else announceOCR(L.t("s_ae65225cb1"));
    return;
  }
  const job = {epoch: startEpoch, controller: new AbortController(), requestId, question, capturedAt: null, kind: visual?"visual":"ocr", hostedVersion: hostedControl.version, hostedGeneration: hostedControl.allowed?hostedControl.generation:null, memory: visual?null:liveMemory.begin()};
  const current = () => ocrJob === job && job.language === L.lang && job.epoch === startEpoch && !!stream && (!visual || job.hostedVersion===hostedControl.version);
  job.language=L.lang;
  ocrJob = job;dashboardManual={state:"processing",captured_at:null,result_at:null};
  if (isAnswer) answerState = {question, requestId, capturedAt: null, status: "processing", rawText: null};
  spokenPlayback.clear();
  ocrResult.textContent = ""; ocrOutput.hidden = true;
  announceOCR(visual?L.t("s_6133ae6cc1"):L.t("s_90ab59540d"));
  if (isAnswer) announceAnswer("processing", visual?L.t("s_738bfea32d"):L.t("s_8eec51d67f"));
  controls();
  let timeout = setTimeout(() => job.controller.abort(), 35000);
  const canvas = document.createElement("canvas");
  try {
    const scale = Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
    diagnostics({"Video intrinsic dimensions": `${video.videoWidth} × ${video.videoHeight}`,
      "Captured dimensions": `${canvas.width} × ${canvas.height}`, "Video readyState": video.readyState,
      Orientation: "Browser-presented video pixels; no rotation or mirroring applied"});
    // Draw synchronously at activation, before toBlob/upload awaits anything.
    const drawing = canvas.getContext("2d");
    if (!drawing) throw new Error(L.t("s_c257d319e0"));
    job.capturedAt = new Date().toISOString();dashboardManual.captured_at=job.capturedAt;
    if (isAnswer) answerState.capturedAt = job.capturedAt;
    drawing.drawImage(video, 0, 0, canvas.width, canvas.height);
    let privacy;
    try { privacy = await OrayaFacePrivacy.protect(canvas); }
    catch { throw Error(L.t('privacy_unavailable')); }
    if (!current() || job.controller.signal.aborted) return;
    diagnostics({'Face masks applied': privacy.masks, 'Face processing (ms)': Math.round(privacy.ms)});
    const image = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", 0.9));
    if (!current()) return;
    if (!image || !image.size) throw new Error(L.t("s_d2ce7b24ed"));
    diagnostics({"Encoded bytes": image.size, "MIME type": image.type});
    if (image.size > 2 * 1024 * 1024) throw new Error(L.t("s_1f04c86621"));
    if (!["image/jpeg", "image/png"].includes(image.type)) throw new Error(L.t("s_931bbe0c9f"));
    if (diagnosticMode) {
      previewURL = URL.createObjectURL(image);
      diagnosticPreview.src = previewURL; diagnosticPreview.hidden = false;
    }
    if(automaticOCR?.job){
      clearTimeout(timeout);
      const waitLimit=setTimeout(()=>job.controller.abort(),35000);
      try{await automaticOCR.waitForManual(job.controller.signal);}finally{clearTimeout(waitLimit);}
      if(!current())return;
      timeout=setTimeout(()=>job.controller.abort(),35000);
    }
    const response = await fetch(visual?"/api/visual-answer":"/api/read-text", {
      method: "POST", cache: "no-store", signal: job.controller.signal,
      headers: {"Authorization": `Bearer ${room}`, "X-Oraya-Client": clientId, "Content-Type": image.type,
        "X-Oraya-Request": requestId,
        ...(visual?{"X-Oraya-Language":job.language,"X-Oraya-Question":encodeURIComponent(job.question),"X-Oraya-Captured-At":job.capturedAt,...(job.hostedGeneration!==null?{"X-Oraya-Hosted-Generation":String(job.hostedGeneration)}:{})}:{}),
        ...(job.memory?{"X-Oraya-Memory-Generation":String(job.memory.generation),"X-Oraya-Captured-At":job.capturedAt}:{})},
      body: image
    });
    if (!current()) return;
    diagnostics({"HTTP status": response.status});
    let result;
    try { result = await response.json(); }
    catch { throw new Error(L.t("s_b6bc028370")); }
    if (!current()) return;
    if (result.request_id && result.request_id !== requestId) {
      diagnostics({"Error code": "request_mismatch", "Server request identifier": result.request_id});
      throw new Error(L.t("s_50ccb810dc"));
    }
    if ((diagnosticMode || isAnswer) && !result.request_id) {
      diagnostics({"Error code": "missing_request_id"});
      throw new Error(L.t("s_39f3d6d27e"));
    }
    diagnostics({"Server request identifier": result.request_id,
      "Server decoded dimensions": result.decoded_image ? `${result.decoded_image.width} × ${result.decoded_image.height}` : null,
      "OCR seconds": result.inference_seconds, "Server request seconds": result.request_seconds});
    if (!response.ok) {
      if(visual){job.errorCode=result.error?.code;if(result.usage){usageText(result.usage);job.usage=result.usage;}}
      diagnostics({"Error code": result.error?.code || "http_error"});
      throw new Error(L.message(result.error?.message) || L.message(result.error) || L.t("s_ae09fa36b6"));
    }
    if(visual){dashboardManual.state=result.status==='answered'?'completed':'error';dashboardManual.result_at=new Date().toISOString();renderVisualAnswer(job,result);diagnostics({Outcome:result.status});return;}
    if (result.status === "empty" && result.raw_text === "") {
      diagnostics({Outcome: "successful empty OCR"});
      announceOCR(L.t("s_248d2be697"));
    } else if (result.status === "ok" && typeof result.raw_text === "string" && result.raw_text.length) {
      diagnostics({Outcome: "recognized text"});
      ocrResult.textContent = result.raw_text; // Plain text only, in returned order.
      ocrOutput.hidden = false;
      spokenPlayback.setResult(result.raw_text);
      // Only the short status is live. The result is an ordinary, focusable text
      // block: TalkBack can read/revisit it without a second automatic announcement.
      announceOCR(L.t("s_43a72f931f"));
    } else throw new Error(L.t("s_7c23683806"));
    dashboardManual={state:result.status==='empty'?'empty':'completed',captured_at:job.capturedAt,result_at:new Date().toISOString()};
    if (isAnswer) renderAnswer(job, result);
    await liveMemory.finish(job, result);
  } catch (error) {
    if (!current()) return;
    diagnostics({Outcome: "request/worker or capture error", "Error code": diagnosticData?.["Error code"] || error.name,
      "Error message": L.message(error.message)});
    const message = error.name === "AbortError"
      ? (visual?L.t("s_8fa8f4a8d2"):L.t("s_cc6806ad99"))
      : (L.message(error.message) === "Failed to fetch"
        ? L.t("s_3f70440eb5")
        : L.message(error.message));
    dashboardManual={state:"error",captured_at:job.capturedAt,result_at:new Date().toISOString()};
    if(!visual)announceOCR(message);
    if (isAnswer) {
      answerState = {question: job.question, requestId: job.requestId, capturedAt: job.capturedAt, status: "error", rawText: null, error: message};
      if(visual){
        answerState.kind='visual';submittedQuestion.textContent=job.question;answerText.textContent=message;
        answerMetadata.textContent=L.t("s_261f2771d9",[job.requestId,job.capturedAt,job.errorCode || 'request_error'])+(job.usage?' '+usageText(job.usage):'');answerOutput.hidden=false;spokenPlayback.setAnswer('');
      }
      announceAnswer("error", message);
    }
  } finally {
    clearTimeout(timeout);
    canvas.width = canvas.height = 0;
    if (ocrJob === job) { ocrJob = null; controls(); }
  }
}

function announce(text) {
  if (status.textContent !== text) status.textContent = text;
}
function controls() {
  if(ocrJob)automaticOCR?.preempt();
  automaticCapture?.sync();
  if(role==='phone' && automaticCapture)document.querySelector('#automatic-capture').disabled=!hasCameraFrame() || ended;
  if (role !== "phone") return;
  // aria-disabled keeps a logical, stable focus order for screen readers.
  startButton.setAttribute("aria-disabled", String(!clientId || !!stream || starting));
  stopButton.setAttribute("aria-disabled", String(!stream && !starting));
  readButton.setAttribute("aria-disabled", String(!clientId || !hasCameraFrame() || !!ocrJob));
  const shareVideo=document.querySelector('#share-live-video');
  shareVideo.disabled=!clientId||!hasCameraFrame()||!peerPresent;
  shareVideo.checked=streamAuthorized;
  askOrayaButton.setAttribute("aria-disabled", String(!!ocrJob || ended));
  cancelRequestButton.setAttribute("aria-disabled", String(!ocrJob || typeof ocrJob.question !== "string"));
  document.querySelector('#find-saved-text').setAttribute('aria-disabled',String(!!ocrJob || ended));
}
function hidePicture(message, clear = false) {
  cover.textContent = message;
  cover.hidden = false;
  video.dataset.live = "false";
  video.setAttribute("aria-hidden", "true");
  if (clear) { video.pause(); video.srcObject = null; }
}
function showPicture() {
  cover.hidden = true;
  video.dataset.live = "true";
  video.removeAttribute("aria-hidden");
}
async function api(path, body, keepalive = false) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 3000);
  try {
    const response = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: {"Authorization": `Bearer ${room}`, ...(body === undefined ? {} : {"Content-Type": "application/json"})},
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal, cache: "no-store", keepalive
    });
    const result = await response.json();
    if (!response.ok) {
      const error = new Error(L.message(result.error) || L.t("s_45ebcd079f",[response.status]));
      error.status = response.status;
      throw error;
    }
    return result;
  } finally { clearTimeout(timeout); }
}
function send(message) {
  const id = clientId;
  if (!id || ended) return Promise.resolve();
  const operation = sendChain.then(() => api("/api/signal", {clientId: id, message}));
  // Keep requests ordered, but do not poison subsequent signaling after a failure.
  sendChain = operation.catch(() => {});
  return operation;
}
const relayImage = document.querySelector('#relay-frame');
const relayStatus = document.querySelector('#relay-status');
const relayMetrics = document.querySelector('#relay-metrics');
let frameRelay = null;

function relayStatusText(state) {
  const status = document.documentElement.lang === 'fr'
    ? { connecting: 'Connexion. En attente d’images caméra.', live: 'En direct',
        disconnected: 'Déconnecté. Aucune image récente.', error: 'Erreur. Réception des images impossible.',
        stopped: 'Déconnecté. Le partage de la caméra est terminé.',
        expired: 'Déconnecté. La session a expiré.', denied: 'Erreur. Ce visionneur n’est pas autorisé.' }
    : { connecting: 'Connecting. Waiting for changing camera frames.', live: 'Live',
        disconnected: 'Disconnected. No recent camera frames.', error: 'Error receiving camera frames.',
        stopped: 'Disconnected. Camera sharing ended.',
        expired: 'Disconnected. The viewer session expired.', denied: 'Error. This viewer is not authorized.' };
  if (relayStatus.textContent !== status[state]) relayStatus.textContent = status[state];
}

function closeFrameRelay() {
  if (!frameRelay) return;
  const old = frameRelay;
  frameRelay = null;
  clearTimeout(old.timer);
  old.abort.abort();
  relayImage.removeAttribute('src');
  relayImage.hidden = true;
  if (old.url) URL.revokeObjectURL(old.url);
  relayMetrics.hidden = true;
  relayMetrics.textContent = '';
  relayStatus.hidden = true;
  video.hidden = false;
}

async function readFrameRelay(relay) {
  if (frameRelay !== relay) return;
  let nextUrl;
  const timeout = setTimeout(() => relay.abort.abort(), 1800);
  try {
    const response = await fetch('/api/camera/frame?' + new URLSearchParams({
      client: relay.viewer, share: relay.id, after: String(relay.sequence),
    }), { headers: {Authorization: 'Bearer ' + room}, cache: 'no-store', signal: relay.abort.signal });
    if (frameRelay !== relay) return;
    if (response.status === 409 || response.status === 410 || response.status === 403) {
      closeFrameRelay();
      hidePicture(L.t('s_54e768b2fa'), true);
      relayStatus.hidden = false;
      relayStatusText(response.status === 409 ? 'stopped' : response.status === 410 ? 'expired' : 'denied');
      return;
    }
    if (response.status === 200) {
      const sequence = Number(response.headers.get('X-Oraya-Frame-Sequence'));
      const age = Number(response.headers.get('X-Oraya-Frame-Age-Ms'));
      if (!Number.isSafeInteger(sequence) || sequence <= relay.sequence ||
          !Number.isFinite(age) || age < 0 || age > 3000 ||
          response.headers.get('Content-Type') !== 'image/jpeg') throw Error('invalid_camera_frame');
      const jpeg = await response.blob();
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', await jpeg.arrayBuffer()));
      nextUrl = URL.createObjectURL(jpeg);
      const decoded = new Image();
      decoded.src = nextUrl;
      await decoded.decode();
      if (frameRelay !== relay) return;
      const received = performance.now();
      const previous = relay.url;
      relay.url = nextUrl;
      nextUrl = null;
      relay.sequence = sequence;
      relay.decoded++;
      relay.ageBase = received - age;
      relay.samples.push(received);
      relay.samples = relay.samples.filter(at => received - at < 2000);
      relayImage.src = relay.url;
      if (previous) URL.revokeObjectURL(previous);
      relay.motion ||= relay.digest !== null && digest.some((value, i) => value !== relay.digest[i]);
      relay.digest = digest;
      if (relay.motion) {
        if (relayImage.hidden) viewerEvent('first_video_frame_received', 'readFrameRelay');
        relayImage.hidden = false;
        cover.hidden = true;
        relayStatusText('live');
        if (received - relay.ackAt >= 1000) {
          relay.ackAt = received;
          send({ type: 'frame-received', session: relay.id, decoded: relay.decoded }).catch(() => {});
        }
      }
    } else if (response.status !== 204 && response.status !== 429) {
      throw Error('frame_response_failed');
    }
    if (relay.ageBase !== null) {
      const age = performance.now() - relay.ageBase;
      const fps = relay.samples.filter(at => performance.now() - at < 2000).length / 2;
      const french = document.documentElement.lang === 'fr';
      relayMetrics.hidden = false;
      relayMetrics.textContent = (french ? 'Dernière image ' : 'Last frame ') +
        (age / 1000).toFixed(1) + ' s · ' + fps.toFixed(1) + ' FPS';
      if (age > 2200) {
        relayImage.hidden = true;
        relayImage.removeAttribute('src');
        if (relay.url) URL.revokeObjectURL(relay.url);
        relay.url = null;
        hidePicture(L.t('s_1d1ca491f6'));
        relayStatusText('disconnected');
      }
    } else if (performance.now() - relay.began > 3500) {
      relayStatusText('disconnected');
    }
  } catch {
    if (frameRelay === relay) {
      relayImage.hidden = true;
      relayImage.removeAttribute('src');
      if (relay.url) URL.revokeObjectURL(relay.url);
      relay.url = null;
      hidePicture(L.t('s_54e768b2fa'));
      relayStatusText('error');
    }
  } finally {
    clearTimeout(timeout);
    if (nextUrl) URL.revokeObjectURL(nextUrl);
    if (frameRelay === relay) {
      relay.abort = new AbortController();
      relay.timer = setTimeout(() => void readFrameRelay(relay), 100);
    }
  }
}

function syncFrameRelay(id) {
  if (!relayImage || frameRelay?.id === id) return;
  closeFrameRelay();
  if (!id) return;
  closePeer('jpeg_relay', 'transport_changed');
  viewerStream = id;
  video.hidden = true;
  relayStatus.hidden = false;
  relayStatusText('connecting');
  frameRelay = { id, viewer: clientId, sequence: 0, began: performance.now(), ageBase: null,
    ackAt: -Infinity, decoded: 0, abort: new AbortController(), url: null, samples: [], timer: null, digest: null, motion: false };
  void readFrameRelay(frameRelay);
}

const viewerTrace = [];
let roomTrace = [], viewerStream = null;
const seenViewerFrames = new WeakSet();
function paintStreamTrace() {
  const panel = document.querySelector('#stream-trace');
  if (!panel || !panel.parentElement.open) return;
  const text = [...roomTrace, ...viewerTrace].sort((a,b) => a.at - b.at).map(row => JSON.stringify(row)).join('\n');
  if (panel.textContent !== text) panel.textContent = text;
}
document.querySelector('#stream-trace')?.parentElement.addEventListener('toggle', paintStreamTrace);
function viewerEvent(event, trigger, reason = null, connection = peer) {
  if (role !== 'viewer' || !viewerStream) return;
  const track = connection?.getReceivers?.().find(receiver => receiver.track?.kind === 'video')?.track;
  const row = {at:Date.now(), side:'viewer', stream:viewerStream, peer:session, event, trigger, reason,
    connection:connection?.connectionState ?? null, ice:connection?.iceConnectionState ?? null,
    signaling:connection?.signalingState ?? null, track:track?.readyState ?? null};
  viewerTrace.push(row);
  if (viewerTrace.length > 48) viewerTrace.shift();
  console.info('oraya_stream_trace', JSON.stringify(row));
  paintStreamTrace();
}
function closePeer(trigger = 'closePeer', reason = 'peer_closed') {
  const old = peer;
  if (old) viewerEvent('cleanup_called', trigger, reason, old);
  peer = null; session = null;
  localCandidates = []; remoteCandidates = []; descriptionSent = false;
  receiving = false; frameAckSent = false; lastFrameAt = 0;
  if (frameCallback !== null && video.cancelVideoFrameCallback) video.cancelVideoFrameCallback(frameCallback);
  frameCallback = null;
  if (old) { old.onconnectionstatechange = null; old.ontrack = null; old.onicecandidate = null; old.close(); }
  if (role === "viewer") {
    hidePicture(L.t("s_3dff5374e2"), true);
    playButton.hidden = true;
  }
}
function connectionLost(message) {
  if(role==='viewer')dashboardBridge?.disconnect();
  if (!lostAnnounced) { announce(message); lostAnnounced = true; }
}
function makePeer(id) {
  closePeer('makePeer', 'peer_replaced'); session = id;
  const connection = new RTCPeerConnection({iceServers: [], bundlePolicy: "max-bundle"});
  peer = connection;
  connection.onicecandidate = event => {
    if (!event.candidate || peer !== connection) return;
    if (!descriptionSent) localCandidates.push(event.candidate.toJSON());
    else send({type: "candidate", session: id, candidate: event.candidate.toJSON()}).catch(signalingLost);
  };
  connection.onconnectionstatechange = () => {
    if (peer !== connection) return;
    viewerEvent(['failed', 'disconnected', 'closed'].includes(connection.connectionState) ? 'connection_disconnected' : 'connection_state', 'onconnectionstatechange', null, connection);
    if (role === "viewer" && connection.connectionState === "disconnected") {
      // A live receiver can resume on this same track after ICE recovers.
      frameAckSent = false;
      hidePicture(L.t("s_54e768b2fa"));
      return;
    }
    if (role === "viewer" && connection.connectionState === "connected" && video.srcObject && video.paused) {
      void playIncoming(connection);
    }
    if (["failed", "disconnected", "closed"].includes(connection.connectionState)) {
      if (role === "viewer") {
        viewerEvent('camera_stopped', 'onconnectionstatechange', 'viewer_detached_track', connection);
        hidePicture(L.t("s_54e768b2fa"), true);
      }
      connectionLost(role === "phone"
        ? L.t("s_9a255e999d")
        : L.t("s_1bf4536048"));
    }
  };
  connection.oniceconnectionstatechange = () => {
    if (peer === connection) viewerEvent(['connected','completed'].includes(connection.iceConnectionState) ? 'ice_connected' : 'ice_state', 'oniceconnectionstatechange', null, connection);
  };
  return connection;
}
async function flushLocal(connection) {
  if (peer !== connection) return;
  descriptionSent = true;
  for (const candidate of localCandidates.splice(0)) {
    await send({type: "candidate", session, candidate});
  }
}
async function flushRemote(connection) {
  for (const candidate of remoteCandidates.splice(0)) {
    if (peer === connection) await connection.addIceCandidate(candidate);
  }
}
function stopProtectedFeed() {
  ++feedGeneration;
  protectedFeed?.stop();
  protectedFeed = null;
}
function sharingPrivacyFailed() {
  stopProtectedFeed();
  streamAuthorized = false;
  document.querySelector('#share-live-video').checked = false;
  closePeer();
  send({type: 'camera-stopped'}).catch(signalingLost);
  controls();
  announce(L.t('privacy_unavailable'));
}
async function offer() {
  if (!stream || !streamAuthorized || !peerPresent || !clientId) return;
  stopProtectedFeed();
  const activeStream = stream, generation = feedGeneration;
  const active = () => stream === activeStream && feedGeneration === generation && streamAuthorized && peerPresent && !ended;
  let feed;
  try { feed = await OrayaFacePrivacy.createStream(video, active, sharingPrivacyFailed); }
  catch (error) {
    if (active()) { console.warn('Face-protected stream could not start', error?.name, error?.message); sharingPrivacyFailed(); }
    return;
  }
  if (!active()) { feed?.stop(); return; }
  if (!feed) { sharingPrivacyFailed(); return; }
  protectedFeed = feed;
  const id = crypto.randomUUID();
  const connection = makePeer(id);
  const track = feed.stream.getVideoTracks()[0];
  connection.addTrack(track, feed.stream);
  const description = await connection.createOffer();
  if (peer !== connection || !active()) return;
  await connection.setLocalDescription(description);
  if (peer !== connection) return;
  await send({type: "offer", session: id, description: {type: description.type, sdp: description.sdp}});
  await flushLocal(connection);
}
function frameReceived(connection) {
  if (peer !== connection || connection.connectionState !== "connected" || video.readyState < 2 || video.paused) return;
  lastFrameAt = performance.now();
  showPicture();
  if (!receiving) { receiving = true; lostAnnounced = false; announce(L.t("s_9586b09d0a")); }
  if (!frameAckSent) {
    if (!seenViewerFrames.has(connection)) {
      seenViewerFrames.add(connection);
      viewerEvent('first_video_frame_received', 'frameReceived', null, connection);
    }
    frameAckSent = true;
    send({type: "frame-received", session}).catch(signalingLost);
  }
}
function monitorFrames(connection) {
  if (video.requestVideoFrameCallback) {
    const next = () => {
      if (peer !== connection) return;
      frameReceived(connection);
      frameCallback = video.requestVideoFrameCallback(next);
    };
    frameCallback = video.requestVideoFrameCallback(next);
  }
}
async function playIncoming(connection) {
  try {
    await video.play();
    if (peer === connection) playButton.hidden = true;
  } catch {
    if (peer === connection) {
      playButton.hidden = false;
      announce(L.t("s_9498b1337d"));
    }
  }
}
async function handle(message) {
  if (message.type === "peer-ready") {
    peerPresent = true; lostAnnounced = false;
    if (role === "phone") {
      if (stream && streamAuthorized) { announce(L.t("s_9430de5ea7")); await offer(); }
      else if(stream) announce(L.t('viewer_connected_video_off'));
      else if (!starting) announce(L.t("s_b369b4cb22"));
    } else announce(L.t("s_4789aaa2a6"));
    return;
  }
  if (message.type === "peer-left") {
    closeFrameRelay();
    dashboardBridge?.disconnect();peerPresent = false;
    if(role==='phone'&&stream){stopProtectedFeed();streamAuthorized=false;document.querySelector('#share-live-video').checked=false;controls();}
    viewerEvent('connection_disconnected', 'handle', 'peer_left');
    closePeer('handle', 'peer_left');
    connectionLost(role === "phone"
      ? (stream ? L.t("viewer_video_disconnected")
                : L.t("s_4b9f0584c0"))
      : L.t("s_95d8d2ac60"));
    return;
  }
  if (message.type === "camera-stopped" && role === "viewer") {
    closeFrameRelay();
    if (relayStatus) relayStatus.hidden = true;
    viewerEvent('camera_stopped', 'handle', 'server_camera_stopped');
    closePeer('handle', 'server_camera_stopped'); lostAnnounced = false;
    hidePicture(L.t("s_1fb187fe0e"), true);
    announce(L.t("s_613610ebf8"));
    return;
  }
  if (message.type === "offer" && role === "viewer") {
    const connection = makePeer(message.session);
    viewerStream = [...roomTrace].reverse().find(row => row.peer === message.session)?.stream ?? null;
    viewerEvent('offer_received', 'handle');
    connection.ontrack = event => {
      if (peer !== connection) return;
      video.srcObject = event.streams[0] || new MediaStream([event.track]);
      event.track.onended = () => {
        if (peer === connection) { viewerEvent('track_ended', 'ontrack.onended'); hidePicture(L.t("s_b7233be92e"), true); connectionLost(L.t("s_bf52d43299")); }
      };
      monitorFrames(connection);
      playIncoming(connection);
    };
    announce(L.t("s_3062a9a69b"));
    await connection.setRemoteDescription(message.description);
    const answer = await connection.createAnswer();
    if (peer !== connection) return;
    await connection.setLocalDescription(answer);
    await send({type: "answer", session, description: {type: answer.type, sdp: answer.sdp}});
    viewerEvent('answer_sent', 'handle');
    await flushLocal(connection);
    return;
  }
  if (!peer || message.session !== session) return; // Ignore old negotiation messages.
  const connection = peer;
  if (message.type === "answer" && role === "phone") {
    await connection.setRemoteDescription(message.description);
    await flushRemote(connection);
  } else if (message.type === "candidate") {
    if (connection.remoteDescription) await connection.addIceCandidate(message.candidate);
    else if (remoteCandidates.length < 128) remoteCandidates.push(message.candidate);
  } else if (message.type === "frame-received" && role === "phone" && stream) {
    lostAnnounced = false;
    announce(L.t("s_fb5b3e44a3"));
  } else if (message.type === "receiver-stalled" && role === "phone" && stream) {
    connectionLost(L.t("s_0720750412"));
  }
}
function permissionMessage(error) {
  if (["NotAllowedError", "SecurityError"].includes(error.name)) return L.t("s_34dbd4140d");
  if (error.name === "NotFoundError") return L.t("s_94903b2337");
  if (error.name === "NotReadableError") return L.t("s_0d59175242");
  return L.t("s_38b9c2b192");
}
async function startCamera() {
  if (!clientId || starting || stream) return;
  questionInput.cancel(L.t("s_eca970d79d"));
  resetReading();
  const epoch = ++startEpoch;
  starting = true; controls(); announce(L.t("s_aa19bf30d8"));
  try {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error(L.t("s_7c60a79453"));
    // Some camera drivers finish releasing just after stop() returns. A restart
    // requested by the user waits briefly; Stop can still cancel this wait.
    const releaseDelay = Math.max(0, 1000 - (performance.now() - lastCameraStop));
    if (releaseDelay) {
      announce(L.t("s_3ea99628e0"));
      await new Promise(resolve => setTimeout(resolve, releaseDelay));
      if (epoch !== startEpoch || ended) return;
    }
    const constraints = {audio: false, video: {facingMode: {ideal: "environment"}, width: {ideal: 1280}, height: {ideal: 720}}};
    let camera;
    try { camera = await navigator.mediaDevices.getUserMedia(constraints); }
    catch (error) {
      // Only a transient busy-device error immediately after our own Stop gets
      // one bounded retry. Permission denial is never retried automatically.
      if (error.name !== "NotReadableError" || performance.now() - lastCameraStop > 4000) throw error;
      await new Promise(resolve => setTimeout(resolve, 600));
      if (epoch !== startEpoch || ended) return;
      camera = await navigator.mediaDevices.getUserMedia(constraints);
    }
    if (epoch !== startEpoch || ended || document.hidden) {
      camera.getTracks().forEach(track => track.stop());
      if (epoch === startEpoch && !ended) {
        starting = false; controls();
        announce(L.t("s_17d7265549"));
      }
      return;
    }
    stream = camera; starting = false; lostAnnounced = false; controls();
    video.srcObject = stream; video.play().catch(() => {}); showPicture();
    void OrayaFacePrivacy.prepare().catch(() => {});
    for (const track of stream.getTracks()) track.onended = () => {
      if (stream === camera) stopCamera(L.t("s_b0393e083d"));
    };
    announce(L.t("s_cbbd3de6e5"));
    if (peerPresent && streamAuthorized) await offer();
  } catch (error) {
    if (epoch !== startEpoch) return;
    if (stream) stopCamera(L.t("s_5631227a00"));
    else { starting = false; controls(); announce(permissionMessage(error)); }
  }
}
function stopCamera(message = L.t("s_a03651b1ec")) {
  automaticCapture?.disable();automaticOCR?.stop();
  questionInput.cancel(L.t("s_ccfd1beb06"));
  spokenPlayback.cameraStopped();
  ++startEpoch; starting = false;
  cancelReading();
  stopProtectedFeed();
  streamAuthorized=false;document.querySelector('#share-live-video').checked=false;
  const old = stream; stream = null;
  if (old) { lastCameraStop = performance.now(); old.getTracks().forEach(track => track.stop()); }
  closePeer(); hidePicture(L.t("s_ad0bfa996f"), true); controls();
  announce(message);
  send({type: "camera-stopped"}).catch(() => {});
}
function signalingLost(error, trigger = 'send') {
  viewerEvent('connection_disconnected', trigger, 'signaling_disconnected');
  dashboardBridge?.disconnect();
  closeFrameRelay();
  if (ended) return;
  const wasConnected = !!clientId;
  clientId = null; peerPresent = false;
  const publisherStatus = document.querySelector('#publisher-status');
  if (publisherStatus) publisherStatus.textContent = '';
  if (role === "phone" && (stream || starting)) {
    stopCamera(L.t("s_2cc658c608"));
    lostAnnounced = true;
  }
  else { closePeer(trigger, 'signaling_disconnected'); connectionLost(L.t("s_42f79f55d6",[L.message(error.message) || L.t("s_21d62adb05")])); }
  controls();
  if (wasConnected || !retryTimer) retryJoin();
}
function retryJoin() {
  if (retryTimer || ended) return;
  retryTimer = setTimeout(() => { retryTimer = null; join(); }, 1200);
}
async function poll(retried = false) {
  if (!clientId || ended) return;
  const id = clientId;
  let trigger = 'poll';
  try {
    const data = await api(`/api/events?client=${encodeURIComponent(id)}`);
    if (id !== clientId) return;
    trigger = 'poll_response';
    const publisherStatus = document.querySelector('#publisher-status');
    if (publisherStatus) {
      const key = data.publisher === 'android' ? (data.nativeSharing ? 'dash_publisher_android_sharing' : 'dash_publisher_android') : data.publisher === 'browser' ? 'dash_publisher_browser' : '';
      const status = key ? L.t(key) : '';
      if (publisherStatus.textContent !== status) publisherStatus.textContent = status;
    }
    if (Array.isArray(data.streamTrace)) { roomTrace = data.streamTrace; paintStreamTrace(); }
    dashboardBridge?.receive(data.dashboard);dashboardBridge?.tick();
    for (const event of data.events) {
      trigger = event.type === 'offer' ? 'handle_offer' : event.type === 'candidate' ? 'handle_candidate' : 'handle';
      await handle(event);
    }
    if (id === clientId) {
      if (role === 'viewer') syncFrameRelay(data.frameStream);
      setTimeout(poll, 400);
    }
  } catch (error) {
    if (id !== clientId) return;
    const transient = error.name === 'AbortError' || error.name === 'TypeError' || error.status >= 500;
    if (role === "viewer" && !retried && trigger === 'poll' && transient) {
      viewerEvent('signaling_poll_failed', 'poll', 'retry_once');
      setTimeout(() => { if (id === clientId) void poll(true); }, 400);
      return;
    }
    signalingLost(error, trigger);
  }
}
async function join() {
  if (ended || clientId) return;
  try {
    const data = await api("/api/join", {role});
    clientId = data.clientId; liveMemory?.joined(clientId); hostedControl?.joined(clientId); historyAnswers?.joined(); semanticUI?.joined(liveMemory.queue); lostAnnounced = false; controls();
    announce(role === "phone" ? L.t("s_64f60147cc") : L.t("s_68b958782a"));
    poll();
  } catch (error) { connectionLost(L.message(error.message) + L.t("s_6f09fd6670")); retryJoin(); }
}
if (role === "phone") {
  startButton.addEventListener("click", startCamera);
  stopButton.addEventListener("click", () => { if (stream || starting) stopCamera(); });
  document.querySelector('#share-live-video').addEventListener('change',async event=>{
    const desired=event.target.checked;
    if(!desired){stopProtectedFeed();streamAuthorized=false;closePeer();send({type:'camera-stopped'}).catch(signalingLost);controls();announce(L.t('viewer_video_stopped'));return;}
    if(!hasCameraFrame()||!peerPresent||!clientId){event.target.checked=false;streamAuthorized=false;controls();return;}
    streamAuthorized=true;controls();
    try{await offer();if(streamAuthorized && protectedFeed)announce(L.t('viewer_video_sharing'));}catch(error){streamAuthorized=false;event.target.checked=false;controls();signalingLost(error);}
  });
  readButton.addEventListener("click", () => readText());
  askOrayaButton.addEventListener("click", askOraya);
  cancelRequestButton.addEventListener("click", () => {
    if (ocrJob && typeof ocrJob.question === "string") cancelReading(L.t("s_50f72de006"));
  });
  for (const event of ["loadeddata", "playing", "resize", "timeupdate"]) video.addEventListener(event, controls);
  document.addEventListener("visibilitychange", () => {
    // A system permission dialog can temporarily hide a mobile page while
    // getUserMedia is pending. Do not cancel that prompt; check visibility when
    // it resolves. Active streams still stop as soon as the page is hidden.
    if (document.hidden) questionInput.cancel(L.t("s_68641457ff"));
    if (document.hidden && stream) stopCamera(L.t("s_7b112bfc72"));
  });
} else {
  playButton.addEventListener("click", () => { if (peer) playIncoming(peer); });
  setInterval(() => {
    if (!peer || !video.srcObject) return;
    // Older Safari fallback when requestVideoFrameCallback is unavailable.
    if (!video.requestVideoFrameCallback && video.currentTime !== previousVideoTime) {
      previousVideoTime = video.currentTime; frameReceived(peer);
    }
    if (receiving && performance.now() - lastFrameAt > 3000) {
      receiving = false; frameAckSent = false;
      hidePicture(L.t("s_1d1ca491f6"));
      connectionLost(L.t("s_9844adce90"));
      viewerEvent('connection_disconnected', 'viewerWatchdog', 'no_fresh_frames');
      send({type: "receiver-stalled", session}).catch(signalingLost);
    }
  }, 500);
}
addEventListener("pagehide", () => {
  historyAnswers?.leave();
  semanticUI?.dispose();dashboardBridge?.dispose();
  automaticOCR?.stop(true);automaticCapture?.disable();
  hostedControl?.leave();
  liveMemory?.leave();
  if (role === "phone") cancelReading();
  questionInput?.dispose();
  spokenPlayback?.dispose();
  if (role === "phone" && (stream || starting)) stopCamera();
  const id = clientId; ended = true; closeFrameRelay(); closePeer('pagehide', 'viewer_page_hidden');
  if (id) api("/api/leave", {clientId: id}, true).catch(() => {});
});
// Restored mobile pages rejoin; cameras never restart without a new user action.
addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
if (!room || room.length < 16) {
  announce(L.t('pairing_incomplete'));
  if(role==='viewer'){
    const link=document.createElement('a');link.href='/pair';link.textContent=L.t('pairing_open');status.after(link);
  }
}
else if (!window.isSecureContext) announce(L.t("s_3783a90fb2"));
else join();

// Changing language cancels pending work explicitly; camera and typed question survive.
if(role==='phone')window.addEventListener('oraya-language',()=>{
  const retainedOCR=ocrResult.textContent, retainedCamera=status.textContent;
  questionInput.cancel(L.t('language_changed'));
  if(!questionInput.busy())questionInput.say(questionInput.state==='unsupported'?'unsupported':'idle',L.message(questionInput.state==='unsupported'?'Voice input is unavailable in this browser. Type your question instead. Review the question, then activate Ask Oraya.':'Type a question, or activate Ask by voice. Only predefined visible-text reading requests are supported.'));
  spokenPlayback.cancel(false);
  cancelReading(L.t('language_changed'));
  for(const id of ['ocr-status','answer-status','cover','keep-memory']){const element=document.getElementById(id);element.textContent=L.message(element.textContent);}
  liveMemory.renderSessionDetails();
  liveMemory.clearSelection();++liveMemory.historyEpoch;liveMemory.items.replaceChildren();liveMemory.entries=[];
  ocrResult.textContent=retainedOCR;ocrOutput.hidden=!retainedOCR;
  spokenPlayback.setResult(retainedOCR);
  spokenPlayback.refresh(); // Keep a failed cancellation in its error state.
  liveMemory.say(L.message(liveMemory.enabled?'Session memory on. New captures can be saved.':'Session memory off. Previously saved captures are kept.'));
  hostedControl.renderProvider();hostedControl.say(hostedControl.allowed?L.t(hostedControl.key('s_743992630c','gemini_on')):hostedControl.configured?L.t(hostedControl.key('s_5d860bc17c','gemini_off')):L.t('s_fafaa208d2'));
  announce(L.message(retainedCamera));
});

// Selection stays local; its separate consumer sends bounded local OCR jobs only after opt-in.
if(role==='phone'){
  const box=document.querySelector('#automatic-capture'),interval=document.querySelector('#automatic-interval');
  const adapter=new OrayaFrameSelection.CanvasCapture(video, canvas => OrayaFacePrivacy.protect(canvas));
  const statusKeys={off:'auto_off',need_camera:'auto_need_camera',selecting:'auto_selecting',manual:'auto_manual',hidden:'auto_hidden',waiting:'auto_waiting',error:'auto_error'};
  function renderAutomatic(){
    const state=automaticCapture.state,node=document.querySelector('#automatic-status'),text=L.t(statusKeys[state]);
    node.setAttribute('aria-live','off');
    if(node.textContent!==text)node.textContent=text;
    node.dataset.state=state;box.checked=automaticCapture.enabled;interval.disabled=automaticCapture.enabled;
    document.querySelector('#automatic-count').textContent=L.t('auto_count',[automaticCapture.samples,automaticCapture.selection.selectedCount]);
    if(!automaticCapture.enabled)automaticOCR?.stop();
  }
  automaticCapture=new OrayaFrameSelection.AutomaticCapture({capture:()=>{const memoryContext=liveMemory.begin();return adapter.capture().then(frame=>({...frame,memoryContext}));},release:()=>adapter.release(),active:()=>!!stream&&!ended,ready:hasCameraFrame,busy:()=>!!ocrJob,hidden:()=>document.hidden,session:()=>startEpoch,onState:renderAutomatic,onSelected:frame=>window.dispatchEvent(new CustomEvent('oraya:selected-frame',{detail:frame}))});
  function renderAutomaticOCR(){
    if(!automaticOCR)return;
    const state=automaticOCR,notice=document.querySelector('#automatic-ocr-notice');
    if(!ocrJob){const text=L.t('auto_ocr_'+state.notice);if(notice.textContent!==text)notice.textContent=text;}
    document.querySelector('#automatic-ocr-progress').textContent=L.t('auto_ocr_count',[state.processed,state.empty,state.dropped]);
    document.querySelector('#automatic-storage-error').textContent=L.message(state.storageError?.message)||'';
    document.querySelector('#automatic-ocr-text').textContent=state.latest?.status==='empty'?L.t('auto_ocr_empty'):state.latest?.rawText||'';
    document.querySelector('#automatic-ocr-time').textContent=state.latest?L.t('auto_ocr_time',[state.latest.capturedAt,L.t('auto_save_'+state.latest.saveStatus)]):'';
  }
  automaticOCR=new OrayaAutomaticOCR({
    control:async(data,keepalive)=>{
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
      try{const response=await fetch('/api/automatic/control',{method:'POST',cache:'no-store',keepalive,signal:controller.signal,headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();if(!response.ok)throw Error('control');return result;}finally{clearTimeout(timer);}
    },
    read:async job=>{
      const frame=job.frame,selection={run_id:frame.runId,selection_index:frame.selectionIndex,elapsed_seconds:frame.elapsedSeconds,interval_start_seconds:frame.intervalStartSeconds,interval_end_seconds:frame.intervalEndSeconds,width:frame.width,height:frame.height,sharpness:frame.sharpness,brightness:frame.brightness,dhash:frame.dhash};
      const timer=setTimeout(()=>job.controller.abort(),35000);
      try{
        const response=await fetch('/api/automatic/read-text',{method:'POST',cache:'no-store',signal:job.controller.signal,headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':frame.image.type,'X-Oraya-Request':job.requestId,'X-Oraya-Captured-At':frame.capturedAt,'X-Oraya-Automatic-Generation':String(job.generation),'X-Oraya-Selection':encodeURIComponent(JSON.stringify(selection)),...(job.memory?{'X-Oraya-Memory-Generation':String(job.memory.generation)}:{})},body:frame.image});
        const result=await response.json();if(!response.ok)throw Object.assign(Error('automatic'),{code:result.error?.code,retry:result.retry_after_seconds});return result;
      }finally{clearTimeout(timer);}
    },
    memory:()=>liveMemory.begin(),validMemory:context=>liveMemory.valid(context),save:(job,result)=>liveMemory.saveAutomatic(job,result),
    cancel:job=>{if(job.memory)liveMemory.request('cancel',{observation:job.requestId},null,true).catch(()=>{});},
    validFrame:frame=>!!stream&&!ended&&!document.hidden&&frame.cameraSession===startEpoch&&automaticCapture.enabled&&frame.runId===automaticCapture.runId,
    manualBusy:()=>!!ocrJob,onUpdate:renderAutomaticOCR
  });
  window.addEventListener('oraya:selected-frame',event=>automaticOCR.consume(event.detail));
  renderAutomaticOCR();
  box.checked=false;interval.value='2';renderAutomatic();
  box.addEventListener('change',()=>{if(box.checked){if(automaticCapture.enable())automaticOCR.start(automaticCapture.runId);}else{automaticCapture.disable();automaticOCR.stop();}});
  interval.addEventListener('change',()=>{if(automaticCapture.enabled){interval.value=String(automaticCapture.selection.intervalSeconds);return;}automaticCapture.selection=new OrayaFrameSelection.IntervalSelection(Number(interval.value));renderAutomatic();});
  window.addEventListener('oraya-language',()=>{renderAutomatic();renderAutomaticOCR();});
}


// Dashboard state is coalesced; no question drafts, microphone audio or automatic OCR text.
if(window.OrayaDashboard){
 let automaticResultId=null,automaticResultAt=null,lastFrameSeen=0,lastFrameWall=null;
 dashboardBridge=new OrayaDashboard({role,
  request:async(action,data,signal=null,keepalive=false)=>{
   const controller=new AbortController(),abort=()=>controller.abort(),timeout=setTimeout(abort,20000);
   if(signal?.aborted){clearTimeout(timeout);throw new DOMException('Cancelled','AbortError');}
   signal?.addEventListener('abort',abort,{once:true});
   try{const response=await fetch('/api/dashboard/'+action,{method:'POST',cache:'no-store',keepalive,signal:controller.signal,headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify(data)});
    if((action==='image'||action==='question-image')&&response.ok)return await response.blob();const result=await response.json();if(!response.ok)throw Object.assign(Error('Dashboard request failed'),{code:result.error?.code});return result;
   }finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort);}
  },
  media:()=>{
   const lastDecoded=frameRelay?frameRelay.samples.at(-1)??lastFrameSeen:lastFrameAt;
   if(lastDecoded!==lastFrameSeen){lastFrameSeen=lastDecoded;lastFrameWall=lastDecoded?new Date().toISOString():null;}
   const live=frameRelay?frameRelay.motion&&!relayImage.hidden&&frameRelay.ageBase!==null&&performance.now()-frameRelay.ageBase<=2200
    :video.dataset.live==='true'&&performance.now()-lastFrameAt<=3000;
   return {state:!clientId||!peerPresent?'disconnected':live?'live':frameRelay||video.srcObject?'stale':'idle',lastFrame:lastFrameWall};
  },
  collect:()=>{
   if(role!=='phone'||!clientId)return null;const a=automaticOCR;
   if(a?.latest?.requestId&&a.latest.requestId!==automaticResultId){automaticResultId=a.latest.requestId;automaticResultAt=new Date().toISOString();}
   const automatic=!automaticCapture?.enabled?'off':a?.blocked?'error':ocrJob?'paused':a?.job?'processing':automaticCapture?.state==='waiting'?'waiting':a?.latest?.status==='empty'?'empty':a?.latest?'completed':'selecting';
   const status={camera:starting?'starting':hasCameraFrame()?'ready':stream?'waiting':'off',automatic,manual:ocrJob&&!['history','history_generated'].includes(ocrJob.kind)?'processing':dashboardManual.state,memory:!liveMemory.available?'unavailable':liveMemory.lastError||a?.storageError?'error':liveMemory.enabled?'enabled':'disabled',captured_at:ocrJob&&!['history','history_generated'].includes(ocrJob.kind)?ocrJob.capturedAt:a?.latest&&(!dashboardManual.result_at||a.latest.resultAt>=dashboardManual.result_at)?a.latest.capturedAt:dashboardManual.captured_at,result_at:ocrJob&&!['history','history_generated'].includes(ocrJob.kind)?null:a?.latest&&(!dashboardManual.result_at||a.latest.resultAt>=dashboardManual.result_at)?a.latest.resultAt:dashboardManual.result_at,processed:a?.processed||0,empty:a?.empty||0,dropped:a?.dropped||0};
   let activity=null;const question=ocrJob?.question??answerState?.question??dashboardSubmission?.question;
   if(typeof question==='string'){
    const kind=(ocrJob?.kind==='history_generated'||answerState?.kind==='history_generated')?'history_generated':(ocrJob?.kind==='history'||answerState?.kind==='history')?'recalled':(ocrJob?.kind==='visual'||answerState?.kind==='visual')?'visual':isTextReadingRequest(question)?'ocr':'unsupported';
    const value=answerStatus.dataset.state||'processing',mapped={ok:'completed',answered:'completed',provider_unavailable:'unavailable',processing_error:'error',insufficient_evidence:'insufficient','camera-unavailable':'error','history-unavailable':'unavailable',no_match:'no_match',no_history:'no_history',matches:'matches','history-error':'error',deleted:'unavailable','history-no-match':'no_match','history-no-history':'no_history'};
    const state=ocrJob?'processing':mapped[value]||(['processing','completed','empty','error','cancelled','unavailable','unsupported','insufficient'].includes(value)?value:'error');
    activity={kind,status:state,question,answer:ocrJob?'':['visual','history_generated'].includes(kind)?answerState?.dashboardAnswer||'':answerState?.rawText||'',submitted_at:dashboardSubmission?.submitted_at||null,captured_at:answerState?.entry?.browser_capture_at_utc||ocrJob?.capturedAt||answerState?.capturedAt||null,receipt_at:answerState?.entry?.server_received_at_utc||null,request_id:ocrJob?.requestId||answerState?.requestId||null};
   }
   return {status,activity};
  }
 });
 if(role==='viewer')window.addEventListener('oraya-language',()=>{status.textContent=L.message(status.textContent);cover.textContent=L.message(cover.textContent);});
}

async function semanticRequest(action,data,signal){
 const controller=new AbortController(),abort=()=>controller.abort(),timer=setTimeout(abort,60000);
 if(signal?.aborted){clearTimeout(timer);throw new DOMException('Cancelled','AbortError');}signal?.addEventListener('abort',abort,{once:true});
 try{const response=await fetch('/api/semantic/'+action,{method:'POST',cache:'no-store',signal:controller.signal,headers:{Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();if(!response.ok)throw Object.assign(Error('Semantic request unavailable'),{code:result.error?.code});return result;}
 finally{clearTimeout(timer);signal?.removeEventListener('abort',abort);}
}
if(role==='phone'&&window.OrayaSemantic){
 semanticUI=new OrayaSemantic.SemanticUI({request:semanticRequest,busy:()=>!!ocrJob,version:()=>liveMemory.version,search:query=>{
  const convert=id=>document.getElementById(id).value?new Date(document.getElementById(id).value).toISOString():null;
  startRecall(L.t('sem_submitted',[query]),{mode:'semantic',query,start:convert('recall-from'),end:convert('recall-to')});
 }});
 if(clientId)semanticUI.joined(liveMemory.queue);
}

if(role==='phone'&&window.OrayaHistoryAnswers){
 historyAnswers=new OrayaHistoryAnswers.HistoryAnswers({
  headers:()=>({Authorization:`Bearer ${room}`,'X-Oraya-Client':clientId,'Content-Type':'application/json'}),
  question:()=>questionInput.field.value,busy:()=>!!ocrJob||questionInput.busy()||ended,
  filters:()=>({start:document.getElementById('recall-from').value?new Date(document.getElementById('recall-from').value).toISOString():null,end:document.getElementById('recall-to').value?new Date(document.getElementById('recall-to').value).toISOString():null}),
  invalidateResult:()=>{if(answerState?.kind==='history_generated'){historyAnswers.result=null;clearAnswer();spokenPlayback.cancel();}},
  begin:question=>{if(!spokenPlayback.cancel()){historyAnswers.say('ha_speech_stop');return null;}clearAnswer();const job={kind:'history_generated',question,requestId:crypto.randomUUID(),controller:new AbortController(),language:L.lang,epoch:startEpoch,version:liveMemory.version};ocrJob=job;controls();dashboardSubmission={question,submitted_at:new Date().toISOString()};answerStatus.textContent='';answerStatus.dataset.state='processing';return job;},
  current:job=>ocrJob===job&&job.epoch===startEpoch&&job.version===liveMemory.version&&job.language===L.lang&&!ended,
  complete:(job,result)=>{
   const text=L.t('ha_'+result.status)+(result.answer?'\n'+result.answer:'')+(result.limitations.length?'\n'+result.limitations.map(L.message).join(' '):'');
   answerState={kind:'history_generated',status:result.status,question:job.question,requestId:job.requestId,dashboardAnswer:result.answer,capturedAt:result.references[0]?.captured_at,provenance:result.provenance};
   document.querySelector('#answer-heading').textContent=L.t('ha_generated');submittedQuestion.textContent=job.question;answerText.textContent=text;
   answerMetadata.textContent=L.t('ha_reference_notice')+'\n'+result.references.filter(ref=>result.citations.includes(ref.observation)).map(ref=>ref.observation+' — '+L.time(ref.captured_at)).join('\n')+'\n'+result.provenance.provider+' / '+result.provenance.model;
   answerOutput.hidden=false;spokenPlayback.setAnswer(text,{recalled:true});answerStatus.dataset.state=result.status==='answered'?'completed':'insufficient';
  },
  fail:()=>{clearAnswer();answerStatus.dataset.state='error';},
  cancelled:()=>{answerStatus.dataset.state='cancelled';},
  finish:job=>{if(ocrJob===job){ocrJob=null;controls();}}
 });
 if(clientId)historyAnswers.joined();
}
