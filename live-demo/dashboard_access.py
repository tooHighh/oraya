"""Transient dashboard sharing. Room membership alone never authorizes history.
No credentials, database connection, model or filesystem writes on import.
Lock order: room -> dashboard -> memory state; database work runs outside room locks.
"""
import hashlib,json,math,threading,time
from collections import deque
from contextlib import contextmanager
from io import BytesIO
from uuid import uuid4
from live_memory import MemoryFailure,utc,iso,now
from PIL import Image

QUESTIONS_LIMIT = 10
QUESTIONS_TTL = 30 * 60
QUESTION_FRAME_TTL = 2 * 60

def question_preview(image, expected_hash):
 if not isinstance(image,bytes) or not 0<len(image)<=2*1024*1024:return None
 if hashlib.sha256(image).hexdigest()!=expected_hash:return None
 try:
  with Image.open(BytesIO(image)) as photo:
   w,h=photo.size
   if photo.format not in ('JPEG','PNG') or not 0<w<=4096 or not 0<h<=4096 or w*h>4000000 or getattr(photo,'n_frames',1)!=1:return None
   photo.load();photo.thumbnail((320,320))
   output=BytesIO();photo.convert('RGB').save(output,'JPEG',quality=75)
   preview=output.getvalue()
   return preview if len(preview)<=96*1024 else None
 except (ValueError,OSError,Image.DecompressionBombError):
  return None

class DashboardError(Exception):
 def __init__(self,status=403,code='dashboard_permission',message='Dashboard access requires phone approval.'):
  self.status,self.code,self.message=status,code,message;super().__init__(message)

def error(status,code,message):return DashboardError(status,code,message)
def text(value,limit):
 if not isinstance(value,str) or len(value.encode('utf-8'))>limit:raise error(400,'dashboard_input','Dashboard text exceeds its limit.')
 return value
def timestamp(value):
 if value is not None:utc(value)
 return value
