"""OFFLINE ONLY. Mock HTTP and temporary TLS endpoints; live API calls forbidden."""
import contextlib
import io
import json
import os
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request,urlopen
from uuid import uuid4
from pathlib import Path
from openai_visual import *
from hosted_access import HostedAccess
from visual_answering import VisualRequest,VisualService,VisualError
from test_visual_answering import png
import test_read_text as endpoint_tests

KEY='OFFLINE_TEST_SECRET_SENTINEL'
def response(status='answered',answer='A fixture cup.',state='completed',usage=True):
    if status!='answered':answer=''
    result={'status':state,'output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':json.dumps({'status':status,'answer':answer,'limitations':['Fixture only.'],'visual_observations':[]})}]}]}
    if usage:result['usage']={'input_tokens':120,'output_tokens':15,'total_tokens':135}
    return result

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.no_network=patch('openai_visual.http.client.HTTPSConnection',side_effect=AssertionError('LIVE API FORBIDDEN'));self.no_network.start();self.addCleanup(self.no_network.stop)
        self.settings=Settings(True,'gpt-5.4-mini',KEY);self.access=HostedAccess(self.settings)
        self.on=self.access.control('phone',True);self.permit=self.access.permit('phone',self.on['generation']);self.addCleanup(self.permit.close)
        self.request=VisualRequest('What is in this image?',png(),'image/png',str(uuid4()),'2026-11-24T10:00:00Z',time.monotonic()+5,self.permit.cancelled,'',authorize_send=self.permit)
        import hashlib
        self.request=replace(self.request,image_sha256=hashlib.sha256(self.request.image).hexdigest())
    def transport(self,document=None,status=200):
        def send(body,headers,deadline,cancelled,permit):
            with permit.send_guard():pass
            return status,json.dumps(response() if document is None else document).encode()
        return Mock(side_effect=send)
    def test_disabled_missing_config_no_http(self):
        for settings in (Settings(),Settings(True,'gpt-5.4-mini',''),Settings(True,'',KEY)):
            transport=Mock();result=OpenAIProvider(settings,transport).answer(self.request)
            self.assertEqual(result['status'],'provider_unavailable');transport.assert_not_called()
    def test_environment_disabled_does_not_read_key(self):
        with patch.dict(os.environ,{'ORAYA_OPENAI_ENABLED':'0'},clear=True),patch.object(os.environ,'get',wraps=os.environ.get) as get:
            self.assertFalse(Settings.from_environment().configured);self.assertNotIn('OPENAI_API_KEY',[c.args[0] for c in get.call_args_list])
        with patch.dict(os.environ,{'ORAYA_OPENAI_ENABLED':'1','ORAYA_OPENAI_MODEL':'gpt-5.4-mini','OPENAI_API_KEY':KEY},clear=True):self.assertTrue(Settings.from_environment().configured)
        self.assertNotIn(KEY,repr(self.settings))
    def test_configuration_bounds_and_no_secret_in_errors(self):
        for kw in ({'per_minute':7},{'max_requests':101},{'timeout':30},{'max_output_tokens':2048},{'model':'https://evil.invalid'},{'api_key':KEY+'\n'}):
            with self.subTest(kw=list(kw)),self.assertRaises(ValueError):replace(self.settings,**kw)
    def test_explicit_consent_required_withdrawn_and_other_phone_off(self):
        send=self.transport();provider=OpenAIProvider(self.settings,send)
        with self.assertRaises(VisualError):provider.answer(replace(self.request,authorize_send=None))
        self.access.control('phone',False)
        with self.assertRaises(VisualError):provider.answer(self.request)
        self.assertFalse(self.access.describe('other')['consent']);send.assert_not_called()
    def test_payload_has_only_current_question_image_and_strict_schema(self):
        send=self.transport();result=OpenAIProvider(self.settings,send).answer(self.request);body,headers,deadline,cancelled,permit=send.call_args.args
        payload=json.loads(body);content=payload['input'][0]['content']
        self.assertEqual(content[0],{'type':'input_text','text':self.request.question});self.assertEqual(base64.b64decode(content[1]['image_url'].split(',')[1]),self.request.image)
        self.assertEqual(len(content),2);self.assertEqual(payload['model'],'gpt-5.4-mini');self.assertFalse(payload['store']);self.assertNotIn('tools',payload)
        self.assertEqual(payload['text']['format']['type'],'json_schema');self.assertTrue(payload['text']['format']['strict']);self.assertEqual(payload['text']['format']['schema'],SCHEMA)
        self.assertEqual(payload['max_output_tokens'],512);self.assertEqual(content[1]['detail'],'low');self.assertLessEqual(deadline,self.request.deadline)
        for private in (KEY,self.request.request_id,self.request.captured_at,'session_identity','history'):self.assertNotIn(private,body.decode())
        self.assertEqual(headers['Authorization'],'Bearer '+KEY);self.assertEqual(result['usage']['total_tokens'],135);send.assert_called_once()
    def test_same_capture_ocr_only_and_image_question_bounds(self):
        send=self.transport();provider=OpenAIProvider(self.settings,send)
        evidence={'request_id':self.request.request_id,'image_sha256':self.request.image_sha256,'raw_text':'OCR fixture'}
        provider.answer(replace(self.request,ocr_evidence=evidence));self.assertIn('OCR fixture',send.call_args.args[0].decode())
        for request in (replace(self.request,image=b'x'*(2*1024*1024+1)),replace(self.request,question='x'*501),replace(self.request,ocr_evidence={**evidence,'image_sha256':'0'*64})):
            before=send.call_count
            with self.assertRaises(VisualError):provider.answer(request)
            self.assertEqual(send.call_count,before)
    def test_valid_insufficient_and_refusal_usage(self):
        result=OpenAIProvider(self.settings,self.transport(response('insufficient_evidence'))).answer(self.request);self.assertEqual(result['status'],'insufficient_evidence');self.assertEqual(result['answer'],'')
        document={'status':'completed','usage':{'input_tokens':10,'output_tokens':2,'total_tokens':12},'output':[{'type':'message','role':'assistant','content':[{'type':'refusal','refusal':'private refusal text'}]}]}
        result=OpenAIProvider(self.settings,self.transport(document)).answer(self.request)
        self.assertEqual(result['status'],'unsupported_request');self.assertEqual(result['provider_outcome'],'refusal');self.assertEqual(result['usage']['total_tokens'],12);self.assertNotIn('private refusal text',str(result))
    def test_auth_quota_rate_http_and_no_retry(self):
        for status,document,code in ((401,{},'provider_auth'),(403,{},'provider_auth'),(429,{'error':{'code':'insufficient_quota','message':KEY}},'provider_quota'),(429,{},'provider_rate_limit'),(400,{},'provider_configuration'),(404,{},'provider_configuration'),(500,{},'provider_http')):
            send=self.transport(document,status)
            with self.subTest(status=status,code=code),self.assertRaises(VisualError) as error:OpenAIProvider(self.settings,send).answer(self.request)
            self.assertEqual(error.exception.code,code);self.assertNotIn(KEY,str(error.exception));send.assert_called_once()
        with self.assertRaises(VisualError) as error:OpenAIProvider(self.settings,Mock(return_value=(401,b'non-JSON private error'))).answer(self.request)
        self.assertEqual(error.exception.code,'provider_auth')
    def test_network_timeout_and_cancellation_no_retry(self):
        for error,code in ((TimeoutError(KEY),'provider_timeout'),(OSError(KEY),'provider_network')):
            send=Mock(side_effect=error)
            with self.assertRaises(VisualError) as caught:OpenAIProvider(self.settings,send).answer(self.request)
            self.assertEqual(caught.exception.code,code);self.assertNotIn(KEY,str(caught.exception));send.assert_called_once()
        self.request.cancelled.set();send=Mock()
        with self.assertRaises(VisualError):OpenAIProvider(self.settings,send).answer(self.request)
        send.assert_not_called()
    def test_malformed_and_incomplete_not_scene_answers_and_usage_retained(self):
        samples=[b'bad JSON',json.dumps(response(state='incomplete')).encode(),json.dumps({'status':'completed','output':[]}).encode()]
        bad=response();bad['output'][0]['content'][0]['text']='{"status":"answered","answer":"x","limitations":[],"visual_observations":[],"confidence":0.99}';samples.append(json.dumps(bad).encode())
        duplicate=response();duplicate['output'][0]['content'][0]['text']='{"status":"answered","status":"answered","answer":"x","limitations":[],"visual_observations":[]}';samples.append(json.dumps(duplicate).encode())
        for raw in samples:
            with self.subTest(raw_size=len(raw)),self.assertRaises(VisualError):OpenAIProvider(self.settings,Mock(return_value=(200,raw))).answer(self.request)
        with self.assertRaises(VisualError) as caught:OpenAIProvider(self.settings,self.transport(response(state='incomplete'))).answer(self.request)
        self.assertEqual(caught.exception.details['usage']['total_tokens'],135)
    def test_local_frequency_and_server_run_limits_not_reset_by_consent(self):
        clock=[0];send=self.transport();provider=OpenAIProvider(replace(self.settings,max_requests=3),send,clock=lambda:clock[0])
        provider.answer(self.request);provider.answer(self.request)
        with self.assertRaises(VisualError) as error:provider.answer(self.request)
        self.assertEqual(error.exception.code,'local_rate_limit');clock[0]=60;provider.answer(self.request)
        clock[0]=120
        with self.assertRaises(VisualError) as error:provider.answer(self.request)
        self.assertEqual(error.exception.code,'local_budget');self.assertEqual(send.call_count,3)
    def test_withdrawal_during_response_discards_result(self):
        def send(*args):self.access.control('phone',False);return 200,json.dumps(response()).encode()
        with self.assertRaises(VisualError):OpenAIProvider(self.settings,send).answer(self.request)
    def test_no_http_before_withdrawn_send_guard(self):
        sent=[]
        def send(body,headers,deadline,cancelled,permit):
            self.access.control('phone',False)
            with permit.send_guard():sent.append(body)
        with self.assertRaises(VisualError):OpenAIProvider(self.settings,send).answer(self.request)
        self.assertEqual(sent,[])
    def test_logs_repr_and_usage_do_not_contain_credentials_or_content(self):
        out=io.StringIO();send=self.transport()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):result=OpenAIProvider(self.settings,send).answer(self.request)
        self.assertEqual(out.getvalue(),'')
        for private in (KEY,self.request.question,str(self.request.image)):self.assertNotIn(private,repr(self.request)+repr(self.settings)+str(result.get('usage')))
    def test_service_external_requires_enable_and_permit_and_preserves_usage(self):
        provider=OpenAIProvider(self.settings,self.transport());service=VisualService(provider,allow_external=True)
        result=service.execute(lambda:self.request.image,'image/png',self.request.question,self.request.request_id,self.request.captured_at,self.request.deadline,authorize_send=self.permit)
        self.assertEqual(result['status'],'answered');self.assertEqual(result['usage']['total_tokens'],135);self.assertTrue(result['provenance']['external'])

