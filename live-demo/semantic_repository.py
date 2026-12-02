"""Scoped derived index repository; shares the existing MySQL connection/lock.
Every observation/vector read joins the authorized owner BEFORE data leaves MySQL.
"""
import json,time
from semantic_contract import SemanticError,canonical,sha,pack,unpack,validate_ranges
from live_memory import MAX_OBSERVATIONS,history_query,FIND_OBSERVATION,iso,now
from visual_memory import semantic_observation_text
MODELS='SELECT identity_json FROM live_embedding_models WHERE model_key=%s'
MODEL_COUNT='SELECT COUNT(*) AS n FROM live_embedding_models'
BY_OBSERVATION='''SELECT e.* FROM live_observation_embeddings e
JOIN live_observations o ON o.session_identity=e.session_identity AND o.observation_identity=e.observation_identity
JOIN live_sessions s ON s.session_identity=o.session_identity
WHERE s.session_identity=%s AND s.owner_digest=%s AND e.observation_identity=%s AND e.model_key=%s'''
INSERT_MODEL='INSERT INTO live_embedding_models(model_key,model_identifier,model_revision,vector_dimension,normalization,identity_json,created_at_utc) VALUES (%s,%s,%s,%s,%s,%s,%s)'
DELETE_VECTOR='DELETE e FROM live_observation_embeddings e JOIN live_sessions s ON s.session_identity=e.session_identity WHERE s.session_identity=%s AND s.owner_digest=%s AND e.observation_identity=%s AND e.model_key=%s'
INSERT_VECTOR='INSERT INTO live_observation_embeddings(session_identity,observation_identity,model_key,vector_dimension,text_sha256,chunk_count,chunk_ranges,vectors,indexed_at_utc) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)'
BUDGET='SELECT COALESCE(SUM(OCTET_LENGTH(vectors)),0) AS n FROM live_observation_embeddings'
class TimedCursor:
 def __init__(self,cursor,deadline):self.cursor,self.deadline=cursor,deadline
 def check(self):
  if time.monotonic()>self.deadline:raise SemanticError('semantic_timeout','Semantic database time budget exhausted.')
 def execute(self,*args):self.check();return self.cursor.execute(*args)
 def fetchone(self):self.check();return self.cursor.fetchone()
 def fetchall(self):self.check();return self.cursor.fetchall()
 def close(self):return self.cursor.close()
