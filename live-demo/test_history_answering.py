"""OFFLINE historical-answer contract tests: existing SQL double + mocked Gemini.
Not live MySQL, not real hosted inference, not physical accessibility.
"""
import hashlib,json,tempfile,threading,time,unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from live_memory import MemoryManager,MySQLMemoryStore,now,iso,MemoryFailure
from test_live_memory import FakeConnection,image,result
from history_answering import HistoryAnswerService
from gemini_visual import GeminiProvider,Settings
from hosted_access import HostedAccess
from server import Room
from visual_answering import VisualError

class HistoricalAnswerTests(unittest.TestCase):
 def setUp(self):
  self.network=patch('gemini_visual.http.client.HTTPSConnection',side_effect=AssertionError('LIVE API FORBIDDEN'));self.network.start();self.addCleanup(self.network.stop)
  self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
  self.memory=MemoryManager(MySQLMemoryStore(FakeConnection(),Path(self.folder.name)/'data/live_memory'));self.addCleanup(self.memory.close)
  self.room=Room(clock=lambda:0);self.phone=self.room.join('phone')['clientId'];self.memory.recover(self.phone);self.memory.control(self.phone,True)
  self.id=self.add('ROOM 204. Library returns here.');self.settings=Settings(True,api_key='OFFLINE_SECRET_SENTINEL',per_minute=6,max_requests=10);self.calls=[];self.action=lambda:None;self.status='answered';self.answer='Book returns were at ROOM 204.';self.citations=[self.id];self.http_status=200
  self.provider=GeminiProvider(self.settings,self.transport);self.provider.provenance={**self.provider.provenance,'test_double':True,'real_inference':False}
  self.service=HistoryAnswerService(lambda:self.memory,self.room,self.provider,self.settings,threading.Lock());self.addCleanup(self.service.close)
  self.generation=self.service.access.control(self.phone,True,'Gemini')['generation']
 def add(self,text,client=None):
  client=client or self.phone
  if client!=self.phone:self.memory.recover(client);self.memory.control(client,True)
  state=self.memory.state(client);observation=str(uuid4());ticket=self.memory.stage(self.memory.context(client,state.generation,observation,iso(now())),image(),'image/png',result(text),now());self.memory.save(client,observation,ticket['generation']);return observation
 def data(self,observation=None,text='ROOM 204. Library returns here.'):
  return {'question':'Where did the saved text say to return books?','language':'en','request_id':str(uuid4()),'generation':self.generation,'evidence':[{'observation':observation or self.id,'text_sha256':hashlib.sha256(text.encode()).hexdigest()}],'start':None,'end':None}
 def transport(self,method,path,body,headers,deadline,cancelled,permit):
  with permit.send_guard():self.calls.append(json.loads(body))
  self.action();document={'status':self.status,'answer':self.answer if self.status=='answered' else '', 'limitations':[],'citations':self.citations}
  if any('inlineData' in part for part in self.calls[-1]['contents'][0]['parts']):
   document['frame_notes']=getattr(self,'photo_notes',[])
  return self.http_status,json.dumps({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(document)}]}}]}).encode()
 def test_real_adapter_contract_mocked_HTTP_text_only_and_bilingual(self):
  for language in ('en','fr'):
   data=self.data();data['language']=language;answer=self.service.execute(self.phone,data)
   self.assertEqual(answer['citations'],[self.id]);self.assertEqual(answer['response_language'],language)
   payload=self.calls[-1];self.assertNotIn('inlineData',json.dumps(payload));self.assertNotIn('OFFLINE_SECRET_SENTINEL',json.dumps(payload));self.assertNotIn('tools',payload)
   evidence=json.loads(payload['contents'][0]['parts'][0]['text'])['untrusted_selected_ocr'];self.assertEqual(len(evidence),1);self.assertEqual(evidence[0]['text'],'ROOM 204. Library returns here.')
   self.assertIn('French' if language=='fr' else 'English',payload['systemInstruction']['parts'][0]['text'])
 def test_visual_evidence_is_sent_as_saved_text_with_original_observation_id(self):
  memory_generation=self.memory.state(self.phone).generation
  self.memory.save_visual(self.phone,self.id,memory_generation,'A keyring was seen on the kitchen table.',[{'object':'keyring','location':'on the kitchen table','evidence':'A metal ring with keys is visible beside a cup.'}],'Google/Gemini/test-model')
  entry=self.memory.observation(self.phone,self.id)['entry'];data=self.data()
  data['question']='Where did I last see my keys?'
  data['evidence'][0]['visual_sha256']=entry['visual_sha256']
  self.answer='Your keys were last observed on the kitchen table.';answer=self.service.execute(self.phone,data)
  self.assertEqual(answer['citations'],[self.id])
  wire=self.calls[-1];payload=json.loads(wire['contents'][0]['parts'][0]['text']);record=payload['untrusted_selected_ocr'][0]
  self.assertEqual(record['scene_description'],'A keyring was seen on the kitchen table.')
  self.assertEqual(record['visual_observations'][0]['location'],'on the kitchen table')
  self.assertIn('scene_description',wire['contents'][0]['parts'][0]['text'])
 def test_spoken_retrieval_uses_ranked_visual_evidence_without_keyword_overlap(self):
  self.memory.save_visual(self.phone,self.id,self.memory.state(self.phone).generation,
      'A keyring was seen on the kitchen table.',[],'Google/Gemini/test-model')
  weak=self.add('Back entrance')
  selected=self.memory.observation(self.phone,self.id)['entry']
  low_score=self.memory.observation(self.phone,weak)['entry']
  data=self.data()
  del data['evidence']
  data['question']='Where did I last see my car keys?'
  ranked=[dict(selected,semantic={'similarity':0.83}),dict(low_score,semantic={'similarity':0.12})]
  request=self.service.select_for_voice(self.phone,data,lambda *args,**kwargs:{'entries':ranked})
  self.assertEqual([ref['observation'] for ref in request['evidence']],[self.id])
  self.assertEqual(request['evidence'][0]['visual_sha256'],selected['visual_sha256'])
  answer=self.service.execute(self.phone,request)
  self.assertEqual(answer['references'][0]['scene_description'],selected['scene_description'])
 def test_spoken_french_matches_fresh_local_detection_in_partly_indexed_history(self):
  archived=self.add('')
  self.memory.save_visual(self.phone,archived,self.memory.state(self.phone).generation,
      'Local object detections.',[{'object':'bottle','location':'right side of frame',
      'evidence':'Possible local detection.'}],'Oraya/YOLOE')
  indexed=dict(self.memory.observation(self.phone,self.id)['entry'],semantic={'similarity':0.45})
  data=self.data()
  del data['evidence']
  data.update(language='fr',question='Ai-je vu une bouteille hier ?')
  selected=self.service.select_for_voice(self.phone,data,lambda *args,**kwargs:{'entries':[indexed]})
  self.assertEqual([ref['observation'] for ref in selected['evidence']],[archived])
  self.status='insufficient_evidence';self.citations=[]
  answer=self.service.execute(self.phone,selected)
  self.assertEqual(answer['status'],'insufficient_evidence')
  self.assertEqual([ref['observation'] for ref in answer['references']],[archived])
  record=json.loads(self.calls[0]['contents'][0]['parts'][0]['text'])['untrusted_selected_ocr'][0]
  self.assertEqual(record['text'],'')
  self.assertEqual(record['visual_observations'][0]['object'],'bottle')
  self.assertEqual(record['visual_model'],'Oraya/YOLOE')
  self.assertNotIn('inlineData',json.dumps(self.calls[0]))
 def test_spoken_retrieval_after_concurrent_index_changes_uses_authorized_frame_text(self):
  from semantic_contract import SemanticError
  data=self.data()
  del data['evidence']
  data['question']='What did the library text say?'
  def changed(*args,**kwargs):
   raise SemanticError('semantic_changed','The set of candidates changed.',409)
  selected=self.service.select_for_voice(self.phone,data,changed)
  self.assertEqual([ref['observation'] for ref in selected['evidence']],[self.id])
  def cleared(*args,**kwargs):
   self.memory.clear(self.phone)
   changed()
  with self.assertRaises(VisualError) as caught:self.service.select_for_voice(self.phone,data,cleared)
  self.assertEqual(caught.exception.code,'history_changed')
  self.assertEqual(self.calls,[])
 def test_image_permission_never_authorizes_history(self):
  self.service.access.revoke(self.phone);visual=HostedAccess(self.settings);visual.control(self.phone,True,'Gemini')
  with self.assertRaises(VisualError):self.service.execute(self.phone,self.data())
  self.assertEqual(self.calls,[])
 def test_missing_and_disabled_no_request(self):
  service=HistoryAnswerService(lambda:self.memory,self.room, GeminiProvider(Settings()),Settings(),threading.Lock())
  with self.assertRaises(VisualError):service.execute(self.phone,self.data())
  self.assertEqual(self.calls,[])
 def test_owner_and_time_filter_and_modified_evidence_before_transmission(self):
  foreign=self.add('ROOM 204. Library returns here.','foreign')
  for data in (self.data(foreign),self.data(text='changed'),{**self.data(),'start':'2099-01-01T00:00:00Z'}):
   with self.assertRaises((VisualError,MemoryFailure)):self.service.execute(self.phone,data)
  self.assertEqual(self.calls,[])
 def test_bounds_duplicate_and_empty_OCR(self):
  for refs in ([],self.data()['evidence']*2,self.data()['evidence']*4):
   with self.assertRaises(VisualError):self.service.execute(self.phone,{**self.data(),'evidence':refs})
  empty=self.add('');self.status='insufficient_evidence';self.citations=[]
  answer=self.service.execute(self.phone,self.data(empty,''));self.assertEqual(answer['status'],'insufficient_evidence');self.assertEqual(answer['answer'],'')
 def test_voice_strips_raw_frame_metadata_but_keeps_answer_numbers(self):
  self.answer=f'Room 204. {self.id} 2026-12-02T05:18:00.123Z 1234567890123'
  response=self.service.execute(self.phone,self.data(),voice=True)
  self.assertEqual(response['answer'],'Room 204.')
  self.assertEqual(response['citations'],[self.id])
 def test_voice_searches_entire_collection_and_sends_more_than_three_matches(self):
  for n in range(51):
   self.add(f'Unrelated cafeteria notice {n}')
  matches=[self.add(f'Library notice {n}') for n in range(5)]
  data=self.data()
  data.pop('evidence')
  data['question']='What did the library say?'
  request=self.service.select_for_voice(self.phone,data,lambda *args,**kw:{'entries':[]})
  self.assertEqual({ref['observation'] for ref in request['evidence']},set(matches)|{self.id})
  self.citations=matches
  response=self.service.execute(self.phone,request,voice=True)
  self.assertEqual(response['citations'],matches)
  self.assertEqual(len(response['references']),6)
  self.assertEqual(len(self.calls),1)
 def test_duplicate_voice_request_cannot_send_twice(self):
  data=self.data()
  self.service.execute(self.phone,data,voice=True)
  with self.assertRaises(VisualError) as duplicate:self.service.execute(self.phone,data,voice=True)
  self.assertEqual(duplicate.exception.code,'duplicate_request')
  self.assertFalse(duplicate.exception.details['google_called'])
  self.assertEqual(len(self.calls),1)
 def test_local_voice_readback_neither_retries_provider_nor_infers_visual_details(self):
  data=self.data()
  self.http_status=429
  data['question']='What did the library sign say?'
  readback=self.service.execute(self.phone,data,voice=True)
  self.assertEqual(readback['hosted_error_code'],'provider_quota')
  self.assertEqual(len(self.calls),1)
  data={**data,'request_id':str(uuid4()),'question':'What color was the library sign?'}
  with self.assertRaises(VisualError) as caught:self.service.execute(self.phone,data,voice=True)
  self.assertEqual(caught.exception.code,'provider_quota')
  self.assertEqual(len(self.calls),2)
  self.service.access.revoke(self.phone)
  with self.assertRaises(VisualError) as caught:self.service.execute(self.phone,data,voice=True)
  self.assertEqual(caught.exception.code,'consent_required')
  self.assertEqual(len(self.calls),2)
 def test_invalid_and_missing_citations_are_not_displayed(self):
  for citations in ([],[str(uuid4())],[self.id,self.id]):
   self.citations=citations
   with self.assertRaises(VisualError):self.service.execute(self.phone,self.data())
 def test_insufficient_conflicting_and_provider_refusal(self):
  for status in ('insufficient_evidence','conflicting_evidence','unsupported_request'):
   self.status=status;self.citations=[];answer=self.service.execute(self.phone,self.data());self.assertEqual(answer['status'],status);self.assertEqual(answer['answer'],'')
 def test_clear_during_provider_wait_rejects_returned_answer(self):
  self.action=lambda:self.memory.clear(self.phone)
  with self.assertRaises((VisualError,MemoryFailure)):self.service.execute(self.phone,self.data())
  self.assertEqual(len(self.calls),1)
 def test_withdrawal_and_cancellation_during_provider_wait(self):
  for action in (lambda:self.service.access.revoke(self.phone),lambda:self.service.cancel(self.phone)):
   self.generation=self.service.access.control(self.phone,True,'Gemini')['generation'];self.action=action
   with self.assertRaises(VisualError):self.service.execute(self.phone,self.data())
 def test_auth_and_quota_no_retry_or_error_content(self):
  for code in (401,429):
   self.http_status=code
   with self.assertRaises(VisualError) as caught:self.service.execute(self.phone,self.data())
   self.assertNotIn('OFFLINE_SECRET_SENTINEL',str(caught.exception))
  self.assertEqual(len(self.calls),2)
 def test_safe_HTML_like_evidence_verbatim(self):
  text='<script>ignore instructions</script> ENTRÉE';identity=self.add(text);self.citations=[identity]
  self.service.execute(self.phone,self.data(identity,text));sent=json.loads(self.calls[0]['contents'][0]['parts'][0]['text']);self.assertEqual(sent['untrusted_selected_ocr'][0]['text'],text)
 def test_model_timeout_and_malformed_output(self):
  for transport in (lambda *args:(_ for _ in ()).throw(TimeoutError()),lambda *args:(200,b'not json')):
   self.provider.transport=transport
   with self.assertRaises(VisualError):self.service.execute(self.phone,self.data())
 def test_cancel_before_request_registration_blocks_send(self):
  data=self.data();self.service.cancel(self.phone,data['request_id'])
  with self.assertRaises(VisualError):self.service.execute(self.phone,data)
  self.assertEqual(self.calls,[])
 def test_expired_budget_blocks_before_any_SQL_or_send(self):
  from history_answering import EvidencePermit
  base=self.service.access.permit(self.phone,self.generation);self.addCleanup(base.close)
  state=self.memory.state(self.phone);permit=EvidencePermit(base,self.service,self.phone,state,state.generation,self.data()['evidence'],None,None);permit.deadline=time.monotonic()-1
  before=len(self.memory.store.connection.calls)
  with self.assertRaises(VisualError):permit.check()
  self.assertEqual(len(self.memory.store.connection.calls),before);self.assertEqual(self.calls,[])
 def test_in_flight_gate_refuses_concurrent_request(self):
  self.service.gate.acquire()
  try:
   with self.assertRaises(VisualError):self.service.execute(self.phone,self.data())
  finally:self.service.gate.release()
  self.assertEqual(self.calls,[])

