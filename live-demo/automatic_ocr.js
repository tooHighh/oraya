/* One automatic OCR job, no backlog, no speech and no hosted-provider path. */
(function(root){'use strict';
class AutomaticOCR{
 constructor({control,read,save=async()=>({status:'temporary'}),cancel=()=>{},memory=()=>null,validMemory=()=>false,validFrame=()=>true,manualBusy=()=>false,onUpdate=()=>{},now=()=>performance.now()}){
  Object.assign(this,{control,read,save,cancel,memory,validMemory,validFrame,manualBusy,onUpdate,now});
  this.epoch=0;this.enabled=false;this.ready=false;this.generation=null;this.runId=null;this.job=null;this.controlBusy=false;this.desired=null;this.controlPromise=Promise.resolve();this.blocked=false;this.storageBlockedVersion=null;this.cooldown=0;this.processed=0;this.empty=0;this.dropped=0;this.latest=null;this.storageError=null;this.notice='off';
 }
 update(){this.onUpdate(this);}
 desire(enabled,runId,keepalive=false){
  this.desired={enabled,run_id:runId,epoch:this.epoch,keepalive};
  if(!this.controlBusy)this.pump();
 }
 async pump(){
  const desired=this.desired;if(!desired)return;this.desired=null;this.controlBusy=true;
  this.controlPromise=(async()=>{
   try{
    const result=await this.control({enabled:desired.enabled,run_id:desired.run_id},desired.keepalive);
    if(desired.epoch!==this.epoch)return;
    if(desired.enabled){if(result.enabled!==true||!Number.isInteger(result.generation)||result.run_id!==this.runId)throw Error('control');this.ready=true;this.generation=result.generation;this.notice=this.memory()?.version===this.storageBlockedVersion?'storage':'enabled';}
   }catch{
    if(desired.epoch===this.epoch&&desired.enabled){this.ready=false;this.blocked=true;this.notice='unavailable';}
   }finally{this.controlBusy=false;this.update();if(this.desired)this.pump();}
  })();await this.controlPromise;
 }
 start(runId){
  if(this.enabled&&this.runId===runId)return;
  ++this.epoch;this.enabled=true;this.ready=false;this.generation=null;this.runId=runId;this.blocked=false;this.latest=null;this.storageError=null;this.notice='starting';this.processed=this.empty=this.dropped=0;this.cooldown=0;this.desire(true,runId);this.update();
 }
 stop(keepalive=false){
  if(!this.enabled&&!this.ready){this.latest=null;return;}
  ++this.epoch;this.enabled=false;this.ready=false;this.latest=null;this.runId=null;this.storageError=null;this.notice='off';this.preempt();this.desire(false,null,keepalive);this.update();
 }
 preempt(){if(this.job&&!this.job.preempted){this.job.preempted=true;this.cancel(this.job);}}
 async waitForManual(signal){
  this.preempt();const pending=this.job?.promise;if(!pending)return;
  if(signal?.aborted)throw new DOMException('Aborted','AbortError');
  let abort;const cancelled=new Promise((_,reject)=>{abort=()=>reject(new DOMException('Aborted','AbortError'));signal?.addEventListener('abort',abort,{once:true});});
  try{await Promise.race([pending,cancelled]);}finally{signal?.removeEventListener('abort',abort);}
 }
 consume(frame){
  if(!this.enabled||!this.ready||this.blocked||this.job||this.manualBusy()||this.now()<this.cooldown||frame.runId!==this.runId||!this.validFrame(frame)){if(this.enabled){++this.dropped;this.update();}return false;}
  // Eligibility belongs to the sampling moment, never to later selection/upload.
  const context=frame.memoryContext&&this.validMemory(frame.memoryContext)?frame.memoryContext:null,memory=context&&context.version!==this.storageBlockedVersion?context:null;
  if(context&&context.version!==this.storageBlockedVersion&&this.storageError){this.storageError=null;this.notice='enabled';}
  const job={requestId:crypto.randomUUID(),epoch:this.epoch,runId:this.runId,generation:this.generation,frame,memory,memoryPaused:!!context&&!memory,controller:new AbortController(),preempted:false,promise:null};
  this.job=job;this.cooldown=this.now()+3000;job.promise=this.run(job);return true;
 }
 current(job){return this.job===job&&this.enabled&&job.epoch===this.epoch&&job.runId===this.runId&&!job.preempted&&!this.manualBusy()&&this.validFrame(job.frame);}
 async run(job){
  try{
   const result=await this.read(job);
   if(!this.current(job))return;
   if(result.request_id!==job.requestId||!['ok','empty'].includes(result.status)||typeof result.raw_text!=='string'||new TextEncoder().encode(result.raw_text).length>16384||(result.status==='empty'&&result.raw_text!=='')||(result.status==='ok'&&!result.raw_text))throw Object.assign(Error('result'),{code:'auto_result'});
   ++this.processed;if(result.status==='empty')++this.empty;
   this.latest={requestId:job.requestId,resultAt:new Date().toISOString(),capturedAt:job.frame.capturedAt,status:result.status,rawText:result.raw_text,saveStatus:job.memory&&this.validMemory(job.memory)?'pending':job.memoryPaused?'paused':'temporary'};this.update();
   if(job.memory&&this.validMemory(job.memory)){
    const saved=await this.save(job,result);
    if(!this.current(job))return;
    if(this.latest?.requestId===job.requestId)this.latest.saveStatus=saved.status;
    if(saved.status==='not-saved'){this.storageBlockedVersion=job.memory.version;this.storageError={code:saved.code,message:String(saved.message||'').slice(0,500)};this.notice='storage';}
   }
  }catch(error){
   if(!this.current(job))return;
   if(['auto_rate','auto_busy','busy'].includes(error.code)){this.cooldown=this.now()+1000*Math.min(60,Math.max(2,Number(error.retry)||2));++this.dropped;}
   else{this.blocked=true;this.latest=null;this.notice='error';}
  }finally{
   // A stale OCR may have staged a ticket before Stop/preemption; cancel it too.
   if(!this.current(job))this.cancel(job);
   job.frame=null;if(this.job===job)this.job=null;this.update();
  }
 }
}
if(typeof module==='object'&&module.exports)module.exports={AutomaticOCR};else root.OrayaAutomaticOCR=AutomaticOCR;
})(globalThis);