class MockTransportTests(unittest.TestCase):
    def test_fixed_tls_origin_no_redirect_or_retry(self):
        settings=Settings(True,'gpt-5.4-mini',KEY);access=HostedAccess(settings);on=access.control('phone',True);permit=access.permit('phone',on['generation'])
        connection=Mock();connection.sock=Mock();reply=Mock();reply.status=302;reply.read1.side_effect=[b'{}',b''];connection.getresponse.return_value=reply
        with patch('openai_visual.http.client.HTTPSConnection',return_value=connection) as factory:
            status,raw=https_post(b'{}',{'Authorization':'Bearer '+KEY},time.monotonic()+1,permit.cancelled,permit)
        self.assertEqual(status,302);factory.assert_called_once();self.assertEqual(factory.call_args.args,('api.openai.com',443));connection.request.assert_called_once();self.assertEqual(connection.request.call_args.args[:2],('POST','/v1/responses'));connection.set_debuglevel.assert_called_once_with(0);connection.close.assert_called();permit.close()

    def test_transport_deadline_interrupts_socket_without_retry(self):
        settings=Settings(True,'gpt-5.4-mini',KEY);access=HostedAccess(settings);on=access.control('phone',True);permit=access.permit('phone',on['generation'])
        interrupted=threading.Event();connection=Mock();connection.sock=Mock();connection.sock.shutdown.side_effect=lambda *args:interrupted.set()
        reply=Mock();reply.status=200
        def read(*args):interrupted.wait(1);return b''
        reply.read1.side_effect=read;connection.getresponse.return_value=reply
        # Windows trust-context setup can exceed the old 50 ms budget. This test
        # measures interruption of an established mocked socket, not TLS setup time.
        tls_context=ssl.create_default_context()
        with patch('openai_visual.http.client.HTTPSConnection',return_value=connection) as factory, patch('openai_visual.ssl.create_default_context',return_value=tls_context):
            with self.assertRaises(TimeoutError):https_post(b'{}',{},time.monotonic()+.2,permit.cancelled,permit)
        self.assertTrue(interrupted.is_set());connection.request.assert_called_once();factory.assert_called_once()
        self.assertTrue(factory.call_args.kwargs['context'].check_hostname);self.assertEqual(factory.call_args.kwargs['context'].verify_mode,ssl.CERT_REQUIRED);permit.close()