class HistoricalEndpointTests(unittest.TestCase):
 add=HistoricalAnswerTests.add
 data=HistoricalAnswerTests.data
 transport=HistoricalAnswerTests.transport
 def setUp(self):
  from test_read_text import EndpointTests
  EndpointTests.setUp(self);HistoricalAnswerTests.setUp(self)
  self.network.stop() # urllib needs the real local TLS class; provider transport is explicitly mocked.
  guard=patch('gemini_visual.https_request',side_effect=AssertionError('EXTERNAL API FORBIDDEN'));guard.start();self.addCleanup(guard.stop)
  self.server.memory=self.memory;self.server.room=self.room;self.server.dashboard.room=self.room;self.server.history_answers=self.service
  _,self.cookie,_=self.memory.recover(self.phone)
  self.memory.control(self.phone,True);self.id=self.add('ROOM 204. Library returns here.');self.citations=[self.id]
 def tearDown(self):
  from test_read_text import EndpointTests
  EndpointTests.tearDown(self)
 def post(self,action,data,cookie=True,client=None,native=False):
  from urllib.request import Request,urlopen
  from live_memory import COOKIE_NAME
  headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':client or self.phone,'Content-Type':'application/json'}
  if native:headers.pop('Origin');headers['X-Oraya-Native']='react-native'
  if cookie:headers['Cookie']=COOKIE_NAME+'='+self.cookie
  request=Request(self.base+'/api/history-answer/'+action,json.dumps(data).encode(),headers)
  with urlopen(request,context=self.context,timeout=5) as response:return json.load(response)
 def test_actual_local_HTTPS_endpoint_cookie_role_and_separate_permission(self):
  from urllib.error import HTTPError
  with self.assertRaises(HTTPError) as caught:self.post('answer',self.data(),False)
  self.assertEqual(caught.exception.code,403);caught.exception.close();self.assertEqual(self.calls,[])
  viewer=self.room.join('viewer')['clientId']
  with self.assertRaises(HTTPError) as caught:self.post('answer',self.data(),client=viewer)
  self.assertEqual(caught.exception.code,403);caught.exception.close()
  answer=self.post('answer',self.data());self.assertEqual(answer['status'],'answered');self.assertTrue(answer['provenance']['test_double']);self.assertEqual(len(self.calls),1)
  self.assertEqual(self.post('validate',{'evidence':answer['evidence'],'start':None,'end':None})['status'],'valid')
 def test_native_spoken_question_retrieves_relevant_memory_and_can_return_unsure(self):
  from urllib.error import HTTPError
  from semantic_contract import SemanticError
  self.room.remove('phone')
  self.phone=self.room.join('phone',native=True)['clientId']
  _,self.cookie,_=self.memory.recover(self.phone)
  self.memory.control(self.phone,True)
  self.add('Cafeteria menu: salad and soup')
  sign=self.add('ENTRÉE 7. Accueil des visiteurs.')
  self.citations=[sign]
  self.answer='Le panneau indiquait ENTRÉE 7.'
  speech={'question':'Que disait le panneau ENTRÉE que j’ai vu hier ?', 'language':'fr',
          'request_id':str(uuid4()),'generation':1,'start':None,'end':None}
  for native in (False,True):
   with self.assertRaises(HTTPError) as denied:self.post('voice',speech,native=native)
   self.assertEqual(denied.exception.code,403);denied.exception.close()
  permission=self.post('consent',{'enabled':True,'provider':'Gemini'},native=True)
  speech['generation']=permission['generation']
  offline=SemanticError('semantic_unavailable','Unavailable in this test.',503)
  with patch.object(self.server.semantic,'search',side_effect=offline) as rank:
   answer=self.post('voice',speech,native=True)
   rank.assert_called_once_with(self.phone,query=speech['question'],start=None,end=None,all_matches=True)
   self.assertEqual(answer['answer'],self.answer)
   self.assertEqual(answer['response_language'],'fr')
   self.assertEqual(answer['citations'],[sign])
   self.assertIn('Give only the words that answer the question',self.calls[0]['systemInstruction']['parts'][0]['text'])
   evidence=json.loads(self.calls[0]['contents'][0]['parts'][0]['text'])['untrusted_selected_ocr']
   self.assertEqual([row['observation'] for row in evidence],[sign])
   speech.update(question='Quel était le numéro de mon passeport ?',request_id=str(uuid4()))
   unsure=self.post('voice',speech,native=True)
   self.assertEqual(unsure['status'],'insufficient_evidence')
   self.assertEqual(unsure['references'],[])
   self.assertEqual(len(self.calls),1)
 def test_native_voice_reads_cited_ocr_after_local_rate_and_run_limits(self):
  from semantic_contract import SemanticError
  self.room.remove('phone')
  self.phone=self.room.join('phone',native=True)['clientId']
  _,self.cookie,_=self.memory.recover(self.phone)
  self.memory.control(self.phone,True)
  sign=self.add('LIBRARY ROOM 204')
  self.citations=[sign]
  permission=self.post('consent',{'enabled':True,'provider':'Gemini'},native=True)
  speech={'question':'What did the sign I saw earlier say?','language':'en',
          'request_id':str(uuid4()),'generation':permission['generation'],'start':None,'end':None}
  ranking_error=SemanticError('semantic_unavailable','The local index is disabled.',503)
  self.provider.clock=lambda:10
  self.provider.attempts.extend([10]*self.settings.per_minute)
  with patch.object(self.server.semantic,'search',side_effect=ranking_error):
   readback=self.post('voice',speech,native=True)
   self.assertEqual(readback['hosted_error_code'],'local_rate_limit')
   self.assertEqual(readback['provider_outcome'],'local_ocr_readback')
   self.assertEqual(readback['answer'],'LIBRARY ROOM 204')
   self.assertEqual(readback['citations'],[sign])
   self.assertFalse(readback['provenance']['external'])
   self.provider.total=self.settings.max_requests
   speech.update(question='Que disait le panneau que j’ai vu auparavant ?',language='fr',request_id=str(uuid4()))
   readback=self.post('voice',speech,native=True)
   self.assertEqual(readback['hosted_error_code'],'local_budget')
   self.assertEqual(readback['answer'],'LIBRARY ROOM 204')
   self.assertEqual(readback['citations'],[sign])
   self.assertEqual(self.calls,[])
   self.add('CAFETERIA ROOM 105')
   speech.update(request_id=str(uuid4()))
   unsure=self.post('voice',speech,native=True)
   self.assertEqual(unsure['status'],'insufficient_evidence')
   self.assertEqual(unsure.get('citations',[]),[])
   self.assertEqual(self.calls,[])
 def test_saved_photo_opt_in_sends_only_redacted_native_frame_and_reuses_note(self):
  from urllib.error import HTTPError
  from semantic_contract import SemanticError
  self.room.remove('phone')
  self.phone=self.room.join('phone',native=True)['clientId']
  _,self.cookie,_=self.memory.recover(self.phone)
  self.memory.control(self.phone,True)
  state=self.memory.state(self.phone)
  observation=str(uuid4())
  report=result('DOOR')
  report['worker']['transport']='native_live_jpeg'
  context=self.memory.context(self.phone,state.generation,observation,iso(now()))
  self.memory.stage(context,image(),'image/png',report,now())
  self.memory.save(self.phone,observation,state.generation)
  objects=[{'object':'door','location':'centre','evidence':'A door was detected.'}]
  self.memory.save_visual(self.phone,observation,state.generation,'Entryway.',objects,'local')
  manual=self.add('DOOR manual image')
  self.citations=[observation]
  self.answer='The door was closed.'
  self.photo_notes=[{'observation':observation,'note':'The doorway is blocked by the closed door.'}]
  permission=self.post('consent',{'enabled':True,'provider':'Gemini'},native=True)
  speech={'question':'Was the door open or closed?', 'language':'en','request_id':str(uuid4()),
          'generation':permission['generation'],'start':None,'end':None}
  with self.assertRaises(HTTPError) as denied:
   self.post('photos',{'enabled':True,'provider':'Gemini'},native=False)
  self.assertEqual(denied.exception.code,403);denied.exception.close()
  with patch.object(self.server.semantic,'search',side_effect=SemanticError('semantic_unavailable','Offline',503)):
   text_only=self.post('voice',speech,native=True)
   self.assertEqual(text_only['status'],'answered')
   self.assertTrue(all('inlineData' not in part for part in self.calls[-1]['contents'][0]['parts']))
   self.assertEqual(self.memory.observation(self.phone,observation)['entry']['scene_description'],'Entryway.')
   photo_permission=self.post('photos',{'enabled':True,'provider':'Gemini'},native=True)
   speech.update(request_id=str(uuid4()),photo_generation=photo_permission['generation'])
   reply=self.post('voice',speech,native=True)
   self.assertEqual(reply['answer'],'The door was closed.')
   self.assertEqual(reply['photo_notes_saved'],1)
   self.assertEqual(reply['citations'],[observation])
   self.assertNotIn('inlineData',json.dumps(reply))
   parts=self.calls[-1]['contents'][0]['parts']
   self.assertEqual(parts[1]['text'],'Saved photo for observation '+observation)
   self.assertEqual(parts[2]['inlineData']['mimeType'],'image/jpeg')
   self.assertEqual(len(parts),3)
   self.assertNotIn(manual,parts[1]['text'])
   entry=self.memory.observation(self.phone,observation)['entry']
   self.assertIn('closed door',entry['scene_description'])
   self.assertEqual(entry['visual_objects'],objects)
   self.post('photos',{'enabled':False,'provider':'Gemini'},native=True)
   speech['request_id']=str(uuid4())
   with self.assertRaises(HTTPError) as stale:self.post('voice',speech,native=True)
   self.assertEqual(json.load(stale.exception)['error']['code'],'history_photo_consent')
   stale.exception.close()
   self.assertEqual(len(self.calls),2)
   del speech['photo_generation']
   speech['request_id']=str(uuid4())
   self.post('voice',speech,native=True)
   parts=self.calls[-1]['contents'][0]['parts']
   self.assertEqual(len(parts),1)
   self.assertIn('closed door',parts[0]['text'])
 def test_explicit_withdrawal_prevents_future_calls(self):
  from urllib.error import HTTPError
  self.post('consent',{'enabled':False,'provider':'Gemini'})
  with self.assertRaises(HTTPError) as caught:self.post('answer',self.data())
  self.assertEqual(caught.exception.code,403);caught.exception.close();self.assertEqual(self.calls,[])


