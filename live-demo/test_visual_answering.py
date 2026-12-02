"""OFFLINE provider doubles, synthetic images, real local TLS. No external calls/models."""
import hashlib
import io
import json
import threading
import time
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import quote
from uuid import uuid4
from PIL import Image
from unittest.mock import patch
from visual_answering import *
import test_read_text as endpoint_tests

class TestProvider:
    provenance={'provider':'deterministic-test','model':'fixture-only','real_inference':False,'test_double':True,'external':False}
    def __init__(self,result=None):self.result=result or {'status':'answered','answer':'<b>A test cup</b> & spoon','limitations':['Synthetic fixture, not real inference.']};self.calls=[]
    def answer(self,request):self.calls.append(request);return self.result

def png(w=40,h=30):
    out=io.BytesIO();Image.new('RGB',(w,h),'white').save(out,'PNG');return out.getvalue()

class VisualBoundaryTests(unittest.TestCase):
    def run_request(self,service=None,**kw):
        return (service or VisualService()).execute(**dict(read_image=lambda:png(),mime='image/png',question='What is in this image?',request_id=str(uuid4()),captured_at='2026-11-24T10:00:00Z',deadline=time.monotonic()+2)|kw)
    def test_default_is_honestly_unavailable_and_has_evidence(self):
        result=self.run_request();self.assertEqual(result['status'],'provider_unavailable');self.assertEqual(result['answer'],'');self.assertFalse(result['provenance']['real_inference']);self.assertFalse(result['provenance']['test_double']);self.assertEqual(result['capture_reference']['image_sha256'],hashlib.sha256(png()).hexdigest())
    def test_answer_and_insufficient_evidence_are_distinct(self):
        for status,answer in (('answered','Fixture only'),('insufficient_evidence','')):
            provider=TestProvider({'status':status,'answer':answer,'limitations':['Unclear image.']});result=self.run_request(VisualService(provider))
            self.assertEqual(result['status'],status);self.assertEqual(result['answer'],answer);self.assertTrue(result['provenance']['test_double']);self.assertIn('untrusted evidence',provider.calls[0].instructions)
    def test_current_visual_and_unsupported_history_safety_identity(self):
        provider=TestProvider();service=VisualService(provider)
        allowed=('What is in front of me?','What color is this cup?','How many cups are in this image?','Describe this image.','Describe visible objects in this image that may obstruct walking.','What is written on this sign?','Explain this text.')
        denied=('What was on the door?','What did you see earlier?','What is the safe route here?','Who is this person?','What is this person name?','Read the text','What does this say about medicine?','What was written on this sign yesterday?')
        for q in allowed:self.assertTrue(supports_question(q));self.run_request(service,question=q)
        before=len(provider.calls)
        for q in denied:self.assertFalse(supports_question(q));self.assertEqual(self.run_request(service,question=q)['status'],'unsupported_request')
        self.assertEqual(len(provider.calls),before)
    def test_french_current_scene_and_text_are_separate_from_historical_recall(self):
        for q in ('Décris cette image, y compris les objets proches et le texte visible.','Décris cette image en indiquant les objets visibles qui pourraient gêner la marche.','Explique ce texte.','Qu’est-ce qui est écrit sur ce document ?'):
            self.assertTrue(supports_question(q,'fr'),q)
        for q in ('Où ai-je vu mes clés hier ?','Qu’est-ce que j’ai vu précédemment ?'):
            self.assertFalse(supports_question(q,'fr'),q)
    def test_structured_visible_objects_are_deduplicated_and_bounded(self):
        provider=TestProvider({'status':'answered','answer':'Keys on a table.','limitations':[],'visual_observations':[{'object':'keys','location':'on a table','evidence':'a keyring is visible'},{'object':'Keys','location':'ON A TABLE','evidence':'duplicate observation'}]})
        result=self.run_request(VisualService(provider));self.assertEqual(len(result['visual_observations']),1)
        provider.result={'status':'answered','answer':'Keys on a table.','limitations':[],'visual_observations':[{'object':'keys','location':'table','evidence':'e' * 241}]}
        with self.assertRaises(VisualError):self.run_request(VisualService(provider))
    def test_external_provider_is_never_called(self):
        provider=TestProvider();provider.provenance={**provider.provenance,'external':True}
        with self.assertRaises(VisualError) as error:self.run_request(VisualService(provider))
        self.assertEqual(error.exception.code,'external_disabled');self.assertEqual(provider.calls,[])
    def test_malformed_provider_results_fail_closed(self):
        for result in ({'status':'answered','answer':'','limitations':[]},{'status':[],'answer':'x','limitations':[]},{'status':'answered','answer':'x','limitations':[],'hidden_reasoning':'secret'},{'status':'answered','answer':'x'*1201,'limitations':[]},{'status':'provider_unavailable','answer':'made up answer','limitations':[]}):
            provider=TestProvider();provider.result=result
            with self.subTest(result=result),self.assertRaises(VisualError):self.run_request(VisualService(provider))
    def test_image_size_dimensions_encoding_and_metadata_limits(self):
        for args in ({'read_image':lambda:b'x'*(MAX_UPLOAD+1)},{'read_image':lambda:png(4097,1)},{'read_image':lambda:b'not an image'},{'mime':'image/jpeg'},{'question':'x'*501},{'request_id':'wrong'},{'captured_at':'NaN'},{'deadline':float('inf')}):
            with self.subTest(args=list(args)),self.assertRaises(VisualError):self.run_request(**args)
    def test_optional_ocr_must_match_id_and_image_and_is_not_logged(self):
        oid=str(uuid4());body=png();provider=TestProvider();service=VisualService(provider)
        result=self.run_request(service,request_id=oid,ocr_evidence={'request_id':oid,'image_sha256':hashlib.sha256(body).hexdigest(),'raw_text':'PRIVATE OCR CONTENT'})
        request=provider.calls[0];self.assertNotIn('PRIVATE OCR CONTENT',repr(request));self.assertNotIn('What is',repr(request));self.assertNotIn(str(body),repr(request))
        with self.assertRaises(VisualError):self.run_request(service,request_id=oid,ocr_evidence={'request_id':oid,'image_sha256':'0'*64,'raw_text':'old text'})
    def test_provider_failure_is_generic_not_exception_or_input_echo(self):
        provider=TestProvider()
        def fail(request):raise RuntimeError('secret-key private-question image bytes')
        provider.answer=fail;result=self.run_request(VisualService(provider));self.assertEqual(result['status'],'processing_error');self.assertNotIn('secret-key',str(result))
    def test_timeout_and_cancellation_hold_gate_until_worker_exits(self):
        for cancel_early in (False,True):
            with self.subTest(cancel=cancel_early):
                provider=TestProvider();entered,release,cancel=threading.Event(),threading.Event(),threading.Event();service=VisualService(provider);errors=[]
                def delayed(request):entered.set();release.wait(2);return provider.result
                provider.answer=delayed
                def call():
                    try:self.run_request(service,deadline=time.monotonic()+.15,cancelled=cancel)
                    except VisualError as error:errors.append(error.code)
                thread=threading.Thread(target=call);thread.start();self.assertTrue(entered.wait(1))
                if cancel_early:cancel.set()
                thread.join(1);self.assertFalse(thread.is_alive());self.assertEqual(errors,['timeout'])
                with self.assertRaises(VisualError) as error:self.run_request(service)
                self.assertEqual(error.exception.code,'busy');release.set()
                for _ in range(100):
                    if not service.gate.locked():break
                    time.sleep(.005)
                self.assertFalse(service.gate.locked())
    def test_upload_finishing_after_deadline_does_not_call_provider(self):
        provider=TestProvider()
        def slow_upload():time.sleep(.03);return png()
        with self.assertRaises(VisualError):self.run_request(VisualService(provider),read_image=slow_upload,deadline=time.monotonic()+.01)
        self.assertEqual(provider.calls,[])
    def test_close_and_pre_cancel_do_not_infer(self):
        provider=TestProvider();service=VisualService(provider);service.close()
        with self.assertRaises(VisualError):self.run_request(service)
        self.assertEqual(provider.calls,[])
        cancel=threading.Event();cancel.set()
        with self.assertRaises(VisualError):self.run_request(VisualService(provider),cancelled=cancel)
        self.assertEqual(provider.calls,[])

