"""Pure/offline runtime policy checks: no model, download or actual network."""
import subprocess,sys,unittest
from pathlib import Path
from semantic_worker import deny_network
class RuntimePolicyTests(unittest.TestCase):
 def test_python_dns_and_socket_access_are_denied(self):
  for event in ('socket.getaddrinfo','socket.connect','socket.connect_ex','socket.bind'):
   with self.assertRaises(PermissionError):deny_network(event,())
  self.assertIsNone(deny_network('open',()))
 def test_audit_hook_blocks_real_python_dns_entry_before_network(self):
  code="import sys,socket; from semantic_worker import deny_network; sys.addaudithook(deny_network)\ntry: socket.getaddrinfo('oraya-offline.invalid',443)\nexcept PermissionError: print('LOCAL_NETWORK_DENIAL_CONFIRMED')\nelse: raise RuntimeError('Expected network denial')"
  result=subprocess.run([sys.executable,'-B','-c',code],cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10,check=True)
  self.assertEqual(result.stdout.strip(),'LOCAL_NETWORK_DENIAL_CONFIRMED')
if __name__=='__main__':unittest.main()