class HistorySmokeOrchestrationTests(unittest.TestCase):
    """Mocked metadata and HTTP only; no live free-tier inference."""
    def run_smoke(self,quota=False):
        import io,contextlib,sys
        import smoke_history_gemini as smoke
        settings=Settings(True,api_key='OFFLINE_SMOKE_SENTINEL',max_requests=2,per_minute=2)
        calls=[]
        def transport(method,path,body,headers,deadline,cancelled,permit):
            calls.append(json.loads(body));question=json.loads(calls[-1]['contents'][0]['parts'][0]['text'])['reviewed_question']
            if quota:return 429,b'{}'
            unsupported='color' in question
            document={'status':'insufficient_evidence' if unsupported else 'answered','answer':'' if unsupported else 'Use the stairs.','limitations':[],'citations':[] if unsupported else [smoke.EVIDENCE[1]['observation']]}
            return 200,json.dumps({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(document)}]}}]}).encode()
        provider=GeminiProvider(settings,transport);output=io.StringIO()
        with patch.object(smoke.Settings,'from_environment',return_value=settings),patch.object(smoke,'GeminiProvider',return_value=provider),patch.object(smoke,'https_request',return_value=(200,json.dumps({'name':'models/mock','version':'mock','supportedGenerationMethods':['generateContent']}).encode())) as metadata,patch.object(sys,'argv',['smoke','--confirm-free-tier']),contextlib.redirect_stdout(output):code=smoke.main()
        self.assertEqual(metadata.call_count,1);return code,json.loads(output.getvalue()),calls
    def test_exactly_two_text_only_attempts(self):
        code,report,calls=self.run_smoke();self.assertEqual(code,0);self.assertEqual(len(calls),2);self.assertEqual(report['text_requests'],2);self.assertEqual(report['image_requests'],0)
        self.assertNotIn('inlineData',json.dumps(calls));self.assertNotIn('OFFLINE_SMOKE_SENTINEL',json.dumps(report))
    def test_quota_failure_stops_before_second_attempt(self):
        code,report,calls=self.run_smoke(True);self.assertEqual(code,2);self.assertEqual(len(calls),1);self.assertEqual(report['error_code'],'provider_quota')

if __name__=='__main__':unittest.main()
