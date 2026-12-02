"""OFFLINE SQL/model doubles, not a real multilingual relevance evaluation."""
import io,json,tempfile,threading,time,unittest
from contextlib import nullcontext
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from PIL import Image
from server import Room,SignalError
from automatic_live import InferencePriority
from live_memory import MemoryManager,MySQLMemoryStore,iso,now,MemoryFailure
from semantic_contract import *
from semantic_backend import LocalEmbeddingBackend
from semantic_service import SemanticService
from visual_memory import semantic_observation_text
from semantic_test_support import SemanticFakeConnection,FixedVectorBackend
class SemanticTests(unittest.TestCase):
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.wall=[now()];self.db=SemanticFakeConnection();self.store=MySQLMemoryStore(self.db,Path(self.folder.name)/'data/live_memory',wall_clock=lambda:self.wall[0]);self.m=MemoryManager(self.store);self.room=Room();self.phone=self.room.join('phone')['clientId'];_info,self.cookie,_age=self.m.recover(self.phone);self.m.control(self.phone,True);self.b=FixedVectorBackend();self.priority=InferencePriority();self.s=SemanticService(lambda:self.m,self.room,self.priority,self.b)
 def tearDown(self):self.s.close();self.m.close();self.folder.cleanup()
 def add(self,text,seconds=-1,client=None,source='manual'):
  client=client or self.phone
  if client!=self.phone and client not in self.m.states:self.m.control(client,True)
  state=self.m.state(client);obs=str(uuid4());image=io.BytesIO();Image.new('RGB',(32,24),'white').save(image,'PNG');result={'status':'ok' if text else 'empty','raw_text':text,'decoded_image':{'width':32,'height':24},'inference_seconds':.1,'worker':{'capture_source':source}}
  self.m.stage(self.m.context(client,state.generation,obs,iso(self.wall[0]+timedelta(seconds=seconds))),image.getvalue(),'image/png',result,self.wall[0]+timedelta(seconds=seconds));self.m.save(client,obs,state.generation);return obs
 def search(self,query='QUERY',**kw):return self.s.search(self.phone,query,**kw)
 def test_unavailable_is_not_keyword_or_fake_fallback(self):
  backend=LocalEmbeddingBackend(python=Path(self.folder.name)/'missing.exe');self.assertFalse(backend.describe()['available']);self.s.backend=backend;self.add('QUERY')
  with self.assertRaises(SemanticError) as e:self.search()
  self.assertEqual(e.exception.code,'semantic_unavailable');self.assertEqual(self.db.embeddings,{})
 def test_scope_time_filter_before_loading_vectors_and_ranking(self):
  permitted=self.add('ALLOWED',-10);self.add('OUTSIDE TIME',-30);self.add('OTHER OWNER',-10,client='foreign');self.s.index(self.phone);self.b.seen.clear();self.db.calls.clear()
  result=self.search(start=iso(self.wall[0]-timedelta(seconds=15)),end=iso(self.wall[0]-timedelta(seconds=5)))
  self.assertEqual([r['observation_identity'] for r in result['entries']],[permitted]);self.assertNotIn('OTHER OWNER',self.b.seen)
  loaded=[obs for q,p in self.db.calls if 'SELECT e.*' in q for obs in p[3:]];self.assertEqual(set(loaded),{permitted});self.assertTrue(all(p[0]==self.m.state(self.phone).scope.session for q,p in self.db.calls if 'SELECT e.*' in q))
 def test_empty_ocr_and_whitespace_skipped_without_error(self):
  self.add('');self.add('  \n ');self.add('REAL TEXT');r=self.s.index(self.phone);self.assertEqual(r['processed'],1);self.assertEqual(r['coverage']['empty_skipped'],2);self.assertTrue(r['coverage']['complete'])
 def test_long_text_chunking_covers_original_and_is_bounded(self):
  text='LONG OCR '*1500;obs=self.add(text);r=self.s.index(self.phone);self.assertEqual(r['processed'],1);record=next(iter(self.db.embeddings.values()));spans=json.loads(record['chunk_ranges']);validate_ranges(text,spans);self.assertLessEqual(len(spans),128);self.assertTrue(all(b-a<=320 for a,b in spans));self.assertEqual(spans[-1][1],len(text));self.assertEqual(len(self.search()['entries']),1)
  with self.assertRaises(SemanticError):ranges('x'*200,lambda t:len(t)<=1)
 def test_deterministic_ties_collapse_chunks_preserve_repeated_observations(self):
  a=self.add('same '*120,-5);b=self.add('same '*120,-4);self.s.index(self.phone);r=self.search();self.assertEqual([e['observation_identity'] for e in r['entries']],[a,b]);self.assertEqual(len(r['entries']),2);self.assertEqual(r['entries'][0]['semantic']['chunk_start'],0)
 def test_semantic_search_ranks_saved_visual_objects_for_english_and_french_queries(self):
  state=self.m.state(self.phone);key_obs=self.add('');description='A keyring rests on the kitchen table beside a blue cup.';facts=[{'object':'keys','location':'on the kitchen table','evidence':'a metal keyring is visible beside a blue cup'}]
  self.m.save_visual(self.phone,key_obs,state.generation,description,facts,'Google/Gemini/test-model')
  unrelated=self.add('The newspaper delivery is every morning.',-5)
  phrase=semantic_observation_text({'raw_ocr_text':'','scene_description':description,'visual_objects':facts})
  self.b.vectors[phrase]=[0.,1.,0.]
  self.s.index(self.phone)
  for query in ('Where did I last see my keys?','Où ai-je vu mes clés pour la dernière fois ?'):
   self.b.vectors[query]=[0.,1.,0.]
   result=self.search(query)
   self.assertEqual(result['entries'][0]['observation_identity'],key_obs)
   self.assertIn('kitchen table',result['entries'][0]['semantic']['matching_text'])
   self.assertEqual(result['entries'][0]['visual_objects'],facts)
   self.assertNotEqual(result['entries'][0]['observation_identity'],unrelated)
 def test_index_two_observations_per_call_and_idempotent_retries(self):
  for n in range(5):self.add(str(n))
  self.assertEqual(self.s.index(self.phone)['coverage']['indexed'],2);self.assertEqual(self.s.index(self.phone)['coverage']['indexed'],4);self.assertEqual(self.s.index(self.phone)['coverage']['indexed'],5);count=len(self.b.seen);self.assertEqual(self.s.index(self.phone)['processed'],0);self.assertEqual(len(self.b.seen),count)
 def test_incomplete_index_coverage_is_explicit(self):
  self.add('A');self.add('B');self.add('C');self.s.index(self.phone);r=self.search();self.assertEqual(r['coverage']['indexed'],2);self.assertEqual(r['coverage']['pending'],1);self.assertFalse(r['coverage']['complete'])
 def test_model_version_mismatch_never_mixes_old_vectors(self):
  self.add('A');self.s.index(self.phone);self.b.identity=replace(self.b.identity,revision='fixture-v2');r=self.search();self.assertEqual(r['entries'],[]);self.assertEqual(r['status'],'index_incomplete');self.assertEqual(r['coverage']['pending'],1)
 def test_dimension_mismatch_and_nonfinite_or_zero_vectors_fail(self):
  self.add('A');self.s.index(self.phone);next(iter(self.db.embeddings.values()))['vector_dimension']=4
  with self.assertRaises(SemanticError):self.search()
  for vector in ([0,0,0],[float('nan'),1,0],[1,2]):
   with self.assertRaises(SemanticError):normalized(vector,3)
 def test_failed_embedding_retry_does_not_change_saved_ocr(self):
  obs=self.add('A');self.b.vectors['A']=[0,0,0];r=self.s.index(self.phone);self.assertEqual(r['coverage']['failed'],1);self.assertEqual(len(self.db.rows),1);self.assertEqual(self.db.embeddings,{})
  self.b.vectors['A']=[1,0,0];r=self.s.index(self.phone,True);self.assertEqual(r['coverage']['indexed'],1);self.assertEqual(self.m.observation(self.phone,obs)['entry']['raw_ocr_text'],'A')
 def test_missing_migration_or_insert_failure_does_not_break_ocr_save(self):
  self.add('A');self.db.fail_vectors=True;r=self.s.index(self.phone);self.assertEqual(r['coverage']['pending'],1);self.assertTrue(self.s.suspended);self.assertEqual(self.db.embeddings,{});self.add('B');self.assertEqual(len(self.db.rows),2)
  self.db.fail_vectors=False;self.s.index(self.phone,True);self.assertEqual(self.s.index(self.phone,True)['coverage']['indexed'],2)
 def test_clear_and_expiry_during_embedding_cannot_recreate_vectors(self):
  for mode in ('clear','expire'):
   if mode=='expire':self.m.recover(self.phone);self.m.control(self.phone,True)
   self.add('A');self.b.hook=lambda:self.m.clear(self.phone) if mode=='clear' else self.wall.__setitem__(0,self.wall[0]+timedelta(days=2))
   with self.assertRaises(SemanticError):self.s.index(self.phone)
   self.assertEqual(self.db.embeddings,{})
   self.b.hook=None
 def test_clear_cascades_derived_rows_in_double_not_live_mysql(self):
  self.add('A');self.s.index(self.phone);self.assertEqual(len(self.db.embeddings),1);self.m.clear(self.phone);self.assertEqual(self.db.embeddings,{})
 def test_clear_expiry_and_phone_replacement_during_query_block_evidence(self):
  self.add('A');self.s.index(self.phone);self.b.hook=lambda:self.m.clear(self.phone)
  with self.assertRaises(SemanticError):self.search()
 def test_queries_and_query_vectors_are_not_in_sql_or_logs(self):
  self.add('A');self.s.index(self.phone);self.db.calls.clear();query='PRIVATE QUERY NOT FOR SQL'
  import contextlib
  output=io.StringIO()
  with contextlib.redirect_stdout(output),contextlib.redirect_stderr(output):self.search(query)
  self.assertNotIn(query,str(self.db.calls));self.assertEqual(output.getvalue(),'');self.assertEqual(len(self.db.embeddings),1)
 def test_semantic_pagination_is_ranked_bounded_and_invalidates_on_index_change(self):
  for n in range(12):self.add(str(n),-20+n)
  for _ in range(6):self.s.index(self.phone)
  r=self.search();self.assertEqual(len(r['entries']),10);r2=self.search(anchor=r['anchor'],cursor=r['next_cursor']);self.assertEqual(len(r2['entries']),2)
  self.b.identity=replace(self.b.identity,revision='changed')
  with self.assertRaises(SemanticError):self.search(anchor=r['anchor'],cursor=r['next_cursor'])
 def test_native_index_batch_yields_to_manual_waiter_without_partial_commit(self):
  self.add('LARGE '*700);self.b.hook=lambda:setattr(self.priority,'waiting',True)
  with self.assertRaises(SemanticError) as e:self.s.index(self.phone)
  self.assertEqual(e.exception.code,'semantic_busy');self.assertEqual(self.db.embeddings,{});self.priority.waiting=False;self.b.hook=None;self.assertEqual(self.s.index(self.phone)['processed'],1)
 def test_registry_budget_and_model_metadata_are_explicit(self):
  self.add('A');self.s.index(self.phone);self.assertEqual(json.loads(next(iter(self.db.models.values()))['identity_json'])['normalization'],'l2');self.assertTrue(self.search()['model']['test_double'])
 def test_expiry_during_ranking_rejects_old_evidence(self):
  self.add('A');self.s.index(self.phone);self.b.hook=lambda:self.wall.__setitem__(0,self.wall[0]+timedelta(days=2))
  with self.assertRaises(SemanticError):self.search()
 def test_phone_disconnect_during_ranking_rejects_old_evidence(self):
  self.add('A');self.s.index(self.phone);self.b.hook=lambda:self.room.leave(self.phone)
  with self.assertRaises((SemanticError,SignalError)):self.search()
 def test_missing_migration_is_honest_without_breaking_new_ocr_saves(self):
  self.add('A');self.db.missing_migration=True
  with self.assertRaises(SemanticError) as e:self.s.index(self.phone)
  self.assertEqual(e.exception.code,'semantic_storage');self.add('B');self.assertEqual(len(self.db.rows),2)
 def test_new_commit_notification_indexes_without_query_persistence(self):
  self.add('NEW COMMIT');self.s.notify_saved(self.phone)
  deadline=time.monotonic()+4
  while not self.db.embeddings and time.monotonic()<deadline:time.sleep(.01)
  self.assertEqual(len(self.db.embeddings),1)
 def test_migration_has_cascade_and_no_query_storage(self):
  text=(Path(__file__).resolve().parent.parent/'migrations/004_live_semantic.sql').read_text(encoding='utf-8-sig');self.assertIn('ON DELETE CASCADE',text);self.assertIn('PRIMARY KEY(session_identity,observation_identity,model_key)',text);self.assertNotIn('query_text',text);self.assertNotIn('ALTER TABLE',text)
