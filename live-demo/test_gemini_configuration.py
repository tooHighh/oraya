"""Offline reproduction/diagnostics for the reported pre-inference setup failure."""
import contextlib,io,json,sys,unittest
from unittest.mock import Mock,patch
import smoke_gemini as smoke

class ConfigurationTests(unittest.TestCase):
 def check(self,**overrides):
  env={'ORAYA_GEMINI_ENABLED':'1','ORAYA_GEMINI_MODEL':'gemini-3.5-flash-lite','GEMINI_API_KEY':'OFFLINE_PRIVATE_SENTINEL','ORAYA_GEMINI_MAX_OUTPUT_TOKENS':'512','ORAYA_GEMINI_REQUESTS_PER_MINUTE':'1','ORAYA_GEMINI_MAX_REQUESTS':'1','ORAYA_GEMINI_TIMEOUT_SECONDS':'20'};env.update(overrides);out=io.StringIO()
  with patch.dict('os.environ',env,clear=True),patch.object(sys,'argv',['smoke','--confirm-free-tier','--check-configuration']),patch.object(smoke,'https_request',side_effect=AssertionError('NO NETWORK')) as network,patch.object(smoke,'GeminiProvider',side_effect=AssertionError('NO INFERENCE')) as provider,contextlib.redirect_stdout(out):code=smoke.main()
  network.assert_not_called();provider.assert_not_called();self.assertNotIn('OFFLINE_PRIVATE_SENTINEL',out.getvalue());return code,json.loads(out.getvalue())
 def test_valid_configuration_only_never_contacts_provider(self):
  code,r=self.check();self.assertEqual(code,0);self.assertEqual(r['configuration'],'valid');self.assertEqual(r['network_requests'],0);self.assertEqual(r['image_requests'],0)
 def test_invalid_private_key_format_is_specific_sanitized_and_local(self):
  for key in ['OFFLINE_PRIVATE_SENTINEL\n','OFFLINE_PRIVATE_SENTINEL space','OFFLINE_PRIVATE_SENTINEL\u0016']:
   code,r=self.check(GEMINI_API_KEY=key);self.assertEqual(code,2);self.assertEqual(r['error_code'],'credential_format');self.assertEqual(r['stage'],'configuration');self.assertEqual(r['image_requests'],0)
 def test_numeric_configuration_error_is_not_a_generic_smoke_failure(self):
  code,r=self.check(ORAYA_GEMINI_MAX_REQUESTS='invalid');self.assertEqual(code,2);self.assertEqual(r['error_code'],'configuration_invalid');self.assertEqual(r['stage'],'configuration')
 def test_missing_key_does_not_contact_network(self):
  code,r=self.check(GEMINI_API_KEY='');self.assertEqual(code,2);self.assertEqual(r['error_code'],'configuration_missing')
if __name__=='__main__':unittest.main()
