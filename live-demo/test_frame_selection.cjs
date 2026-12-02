/* Deterministic component tests; fake clocks/captures, no physical camera/OCR. */
'use strict';
const assert=require('node:assert/strict');
const {LIMITS,dimensions,quality,dhash,IntervalSelection,AutomaticCapture}=require('./frame_selection.js');
let passed=0;function test(name,fn){return Promise.resolve().then(fn).then(()=>{passed++;console.log('PASS '+name);});}
const frame=(id,sharpness=1)=>({id,sharpness,brightness:128,width:20,height:10,capturedAt:'2026-11-25T10:00:00Z',dhash:'0'.repeat(16),image:new Blob(['fixture'])});
class Clock{
 constructor(){this.now=0;this.jobs=new Map();this.id=0;this.peak=0;}
 schedule(fn,ms){const id=++this.id;this.jobs.set(id,{at:this.now+ms,fn});this.peak=Math.max(this.peak,this.jobs.size);return id;}
 clear(id){this.jobs.delete(id);}
 async step(ms){this.now+=ms;const due=[...this.jobs].filter(([,v])=>v.at<=this.now);for(const [id,job]of due){if(this.jobs.delete(id))job.fn();}for(let i=0;i<8;i++)await Promise.resolve();}
}
function fixture(options={}){
 const clock=new Clock(),state={active:true,ready:true,busy:false,hidden:false,calls:0,releases:0,selected:0};
 const engine=new AutomaticCapture({active:()=>state.active,ready:()=>state.ready,busy:()=>state.busy,hidden:()=>state.hidden,capture:async()=>frame(++state.calls),release:()=>state.releases++,onSelected:()=>state.selected++,now:()=>clock.now,schedule:(fn,ms)=>clock.schedule(fn,ms),unschedule:id=>clock.clear(id),...options});return {clock,state,engine};
}
(async()=>{
await test('two-second bins, strict higher score and earlier ties',()=>{
 const s=new IntervalSelection();s.offer(frame('early',8),0);s.offer(frame('tie',8),.5);s.offer(frame('lower',3),1.5);
 const selected=s.offer(frame('boundary',4),2);assert.equal(selected.id,'early');assert.equal(selected.intervalStartSeconds,0);assert.equal(selected.intervalEndSeconds,2);assert.equal(s.current.id,'boundary');
 s.offer(frame('better',9),2.7);assert.equal(s.advance(4).id,'better');
});
await test('variable timing skips empty bins; partial current dropped on clear',()=>{
 const s=new IntervalSelection(1);s.offer(frame('a'),.1);assert.equal(s.offer(frame('b'),8.9).id,'a');assert.equal(s.selectedCount,1);assert.equal(s.current.intervalIndex,8);s.clear();assert.equal(s.latest,null);assert.equal(s.current,null);
 assert.throws(()=>s.offer(frame('bad'),NaN));assert.throws(()=>new IntervalSelection(0));assert.throws(()=>new IntervalSelection(31));
});
await test('quality measurements and 64-bit right-neighbour convention',()=>{
 const flat=new Float64Array(32*16).fill(128),sharp=Float64Array.from(flat,(_,i)=>i%2?255:0);
 assert.equal(quality(flat,32,16).sharpness,0);assert.equal(quality(flat,32,16).brightness,128);assert(quality(sharp,32,16).sharpness>0);
 assert.equal(dhash(Float64Array.from({length:72},(_,i)=>8-i%9)),'ffffffffffffffff');assert.equal(dhash(Float64Array.from({length:72},(_,i)=>i%9)),'0000000000000000');
});
await test('capture and measurement dimensions bounded; invalid dimensions unavailable',()=>{
 assert.equal(dimensions(0,720,1600,1600),null);assert.equal(dimensions(NaN,720,1600,1600),null);
 assert.deepEqual(dimensions(4000,3000,1600,1600),{width:1600,height:1200});assert.deepEqual(dimensions(720,1280,640,960),{width:540,height:960});assert.deepEqual(dimensions(320,180,640,960),{width:320,height:180});
});
await test('bounded candidates over 10,000 samples; no history array',()=>{
 const s=new IntervalSelection();for(let i=0;i<10000;i++){s.offer(frame(i,i%7),i*.5);assert(s.current);assert(!Array.isArray(s.current));}
 assert(s.latest);assert.equal(Object.keys(s).filter(k=>Array.isArray(s[k])).length,0);s.clear();assert.equal(s.current,null);assert.equal(s.latest,null);
});
await test('off default, repeated enable/disable and two-Hz single timer',async()=>{
 const {engine,clock,state}=fixture();assert.equal(engine.enabled,false);engine.enable();engine.enable();await clock.step(0);assert.equal(state.calls,1);
 await clock.step(250);assert.equal(state.calls,1);await clock.step(250);assert.equal(state.calls,2);assert(clock.peak<=1);
 engine.disable();engine.disable();await clock.step(10000);assert.equal(state.calls,2);assert.equal(clock.jobs.size,0);assert.equal(engine.latest,null);
});
await test('frequent video-ready updates do not exceed two samples per second',async()=>{
 let resolve;let calls=0;const pending=new Promise(r=>resolve=r);const {engine,clock}=fixture({capture:async()=>{calls++;if(calls===1)await pending;return frame(calls);}});
 engine.enable();await clock.step(0);await clock.step(100);engine.sync();resolve();await clock.step(0);assert.equal(calls,1);await clock.step(399);engine.sync();await clock.step(0);assert.equal(calls,1);await clock.step(1);assert.equal(calls,2);
});
await test('a cancelled timer delivered late cannot detach a new run timer',async()=>{
 const {engine,clock,state}=fixture();engine.enable();const stale=[...clock.jobs.values()][0].fn;engine.disable();engine.enable();const currentTimer=engine.timer;stale();assert.equal(engine.timer,currentTimer);assert.equal(clock.jobs.size,1);await clock.step(0);assert.equal(state.calls,1);engine.disable();stale();assert.equal(clock.jobs.size,0);
});
await test('manual priority drops partial candidate and resumes without missed-work bursts',async()=>{
 const {engine,clock,state}=fixture();engine.enable();await clock.step(0);state.busy=true;engine.sync();assert.equal(engine.state,'manual');assert.equal(engine.selection.current,null);await clock.step(5000);assert.equal(state.calls,1);
 state.busy=false;engine.sync();await clock.step(0);assert.equal(state.calls,2);assert.equal(engine.selection.current.intervalIndex,2);assert.equal(clock.jobs.size,1);
});
await test('hidden pause/return and unavailable frame readiness',async()=>{
 const {engine,clock,state}=fixture();state.ready=false;assert.equal(engine.enable(),false);assert.equal(state.calls,0);
 state.ready=true;engine.enable();await clock.step(0);state.hidden=true;engine.sync();await clock.step(2000);assert.equal(state.calls,1);assert.equal(engine.state,'hidden');
 state.hidden=false;engine.sync();await clock.step(0);assert.equal(state.calls,2);state.ready=false;engine.sync();assert.equal(engine.state,'waiting');assert.equal(engine.selection.current,null);
});
await test('slow capture: one in-flight job even across repeated disable/enable; stale reply ignored',async()=>{
 let release;let calls=0,active=0,peak=0;const pending=new Promise(r=>release=r);
 const {engine,clock}=fixture({capture:async()=>{calls++;active++;peak=Math.max(peak,active);await pending;active--;return frame(calls);}});
 engine.enable();await clock.step(0);for(let i=0;i<8;i++){engine.disable();engine.enable();await clock.step(500);}assert.equal(calls,1);assert.equal(engine.samples,0);
 engine.disable();release();await clock.step(0);assert.equal(engine.latest,null);assert.equal(engine.selection.current,null);assert.equal(clock.jobs.size,0);assert.equal(peak,1);
});
await test('camera Stop clears buffers, cannot resume without explicit enable',async()=>{
 const {engine,clock,state}=fixture();engine.enable();await clock.step(0);state.active=false;engine.sync();assert.equal(engine.enabled,false);assert(state.releases>0);state.active=true;engine.sync();await clock.step(4000);assert.equal(state.calls,1);
});
await test('selected event consumer can start manual work before next sample',async()=>{
 let state;const f=fixture({onSelected:()=>{state.busy=true;f.engine.sync();}});state=f.state;f.engine.enable();await f.clock.step(0);await f.clock.step(2000);assert.equal(state.calls,1);assert.equal(f.engine.state,'manual');
});
await test('capture failure disables and releases; selection never calls network or persistence',async()=>{
 const originalFetch=global.fetch;global.fetch=()=>{throw Error('Unexpected network');};
 try{const {engine,clock,state}=fixture({capture:async()=>{throw Error('controlled');}});engine.enable();await clock.step(0);assert.equal(engine.state,'error');assert.equal(engine.enabled,false);assert(state.releases>0);assert.equal(clock.jobs.size,0);}finally{global.fetch=originalFetch;}
});
console.log('Passed '+passed+' focused component tests (clock/capture doubles).');
})().catch(e=>{console.error(e);process.exitCode=1;});
