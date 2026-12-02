"""OFFLINE semantic fixtures only. Arbitrary fixed vectors are NOT semantic inference."""
import copy
from semantic_contract import ModelIdentity,ranges
import semantic_repository as sql
from test_live_memory import FakeConnection,FakeCursor
from live_memory import DELETE_OBSERVATIONS
class SemanticFakeConnection(FakeConnection):
 def __init__(self):super().__init__();self.models={};self.embeddings={};self.fail_vectors=False;self.missing_migration=False
 def start_transaction(self,**kw):super().start_transaction(**kw);self.work_models=copy.deepcopy(self.models);self.work_embeddings=copy.deepcopy(self.embeddings)
 def cursor(self,**kw):return SemanticFakeCursor(self)
 def commit(self):
  if self.commit_failure!='before':self.models=self.work_models;self.embeddings=self.work_embeddings
  super().commit()
class SemanticFakeCursor(FakeCursor):
 def execute(self,q,p=()):
  c=self.c
  if 'live_embedding' in q or 'live_observation_embeddings' in q:
   c.calls.append((q,p))
   if c.missing_migration:raise OSError('OFFLINE missing migration')
   if q==sql.MODELS:self.result=copy.deepcopy(c.work_models.get(p[0]))
   elif q==sql.MODEL_COUNT:self.result={'n':len(c.work_models)}
   elif q==sql.INSERT_MODEL:c.work_models[p[0]]={'identity_json':p[5]};self.result=None
   elif q.startswith('SELECT e.*') and ' IN (' in q:self.result=[copy.deepcopy(r) for (session,obs,model),r in c.work_embeddings.items() if session==p[0] and c.work_sessions.get(session)==p[1] and model==p[2] and obs in p[3:] and (session,obs) in c.work_rows]
   elif q==sql.BY_OBSERVATION:self.result=copy.deepcopy(c.work_embeddings.get((p[0],p[2],p[3]))) if c.work_sessions.get(p[0])==p[1] and (p[0],p[2]) in c.work_rows else None
   elif q==sql.BUDGET:self.result={'n':sum(len(r['vectors']) for r in c.work_embeddings.values())}
   elif q==sql.DELETE_VECTOR:
    if c.work_sessions.get(p[0])==p[1]:c.work_embeddings.pop((p[0],p[2],p[3]),None)
   elif q==sql.INSERT_VECTOR:
    if c.fail_vectors:raise OSError('OFFLINE vector insert failure')
    names=('session_identity','observation_identity','model_key','vector_dimension','text_sha256','chunk_count','chunk_ranges','vectors','indexed_at_utc');c.work_embeddings[(p[0],p[1],p[2])]=dict(zip(names,p));self.result=None
   else:raise AssertionError('Unexpected semantic SQL')
   return
  super().execute(q,p)
  if q.startswith('SELECT o.observation_identity') and 'o.engine_json' in q:
   for row in self.result:
    stored=c.work_rows[(p[0],row['observation_identity'])];row['engine_json']=stored['engine_json']
    for key in ('scene_description','visual_objects','visual_sha256','visual_saved_at_utc','visual_model'):
     if key in q:row[key]=stored.get(key)
  if q==DELETE_OBSERVATIONS:c.work_embeddings={key:r for key,r in c.work_embeddings.items() if (key[0],key[1]) in c.work_rows}
class FixedVectorBackend:
 def __init__(self):
  self.identity=ModelIdentity('OFFLINE-TEST-DOUBLE','fixture-v1',3,'0'*64,'unittest',True);self.vectors={};self.seen=[];self.hook=None;self.closed=False
 def describe(self):return {'available':True,'initialized':True,'real_model_verified':False,'test_double':True,'identity':self.identity.data,'reason':None}
 def prepare(self,text):return ranges(text)
 def embed(self,texts):
  self.seen.extend(texts)
  if self.hook:self.hook()
  return [self.vectors.get(text,[1.,0.,0.]) for text in texts]
 def close(self):self.closed=True