class SemanticEndpointTests(unittest.TestCase):
 add=SemanticTests.add
 def setUp(self):
  import test_read_text
  from dashboard_access import DashboardAccess
  SemanticTests.setUp(self);test_read_text.EndpointTests.setUp(self);self.server.room=self.room;self.server.memory=self.m;self.server.semantic=self.s;self.server.inference_priority=self.priority;self.server.dashboard=DashboardAccess(self.room,lambda:self.m);self.room.on_remove=self.server.phone_removed;self.room.on_viewer_remove=self.server.dashboard.disconnect
 def tearDown(self):
  import test_read_text
  test_read_text.EndpointTests.tearDown(self);self.folder.cleanup()
 def post(self,path,data,client=None,cookie=True):
  from urllib.request import Request,urlopen
  from live_memory import COOKIE_NAME
  headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','Content-Type':'application/json','X-Oraya-Client':client or self.phone}
  if cookie:headers['Cookie']=COOKIE_NAME+'='+self.cookie
  with urlopen(Request(self.base+path,data=json.dumps(data).encode(),headers=headers),context=self.context,timeout=5) as r:return json.load(r)
 def test_phone_cookie_and_role_required_before_semantic_search(self):
  from urllib.error import HTTPError
  viewer=self.room.join('viewer')['clientId'];query={'query':'QUERY','start':None,'end':None,'anchor':None,'cursor':None}
  for client,cookie in ((self.phone,False),(viewer,True)):
   with self.assertRaises(HTTPError) as e:self.post('/api/semantic/search',query,client,cookie)
   self.assertEqual(e.exception.code,403);e.exception.close()
  self.assertEqual(self.b.seen,[])
 def test_dashboard_semantics_requires_exact_grant_and_is_read_only(self):
  from urllib.error import HTTPError
  viewer=self.room.join('viewer')['clientId'];self.add('A');self.s.index(self.phone);snapshot=self.server.dashboard.snapshot(self.phone);data={'revision':snapshot['revision'],'query':'QUERY','start':None,'end':None,'anchor':None,'cursor':None}
  with self.assertRaises(HTTPError) as e:self.post('/api/dashboard/semantic',data,viewer,False)
  self.assertEqual(e.exception.code,403);e.exception.close()
  granted=self.post('/api/dashboard/control',{'viewer_reference':snapshot['viewer_reference'],'history':True,'activity':False});data['revision']=granted['revision'];before=len(self.db.embeddings);r=self.post('/api/dashboard/semantic',data,viewer,False);self.assertEqual(len(r['entries']),1);self.assertEqual(len(self.db.embeddings),before);self.assertTrue(r['model']['test_double'])
 def test_unavailable_is_explicit_and_keyword_search_still_works(self):
  from urllib.error import HTTPError
  self.add('LIBRARY');self.s.backend=LocalEmbeddingBackend(python=Path(self.folder.name)/'missing.exe')
  with self.assertRaises(HTTPError) as e:self.post('/api/semantic/search',{'query':'books','start':None,'end':None,'anchor':None,'cursor':None})
  body=json.load(e.exception);e.exception.close();self.assertEqual(body['error']['code'],'semantic_unavailable')
  literal=self.post('/api/memory/retrieve',{'mode':'search','keyword':'LIBRARY','start':None,'end':None,'anchor':None,'cursor':None});self.assertEqual(len(literal['entries']),1)
 def test_broken_postcommit_index_hook_cannot_change_saved_response(self):
  from test_live_memory import image,result
  from unittest.mock import Mock
  obs=str(uuid4());state=self.m.state(self.phone);self.m.stage(self.m.context(self.phone,state.generation,obs,iso(self.wall[0])),image(),'image/png',result('SAVED OCR'),self.wall[0]);self.s.notify_saved=Mock(side_effect=RuntimeError('PRIVATE CONTENT'))
  result=self.post('/api/memory/save',{'observation':obs,'generation':state.generation});self.assertEqual(result['status'],'saved');self.s.notify_saved.assert_called_once();self.assertEqual(self.m.observation(self.phone,obs)['entry']['raw_ocr_text'],'SAVED OCR')

if __name__=='__main__':unittest.main()
