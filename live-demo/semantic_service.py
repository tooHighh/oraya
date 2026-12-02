"""Owner-first, bounded semantic indexing/retrieval; no generated answers/query storage."""
import json,math,threading,time
from contextlib import contextmanager
from semantic_contract import SemanticError,BATCH,PAGE,canonical,sha,normalized,validate_ranges
from semantic_backend import LocalEmbeddingBackend
from semantic_repository import SemanticRepository
from live_memory import MAX_OBSERVATIONS,history_query,utc,iso
from live_ocr import LiveOCRError
class SemanticService:
 def __init__(self,memory,room,priority,backend=None):
  self.memory=memory;self.room=room;self.priority=priority;self.backend=backend or LocalEmbeddingBackend();self.local=threading.local();self.gate=threading.Lock();self.failed={};self.last_error=None;self.suspended=False
  self.event=threading.Event();self.stopping=threading.Event();self.pending=None;self.pending_lock=threading.Lock();self.thread=None
 def m(self):return self.memory()
 def snapshot(self,client):
  self.m().available();s=self.m().state(client)
  with self.guard(client,s,s.generation):pass
  return s,s.generation
 @contextmanager
 def guard(self,client,s,generation):
  self.budget()
  with self.room.lock:
   self.room.authorize_phone(client)
   with s.guard:
    m=self.m()
    if m.states.get(client) is not s or client in m.revoked or s.generation!=generation or s.clearing or not s.expires or s.expires<=m.store.wall_clock():raise SemanticError('semantic_changed','Saved history expired or changed. Search/index again.',409)
    yield
 @contextmanager
 def commit_guard(self,client,s,generation):
  # Do not hold the signaling room lock over a potentially slow SQL commit.
  # Disconnect acknowledgement invalidates this same state guard; Clear changes
  # its generation before deleting rows, and the DB FK cascades derived vectors.
  self.budget()
  with self.room.lock:self.room.authorize_phone(client)
  with s.guard:
   m=self.m()
   if m.states.get(client) is not s or client in m.revoked or s.generation!=generation or s.clearing or not s.expires or s.expires<=m.store.wall_clock():raise SemanticError('semantic_changed','History changed during indexing.',409)
   yield
 @contextmanager
 def work(self):
  if not self.gate.acquire(False):raise SemanticError('semantic_busy','Semantic work is busy. Camera and OCR requests have priority.',429)
  self.local.deadline=time.monotonic()+45
  try:yield
  finally:
   del self.local.deadline;self.gate.release()
 def budget(self):
  if time.monotonic()>getattr(self.local,'deadline',math.inf):raise SemanticError('semantic_timeout','Semantic work exhausted its time budget. Index coverage remains incomplete.')
 def batch(self,client,s,generation,operation):
  self.budget()
  with self.guard(client,s,generation):pass
  try:
   with self.priority.automatic_job():result=operation()
  except LiveOCRError:raise SemanticError('semantic_busy','Camera/OCR work has priority. Retry semantic work later.',429) from None
  with self.guard(client,s,generation):pass
  return result
 def ready(self,client,s,generation):
  if not self.backend.describe()['available']:raise SemanticError('semantic_unavailable','No usable local embedding backend is installed/configured. Literal keyword/time search is unchanged.')
  if self.backend.identity is None:self.batch(client,s,generation,lambda:self.backend.prepare(''))
  return self.backend.identity
 def state(self,client,model=None,start=None,end=None):
  s,g=self.snapshot(client);repo=SemanticRepository(self.m().store,getattr(self.local,'deadline',None));rows=repo.candidates(s.scope,start,end)
  saved=repo.load(s.scope,model,rows) if model else {}
  eligible=sum(bool(r.get('semantic_text',r['raw_ocr_text']).strip()) for r in rows);indexed=len(saved)
  coverage={'observations':len(rows),'eligible':eligible,'indexed':indexed,'pending':eligible-indexed,'empty_skipped':len(rows)-eligible,'complete':indexed==eligible,'failed':sum((s.scope.session,r['observation_identity'],r['text_sha256'],model.key if model else '') in self.failed and r['observation_identity'] not in saved for r in rows)}
  return s,g,repo,rows,saved,coverage
 def describe(self,client):
  info=self.backend.describe();coverage=None
  # No index/model startup and no DB writes from a status request.
  if self.m().store is not None and info['available'] and self.backend.identity is not None:
   try:coverage=self.state(client,self.backend.identity)[-1]
   except Exception:pass
  return {'backend':info,'coverage':coverage,'index_error':self.last_error,'limits':{'observations_per_batch':2,'chunks_per_observation':128,'embedding_batch':BATCH,'page_size':PAGE},'notice':'Similarity ranks saved OCR and explicitly saved visual descriptions/object notes, not correctness. Irrelevant matches are possible; visual claims require evidence review.'}
 def index(self,client,retry=False):
  with self.work():
   if retry:self.suspended=False
   s,g=self.snapshot(client);model=self.ready(client,s,g);s,g,repo,rows,saved,coverage=self.state(client,model)
   pending=[r for r in rows if r.get('semantic_text',r['raw_ocr_text']).strip() and r['observation_identity'] not in saved]
   key=lambda r:(s.scope.session,r['observation_identity'],r['text_sha256'],model.key)
   targets=[r for r in pending if key(r) not in self.failed]
   if not targets and retry:
    for r in pending:self.failed.pop(key(r),None)
    targets=pending
   done=0;errors=[]
   for row in targets[:2]:
    try:
     content=row.get('semantic_text',row['raw_ocr_text']);spans=self.batch(client,s,g,lambda:self.backend.prepare(content));validate_ranges(content,spans);vectors=[]
     for i in range(0,len(spans),BATCH):
      part=spans[i:i+BATCH];values=self.batch(client,s,g,lambda:self.backend.embed([content[a:b] for a,b in part]))
      if len(values)!=len(part):raise SemanticError('semantic_vector','Embedding batch was incomplete.')
      vectors.extend(values)
     repo.put(s.scope,model,row,spans,vectors,lambda:self.commit_guard(client,s,g));done+=1
    except SemanticError as exc:
     if exc.code in ('semantic_busy','semantic_changed'):raise
     self.failed[key(row)]=exc.code
     if len(self.failed)>50:self.failed.pop(next(iter(self.failed)))
     errors.append({'observation':row['observation_identity'],'code':exc.code})
   final=self.state(client,model)[-1];self.last_error=errors[-1]['code'] if errors else None
   if self.last_error in ('semantic_storage','semantic_model','semantic_backend_failed','semantic_timeout','semantic_limit'):self.suspended=True
   return {'status':'index_incomplete' if final['pending'] else 'indexed','processed':done,'coverage':final,'failures':errors,'model':model.data,'model_key':model.key}
 def search(self,client,query,start=None,end=None,anchor=None,cursor=None,extra_guard=lambda:None,*,all_matches=False):
  if not isinstance(query,str) or not query.strip() or len(query)>500 or len(query.encode('utf-8'))>2000:raise SemanticError('semantic_query','Enter a meaning query of 1–500 characters.',400)
  with self.work():
   s,g=self.snapshot(client);model=self.ready(client,s,g)
   cutoff=utc(anchor) if anchor else self.m().store.wall_clock()
   if cutoff>self.m().store.wall_clock():raise SemanticError('semantic_filter','Search anchor cannot be in the future.',400)
   finish=iso(min(utc(end),cutoff)) if end else iso(cutoff);history_query(s.scope,start=start,end=finish)
   s,g,repo,rows,saved,coverage=self.state(client,model,start,finish)
   signature=sha(canonical([[r['observation_identity'],r['text_sha256'],r['observation_identity'] in saved] for r in rows]+[model.key]))
   offset=0
   if cursor is not None:
    if not isinstance(cursor,dict) or set(cursor)!={'offset','snapshot','model_key'} or type(cursor['offset']) is not int or not 0<=cursor['offset']<=MAX_OBSERVATIONS or cursor['snapshot']!=signature or cursor['model_key']!=model.key:raise SemanticError('semantic_changed','Semantic candidates/model/index changed. Start a fresh search.',409)
    offset=cursor['offset']
   ranked=[]
   if saved:
    query_spans=self.batch(client,s,g,lambda:self.backend.prepare(query));validate_ranges(query,query_spans);query_parts=[]
    for i in range(0,len(query_spans),BATCH):
     part=query_spans[i:i+BATCH];values=self.batch(client,s,g,lambda:self.backend.embed([query[a:b] for a,b in part]))
     if len(values)!=len(part):raise SemanticError('semantic_vector','Query embedding batch was incomplete.')
     query_parts.extend(normalized(v,model.dimension) for v in values)
    q=normalized([sum(v[i] for v in query_parts)/len(query_parts) for i in range(model.dimension)],model.dimension)
    for row in rows:
     record=saved.get(row['observation_identity'])
     if record is None:continue
     best=max(enumerate(record['vectors']),key=lambda pair:(sum(a*b for a,b in zip(q,pair[1])),-pair[0]));score=max(-1.,min(1.,sum(a*b for a,b in zip(q,best[1]))));a,b=record['spans'][best[0]];content=row.get('semantic_text',row['raw_ocr_text'])
     ranked.append({**{k:v for k,v in row.items() if k not in ('text_sha256','semantic_text')},'semantic':{'similarity':score,'matching_text':content[a:b],'chunk_start':a,'chunk_end':b,'model_key':model.key,'test_double':model.test_double}})
    ranked.sort(key=lambda row:(-row['semantic']['similarity'],row['server_received_at_utc'],row['observation_identity']))
   # Requery only the same authorized time window; queries/vectors are never persisted.
   current=repo.candidates(s.scope,start,finish)
   if [(r['observation_identity'],r['text_sha256']) for r in current]!=[(r['observation_identity'],r['text_sha256']) for r in rows]:raise SemanticError('semantic_changed','Saved evidence changed during ranking. Search again.',409)
   with self.guard(client,s,g):extra_guard()
   if all_matches:return {'entries':ranked}
   page=ranked[offset:offset+PAGE];more={'offset':offset+PAGE,'snapshot':signature,'model_key':model.key} if offset+PAGE<len(ranked) else None
   return {'status':'ok' if page else 'index_incomplete' if coverage['pending'] else 'no_match','entries':page,'next_cursor':more,'anchor':iso(cutoff),'generation':g,'coverage':coverage,'model':model.data,'model_key':model.key,'ranking':'cosine; not a probability; no relevance threshold'}
 def notify_saved(self,client):
  # Post-commit notification only. One coalesced client, no observation/query queue.
  try:
   if self.suspended or not self.backend.describe()['available'] or self.stopping.is_set():return
  except Exception:self.last_error='semantic_backend_failed';return
  with self.pending_lock:
   self.pending=client
   if self.thread is None:self.thread=threading.Thread(target=self.background,daemon=True,name='local-semantic-index');self.thread.start()
  self.event.set()
 def background(self):
  while not self.stopping.is_set():
   self.event.wait(1);self.event.clear()
   with self.pending_lock:client=self.pending;self.pending=None
   if not client:continue
   try:
    result=self.index(client)
    if not self.suspended and result['coverage']['pending']>result['coverage']['failed'] and not self.stopping.is_set():
     with self.pending_lock:self.pending=client
   except SemanticError as exc:
    self.last_error=exc.code
    if exc.code=='semantic_busy':
     with self.pending_lock:self.pending=client
    elif exc.code!='semantic_changed':self.suspended=True
   except Exception:self.last_error='semantic_storage';self.suspended=True
   self.stopping.wait(1)
 def close(self):
  self.stopping.set();self.event.set();self.backend.close()
  if self.thread:self.thread.join(2)