class HostedEndpointTests(unittest.TestCase):
    setUp=endpoint_tests.EndpointTests.setUp
    tearDown=endpoint_tests.EndpointTests.tearDown
    def setup_hosted(self):
        self.settings=Settings(True,'gpt-5.4-mini',KEY);self.server.hosted=HostedAccess(self.settings)
        def fake(body,headers,deadline,cancelled,permit):
            with permit.send_guard():pass
            return 200,json.dumps(response()).encode()
        self.send=Mock(side_effect=fake);self.server.visual=VisualService(OpenAIProvider(self.settings,self.send),allow_external=True)
        self.client=self.server.room.join('phone')['clientId']
    def post(self,path,data=None,**headers):
        body=png() if path=='/api/visual-answer' else json.dumps(data or {}).encode()
        req=Request(self.base+path,data=body,headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':self.client,'Content-Type':'image/png' if path=='/api/visual-answer' else 'application/json','X-Oraya-Question':quote('What is in this image?'),'X-Oraya-Request':str(uuid4()),'X-Oraya-Captured-At':'2026-11-24T10:00:00Z',**headers})
        with urlopen(req,context=self.context,timeout=5) as reply:return json.load(reply)
    def test_http_explicit_optin_withdraw_and_memory_independence(self):
        self.setup_hosted();self.assertFalse(self.post('/api/visual-config')['consent'])
        with self.assertRaises(HTTPError) as error:self.post('/api/visual-answer')
        self.assertEqual(error.exception.code,403);error.exception.close();self.send.assert_not_called()
        on=self.post('/api/visual-consent',{'enabled':True});result=self.post('/api/visual-answer',**{'X-Oraya-Hosted-Generation':str(on['generation'])})
        self.assertEqual(result['status'],'answered');self.assertEqual(result['usage']['total_tokens'],135)
        self.post('/api/visual-consent',{'enabled':False})
        with self.assertRaises(HTTPError) as error:self.post('/api/visual-answer',**{'X-Oraya-Hosted-Generation':str(on['generation'])})
        self.assertEqual(error.exception.code,403);error.exception.close();self.assertEqual(self.send.call_count,1)
    def test_new_phone_and_viewer_cannot_inherit_consent(self):
        self.setup_hosted();self.post('/api/visual-consent',{'enabled':True});self.server.room.leave(self.client);self.client=self.server.room.join('phone')['clientId']
        self.assertFalse(self.post('/api/visual-config')['consent'])
        viewer=self.server.room.join('viewer')['clientId']
        with self.assertRaises(HTTPError) as error:self.post('/api/visual-config',**{'X-Oraya-Client':viewer})
        self.assertEqual(error.exception.code,403);error.exception.close();self.send.assert_not_called()

if __name__=='__main__':unittest.main()
