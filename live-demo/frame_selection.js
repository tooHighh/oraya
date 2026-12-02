/* Temporary frame measurements and bounded selection. No network or persistence. */
(function(root){
'use strict';
const LIMITS=Object.freeze({sampleMs:500,minimumYieldMs:16,intervalSeconds:2,minIntervalSeconds:.5,maxIntervalSeconds:30,captureSide:1600,measurementWidth:640,measurementHeight:960,maxImageBytes:2*1024*1024});
function dimensions(width,height,maxWidth,maxHeight){
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<=0||height<=0)return null;
 const scale=Math.min(1,maxWidth/width,maxHeight/height);
 return {width:Math.max(1,Math.round(width*scale)),height:Math.max(1,Math.round(height*scale))};
}
function grayscale(rgba){
 const gray=new Float64Array(rgba.length/4);
 for(let i=0;i<gray.length;i++)gray[i]=Math.round(.299*rgba[i*4]+.587*rgba[i*4+1]+.114*rgba[i*4+2]);
 return gray;
}
function quality(gray,width,height){
 if(width<1||height<1||gray.length!==width*height)throw Error('dimensions');
 // Four-neighbour ksize=1 Laplacian, population variance, Float64 arithmetic.
 // Reflect-101 at edges, like OpenCV's default border handling.
 let sum=0,squares=0,brightness=0;
 const reflect=(i,n)=>n===1?0:i<0?1:i>=n?n-2:i;
 for(let y=0;y<height;y++)for(let x=0;x<width;x++){
  const c=gray[y*width+x];brightness+=c;
  const lap=gray[y*width+reflect(x-1,width)]+gray[y*width+reflect(x+1,width)]+gray[reflect(y-1,height)*width+x]+gray[reflect(y+1,height)*width+x]-4*c;
  sum+=lap;squares+=lap*lap;
 }
 const count=gray.length,mean=sum/count;
 return {sharpness:Math.max(0,squares/count-mean*mean),brightness:brightness/count};
}
function dhash(gray9x8){
 if(gray9x8.length!==72)throw Error('hash_dimensions');
 let bits=0n;for(let y=0;y<8;y++)for(let x=0;x<8;x++)bits=(bits<<1n)|BigInt(gray9x8[y*9+x]>gray9x8[y*9+x+1]);
 return bits.toString(16).padStart(16,'0');
}
class IntervalSelection{
 constructor(intervalSeconds=LIMITS.intervalSeconds){
  if(!Number.isFinite(intervalSeconds)||intervalSeconds<LIMITS.minIntervalSeconds||intervalSeconds>LIMITS.maxIntervalSeconds)throw Error('interval');
  this.intervalSeconds=intervalSeconds;this.current=null;this.latest=null;this.lastTime=-Infinity;this.selectedCount=0;
 }
 advance(time){
  if(!Number.isFinite(time)||time<0||time<this.lastTime)throw Error('timestamp');
  this.lastTime=time;
  if(this.current && Math.floor(time/this.intervalSeconds)>this.current.intervalIndex){
   const selected=Object.freeze({...this.current,selectionIndex:++this.selectedCount});
   this.current=null;this.latest=selected;return selected;
  }return null;
 }
 offer(frame,time){
  if(!frame||!Number.isFinite(frame.sharpness)||frame.sharpness<0||!Number.isFinite(frame.brightness)||frame.brightness<0||frame.brightness>255)throw Error('measurements');
  const selected=this.advance(time),index=Math.floor(time/this.intervalSeconds);
  if(!this.current||frame.sharpness>this.current.sharpness)this.current=Object.freeze({...frame,elapsedSeconds:time,intervalIndex:index,intervalStartSeconds:index*this.intervalSeconds,intervalEndSeconds:(index+1)*this.intervalSeconds});
  return selected;
 }
 discardCurrent(){this.current=null;}
 clear(){this.current=null;this.latest=null;this.selectedCount=0;this.lastTime=-Infinity;}
}
class CanvasCapture{
 constructor(video,protect){this.video=video;this.protect=protect;this.full=null;this.measurement=null;this.hash=null;}
 canvas(name){return this[name]||(this[name]=document.createElement('canvas'));}
 async capture(){
  const size=dimensions(this.video.videoWidth,this.video.videoHeight,LIMITS.captureSide,LIMITS.captureSide);
  if(!size)throw Error('unavailable_frame');
  const full=this.canvas('full');full.width=size.width;full.height=size.height;
  const drawing=full.getContext('2d');if(!drawing)throw Error('canvas');
  const capturedAt=new Date().toISOString();drawing.drawImage(this.video,0,0,size.width,size.height);
  const m=dimensions(size.width,size.height,LIMITS.measurementWidth,LIMITS.measurementHeight),measurement=this.canvas('measurement');measurement.width=m.width;measurement.height=m.height;
  const context=measurement.getContext('2d',{willReadFrequently:true});if(!context)throw Error('canvas');
  context.imageSmoothingEnabled=true;context.imageSmoothingQuality='high';context.drawImage(full,0,0,m.width,m.height);
  const pixels=context.getImageData(0,0,m.width,m.height),gray=grayscale(pixels.data),scores=quality(gray,m.width,m.height);
  // Reuse the gray measurement copy for the 9x8 hash, preserving the color capture.
  for(let i=0;i<gray.length;i++)pixels.data[i*4]=pixels.data[i*4+1]=pixels.data[i*4+2]=gray[i];
  context.putImageData(pixels,0,0);
  const hash=this.canvas('hash');hash.width=9;hash.height=8;const hc=hash.getContext('2d',{willReadFrequently:true});if(!hc)throw Error('canvas');
  hc.imageSmoothingEnabled=true;hc.imageSmoothingQuality='high';hc.drawImage(measurement,0,0,9,8);const hashValue=dhash(grayscale(hc.getImageData(0,0,9,8).data));
  await this.protect(full);
  const image=await new Promise(resolve=>full.toBlob(resolve,'image/jpeg',.9));
  if(!image||!image.size||image.size>LIMITS.maxImageBytes||image.type!=='image/jpeg')throw Error('encoding');
  return {...size,...scores,capturedAt,captureTimeSource:'browser_clock_untrusted',measurementWidth:m.width,measurementHeight:m.height,dhash:hashValue,image};
 }
 release(){for(const name of ['full','measurement','hash']){if(this[name])this[name].width=this[name].height=0;this[name]=null;}}
}
class AutomaticCapture{
 constructor({capture,release=()=>{},active=()=>false,ready=()=>false,busy=()=>false,hidden=()=>false,session=()=>null,onState=()=>{},onSelected=()=>{},now=()=>performance.now(),schedule=(f,ms)=>setTimeout(f,ms),unschedule=id=>clearTimeout(id),intervalSeconds=LIMITS.intervalSeconds}){
  Object.assign(this,{capture,release,active,ready,busy,hidden,session,onState,onSelected,now,schedule,unschedule});
  this.selection=new IntervalSelection(intervalSeconds);this.enabled=false;this.state='off';this.generation=0;this.timer=null;this.inFlight=false;this.samples=0;this.origin=0;this.nextSampleAt=0;this.runId=null;
 }
 get latest(){return this.selection.latest;}
 report(state){const changed=this.state!==state;this.state=state;this.onState({state,changed,enabled:this.enabled,samples:this.samples,selected:this.selection.selectedCount});}
 enable(){
  if(this.enabled){this.sync();return true;}
  if(!this.active()||!this.ready()||this.hidden()){this.report('need_camera');return false;}
  this.enabled=true;++this.generation;this.origin=this.now();this.nextSampleAt=this.origin;this.runId=globalThis.crypto?.randomUUID?.()||String(this.origin);this.samples=0;this.selection.clear();this.sync();return true;
 }
 disable(state='off'){
  this.enabled=false;++this.generation;if(this.timer!==null)this.unschedule(this.timer);this.timer=null;
  this.selection.clear();this.samples=0;this.runId=null;this.release();this.report(state);
 }
 pause(state){
  if(this.state!==state){++this.generation;this.selection.discardCurrent();if(this.timer!==null)this.unschedule(this.timer);this.timer=null;}
  this.report(state);
 }
 sync(){
  if(!this.enabled)return;
  if(!this.active()){this.disable();return;}
  if(this.hidden()){this.pause('hidden');return;}
  if(this.busy()){this.pause('manual');return;}
  if(!this.ready()){this.pause('waiting');return;}
  this.report('selecting');this.queue(Math.max(0,this.nextSampleAt-this.now()));
 }
 queue(delay){
  if(this.enabled&&this.state==='selecting'&&this.timer===null){
   const generation=this.generation;
   const timer=this.schedule(()=>{if(generation!==this.generation||this.timer!==timer)return;this.timer=null;this.tick(generation);},delay);
   this.timer=timer;
  }
 }
 publish(record){if(record){const result=Object.freeze({...record,runId:this.runId,cameraSession:this.session()});this.selection.latest=result;this.onSelected(result);}}
 async tick(generation){
  if(!this.enabled||generation!==this.generation)return;
  if(!this.active()||this.hidden()||this.busy()||!this.ready()){this.sync();return;}
  if(this.inFlight){this.queue(LIMITS.sampleMs);return;}
  const started=this.now();
  if(started<this.nextSampleAt){this.queue(this.nextSampleAt-started);return;}
  const time=(started-this.origin)/1000;
  this.publish(this.selection.advance(time));
  if(!this.enabled||generation!==this.generation)return;
  if(this.busy()||this.hidden()||!this.ready()){this.sync();return;}
  this.nextSampleAt=started+LIMITS.sampleMs;this.inFlight=true;
  try{
   const frame=await this.capture();
   if(!this.enabled||generation!==this.generation)return;
   if(!this.active()||this.hidden()||this.busy()||!this.ready()){this.sync();return;}
   this.selection.offer(frame,time);++this.samples;this.report('selecting');
  }catch{
   if(this.enabled&&generation===this.generation)this.disable('error');
  }finally{
   this.inFlight=false;
   if(this.enabled&&generation===this.generation&&this.state==='selecting')this.queue(Math.max(LIMITS.minimumYieldMs,this.nextSampleAt-this.now()));
  }
 }
}
const exports={LIMITS,dimensions,grayscale,quality,dhash,IntervalSelection,CanvasCapture,AutomaticCapture};
if(typeof module==='object'&&module.exports)module.exports=exports;else root.OrayaFrameSelection=exports;
})(globalThis);
