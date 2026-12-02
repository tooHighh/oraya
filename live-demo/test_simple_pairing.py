"""Offline tests: loopback pairing disclosure only; no live OCR/provider/DB."""
import json
import unittest
from unittest.mock import Mock
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from server import Handler
import test_read_text as endpoint_tests

class PairingTests(unittest.TestCase):
    setUp=endpoint_tests.EndpointTests.setUp
    tearDown=endpoint_tests.EndpointTests.tearDown
    def test_loopback_pair_links_have_token_and_simple_mode(self):
        with urlopen(self.base+'/pair',context=self.context,timeout=5) as response:
            body=response.read().decode();self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertIn('id="phone-link"',body);self.assertIn('oraya-endpoint-test-token',body)
        self.assertIn('&amp;simple=1',body);self.assertIn('id="viewer-link"',body)
        self.assertFalse(self.server.hosted.settings.enabled)
    def test_lan_client_cannot_read_pairing_links(self):
        request=Mock();request.path='/pair';request.client_address=('192.168.1.20',12345)
        Handler.do_GET(request)
        self.assertEqual(request.respond.call_args.args[0],403)
        self.assertNotIn('room=',json.dumps(request.respond.call_args.args))
    def test_pair_page_does_not_remove_api_authentication(self):
        with self.assertRaises(HTTPError) as error:urlopen(self.base+'/api/events?client=no-client',context=self.context,timeout=5)
        self.assertEqual(error.exception.code,403);error.exception.close()
if __name__=='__main__':unittest.main()
