"""OFFLINE Gemini adapter/consent tests. Dummy key, mocked HTTP, no live API."""
import contextlib,hashlib,io,json,os,threading,time,unittest
from dataclasses import replace
from unittest.mock import Mock,patch
from uuid import uuid4
import gemini_visual as g
from hosted_access import HostedAccess
from openai_visual import Settings as OpenAISettings
from visual_answering import VisualRequest,VisualService,VisualError
from test_visual_answering import png
KEY='OFFLINE_GEMINI_SECRET_SENTINEL'
def document(status='answered',answer='A red circle and a blue square.'):
 return {'candidates':[{'finishReason':'STOP','content':{'role':'model','parts':[{'text':json.dumps({'status':status,'answer':answer if status=='answered' else '','limitations':[],'visual_observations':[{'object':'cup','location':'on a table','evidence':'a cup is visible beside the table edge'}] if status=='answered' else []})}]}}],'usageMetadata':{'promptTokenCount':35,'candidatesTokenCount':20,'totalTokenCount':60,'thoughtsTokenCount':5}}
class GeminiTests(unittest.TestCase):
 def setUp(self):
  p=patch('gemini_visual.http.client.HTTPSConnection',side_effect=AssertionError('LIVE API FORBIDDEN'));p.start();self.addCleanup(p.stop)
  self.settings=g.Settings(True,api_key=KEY,per_minute=6,max_requests=10);self.access=HostedAccess(self.settings)
  on=self.access.control('phone',True,'Gemini');self.permit=self.access.permit('phone',on['generation']);self.addCleanup(self.permit.close)
  image=png();self.request=VisualRequest('What shapes are in this image?',image,'image/png',str(uuid4()),'2026-11-26T10:00:00Z',time.monotonic()+5,self.permit.cancelled,hashlib.sha256(image).hexdigest(),authorize_send=self.permit)
 def send(self,d=None,status=200):return Mock(return_value=(status,json.dumps(document() if d is None else d).encode()))
 def test_disabled_and_missing_no_credentials_read_or_http(self):
  with patch.dict(os.environ,{'ORAYA_GEMINI_ENABLED':'0'},clear=True),patch.object(os.environ,'get',wraps=os.environ.get) as get:
   self.assertFalse(g.Settings.from_environment().configured);self.assertNotIn('GEMINI_API_KEY',[c.args[0] for c in get.call_args_list]);self.assertNotIn('OPENAI_API_KEY',[c.args[0] for c in get.call_args_list])
  for s in (g.Settings(),g.Settings(True)):
   send=self.send();self.assertEqual(g.GeminiProvider(s,send).answer(self.request)['status'],'provider_unavailable');send.assert_not_called()
  self.assertNotIn(KEY,repr(self.settings))
 def test_config_bounds_and_paid_model_refused(self):
  for kw in ({'model':'gemini-paid-unknown'},{'api_key':KEY+'\n'},{'timeout':30},{'max_requests':101},{'per_minute':7}):
   with self.assertRaises(ValueError):replace(self.settings,**kw)
 def test_payload_language_image_and_no_history_or_key_in_body(self):
  for lang,q in [('en',self.request.question),('fr','Décris cette image.')]:
   send=self.send();r=g.GeminiProvider(self.settings,send).answer(replace(self.request,response_language=lang,question=q));args=send.call_args.args;payload=json.loads(args[2]);parts=payload['contents'][0]['parts']
   self.assertEqual(args[:2],('POST','/v1beta/models/'+g.DEFAULT_MODEL+':generateContent'));self.assertEqual(args[3]['x-goog-api-key'],KEY);self.assertEqual(parts[1]['text'],q);self.assertEqual(base64_decode(parts[0]['inlineData']['data']),self.request.image)
   self.assertEqual(payload['generationConfig']['candidateCount'],1);self.assertEqual(payload['generationConfig']['responseJsonSchema'],g.SCHEMA);self.assertNotIn('tools',payload);self.assertEqual(len(parts),2)
   self.assertIn('French' if lang=='fr' else 'English',payload['systemInstruction']['parts'][0]['text']);self.assertEqual(r['usage'],{'input_tokens':35,'output_tokens':20,'total_tokens':60});send.assert_called_once()
   for private in (KEY,self.request.request_id,self.request.captured_at,'session_identity'):self.assertNotIn(private,args[2].decode())
 def test_same_capture_and_bounds(self):
  send=self.send();p=g.GeminiProvider(self.settings,send)
  for kw in ({'image':b'bad'},{'image_sha256':'bad'},{'question':'x'*501},{'image':b'x'*(2*1024*1024+1)},{'ocr_evidence':{'request_id':'wrong','image_sha256':self.request.image_sha256,'raw_text':'PRIVATE'}}):
   with self.assertRaises(VisualError):p.answer(replace(self.request,**kw))
  send.assert_not_called()
 def test_auth_quota_network_timeout_and_no_retry(self):
  for status,code in [(401,'provider_auth'),(403,'provider_auth'),(429,'provider_quota'),(404,'provider_configuration'),(500,'provider_http')]:
   send=self.send({'error':{'message':KEY+' PRIVATE CONTENT'}},status)
   with self.assertRaises(VisualError) as e:g.GeminiProvider(self.settings,send).answer(self.request)
   self.assertEqual(e.exception.code,code);self.assertNotIn(KEY,str(e.exception));self.assertNotIn('PRIVATE CONTENT',str(e.exception));send.assert_called_once()
  for exc,code in [(TimeoutError(KEY),'provider_timeout'),(OSError(KEY),'provider_network')]:
   send=Mock(side_effect=exc)
   with self.assertRaises(VisualError) as e:g.GeminiProvider(self.settings,send).answer(self.request)
   self.assertEqual(e.exception.code,code);self.assertNotIn(KEY,str(e.exception));send.assert_called_once()
 def test_valid_empty_insufficient_blocked_and_malformed(self):
  send=self.send(document('insufficient_evidence'));self.assertEqual(g.GeminiProvider(self.settings,send).answer(self.request)['status'],'insufficient_evidence')
  for d in ({'promptFeedback':{'blockReason':'SAFETY'}},{'candidates':[{'finishReason':'SAFETY'}]}):self.assertEqual(g.GeminiProvider(self.settings,self.send(d)).answer(self.request)['provider_outcome'],'refusal')
  for raw in (b'not json',b'{"candidates":[],"candidates":[]}',json.dumps(document(answer='')).encode(),json.dumps({'candidates':[{'finishReason':'MAX_TOKENS'}]}).encode(),b'{}'):
   with self.assertRaises(VisualError):g.GeminiProvider.parse(200,raw)
 def test_no_consent_wrong_provider_withdrawal_or_stale(self):
  send=self.send()
  with self.assertRaises(VisualError):g.GeminiProvider(self.settings,send).answer(replace(self.request,authorize_send=None))
  old=HostedAccess(OpenAISettings(True,'offline-model',KEY));on=old.control('old',True);permit=old.permit('old',on['generation']);self.addCleanup(permit.close)
  with self.assertRaises(VisualError):g.GeminiProvider(self.settings,send).answer(replace(self.request,authorize_send=permit,cancelled=permit.cancelled))
  old.settings=self.settings;self.assertFalse(old.describe('old')['consent'])
  with self.assertRaises(VisualError):old.control('old',True)
  self.assertTrue(old.control('old',True,'Gemini')['consent'])
  self.access.control('phone',False)
  with self.assertRaises(VisualError):g.GeminiProvider(self.settings,send).answer(self.request)
  send.assert_not_called()
 def test_cancellation_during_reply_discards_answer(self):
  def send(*args):self.access.control('phone',False);return 200,json.dumps(document()).encode()
  with self.assertRaises(VisualError):g.GeminiProvider(self.settings,send).answer(self.request)
 def test_budget_dedup_and_redacted_diagnostics(self):
  send=self.send();p=g.GeminiProvider(replace(self.settings,max_requests=1),send)
  with self.assertLogs('gemini_visual',level='INFO') as capture:
   p.answer(self.request)
   with self.assertRaises(VisualError) as duplicate:p.answer(self.request)
   with self.assertRaises(VisualError) as limit:p.answer(replace(self.request,request_id=str(uuid4())))
  self.assertEqual(duplicate.exception.code,'duplicate_request')
  self.assertEqual(limit.exception.code,'local_budget')
  self.assertEqual(limit.exception.details,{'limit':'server_run','configured_limit':1,'retry_after_seconds':None,
    'reset':'server_restart','google_called':False,'upstream_calls':0})
  self.assertIn('upstream_calls=1',capture.output[0])
  self.assertNotIn(KEY,' '.join(capture.output))
  self.assertNotIn(self.request.question,' '.join(capture.output))
  send.assert_called_once()
 def test_normal_limit_and_distinct_google_429(self):
  clock=[0];send=self.send();p=g.GeminiProvider(g.Settings(True,api_key=KEY),send,lambda:clock[0])
  for stamp in (0,60,120,180):
   clock[0]=stamp
   p.answer(replace(self.request,request_id=str(uuid4())))
  with self.assertRaises(VisualError) as rate:p.answer(replace(self.request,request_id=str(uuid4())))
  self.assertEqual(rate.exception.code,'local_rate_limit')
  self.assertEqual(rate.exception.details['retry_after_seconds'],60)
  self.assertFalse(rate.exception.details['google_called'])
  clock[0]=240
  send.return_value=429,b'{"error":{"status":"RESOURCE_EXHAUSTED","message":"private"}}'
  with self.assertRaises(VisualError) as quota:p.answer(replace(self.request,request_id=str(uuid4())))
  self.assertEqual(quota.exception.code,'provider_quota')
  self.assertEqual(quota.exception.details['upstream_status'],'RESOURCE_EXHAUSTED')
  self.assertTrue(quota.exception.details['google_called'])
  self.assertEqual(send.call_count,5)
  self.assertNotIn('private',str(quota.exception))
 def test_connection_failure_before_post_does_not_charge(self):
  p=g.GeminiProvider(self.settings)
  connection=Mock()
  connection.connect.side_effect=OSError('test connect failure')
  with patch('gemini_visual.http.client.HTTPSConnection',return_value=connection):
   for _ in range(2):
    with self.assertRaises(VisualError) as error:p.answer(self.request)
    self.assertEqual(error.exception.code,'provider_network')
    self.assertFalse(error.exception.details['google_called'])
  self.assertEqual(p.total,0)
  connection.request.assert_not_called()
 def test_transport_fixed_host_header_not_url_and_one_request(self):
  connection=Mock();connection.sock=Mock();reply=Mock();reply.status=200;reply.read1.side_effect=[b'{}',b''];connection.getresponse.return_value=reply
  with patch('gemini_visual.http.client.HTTPSConnection',return_value=connection) as make:
   g.https_request('POST','/v1beta/models/'+g.DEFAULT_MODEL+':generateContent',b'{}',{'x-goog-api-key':KEY},time.monotonic()+2,self.permit.cancelled,self.permit)
  self.assertEqual(make.call_args.args,('generativelanguage.googleapis.com',443));connection.request.assert_called_once();self.assertNotIn(KEY,connection.request.call_args.args[1]);connection.set_debuglevel.assert_called_once_with(0);connection.close.assert_called()
 def test_model_change_invalidates_active_consent(self):
  self.access.settings=replace(self.settings,model='gemini-2.5-flash-lite')
  with self.assertRaises(VisualError):self.permit.check()
  self.assertFalse(self.access.describe('phone')['consent'])
 def test_service_cancellation_keeps_gate_until_provider_finishes(self):
  started=threading.Event();release=threading.Event();send=self.send()
  def delayed(*args):started.set();release.wait(2);return send(*args)
  service=VisualService(g.GeminiProvider(self.settings,delayed),allow_external=True)
  def cancel():started.wait(1);self.permit.cancelled.set()
  t=threading.Thread(target=cancel);t.start()
  try:
   with self.assertRaises(VisualError):service.execute(lambda:self.request.image,'image/png',self.request.question,self.request.request_id,self.request.captured_at,self.request.deadline,authorize_send=self.permit)
  finally:release.set();t.join();service.close()

def base64_decode(value):
 import base64
 return base64.b64decode(value)
if __name__=='__main__':unittest.main()
