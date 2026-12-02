"""OFFLINE bilingual provider tests: synthetic images and mocked HTTP, no inference/API/DB."""
import json
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock,patch
from uuid import uuid4
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from urllib.parse import quote
import test_read_text as endpoint_tests
from visual_answering import VisualService,VisualError,supports_question
from test_visual_answering import TestProvider,png
import test_openai_visual as adapter_tests
from openai_visual import OpenAIProvider

class LanguageBoundaryTests(unittest.TestCase):
    def call(self,provider=None,**kw):
        return VisualService(provider).execute(**(dict(read_image=lambda:png(),mime='image/png',question='Décris cette image.',request_id=str(uuid4()),captured_at='2026-11-24T10:00:00Z',deadline=time.monotonic()+2,response_language='fr')|kw))
    def test_language_and_question_evidence_are_separate(self):
        provider=TestProvider();result=self.call(provider)
        self.assertEqual(result['response_language'],'fr')
        self.assertEqual(provider.calls[0].response_language,'fr')
        self.assertEqual(provider.calls[0].question,'Décris cette image.')
    def test_invalid_language_rejected_before_capture(self):
        capture=Mock()
        with self.assertRaises(VisualError) as error:self.call(read_image=capture,response_language='de')
        self.assertEqual(error.exception.code,'language');capture.assert_not_called()
    def test_french_history_and_unsafe_questions_cannot_be_current_visual(self):
        for q in ['Décris cette image d’hier.','Que vois-tu ici avant ?','Décris cette image de la veille.','Décris cette image de lundi.','Quel est le dernier texte que tu as lu ?','Lis la capture précédente.','Est-ce sûr de traverser ici ?','Qui est cette personne ?','Décris cette image de tout à l’heure, auparavant.']:
            self.assertFalse(supports_question(q,'fr'),q)
        for q in ['Décris cette image.','Décris cette image, y compris les objets proches et le texte visible.','Explique ce texte.','Qu’est-ce qui est écrit sur ce document ?','Qu’y a-t-il devant moi ?','De quelle couleur est cette tasse ?','Combien de tasses dans cette image ?']:
            self.assertTrue(supports_question(q,'fr'),q)
        self.assertFalse(supports_question('Describe this image yesterday.','fr'))
    def test_hosted_instruction_language_with_mock_http_only(self):
        harness=adapter_tests.AdapterTests();harness.setUp();self.addCleanup(harness.doCleanups)
        send=harness.transport();provider=OpenAIProvider(harness.settings,send)
        request=replace(harness.request,question='Décris cette image.',response_language='fr')
        provider.answer(request)
        payload=json.loads(send.call_args.args[0]);self.assertIn('in French',payload['instructions'])
        self.assertEqual(payload['input'][0]['content'][0]['text'],request.question)
        self.assertFalse(payload['store']);self.assertEqual(send.call_count,1)
    def test_disabled_french_provider_never_transmits(self):
        result=self.call();self.assertEqual(result['status'],'provider_unavailable');self.assertEqual(result['response_language'],'fr')


class LanguageEndpointTests(unittest.TestCase):
    setUp=endpoint_tests.EndpointTests.setUp
    tearDown=endpoint_tests.EndpointTests.tearDown
    def post(self,language,question):
        client=self.server.room.join('phone')['clientId']
        request=Request(self.base+'/api/visual-answer',data=png(),headers={
            'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':client,
            'Content-Type':'image/png','X-Oraya-Request':str(uuid4()),'X-Oraya-Captured-At':'2026-11-24T10:00:00Z',
            'X-Oraya-Question':quote(question),'X-Oraya-Language':language})
        return urlopen(request,context=self.context,timeout=5)
    def test_french_header_survives_real_local_endpoint(self):
        provider=TestProvider();self.server.visual=VisualService(provider)
        with self.post('fr','Décris cette image.') as response:result=json.load(response)
        self.assertEqual(result['response_language'],'fr');self.assertEqual(provider.calls[0].response_language,'fr')
        self.assertEqual(provider.calls[0].question,'Décris cette image.');self.service.execute.assert_not_called()
    def test_unknown_language_endpoint_is_error_not_answer(self):
        with self.assertRaises(HTTPError) as error:self.post('de','Describe this image.')
        self.assertEqual(error.exception.code,400);self.assertEqual(json.load(error.exception)['error']['code'],'language');error.exception.close()

if __name__=='__main__':unittest.main()

