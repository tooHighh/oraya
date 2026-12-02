"""ISOLATED TEST ONLY: real cached OCR + TLS, temporary images, offline SQL double.
No real MySQL, hosted provider, certificates or production server changes.
"""
import json,sys,tempfile,threading
from pathlib import Path
from server import make_server,Handler
from live_memory import MemoryManager,MySQLMemoryStore
from test_live_memory import FakeConnection

def main():
 with tempfile.TemporaryDirectory(prefix='oraya_auto_browser_') as folder:
  base=Path(__file__).parent;db=FakeConnection();memory=MemoryManager(MySQLMemoryStore(db,Path(folder)/'memory'))
  class TestHandler(Handler):
   def do_GET(self):
    if self.path=='/test-state' and self.client_address[0]=='127.0.0.1':
     worker=self.server.ocr
     self.respond(200,{'rows':len(db.rows),'sources':[json.loads(r['engine_json']).get('capture_source') for r in db.rows.values()],
       'statuses':[r['ocr_status'] for r in db.rows.values()], 'worker_pid':worker.process.pid if worker.process else None,
       'temporary_uploads':len(list(Path(worker.temporary.name).iterdir())) if worker.temporary else 0,
       'images':len(list(Path(folder).rglob('*.jpg')))})
    else:super().do_GET()
  server=make_server('127.0.0.1',30443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],memory_service=memory)
  server.RequestHandlerClass=TestHandler
  def stop():sys.stdin.readline();server.shutdown()
  threading.Thread(target=stop,daemon=True).start();print('Test ready',flush=True)
  try:server.serve_forever(poll_interval=.05)
  finally:server.server_close()
if __name__=='__main__':main()
