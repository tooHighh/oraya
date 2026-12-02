"""Additional OFFLINE endpoint, transport and smoke orchestration tests. No API calls."""
import contextlib,io,json,socket,sys,threading,time,unittest
from dataclasses import replace
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request,urlopen
from uuid import uuid4
import test_read_text as endpoints
import gemini_visual as g
import smoke_gemini as smoke
from hosted_access import HostedAccess
from visual_answering import VisualService
from test_gemini_visual import document,KEY
from test_visual_answering import png
class EndpointTests(unittest.TestCase):
 setUp=endpoints.EndpointTests.setUp
 tearDown=endpoints.EndpointTests.tearDown
 def configure(self):
  self.server.hosted=HostedAccess(g.Settings(True,api_key=KEY,per_minute=6));self.send=Mock(return_value=(200,json.dumps(document()).encode()));self.server.visual=VisualService(g.GeminiProvider(self.server.hosted.settings,self.send),allow_external=True);self.client=self.server.room.join('phone')['clientId']
 def post(self,path,data=None,*,native=False,**extra):
  image=path=='/api/visual-answer';headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':self.client,'Content-Type':'image/png' if image else 'application/json','X-Oraya-Request':str(uuid4()),'X-Oraya-Captured-At':'2026-11-26T10:00:00Z','X-Oraya-Question':quote('Décris cette image.'),'X-Oraya-Language':'fr',**extra}
  if native:
   headers.pop('Origin');headers['X-Oraya-Native']='react-native'
  with urlopen(Request(self.base+path,data=png() if image else json.dumps(data or {}).encode(),headers=headers),context=self.context,timeout=5) as r:return json.load(r)
 def test_real_local_endpoint_requires_named_gemini_consent_and_preserves_french(self):
  self.configure()
  for consent in ({'enabled':True},{'enabled':True,'provider':'OpenAI'}):
   with self.assertRaises(HTTPError) as e:self.post('/api/visual-consent',consent)
   self.assertEqual(e.exception.code,403);e.exception.close()
  self.send.assert_not_called();on=self.post('/api/visual-consent',{'enabled':True,'provider':'Gemini'});r=self.post('/api/visual-answer',**{'X-Oraya-Hosted-Generation':str(on['generation'])})
  self.assertEqual(r['status'],'answered');self.assertEqual(r['response_language'],'fr');self.assertEqual(r['provenance']['provider'],'Google/Gemini');self.service.execute.assert_called_once();self.assertIn('French',json.loads(self.send.call_args.args[2])['systemInstruction']['parts'][0]['text']);self.assertTrue(any('same-capture OCR evidence' in part.get('text','') for part in json.loads(self.send.call_args.args[2])['contents'][0]['parts']))
 def test_native_open_ended_speech_reaches_gemini_with_opt_in(self):
  self.configure()
  self.server.room.remove('phone')
  self.client=self.server.room.join('phone',native=True)['clientId']
  question='What is written on the label in front of me?'
  headers={'X-Oraya-Voice-Fallback':'1','X-Oraya-Question':quote(question),'X-Oraya-Language':'en'}
  with self.assertRaises(HTTPError) as e:self.post('/api/visual-answer',native=True,**headers)
  self.assertEqual(e.exception.code,403);e.exception.close();self.send.assert_not_called()
  self.post('/api/visual-consent',{'enabled':True,'provider':'Gemini'},native=True)
  response=self.post('/api/visual-answer',native=True,**headers)
  self.assertEqual(response['status'],'answered')
  payload=json.loads(self.send.call_args.args[2])
  self.assertIn({'text':question},payload['contents'][0]['parts'])
  instructions=payload['systemInstruction']['parts'][0]['text']
  self.assertIn('using only the current image',instructions)
  self.assertIn('give only the words that answer the question',instructions)
  self.assertIn('insufficient_evidence',instructions)
  self.assertIn('cannot operate the app',instructions)
  self.send.reset_mock()
  unsafe=self.post('/api/visual-answer',native=True,**(headers|{'X-Oraya-Question':quote('Is it safe to cross?')}))
  self.assertEqual(unsafe['status'],'unsupported_request');self.send.assert_not_called()
 def test_normal_server_default_cannot_enable_openai(self):
  self.assertEqual(self.server.hosted.describe('offline')['provider'],'Gemini');self.assertFalse(self.server.hosted.settings.enabled)
  with patch.dict('os.environ',{'ORAYA_OPENAI_ENABLED':'1','ORAYA_GEMINI_ENABLED':'0'},clear=True),patch.object(g.os.environ,'get',wraps=g.os.environ.get) as get:
   self.assertFalse(g.Settings.from_environment().enabled);self.assertNotIn('OPENAI_API_KEY',[v.args[0] for v in get.call_args_list])
class SmokeAndTransportTests(unittest.TestCase):
 def test_transport_interrupts_deadline_without_retry(self):
  access=HostedAccess(g.Settings(True,api_key=KEY));on=access.control('phone',True,'Gemini');permit=access.permit('phone',on['generation']);self.addCleanup(permit.close)
  interrupted=threading.Event();conn=Mock();conn.sock=Mock();conn.sock.shutdown.side_effect=lambda *a:interrupted.set();reply=Mock();reply.status=200
  reply.read1.side_effect=lambda *a:(interrupted.wait(1) and b'') or b'';conn.getresponse.return_value=reply
  context=g.ssl.create_default_context()
  with patch('gemini_visual.http.client.HTTPSConnection',return_value=conn) as make,patch('gemini_visual.ssl.create_default_context',return_value=context):
   with self.assertRaises(TimeoutError):g.https_request('POST','/v1beta/models/'+g.DEFAULT_MODEL+':generateContent',b'{}',{},time.monotonic()+.2,permit.cancelled,permit)
  self.assertTrue(interrupted.is_set());make.assert_called_once();conn.request.assert_called_once()
 def run_smoke(self,metadata_status=200,generation_status=200):
  metadata=Mock(return_value=(metadata_status,json.dumps({'name':'models/'+g.DEFAULT_MODEL,'version':'offline','supportedGenerationMethods':['generateContent']}).encode()));send=Mock(return_value=(generation_status,json.dumps(document()).encode()));out=io.StringIO()
  provider=g.GeminiProvider(g.Settings(True,api_key=KEY),send)
  with patch.object(smoke.Settings,'from_environment',return_value=g.Settings(True,api_key=KEY)),patch.object(smoke,'https_request',metadata),patch.object(smoke,'GeminiProvider',return_value=provider),patch.object(sys,'argv',['smoke','--confirm-free-tier']),contextlib.redirect_stdout(out):code=smoke.main()
  return code,json.loads(out.getvalue()),metadata,send
 def test_smoke_exactly_one_metadata_and_one_image_and_sanitized_output(self):
  code,r,metadata,send=self.run_smoke();self.assertEqual(code,0);metadata.assert_called_once();send.assert_called_once();self.assertEqual(r['image_requests'],1);self.assertTrue(r['basic_expected_words_present']);self.assertNotIn(KEY,json.dumps(r))
 def test_smoke_metadata_failure_sends_no_image(self):
  code,r,metadata,send=self.run_smoke(metadata_status=403);self.assertEqual(code,2);send.assert_not_called();self.assertEqual(r['image_requests'],0)
 def test_smoke_quota_failure_stops_at_one_request(self):
  code,r,metadata,send=self.run_smoke(generation_status=429);self.assertEqual(code,2);send.assert_called_once();self.assertEqual(r['error_code'],'provider_quota');self.assertEqual(r['image_requests'],1)
if __name__=='__main__':unittest.main()