def digest(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()

class DashboardAccess:
 def __init__(self,room,memory,clock=time.monotonic):
  self.room=room;self.memory=lambda:memory() if callable(memory) else memory;self.clock=clock;self.lock=threading.RLock()
  self.pair=None;self.reference=None;self.revision=0;self.history_epoch=0;self.saved_revision=0;self.history=False;self.activity_allowed=False;self.scope=None;self.native_share_grant=None
  self.questions=deque(maxlen=QUESTIONS_LIMIT);self.question_frames={}
  self.auto_history_used=False
  self.latest=None;self.activity=None;self.visual_receipt=None;self.history_receipt=None;self.received=0;self.sequence=0;self.last_publish=-math.inf;self.busy=False;self.last_history=-math.inf;self.last_image=-math.inf;self.history_error=None
 def sync(self):
  # Called only with room.lock and self.lock. Exactly one pair, no accumulating queues.
  self.room.expire();pair=tuple(self.room.clients.get(role,{}).get('id') for role in ('phone','viewer'))
  if pair!=self.pair:
   self.auto_history_used=False
   self.pair=pair;self.reference=str(uuid4()) if all(pair) else None;self.revision+=1;self.history_epoch+=1;self.saved_revision+=1
   self.clear_questions()
   self.history=False;self.activity_allowed=False;self.scope=None;self.native_share_grant=None;self.latest=None;self.activity=None;self.visual_receipt=None;self.history_receipt=None;self.sequence=0;self.received=0;self.last_publish=-math.inf;self.history_error=None
  return pair
 def disconnect(self,client):
  with self.lock:
   if self.pair and client in self.pair:
    self.clear_questions()
    self.revision+=1;self.history_epoch+=1;self.history=False;self.activity_allowed=False;self.scope=None;self.native_share_grant=None;self.activity=None;self.latest=None;self.visual_receipt=None;self.history_receipt=None
 def stop_native_share(self,client,share):
  with self.lock:
   if self.pair and client==self.pair[0] and share==self.native_share_grant:
    self.clear_questions()
    self.history=False;self.activity_allowed=False;self.native_share_grant=None;self.scope=None;self.activity=None;self.visual_receipt=None;self.history_receipt=None;self.revision+=1;self.history_epoch+=1

 def memory_state(self,phone):
  m=self.memory();s=m.states.get(phone)
  if m.store is None:return s,'unavailable',None
  if s is None:return None,'disabled',None
  remaining=(s.expires-m.store.wall_clock()).total_seconds() if s.expires else 0
  if phone in m.revoked or remaining<=0:return s,'expired',0
  if s.clearing:return s,'clearing',remaining
  return s,'enabled' if s.enabled else 'disabled',remaining
 def snapshot(self,client):
  with self.room.lock,self.lock:
   role,_=self.room.client(client);phone,viewer=self.sync();s,memory_status,remaining=self.memory_state(phone)
   native=self.room.clients.get('phone',{})
   laptop=self.room.clients.get('viewer',{})
   if (not self.auto_history_used and not self.history and native.get('native')
       and native.get('auto_viewer_history') and laptop.get('local_viewer')
       and s is not None and memory_status in ('enabled','disabled')):
    self.history=True;self.scope=s.scope;self.revision+=1;self.auto_history_used=True
   if self.history and (s is None or self.scope!=s.scope or memory_status in ('expired','clearing','unavailable')):
    self.history=False;self.revision+=1;self.history_epoch+=1
   if memory_status in ('expired','clearing','unavailable'):
    self.drop_history_answers()
   self.prune_questions()
   questions=[dict(entry,has_question_frame=entry['request_id'] in self.question_frames)
              for _,entry in self.questions] if role=='viewer' and self.activity_allowed else []
   native_camera=None
   if native.get('native'):
    frame=native.get('latest_frame')
    native_camera='off' if not native.get('share_id') else 'ready' if frame and self.room.clock()-frame['seen']<=3 else 'waiting'
   fresh=bool(self.latest is not None and self.clock()-self.received<=8 and phone)
   activity=self.activity if role=='viewer' and self.activity_allowed and fresh else None
   if native_camera is not None and questions:activity=questions[0]
   return {'viewer_reference':self.reference,'viewer_present':bool(viewer),'phone_present':bool(phone),'revision':self.revision,'history_epoch':self.history_epoch,'saved_revision':self.saved_revision,
     'history_allowed':self.history,'activity_allowed':self.activity_allowed,'memory':memory_status,'expires_in_seconds':remaining,
     'reported_at':iso(now()) if not fresh else self.latest['received_at'],'fresh':fresh,
     'application':self.latest['status'] if fresh else None,'native_camera':native_camera,'activity':activity,'questions':questions}
 def control(self,client,data,credential=None):
  fields={'viewer_reference','history','activity'}
  if set(data) not in (fields,fields|{'during_native_share'}) or type(data['history']) is not bool or type(data['activity']) is not bool or type(data.get('during_native_share',False)) is not bool:raise error(400,'dashboard_input','Invalid dashboard approval.')
  with self.room.lock,self.lock:
   role,_=self.room.client(client);phone,viewer=self.sync()
   if role!='phone' or not viewer or data['viewer_reference']!=self.reference:raise error(403,'dashboard_viewer','This viewer connection changed. Review the connected viewer again.')
   state=None;share=None
   if data.get('during_native_share'):
    session=self.room.clients['phone']
    share=session.get('share_id') if session['native'] else None
    if not share and (data['history'] or data['activity']):raise error(403,'dashboard_viewer','Start native camera sharing before approving this viewer.')
   if data['history']:
    m=self.memory();m.available();state=m.check_credential(client,credential)
    if state.clearing:raise error(409,'dashboard_history','History is being cleared.')
   self.auto_history_used=True
   if not data['history']:self.room.clients['phone']['auto_viewer_history']=False
   self.revision+=1;self.history=data['history'];self.activity_allowed=data['activity'];self.scope=state.scope if state else None;self.native_share_grant=share if state or self.activity_allowed else None;self.activity=None
   self.question_frames.clear()
   if not self.activity_allowed:
    self.clear_questions();self.visual_receipt=None;self.history_receipt=None
   return self.snapshot(client)
 def release(self,client,reference=None,*,reset_auto=False):
  with self.room.lock,self.lock:
   self.room.client(client);self.sync()
   if client not in self.pair:raise error(403,'dashboard_permission','Dashboard session changed.')
   if reference is None or reference==self.reference:
    self.auto_history_used=not reset_auto
    if not reset_auto and client==self.pair[0]:self.room.clients['phone']['auto_viewer_history']=False
    self.clear_questions()
    self.history=False;self.activity_allowed=False;self.scope=None;self.native_share_grant=None;self.activity=None;self.visual_receipt=None;self.history_receipt=None;self.revision+=1
   return {'status':'revoked','revision':self.revision}
 def history_changed(self,client,cleared=False):
  with self.room.lock,self.lock:
   phone,_=self.sync()
   if phone==client:
    self.saved_revision+=1
    if cleared:
     self.history_epoch+=1
     self.drop_history_answers()
 def drop_history_answers(self):
  self.history_receipt=None
  if self.activity and self.activity['kind'] in ('recalled','history_generated'):self.activity=None
  if any(entry['kind']=='history_generated' for _,entry in self.questions):
   self.questions=deque(((expires,entry) for expires,entry in self.questions if entry['kind']!='history_generated'),maxlen=QUESTIONS_LIMIT)
 def revoke_history_answers(self,client):
  with self.room.lock,self.lock:
   phone,_=self.sync()
   if phone==client:
    self.history_epoch+=1
    self.drop_history_answers()
 def clear_questions(self):
  self.questions.clear()
  self.question_frames.clear()

 def prune_questions(self):
  with self.lock:
   now_value=self.clock()
   while self.questions and self.questions[-1][0]<=now_value:self.questions.pop()
   visible_ids={entry['request_id'] for _,entry in self.questions}
   self.question_frames={identity:value for identity,value in self.question_frames.items()
                         if identity in visible_ids and value[0]>now_value}
 def activity_grant(self,client):
  with self.room.lock,self.lock:
   phone,viewer=self.sync()
   if phone==client and viewer and self.activity_allowed:
    return self.reference,self.revision,self.history_epoch,iso(now())
  return None
 def record_question_answer(self,client,result,question,grant,kind,frame=None):
  if grant is None or kind not in ('visual','history_generated'):return
  status={'answered':'completed','insufficient_evidence':'insufficient',
          'conflicting_evidence':'insufficient','unsupported_request':'unsupported'}.get(result.get('status'))
  if status is None:return
  capture=result.get('capture_reference',{})
  request_id=result.get('request_id') or capture.get('request_id')
  answer=result.get('answer','') if status=='completed' else ''
  if not request_id or not isinstance(answer,str) or len(answer.encode('utf-8'))>4096:return
  provenance=result.get('provenance',{})
  citations=result.get('citations',[])
  references=[{'observation':entry['observation'],'captured_at':entry['captured_at']}
    for entry in result.get('references',[]) if entry['observation'] in citations]
  preview=question_preview(frame,capture.get('image_sha256')) if kind=='visual' and status in ('completed','insufficient') and frame is not None else None
  with self.room.lock,self.lock:
   phone,viewer=self.sync()
   if phone!=client or not viewer or not self.activity_allowed or grant[:3]!=(self.reference,self.revision,self.history_epoch):return
   if kind=='history_generated' and self.memory_state(phone)[1] in ('expired','clearing','unavailable'):return
   if any(entry['request_id']==request_id for _,entry in self.questions):return
   entry={'kind':kind,'status':status,'question':question,'answer':answer,'request_id':request_id,
          'submitted_at':grant[3],'captured_at':capture.get('captured_at'),'receipt_at':iso(now()),
          'provenance':{k:provenance.get(k) for k in ('provider','model','real_inference','test_double','external')},
          'references':references,'citations':[entry['observation'] for entry in references]}
   self.questions.appendleft((self.clock()+QUESTIONS_TTL,entry))
   if preview and self.active_native_share():
    self.question_frames[request_id]=(self.clock()+QUESTION_FRAME_TTL,preview)
    self.prune_questions()

 def active_native_share(self):
  phone=self.room.clients.get('phone',{})
  return self.native_share_grant and phone.get('native') and phone.get('share_id')==self.native_share_grant

 def question_image(self,client,data):
  if set(data)!={'revision','request_id'} or not isinstance(data['request_id'],str) or len(data['request_id'])!=36:
   raise error(400,'dashboard_input','Invalid question-image request.')
  with self.room.lock,self.lock:
   role,_=self.room.client(client)
   self.sync()
   if role!='viewer' or not self.activity_allowed or not self.active_native_share() or type(data['revision']) is not int or data['revision']!=self.revision:
    raise DashboardError()
   self.prune_questions()
   frame=self.question_frames.get(data['request_id'])
   if frame is None:raise error(410,'dashboard_image_expired','This question frame has expired.')
   now_value=self.clock()
   if self.busy or now_value-self.last_image<.25:
    raise error(429,'dashboard_busy','Wait for the current dashboard request to finish.')
   self.last_image=now_value
   return frame[1],'image/jpeg'
 def record_visual(self,client,result,question):
  with self.room.lock,self.lock:
   phone,_=self.sync()
   if phone==client:
    ref=result.get('capture_reference',{});p=result.get('provenance',{})
    self.visual_receipt={'request_id':ref.get('request_id'),'question_hash':digest(question),'answer_hash':digest(result.get('answer','')),'status':result.get('status'),'provenance':{k:p.get(k) for k in ('provider','model','real_inference','test_double','external')},'captured_at':ref.get('captured_at')}
 def publish(self,client,data):
  if set(data)!={'sequence','revision','history_epoch','status','activity'} or type(data['sequence']) is not int:raise error(400,'dashboard_input','Invalid dashboard update.')
  status=data['status']
  if not isinstance(status,dict) or set(status)!={'camera','automatic','manual','memory','captured_at','result_at','processed','empty','dropped'}:raise error(400,'dashboard_input','Invalid dashboard state.')
  if status['camera'] not in ('off','starting','ready','waiting') or status['automatic'] not in ('off','idle','selecting','processing','paused','waiting','completed','empty','error') or status['manual'] not in ('idle','processing','completed','empty','error','cancelled') or status['memory'] not in ('enabled','disabled','unavailable','error'):raise error(400,'dashboard_input','Unknown dashboard state.')
  for key in ('processed','empty','dropped'):
   if type(status[key]) is not int or not 0<=status[key]<=2**53-1:raise error(400,'dashboard_input','Invalid dashboard count.')
  timestamp(status['captured_at']);timestamp(status['result_at'])
  activity=data['activity']
  if activity is not None:
   if not isinstance(activity,dict) or set(activity)!={'kind','status','question','answer','submitted_at','captured_at','receipt_at','request_id'}:raise error(400,'dashboard_input','Invalid shared activity.')
   if activity['kind'] not in ('ocr','recalled','visual','history_generated','unsupported') or activity['status'] not in ('processing','completed','empty','error','cancelled','unavailable','unsupported','insufficient','no_match','no_history','matches'):raise error(400,'dashboard_input','Invalid activity status.')
   if len(text(activity['question'],2000))>500:raise error(400,'dashboard_input','Question limit is 500 characters.')
   text(activity['answer'],16384)
   for key in ('submitted_at','captured_at','receipt_at'):timestamp(activity[key])
   if activity['request_id'] is not None:text(activity['request_id'],100)
  with self.room.lock,self.lock:
   role,_=self.room.client(client);phone,viewer=self.sync()
   if role!='phone':raise error(403,'dashboard_permission','Only the phone can publish its state.')
   if data['revision']!=self.revision:raise error(409,'dashboard_changed','Dashboard approval changed.')
   if activity is not None and not self.activity_allowed:raise error(403,'dashboard_permission','Question and answer sharing is off.')
   if activity is not None and activity['kind'] in ('recalled','history_generated') and data['history_epoch']!=self.history_epoch:raise error(409,'dashboard_changed','History changed; stale activity was discarded.')
   if not 0<data['sequence']<=2**53-1 or data['sequence']<=self.sequence:raise error(409,'dashboard_sequence','Old dashboard update discarded.')
   if self.clock()-self.last_publish<.75:raise error(429,'dashboard_rate','Dashboard updates are limited to once per second.')
   self.last_publish=self.clock();self.sequence=data['sequence'];self.received=self.clock();self.latest={'status':dict(status),'received_at':iso(now())}
   if activity is not None:
    activity=dict(activity)
    if activity['kind']=='visual':
     receipt=self.visual_receipt
     if not receipt or receipt['request_id']!=activity['request_id'] or receipt['question_hash']!=digest(activity['question']) or receipt['answer_hash']!=digest(activity['answer']):
      activity.update(answer='',provenance={'provider':'unverified','model':None,'real_inference':False,'test_double':False,'external':False})
      if activity['status'] in ('completed','insufficient','empty'):activity['status']='unavailable'
     else:
      activity['provenance']=receipt['provenance'];activity['captured_at']=receipt['captured_at']
      if receipt['status']!='answered':activity['answer']='';activity['status']={'provider_unavailable':'unavailable','processing_error':'error','insufficient_evidence':'insufficient','unsupported_request':'unsupported'}.get(receipt['status'],'error')
    if activity['kind']=='history_generated':
     receipt=self.history_receipt
     if not receipt or receipt['request_id']!=activity['request_id'] or receipt['question_hash']!=digest(activity['question']) or receipt['answer_hash']!=digest(activity['answer']):
      activity.update(answer='',provenance={'provider':'unverified','model':None,'real_inference':False,'test_double':False,'external':False})
      if activity['status'] in ('completed','insufficient','empty'):activity['status']='unavailable'
     else:activity.update(provenance=receipt['provenance'],references=receipt['references'],citations=receipt['citations'])
    if activity['kind'] in ('recalled','history_generated') and self.memory_state(phone)[1] in ('expired','clearing','unavailable'):activity=None
   self.activity=activity
   return {'status':'updated'}
 def record_history(self,client,result,question):
  with self.room.lock,self.lock:
   phone,_=self.sync()
   if phone==client:
    self.history_receipt={'request_id':result['request_id'],'question_hash':digest(question),'answer_hash':digest(result['answer']),'provenance':result['provenance'],'references':result['references'],'citations':result['citations']}
 def permit(self,client,revision):
  with self.room.lock,self.lock:
   role,_=self.room.client(client);phone,viewer=self.sync();self.snapshot(client)
   if role!='viewer' or not self.history or type(revision) is not int or revision!=self.revision or self.scope is None:raise DashboardError()
   s=self.memory().states.get(phone)
   return (phone,viewer,self.revision,self.history_epoch,s,self.scope)
 def check(self,client,permit):
  current=self.permit(client,permit[2])
  if current!=permit:raise error(409,'dashboard_changed','History or dashboard permission changed.')
  return current
 @contextmanager
 def operation(self,client,data,image=False):
  permit=self.permit(client,data.get('revision'))
  with self.lock:
   now_value=self.clock();last=self.last_image if image else self.last_history
   if self.busy or now_value-last<(.25 if image else 1):raise error(429,'dashboard_busy','Wait for the current dashboard request to finish.')
   self.busy=True
   if image:self.last_image=now_value
   else:self.last_history=now_value
  try:yield permit
  finally:
   with self.lock:self.busy=False
 def history_page(self,client,data):
  if set(data)!={'revision','keyword','start','end','anchor','cursor'}:raise error(400,'dashboard_input','Invalid history filters.')
  with self.operation(client,data) as permit:
   m=self.memory();phone=permit[0];s=permit[4];deadline=self.clock()+15
   page=m.retrieve(phone,'search',**{k:data[k] for k in ('keyword','start','end','anchor','cursor')})
   with s.operations:
    for row in page['entries']:
     if self.clock()>deadline:raise error(504,'dashboard_timeout','Dashboard history timed out.')
     asset=m.store.dashboard_asset(s.scope,row['observation_identity'])
     row.update(capture_source=asset['capture_source'],thumbnail_available=asset['available'])
    self.check(client,permit)
   with self.lock:self.history_error=False
   page.update(revision=permit[2],history_epoch=permit[3]);return page
 def semantic_page(self,client,data,service):
  if set(data)!={'revision','query','start','end','anchor','cursor'}:raise error(400,'dashboard_input','Invalid semantic filters.')
  with self.operation(client,data) as permit:
   page=service.search(permit[0],**{k:data[k] for k in ('query','start','end','anchor','cursor')},extra_guard=lambda:self.check(client,permit))
   for row in page['entries']:
    asset=self.memory().store.dashboard_asset(permit[5],row['observation_identity']);row['thumbnail_available']=asset['available']
   self.check(client,permit);page.update(revision=permit[2],history_epoch=permit[3]);return page
 def image(self,client,data):
  if set(data)!={'revision','observation','kind'} or data['kind'] not in ('thumbnail','full'):raise error(400,'dashboard_input','Invalid saved-image request.')
  with self.operation(client,data,True) as permit:
   s=permit[4];m=self.memory()
   m.observation(permit[0],data['observation'])
   with s.operations:
    asset=m.store.dashboard_asset(s.scope,data['observation'],data['kind']);self.check(client,permit)
   return asset['bytes'],asset['mime']