class VisualEndpointTests(unittest.TestCase):
    setUp=endpoint_tests.EndpointTests.setUp
    tearDown=endpoint_tests.EndpointTests.tearDown
    def post(self,client,**headers):
        request=Request(self.base+'/api/visual-answer',data=png(),headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':client,'Content-Type':'image/png','X-Oraya-Request':str(uuid4()),'X-Oraya-Captured-At':'2026-11-24T10:00:00Z','X-Oraya-Question':quote('What is in this image?'),**headers})
        return urlopen(request,context=self.context,timeout=5)
    def test_real_endpoint_default_no_fake_answer_no_ocr(self):
        phone=self.server.room.join('phone')['clientId']
        with self.post(phone) as response:result=json.load(response)
        self.assertEqual(result['status'],'provider_unavailable');self.assertEqual(result['answer'],'');self.service.execute.assert_not_called()
    def test_endpoint_injected_provider_is_clearly_a_double(self):
        self.server.visual=VisualService(TestProvider());phone=self.server.room.join('phone')['clientId']
        with self.post(phone) as response:result=json.load(response)
        self.assertEqual(result['status'],'answered');self.assertTrue(result['provenance']['test_double'])
    def test_consented_current_text_question_gets_same_capture_local_ocr_evidence(self):
        from hosted_access import HostedAccess
        from openai_visual import Settings
        phone=self.server.room.join('phone')['clientId'];self.server.hosted=HostedAccess(Settings(True,'fixture-model','OFFLINE_ONLY_KEY'))
        generation=self.server.hosted.control(phone,True)['generation']
        raw='LIBRARY HOURS: OPEN 9 AM';self.service.execute.side_effect=lambda read,mime,deadline: (read() and {'status':'ok','raw_text':raw,'regions':[],'model_scores':[],'inference_seconds':0})
        fact={'object':'sign','location':'beside the entrance','evidence':'the word LIBRARY and opening time are visible'}
        provider=TestProvider({'status':'answered','answer':'The sign says the library opens at 9 AM.','limitations':[],'visual_observations':[fact]});provider.provenance={**provider.provenance,'external':True}
        self.server.visual=VisualService(provider,allow_external=True)
        with self.post(phone,**{'X-Oraya-Hosted-Generation':str(generation),'X-Oraya-Question':quote('What is written on this sign?')}) as response:result=json.load(response)
        self.assertEqual(result['status'],'answered');self.assertEqual(result['visual_observations'],[fact])
        evidence=provider.calls[0].ocr_evidence;self.assertEqual(evidence['raw_text'],raw);self.assertEqual(evidence['request_id'],provider.calls[0].request_id);self.assertEqual(evidence['image_sha256'],result['capture_reference']['image_sha256'])
        self.service.execute.assert_called_once()
    def test_room_origin_role_and_upload_bounds(self):
        phone=self.server.room.join('phone')['clientId'];viewer=self.server.room.join('viewer')['clientId']
        for client,headers,status in ((viewer,{},403),(phone,{'Origin':'https://wrong.invalid'},403),(phone,{'Authorization':'Bearer wrong'},403),(phone,{'Content-Length':str(MAX_UPLOAD+1)},413)):
            with self.assertRaises(HTTPError) as error:self.post(client,**headers)
            self.assertEqual(error.exception.code,status);error.exception.close()
    def test_logs_exclude_headers_questions_images_and_credentials(self):
        phone=self.server.room.join('phone')['clientId'];out=io.StringIO()
        import contextlib
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
            with self.post(phone):pass
        self.assertEqual(out.getvalue(),'')

if __name__=='__main__':unittest.main()