class SemanticRepository:
 def __init__(self,store,deadline=None):self.store=store;self.deadline=deadline or time.monotonic()+45
 def cursor(self,scope):
  if time.monotonic()>self.deadline:raise SemanticError('semantic_timeout','Semantic request time budget exhausted.')
  c=TimedCursor(self.store.begin(),self.deadline)
  try:self.store.authorize(c,scope);return c
  except Exception:c.close();raise
 def read(self,scope,action):
  with self.store.lock:
   c=None
   try:
    c=self.cursor(scope);result=action(c);self.store.connection.rollback();return result
   except Exception as exc:
    self.store.rollback()
    if isinstance(exc,SemanticError) or hasattr(exc,'code'):raise
    raise SemanticError('semantic_storage','Semantic index storage is unavailable. Check migration 004 and MySQL; literal search is unchanged.') from None
   finally:
    if c:c.close()
 def candidates(self,scope,start=None,end=None):
  q,p=history_query(scope,start=start,end=end,limit=MAX_OBSERVATIONS)
  legacy=q.replace('o.width,o.height FROM','o.width,o.height,o.engine_json FROM')
  q=q.replace('o.width,o.height FROM','o.width,o.height,o.engine_json,o.scene_description,o.visual_objects,o.visual_sha256,o.visual_saved_at_utc,o.visual_model FROM')
  def action(c):
   try:c.execute(q,p);rows=c.fetchall();visual_supported=True
   except Exception as error:
    if getattr(error,'errno',None)!=1054:raise
    c.execute(legacy,p);rows=c.fetchall();visual_supported=False
   for row in rows:
    for key in ('browser_capture_at_utc','server_received_at_utc'):row[key]=iso(row[key])
    engine=row.pop('engine_json');engine=json.loads(engine) if isinstance(engine,str) else engine
    source=engine.get('capture_source','manual');row['capture_source']=source if source in ('manual','automatic') else 'unknown'
    if visual_supported:
     row['visual_objects']=row.get('visual_objects') or []
     if isinstance(row['visual_objects'],str):row['visual_objects']=json.loads(row['visual_objects'])
     if row.get('visual_saved_at_utc') is not None:row['visual_saved_at_utc']=iso(row['visual_saved_at_utc'])
    else:row.update(scene_description=None,visual_objects=[],visual_sha256=None,visual_saved_at_utc=None,visual_model=None)
    row['semantic_text']=semantic_observation_text(row)
    row['text_sha256']=sha(row['semantic_text'])
   return rows
  return self.read(scope,action)
 def load(self,scope,model,rows):
  def action(c):
   result={};c.execute(MODELS,(model.key,));registered=c.fetchone()
   if registered:
    identity=registered['identity_json'];identity=json.loads(identity) if isinstance(identity,str) else identity
    if canonical(identity)!=canonical(model.data):raise SemanticError('semantic_model','Registered model identity/version does not match.')
   eligible=[r for r in rows if r.get('semantic_text',r['raw_ocr_text']).strip()]
   records={}
   if eligible:
    query=BY_OBSERVATION.replace('e.observation_identity=%s AND e.model_key=%s','e.model_key=%s AND e.observation_identity IN ('+','.join(['%s']*len(eligible))+')')
    c.execute(query,(scope.session,scope.owner,model.key,*[r['observation_identity'] for r in eligible]));records={r['observation_identity']:r for r in c.fetchall()}
   for row in eligible:
    saved=records.get(row['observation_identity'])
    if not saved or saved['text_sha256']!=row['text_sha256']:continue
    if registered is None:raise SemanticError('semantic_model','Embedding model registration is missing.')
    if saved['vector_dimension']!=model.dimension:raise SemanticError('semantic_model','Stored vector dimensions do not match the configured model.')
    spans=saved['chunk_ranges'];spans=json.loads(spans) if isinstance(spans,str) else spans;validate_ranges(row.get('semantic_text',row['raw_ocr_text']),spans)
    vectors=unpack(bytes(saved['vectors']),saved['chunk_count'],model.dimension)
    if len(spans)!=len(vectors):raise SemanticError('semantic_vector','Stored chunk/vector counts do not match.')
    result[row['observation_identity']]={'spans':spans,'vectors':vectors}
   return result
  return self.read(scope,action)
 def put(self,scope,model,row,spans,vectors,guard):
  validate_ranges(row.get('semantic_text',row['raw_ocr_text']),spans)
  if len(spans)!=len(vectors):raise SemanticError('semantic_vector','Incomplete observation embedding; nothing indexed.')
  data=pack(vectors,model.dimension)
  if len(data)>524288:raise SemanticError('semantic_limit','Observation vector budget exceeded.')
  with self.store.lock:
   c=None
   try:
    c=self.cursor(scope);c.execute(FIND_OBSERVATION,(scope.session,scope.owner,row['observation_identity']));actual=c.fetchone()
    if actual is None or sha(semantic_observation_text(actual))!=row['text_sha256']:raise SemanticError('semantic_changed','Observation changed or was cleared during indexing.',409)
    c.execute(MODELS,(model.key,));old_model=c.fetchone()
    if old_model:
     identity=old_model['identity_json'];identity=json.loads(identity) if isinstance(identity,str) else identity
     if canonical(identity)!=canonical(model.data):raise SemanticError('semantic_model','Model identity/version mismatch.')
    else:
     c.execute(MODEL_COUNT);count=c.fetchone()['n']
     if count>=4:raise SemanticError('semantic_limit','The four-model registry budget is full; local review is required.')
     c.execute(INSERT_MODEL,(model.key,model.identifier,model.revision,model.dimension,model.normalization,canonical(model.data),now()))
    c.execute(BY_OBSERVATION,(scope.session,scope.owner,row['observation_identity'],model.key));old=c.fetchone()
    if old and old['text_sha256']==row['text_sha256']:
     self.store.connection.rollback();return False
    c.execute(BUDGET);size=c.fetchone()['n']
    if size+len(data)>512*1024*1024:raise SemanticError('semantic_limit','The derived embedding budget is full (512 MiB).')
    if old:c.execute(DELETE_VECTOR,(scope.session,scope.owner,row['observation_identity'],model.key))
    c.execute(INSERT_VECTOR,(scope.session,row['observation_identity'],model.key,model.dimension,row['text_sha256'],len(spans),canonical(spans),data,now()))
    with guard():self.store.connection.commit()
    return True
   except Exception as exc:
    self.store.rollback()
    if isinstance(exc,SemanticError) or hasattr(exc,'code'):raise
    raise SemanticError('semantic_storage','Observation saved, but its semantic index could not be committed.') from None
   finally:
    if c:c.close()
