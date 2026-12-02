"""Isolated semantic UI harness. SQL, vectors, camera OCR and speech are doubles.
Default backend is genuinely unavailable; enabling a fixture NEVER enables real embeddings.
"""
import io,json,sys,tempfile,threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from server import make_server,Handler
from live_memory import MemoryManager,MySQLMemoryStore,now
from semantic_service import SemanticService
from semantic_backend import LocalEmbeddingBackend
from semantic_test_support import SemanticFakeConnection,FixedVectorBackend
import test_dashboard as fixtures

def main():
 with tempfile.TemporaryDirectory(prefix='oraya_semantic_browser_') as folder:
  base=Path(__file__).parent;db=SemanticFakeConnection()
  class MemoryFixtures(MemoryManager):
   def recover(self,client,credential=None):
    result,credential,age=super().recover(client,credential)
    if not self.state(client).registered:
     self.control(client,True);fixtures.DashboardTests.seed(SimpleNamespace(memory=self,phone=client,wall=[now()]),18);self.control(client,False);result['generation']=self.state(client).generation
    return result,credential,age
  memory=MemoryFixtures(MySQLMemoryStore(db,Path(folder)/'data/live_memory'));engine=Mock()
  class TestHandler(Handler):
   def do_POST(self):
    if self.path=='/fixture' and self.client_address[0]=='127.0.0.1':
     data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
     if data=={'enable_test_vectors':True}:
      self.server.semantic.backend.close();self.server.semantic.backend=FixedVectorBackend();self.respond(200,{'status':'OFFLINE TEST DOUBLE ENABLED; not real semantic inference'})
     else:self.respond(400,{'error':'Invalid fixture'})
    else:super().do_POST()
  server=make_server('127.0.0.1',33443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],ocr_service=engine,memory_service=memory)
  # Deliberately absent path keeps unavailable-mode UI tests independent of
  # whether the real model has been installed on this development machine.
  server.semantic.backend=LocalEmbeddingBackend(python=Path(folder)/'absent-python.exe')
  server.RequestHandlerClass=TestHandler
  def stop():sys.stdin.readline();server.shutdown()
  threading.Thread(target=stop,daemon=True).start();print('Semantic test ready',flush=True)
  try:server.serve_forever(poll_interval=.05)
  finally:server.server_close()
if __name__=='__main__':main()
