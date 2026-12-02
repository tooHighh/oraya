/* Read-only viewer dashboard and explicit per-viewer phone sharing.
   Latest status rides existing signaling polls. No speech, storage or inference. */
(function(root){'use strict';
const HISTORY_INTERVAL_MS=1100,HISTORY_PAGE_SIZE=10,MAX_HISTORY_ENTRIES=300;
class Dashboard{
 constructor({role,request,collect=()=>null,media=()=>null}){
  Object.assign(this,{role,request,collect,media});this.state=null;this.questionsKey=null;this.latestEvidenceKey=null;this.epoch=0;this.sequence=0;this.lastPublish=0;this.lastKey='';this.publishing=false;this.controlBusy=false;this.suppressActivity=false;this.entries=[];this.urls=new Set();this.controllers=new Set();this.ack=0;this.loading=false;this.imageBusy=false;this.historyNextAt=0;
  if(role==='phone'){
   for(const id of ['dashboard-history-share','dashboard-activity-share'])document.getElementById(id).addEventListener('change',()=>this.approve());
  }else{
   document.getElementById('dashboard-keyword-form').addEventListener('submit',event=>{event.preventDefault();void this.history();});
   document.getElementById('dashboard-meaning-form').addEventListener('submit',event=>{event.preventDefault();void this.history('semantic');});
   for(const id of ['dashboard-timeline','dashboard-latest-evidence','dashboard-questions']){
    document.getElementById(id).addEventListener('click',event=>{
     const button=event.target.closest('button[data-observation],button[data-question-frame]');
     if(button)void this.image(button);
    });
   }
   this.watch=setInterval(()=>{this.renderMedia();this.renderActions();if(this.ack&&performance.now()-this.ack>2000){this.disconnect();}},500);
  }
  window.addEventListener('oraya-language',()=>{this.questionsKey=null;this.latestEvidenceKey=null;this.render();if(role==='viewer')this.renderEntries();this.say(this.statusKey||(role==='phone'?'dash_sharing_off':'dash_history_locked'));});this.render();
 }
 put(id,text){const node=document.getElementById(id);if(node.textContent!==text)node.textContent=text;}
 say(key){this.statusKey=key;const node=document.getElementById(this.role==='phone'?'dashboard-sharing-status':'dashboard-history-status');const value=L.t(key);if(node.textContent!==value)node.textContent=value;}
 receive(state){
  if(!state)return;
  if(this.blocked?.reference===state.viewer_reference&&(this.releasing||state.revision<=this.blocked.revision))state={...state,history_allowed:false,activity_allowed:false,activity:null,questions:[]};
  if(this.state?.viewer_reference===state.viewer_reference&&(state.revision<this.state.revision||state.history_epoch<this.state.history_epoch))return;
  const old=this.state,changed=!old||old.revision!==state.revision||old.viewer_reference!==state.viewer_reference;
  const historyUpdated=old?.history_epoch!==state.history_epoch||old?.saved_revision!==state.saved_revision;
  if(changed||old?.history_epoch!==state.history_epoch)this.clearProtected();
  this.state=state;this.ack=performance.now();
  if(this.role==='phone'){
   if(changed){this.lastKey='';if(!state.activity_allowed)this.suppressActivity=false;if(!this.controlBusy&&!state.history_allowed&&!state.activity_allowed)this.say('dash_sharing_off');}
  }else{
   if(old?.saved_revision!==undefined&&old.saved_revision!==state.saved_revision&&old.history_epoch===state.history_epoch&&state.history_allowed)this.say('dash_new_captures');
   if(!state.history_allowed)this.say(state.memory==='expired'?'dash_history_expired':state.memory==='clearing'?'dash_history_clearing':state.memory==='unavailable'?'dash_history_unavailable':'dash_history_locked');
   else if(changed||old?.history_epoch!==state.history_epoch)this.say('dash_refresh_hint');
  }
  this.render();
  if(this.role==='viewer'&&state.history_allowed&&(changed||historyUpdated)&&!this.entries.length&&
     ['dashboard-keyword','dashboard-from','dashboard-to','dashboard-semantic-query'].every(id=>!document.getElementById(id).value)){
   void this.history();
  }
 }
 async approve(){
  if(this.controlBusy||!this.state?.viewer_reference)return;
  const history=document.getElementById('dashboard-history-share').checked,activity=document.getElementById('dashboard-activity-share').checked;
  if(!activity)this.suppressActivity=true;
  const reference=this.state.viewer_reference;this.pendingReference=reference;this.controlBusy=true;this.render();this.say('dash_approval_pending');
  try{const result=await this.request('control',{viewer_reference:reference,history,activity});if(this.state?.viewer_reference!==reference||result.revision<this.state.revision)return;this.suppressActivity=!activity;this.receive(result);this.say(history||activity?'dash_approved':'dash_withdrawn');}
  catch{if(this.state?.viewer_reference===reference)this.say('dash_approval_failed');}
  finally{this.controlBusy=false;this.render();}
 }
 tick(){
  if(this.role!=='phone'||!this.state||this.publishing||performance.now()-this.lastPublish<1100)return;
  const value=this.collect();if(!value)return;
  if(!this.state.activity_allowed||this.suppressActivity)value.activity=null;
  const key=JSON.stringify(value);if(key===this.lastKey&&performance.now()-this.lastPublish<4000)return;
  this.publishing=true;this.lastPublish=performance.now();const revision=this.state.revision;
  this.request('publish',{sequence:++this.sequence,revision,history_epoch:this.state.history_epoch,...value}).then(()=>{if(this.state?.revision===revision)this.lastKey=key;}).catch(()=>{}).finally(()=>{this.publishing=false;});
 }
 clearProtected(){
  ++this.epoch;for(const c of this.controllers)c.abort();this.controllers.clear();for(const url of this.urls)URL.revokeObjectURL(url);this.urls.clear();this.entries=[];this.loading=false;this.imageBusy=false;
  if(this.role==='viewer'){
   document.getElementById('dashboard-semantic-coverage').textContent='';document.getElementById('dashboard-timeline').replaceChildren();document.getElementById('dashboard-activity-text').textContent='';document.getElementById('dashboard-activity-meta').textContent='';document.getElementById('dashboard-question').textContent='';document.getElementById('dashboard-activity-status').textContent='';document.getElementById('dashboard-questions').replaceChildren();document.getElementById('dashboard-latest-evidence').replaceChildren();this.questionsKey=null;this.latestEvidenceKey=null;
  }
 }
 disconnect(){
  const old=this.state,had=old?.history_allowed||old?.activity_allowed;if(old?.viewer_reference)this.blocked={reference:old.viewer_reference,revision:old.revision};this.clearProtected();this.state=null;this.ack=0;this.lastKey='';this.render();this.say('dash_connection_lost');
  if(had){this.releasing=true;this.request('release',{viewer_reference:old.viewer_reference},null,true).then(result=>{if(this.blocked?.reference===old.viewer_reference){this.blocked.revision=Math.max(this.blocked.revision,result.revision);this.releasing=false;}}).catch(()=>{});}
 }
 render(){
  const s=this.state;
  const ref=document.getElementById('dashboard-viewer-reference');ref.textContent=s?.viewer_reference?L.t('dash_connection_code',[s.viewer_reference.slice(0,8)]):L.t('dash_no_viewer');
  if(this.role==='phone'){
   for(const [id,key] of [['dashboard-history-share','history_allowed'],['dashboard-activity-share','activity_allowed']]){const box=document.getElementById(id);box.disabled=!s?.viewer_reference||this.controlBusy||(key==='history_allowed'&&(!s?.expires_in_seconds||['expired','clearing','unavailable'].includes(s.memory)));if(!this.controlBusy||this.pendingReference!==s?.viewer_reference)box.checked=!!s?.[key];}
   return;
  }
  const app=s?.fresh?s.application:null,archive=s?.archive;
  const camera=app?.camera||s?.native_camera;
  document.getElementById('dashboard-camera').textContent=camera?L.t((s?.native_camera&&!app?'dash_native_camera_':'dash_camera_')+camera):L.t('dash_report_stale');
  let processing=L.t('dash_state_disconnected');
  if(archive){
   const state=['off','waiting','selecting','processing','paused','completed','error','idle','unavailable'].includes(archive.state)?archive.state:(archive.enabled?'selecting':'off');
   processing=L.t('dash_state_'+state)+' · '+L.t('dash_archive_counts',[archive.received,archive.saved,archive.skipped]);
  }else if(app)processing=L.t('dash_state_'+app.automatic)+' · '+L.t('dash_counts',[app.processed,app.empty,app.dropped]);
  this.put('dashboard-automatic',processing);
  document.getElementById('dashboard-manual').textContent=app?L.t('dash_state_'+app.manual):L.t('dash_state_disconnected');
  const memory=['expired','clearing','unavailable'].includes(s?.memory)?s.memory:s?.memory==='error'||app?.memory==='error'?'error':app?.memory==='unavailable'?'unavailable':s?.memory||'unavailable';document.getElementById('dashboard-memory').textContent=L.t('dash_memory_'+memory);
  document.getElementById('dashboard-result-time').textContent=app?L.t('dash_result_times',[app.captured_at?L.time(app.captured_at):L.t('dash_none'),app.result_at?L.time(app.result_at):L.t('dash_none')]):L.t('dash_none');
  document.getElementById('dashboard-reported').textContent=s?.fresh?L.t('dash_reported',[L.time(s.reported_at)]):L.t('dash_report_stale');
  this.renderActions();this.renderMedia();this.renderActivity();
 }
 renderActions(){
  if(this.role!=='viewer')return;const blocked=!this.state?.history_allowed||this.loading||this.imageBusy;
  const refresh=document.getElementById('dashboard-refresh');refresh.disabled=false;refresh.setAttribute('aria-disabled',String(blocked));document.getElementById('dashboard-semantic-search').setAttribute('aria-disabled',String(blocked));
 }
 renderMedia(){
  if(this.role!=='viewer')return;const value=this.media();if(!value)return;
  document.getElementById('dashboard-stream').textContent=L.t('dash_stream_'+value.state)+(value.lastFrame? ' · '+L.t('dash_last_frame',[L.time(value.lastFrame)]):'');
 }
 renderActivity(){
  if(this.role!=='viewer')return;
  const a=this.state?.activity_allowed?this.state.activity:null;
  document.getElementById('dashboard-latest-entry').hidden=!a;
  this.put('dashboard-question',a?.question||'');this.put('dashboard-activity-text',a?.answer||(a?.status==='insufficient'?L.t('dash_question_uncertain'):''));
  document.getElementById('dashboard-activity-status').textContent=a?L.t('dash_kind_'+a.kind)+' · '+L.t('dash_state_'+a.status):L.t(this.state?.activity_allowed?'dash_no_activity':'dash_activity_locked');
  let meta=a?L.t('dash_activity_times',[a.submitted_at?L.time(a.submitted_at):L.t('dash_none'),a.captured_at?L.time(a.captured_at):L.t('dash_none'),a.receipt_at?L.time(a.receipt_at):L.t('dash_none')]):'';
  if(['visual','history_generated'].includes(a?.kind)){
    const p=a.provenance;
    if(p?.provider==='Oraya local OCR'&&p.external===false){
      meta+=' · '+L.t('dash_local_ocr_readback');
    }else{
      meta+=' · '+L.t(p?.test_double?'dash_visual_mock':p?.real_inference&&['completed','insufficient'].includes(a.status)?'dash_visual_real':'dash_visual_unverified')+' · '+(p?.provider||'—')+' / '+(p?.model||'—');
    }
  }
  this.put('dashboard-activity-meta',meta);
  const key=this.evidenceKey(a);
  if(this.latestEvidenceKey!==key){
   this.latestEvidenceKey=key;
   const container=document.getElementById('dashboard-latest-evidence'),evidence=this.answerEvidence(a);
   this.releaseImages(container);container.replaceChildren(...(evidence?[evidence]:[]));
  }
  this.renderQuestions(a?.request_id);
 }
 renderQuestions(latestId){
  const allowed=!!this.state?.activity_allowed;
  const questions=allowed&&Array.isArray(this.state.questions)?this.state.questions.filter(item=>item.request_id!==latestId).slice(0,10):[];
  const key=String(allowed)+questions.map(item=>this.evidenceKey(item)).join(',');
  if(this.questionsKey===key)return;
  this.questionsKey=key;
  document.getElementById('dashboard-questions-heading').parentElement.hidden=!allowed;
  const list=document.getElementById('dashboard-questions');
  const items=questions.map(answer=>{
   const item=document.createElement('li');
   const time=document.createElement('time');
   time.dateTime=answer.receipt_at;
   time.textContent=L.time(answer.receipt_at)+' · '+L.t('dash_kind_'+answer.kind);
   const question=document.createElement('h4');
   question.textContent=answer.question;
   const response=document.createElement('p');
   response.textContent=answer.answer||L.t(answer.status==='insufficient'?'dash_question_uncertain':'dash_state_'+answer.status);
   item.append(time,question,response);
   const sources=this.answerEvidence(answer);
   if(sources)item.append(sources);
   return item;
  });
  this.releaseImages(list);list.replaceChildren(...items);
  this.put('dashboard-questions-status',allowed&&!questions.length?L.t('dash_questions_empty'):'');
 }
 evidenceKey(answer){
  return JSON.stringify([answer?.request_id,answer?.has_question_frame,this.state?.history_allowed,answer?.citations]);
 }
 answerEvidence(answer){
  if(!answer)return null;
  const saved=this.state?.history_allowed
   ?(answer.references||[]).filter(ref=>(answer.citations||[]).includes(ref.observation)):[];
  if(!answer.has_question_frame&&!saved.length)return null;
  const section=document.createElement('section'),heading=document.createElement('h4'),list=document.createElement('ul');
  section.className='dashboard-evidence';heading.textContent=L.t('dash_evidence_heading');list.className='dashboard-evidence-list';
  section.append(heading,list);
  const addFrame=(label,capturedAt,observation,requestId)=>{
   const row=document.createElement('li'),timestamp=document.createElement('p'),button=document.createElement('button');
   const image=document.createElement('img'),status=document.createElement('span');
   const when=capturedAt?L.time(capturedAt):L.t('dash_none');
   timestamp.textContent=L.t('dash_evidence_time',[label,when]);
   button.type='button';button.textContent=L.t('dash_show_evidence_frame');
   button.setAttribute('aria-label',L.t('dash_image_action',[button.textContent,when]));
   if(requestId)button.dataset.questionFrame=requestId;
   else{button.dataset.observation=observation;button.dataset.kind='thumbnail';}
   image.alt=timestamp.textContent;image.hidden=true;
   status.className='dashboard-image-status';status.setAttribute('role','status');
   row.append(timestamp,button,status,image);list.append(row);
  };
  if(answer.has_question_frame)addFrame(L.t('dash_evidence_current'),answer.captured_at,null,answer.request_id);
  for(const ref of saved)addFrame(L.t('dash_evidence_saved'),ref.captured_at,ref.observation,null);
  return section;
 }
 clearTimeline(){
  const timeline=document.getElementById('dashboard-timeline');
  this.releaseImages(timeline);timeline.replaceChildren();
  document.getElementById('dashboard-semantic-coverage').textContent='';
  this.entries=[];
 }
 releaseImage(image){
  const url=image.dataset.url;
  if(url){URL.revokeObjectURL(url);this.urls.delete(url);}
  delete image.dataset.url;image.removeAttribute('src');image.hidden=true;
 }
 releaseImages(section){
  for(const image of section.querySelectorAll('img[data-url]'))this.releaseImage(image);
 }
 async historyPage(source,params,signal){
  // Match the server's history request interval and retry once if an image request overlaps.
  for(let attempt=0;attempt<2;attempt++){
   const delay=this.historyNextAt-performance.now();
   if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay));
   if(signal.aborted)return null;
   this.historyNextAt=performance.now()+HISTORY_INTERVAL_MS;
   try{return await this.request(source,params,signal);}
   catch(error){if(error.code!=='dashboard_busy'||attempt>0)throw error;}
  }
 }
 async history(source='history'){
  if(!this.state?.history_allowed||this.loading||this.imageBusy)return;
  this.clearTimeline();const epoch=this.epoch,revision=this.state.revision,controller=new AbortController();this.controllers.add(controller);this.loading=true;this.render();this.say('dash_loading');
  try{
   const convert=id=>{const value=document.getElementById(id).value;return value?new Date(value).toISOString():null;};
   const semantic=source==='semantic';
   const filters={...(semantic?{query:document.getElementById('dashboard-semantic-query').value.trim()}:{keyword:document.getElementById('dashboard-keyword').value.trim()}),start:convert('dashboard-from'),end:convert('dashboard-to')};
   let anchor=null,cursor=null,result,restarted=false;
   while(true){
    try{result=await this.historyPage(source,{revision,...filters,anchor,cursor},controller.signal);}
    catch(error){
     if(!semantic||restarted||error.code!=='semantic_changed'||epoch!==this.epoch)throw error;
     // Indexing can finish between pages. Restart the search once with a fresh snapshot.
     restarted=true;this.clearTimeline();anchor=null;cursor=null;continue;
    }
    if(!result||epoch!==this.epoch||revision!==this.state?.revision||!this.state.history_allowed)return;
    if(result.revision!==revision||result.history_epoch!==this.state.history_epoch||!Array.isArray(result.entries)||result.entries.length>HISTORY_PAGE_SIZE)throw Error('invalid dashboard result');
    const start=this.entries.length,total=start+result.entries.length;
    if(total>MAX_HISTORY_ENTRIES||(result.next_cursor&&(!result.entries.length||total===MAX_HISTORY_ENTRIES)))throw Error('dashboard bound');
    if(semantic)this.put('dashboard-semantic-coverage',OrayaSemantic.coverage(result.coverage,result.model));
    anchor=result.anchor;cursor=result.next_cursor;
    this.entries.push(...result.entries);this.renderEntries(start);
    if(!cursor)break;
   }
   this.say(this.entries.length?'dash_history_ready':result.status==='index_incomplete'?'sem_no_index':'dash_history_empty');
  }catch(error){if(epoch===this.epoch){this.clearTimeline();this.say(error.code?.startsWith('semantic_')?OrayaSemantic.errorKey(error.code):error.code==='expired'?'dash_history_expired':['filter','invalid_time'].includes(error.code)?'dash_filter_error':'dash_history_failed');}}
  finally{this.controllers.delete(controller);if(epoch===this.epoch)this.loading=false;this.render();}
 }
 renderEntries(start=0){
  if(this.role!=='viewer')return;
  const list=document.getElementById('dashboard-timeline');
  if(start===0){this.releaseImages(list);list.replaceChildren();}
  for(const entry of this.entries.slice(start)){
   const item=document.createElement('li'),title=document.createElement('h3'),times=document.createElement('p'),body=document.createElement('pre');item.dataset.observation=entry.observation_identity;
   title.textContent=L.t('dash_source_'+entry.capture_source)+' · '+L.t(entry.ocr_status==='empty'?'dash_state_empty':'dash_state_completed');
   times.textContent=L.t('dash_capture_times',[L.time(entry.browser_capture_at_utc),L.time(entry.server_received_at_utc)]);body.textContent=entry.ocr_status==='empty'?L.t('dash_empty'):entry.raw_ocr_text;body.tabIndex=0;item.append(title,times);
   if(entry.scene_description){const scene=document.createElement('p');scene.textContent=L.t('dash_scene_description',[entry.scene_description]);item.append(scene);}
   if(Array.isArray(entry.visual_objects)&&entry.visual_objects.length){const objects=document.createElement('p');objects.textContent=L.t('dash_detected_objects',[entry.visual_objects.map(object=>[object.object,object.location].filter(Boolean).join(' — ')).join(', ')]);item.append(objects);}
   item.append(body);if(entry.semantic){const matching=document.createElement('pre');matching.textContent=L.t('sem_similarity',[entry.semantic.similarity.toFixed(4),L.t('dash_source_'+entry.capture_source)])+'\n'+entry.semantic.matching_text+'\n'+L.t('sem_caution')+(entry.semantic.test_double?' '+L.t('sem_test_double'):'');item.append(matching);}
   if(entry.thumbnail_available){for(const kind of ['thumbnail','full']){const button=document.createElement('button');button.type='button';button.textContent=L.t('dash_show_'+kind);button.dataset.kind=kind;button.dataset.observation=entry.observation_identity;button.setAttribute('aria-label',L.t('dash_image_action',[L.t('dash_show_'+kind),L.time(entry.browser_capture_at_utc)]));item.append(button);}const image=document.createElement('img'),status=document.createElement('span');image.hidden=true;image.alt=L.t('dash_image_action',[L.t('dash_saved_image'),L.time(entry.browser_capture_at_utc)]);status.className='dashboard-image-status';status.setAttribute('role','status');item.append(status,image);}
   else{const p=document.createElement('p');p.textContent=L.t('dash_image_unavailable');item.append(p);}list.append(item);
  }
 }
 async image(button){
  const {observation,kind,questionFrame}=button.dataset;
  const permitted=()=>questionFrame?this.state?.activity_allowed:this.state?.history_allowed;
  if(!permitted()||button.getAttribute('aria-disabled')==='true'||this.imageBusy)return;
  this.imageBusy=true;this.renderActions();
  const epoch=this.epoch,controller=new AbortController(),availableAt=performance.now()+300;
  const selector='button[data-observation],button[data-question-frame]',row=button.closest('li');
  const image=row.querySelector('img'),status=row.querySelector('.dashboard-image-status');
  this.controllers.add(controller);status.textContent='';
  for(const b of document.querySelectorAll(selector))b.setAttribute('aria-disabled','true');
  try{
   const revision=this.state.revision;
   const blob=questionFrame?await this.request('question-image',{revision,request_id:questionFrame},controller.signal)
    :await this.request('image',{revision,observation,kind},controller.signal);
   if(epoch!==this.epoch||!permitted()||!button.isConnected)return;
   if(!(blob instanceof Blob)||!blob.size||blob.size>2097152||!['image/jpeg','image/png'].includes(blob.type))throw Error('image bound');
   this.releaseImage(image);
   while(this.urls.size>=4){
    const oldest=this.urls.values().next().value;
    const old=[...document.querySelectorAll('img[data-url]')].find(node=>node.dataset.url===oldest);
    if(old)this.releaseImage(old);
    else{URL.revokeObjectURL(oldest);this.urls.delete(oldest);}
   }
   const url=URL.createObjectURL(blob);this.urls.add(url);image.dataset.url=url;image.src=url;image.hidden=false;
  }catch{
   if(epoch===this.epoch&&button.isConnected)status.textContent=L.t('dash_image_unavailable');
  }finally{
   this.controllers.delete(controller);
   setTimeout(()=>{if(epoch===this.epoch){this.imageBusy=false;this.renderActions();for(const b of document.querySelectorAll(selector))b.removeAttribute('aria-disabled');}},Math.max(0,availableAt-performance.now()));
  }
 }
 dispose(){clearInterval(this.watch);this.disconnect();}
}
root.OrayaDashboard=Dashboard;
})(globalThis);
