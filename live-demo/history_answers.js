/* Selected historical OCR only. No storage, camera access or automatic inference. */
(function(root){'use strict';
class HistoryAnswers {
 constructor(options){
  Object.assign(this,options);this.entries=[];this.selected=new Set();this.config=null;this.allowed=false;this.generation=null;this.epoch=0;this.controller=null;this.job=null;this.queue=Promise.resolve();
  this.box=document.getElementById('history-gemini-consent');this.button=document.getElementById('generate-history-answer');
  this.box.checked=false;this.box.disabled=true;this.button.addEventListener('click',()=>this.answer());this.box.addEventListener('change',()=>this.consent());
  window.addEventListener('oraya-language',()=>{this.cancel();this.render();});this.render();
 }
 say(key){const node=document.getElementById('history-answer-status'),value=L.t(key);if(node.textContent!==value)node.textContent=value;}
 async request(action,data,signal,keepalive=false){
  const c=new AbortController(),abort=()=>c.abort(),timer=setTimeout(abort,45000);if(signal?.aborted)c.abort();signal?.addEventListener('abort',abort,{once:true});
  try{const r=await fetch('/api/history-answer/'+action,{method:'POST',cache:'no-store',keepalive,signal:c.signal,headers:this.headers(),body:JSON.stringify(data)}),result=await r.json();if(!r.ok)throw Object.assign(Error('history'),{code:result.error?.code});return result;}
  finally{clearTimeout(timer);signal?.removeEventListener('abort',abort);}
 }
 async joined(){
  this.invalidate();this.config=null;this.allowed=false;this.box.checked=false;this.box.disabled=true;const epoch=this.epoch;
  try{const config=await this.request('config',{});if(epoch!==this.epoch)return;this.config=config;this.generation=config.generation;this.box.disabled=!config.configured;this.say(config.configured?'ha_ready':'ha_unavailable');}
  catch{if(epoch===this.epoch)this.say('ha_unavailable');}this.render();
 }
 async consent(){
  const enabled=this.box.checked;this.cancel();const epoch=this.epoch;this.allowed=false;this.render();this.invalidateResult();
  try{const result=await (this.queue=this.queue.catch(()=>{}).then(()=>epoch===this.epoch?this.request('consent',{enabled,provider:'Gemini'}):null));if(epoch!==this.epoch||!result)return;this.allowed=enabled&&result.consent===true;this.generation=result.generation;this.box.checked=this.allowed;this.say(this.allowed?'ha_on':'ha_off');}
  catch{if(epoch===this.epoch){this.box.checked=false;this.say('ha_consent_error');}}this.render();
 }
 review(entries,coverage){
  this.entries=entries;const ids=new Set(this.entries.map(r=>r.observation_identity));for(const id of this.selected)if(!ids.has(id))this.selected.delete(id);
  document.getElementById('history-answer-coverage').textContent=OrayaSemantic.coverage(coverage);this.render();
 }
 render(){
  this.button.setAttribute('aria-disabled',String(!this.allowed||!this.selected.size||!!this.controller));
  const list=document.getElementById('history-answer-evidence');list.replaceChildren();
  for(const entry of this.entries){
   const label=document.createElement('label'),box=document.createElement('input'),span=document.createElement('span'),text=document.createElement('pre');box.type='checkbox';box.checked=this.selected.has(entry.observation_identity);
   span.textContent=L.t('ha_capture',[L.time(entry.browser_capture_at_utc),entry.observation_identity]);const visual=document.createElement('pre');text.textContent=entry.raw_ocr_text||L.t('ha_empty');visual.textContent=[entry.scene_description||'',...(entry.visual_objects||[]).map(o=>[o.object,o.location,o.evidence].filter(Boolean).join(' — '))].filter(Boolean).join('\n');label.append(box,span,text);if(visual.textContent)label.append(visual);list.append(label);
   box.addEventListener('change',()=>{box.checked?this.selected.add(entry.observation_identity):this.selected.delete(entry.observation_identity);this.button.setAttribute('aria-disabled',String(!this.allowed||!this.selected.size||!!this.controller));});
  }
 }
 cancel(){
  const previous=this.job;++this.epoch;if(this.job)this.request('cancel',{request_id:this.job.requestId},null,true).catch(()=>{});
  this.controller?.abort();this.controller=null;this.job=null;if(previous){this.finish(previous);this.cancelled();this.say('ha_cancelled');}
 }
 invalidate(){this.cancel();this.entries=[];this.selected.clear();this.invalidateResult();this.render();}
 leave(){this.invalidate();this.allowed=false;this.box.checked=false;this.queue=this.queue.catch(()=>{}).then(()=>this.request('consent',{enabled:false,provider:'Gemini'},null,true)).catch(()=>{});}
 async verify(result=this.result){
  if(!result)throw Error('history');try{await this.request('validate',{evidence:result.evidence,start:result.start,end:result.end});}catch(error){this.invalidateResult();throw error;}
 }
 async answer(){
  if(this.busy()||this.controller){this.say('ha_busy');return;}
  if(!this.allowed||!this.selected.size){this.say('ha_choose');return;}
  const question=this.question();if(!question.trim()||Array.from(question).length>500){this.say('ha_question');return;}
  let filters;try{filters=this.filters();}catch{this.say('ha_filters');return;}const job=this.begin(question);if(!job)return;const epoch=++this.epoch;this.job=job;this.controller=job.controller;this.say('ha_processing');this.render();
  const current=()=>epoch===this.epoch&&this.allowed&&this.current(job);
  try{
   const evidence=[];
   for(const entry of this.entries.filter(r=>this.selected.has(r.observation_identity))){const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(entry.raw_ocr_text));const ref={observation:entry.observation_identity,text_sha256:Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')};if(entry.visual_sha256)ref.visual_sha256=entry.visual_sha256;evidence.push(ref);}
   if(!current())return;
   const result=await this.request('answer',{question,evidence,language:job.language,request_id:job.requestId,generation:this.generation,...filters},job.controller.signal);
   if(!current())return;
   if(result.request_id!==job.requestId||result.question!==question||result.response_language!==job.language||result.kind!=='history_generated'||!['answered','insufficient_evidence','conflicting_evidence','unsupported_request'].includes(result.status)||typeof result.answer!=='string'||!Array.isArray(result.citations)||result.citations.some(id=>!evidence.some(e=>e.observation===id))||!Array.isArray(result.references)||result.references.some(ref=>!evidence.some(e=>e.observation===ref.observation)))throw Error('history');
   await this.verify(result);if(!current())return;this.result=result;this.complete(job,result);this.say(result.status==='answered'?'ha_done':'ha_'+result.status);
  }catch(error){if(current()){const key=({provider_quota:'ha_quota',provider_auth:'ha_auth',provider_timeout:'ha_timeout',history_changed:'ha_changed',history_limit:'ha_limit',consent_revoked:'ha_off'})[error.code]||'ha_error';this.fail();this.say(key);}}
  finally{if(this.job===job){this.controller=null;this.job=null;this.finish(job);this.button.setAttribute('aria-disabled',String(!this.allowed||!this.selected.size));}}
 }
}
root.OrayaHistoryAnswers={HistoryAnswers};
})(globalThis);
