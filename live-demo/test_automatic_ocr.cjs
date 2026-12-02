/* OFFLINE coordination tests. OCR, persistence and time are controlled doubles. */
'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {AutomaticOCR}=require('./automatic_ocr.js');
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
function fixture(overrides={}){
 const state={clock:10000,manual:false,memory:null,reads:[],saves:[],cancels:[],controls:[]};
 const engine=new AutomaticOCR({now:()=>state.clock,manualBusy:()=>state.manual,memory:()=>state.memory,validMemory:m=>m===state.memory,
  control:async value=>{state.controls.push(value);return {...value,generation:1};},
  read:job=>{const d=deferred();state.reads.push({job,d});return d.promise;},
  save:async(job,result)=>{state.saves.push({job,result});return {status:'saved'};},cancel:job=>state.cancels.push(job.requestId),...overrides});
 const frame=()=>({runId:'run',memoryContext:state.memory,capturedAt:'2026-11-25T10:00:00Z',image:new Blob(['fixture'])});
 const start=async()=>{engine.start('run');await engine.controlPromise;};
 const finish=async(text='ROOM 204')=>{const {job,d}=state.reads.at(-1),pending=job.promise;d.resolve({request_id:job.requestId,status:text?'ok':'empty',raw_text:text});await pending;};
 return {state,engine,frame,start,finish};
}
test('off by default; one automatic job; selections dropped without backlog; raw safe text retained separately',async()=>{
 const f=fixture();assert.equal(f.engine.consume(f.frame()),false);await f.start();assert(f.engine.consume(f.frame()));
 for(let i=0;i<100;i++)assert.equal(f.engine.consume(f.frame()),false);
 assert.equal(f.state.reads.length,1);assert.equal(f.engine.dropped,100);await f.finish('<b>ROOM</b> 204 & exit\nENTRÉE');
 assert.equal(f.engine.latest.rawText,'<b>ROOM</b> 204 & exit\nENTRÉE');assert.equal(f.engine.job,null);assert.equal(f.state.saves.length,0);assert.equal(f.engine.consume(f.frame()),false);
 f.state.clock+=3000;assert(f.engine.consume(f.frame()));await f.finish('');assert.equal(f.engine.empty,1);assert.equal(f.engine.latest.status,'empty');
});
test('manual request preempts and drains automatic work, then resumes without a queue',async()=>{
 const f=fixture();await f.start();f.engine.consume(f.frame());f.state.manual=true;let drained=false;const wait=f.engine.waitForManual().then(()=>drained=true);
 f.engine.preempt();f.engine.preempt();assert.equal(f.state.cancels.length,1);assert(!drained);assert(!f.engine.consume(f.frame()));await f.finish();await wait;
 assert(drained);assert.equal(f.engine.latest,null);f.state.manual=false;f.state.clock+=3000;assert(f.engine.consume(f.frame()));await f.finish();assert.equal(f.engine.processed,1);
});
test('memory saves existing result once; known failure latches automatic saving until explicit consent version changes',async()=>{
 const f=fixture({save:async()=>({status:'not-saved',code:'limit',message:'Storage full.'})});f.state.memory={version:1,generation:2};await f.start();f.engine.consume(f.frame());await f.finish();
 assert.equal(f.engine.latest.saveStatus,'not-saved');assert.equal(f.engine.storageBlockedVersion,1);f.state.clock+=3000;f.engine.consume(f.frame());assert.equal(f.engine.job.memory,null);await f.finish();assert.equal(f.engine.latest.saveStatus,'paused');
 f.state.memory={version:2,generation:3};f.state.clock+=3000;f.engine.consume(f.frame());assert.equal(f.engine.storageError,null);assert.equal(f.engine.job.memory.version,2);await f.finish();
});
test('withdrawal or session clear during OCR prevents save while preserving temporary OCR',async()=>{
 for(const action of ['withdraw','clear']){const f=fixture();f.state.memory={version:1};await f.start();f.engine.consume(f.frame());f.state.memory=action==='withdraw'?null:{version:2};await f.finish();assert.equal(f.state.saves.length,0);assert.equal(f.engine.latest.saveStatus,'temporary');}
});
test('Stop/restart and stale callbacks cannot restore UI or save; old image buffer released',async()=>{
 const f=fixture();f.state.memory={version:1};await f.start();f.engine.consume(f.frame());const old=f.engine.job;f.engine.stop();await f.engine.controlPromise;f.engine.start('new-run');await f.engine.controlPromise;await f.finish();
 assert.equal(old.frame,null);assert.equal(f.engine.latest,null);assert.equal(f.state.saves.length,0);assert.equal(f.engine.processed,0);
});
test('hidden or unavailable camera drops selection and invalidates outstanding result',async()=>{
 let ready=true;const f=fixture({validFrame:()=>ready});await f.start();ready=false;assert(!f.engine.consume(f.frame()));ready=true;f.engine.consume(f.frame());ready=false;await f.finish();assert.equal(f.engine.latest,null);
});
test('rate and busy errors drop work; OCR failure blocks only automatic consumer until explicitly restarted',async()=>{
 for(const code of ['auto_rate','auto_busy','inference_failed']){const f=fixture();await f.start();f.engine.consume(f.frame());const {job,d}=f.state.reads[0];d.reject(Object.assign(Error('controlled'),{code,retry:5}));await job.promise;assert.equal(f.engine.latest,null);assert.equal(f.engine.blocked,code==='inference_failed');assert(!f.engine.consume(f.frame()));f.engine.stop();await f.engine.controlPromise;await f.start();assert.equal(f.engine.blocked,false);}
});
test('bad identity/status/oversized result rejected as an error rather than successful empty OCR',async()=>{
 for(const data of [{request_id:'wrong'},{status:'ok',raw_text:''},{raw_text:'x'.repeat(16385)},{status:'empty',raw_text:'not empty'}]){const f=fixture();await f.start();f.engine.consume(f.frame());const {job,d}=f.state.reads[0];d.resolve({request_id:job.requestId,status:'ok',raw_text:'text',...data});await job.promise;assert.equal(f.engine.notice,'error');assert.equal(f.engine.latest,null);}
});
test('repeated toggles coalesce control work, never make multiple inference loops',async()=>{
 const controls=[],pending=[];const f=fixture({control:value=>{const d=deferred();controls.push(value);pending.push(d);return d.promise;}});
 f.engine.start('one');f.engine.start('one');f.engine.stop();f.engine.start('two');assert.equal(controls.length,1);pending[0].resolve({...controls[0],generation:1});await f.engine.controlPromise;await Promise.resolve();assert.equal(controls.length,2);pending[1].resolve({...controls[1],generation:2});await f.engine.controlPromise;assert.equal(f.engine.ready,true);assert.equal(f.engine.runId,'two');assert.equal(f.state.reads.length,0);
});
test('manual waiter can be cancelled without aborting native automatic inference',async()=>{
 const f=fixture();await f.start();f.engine.consume(f.frame());const controller=new AbortController(),waiting=f.engine.waitForManual(controller.signal);controller.abort();await assert.rejects(waiting,{name:'AbortError'});assert.equal(f.engine.job.controller.signal.aborted,false);await f.finish();assert.equal(f.engine.latest,null);
});

test('enabling memory cannot retroactively save a candidate sampled before consent, including consent renewal',async()=>{
 const f=fixture(),before=f.frame();f.state.memory={version:1,generation:1};await f.start();f.engine.consume(before);assert.equal(f.engine.job.memory,null);await f.finish();assert.equal(f.state.saves.length,0);
 const oldConsent=f.frame();f.state.memory={version:2,generation:2};f.state.clock+=3000;f.engine.consume(oldConsent);assert.equal(f.engine.job.memory,null);await f.finish();assert.equal(f.state.saves.length,0);
 f.state.clock+=3000;f.engine.consume(f.frame());await f.finish();assert.equal(f.state.saves.length,1);
});
