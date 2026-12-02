"""ISOLATED dashboard browser harness. Fake SQL, fake OCR/provider, synthetic files.
No real DB/models/external requests. Bound only to loopback; not production routes.
"""
import io,json,sys,tempfile,threading
from pathlib import Path
from types import SimpleNamespace
from datetime import timedelta
from unittest.mock import Mock
from PIL import Image
from server import make_server,Handler
from live_memory import MemoryManager,MySQLMemoryStore,now
from live_ocr import LiveOCRError
from test_live_memory import FakeConnection
import test_dashboard as dashboard_fixtures
from visual_answering import VisualService
from test_visual_answering import TestProvider

def main():
 with tempfile.TemporaryDirectory(prefix='oraya_dashboard_browser_') as folder:
  base=Path(__file__).parent;db=FakeConnection();flags={'database_failed':False,'expire':False};original_begin=db.start_transaction
  def begin(**kw):
   if flags['database_failed']:raise OSError('controlled OFFLINE database failure')
   return original_begin(**kw)
  db.start_transaction=begin
  class Fixtures(MemoryManager):
   def recover(self,client,credential=None):
    result,credential,age=super().recover(client,credential)
    if not self.state(client).registered:
     control=self.control(client,True);helper=SimpleNamespace(memory=self,phone=client,wall=[now()]);dashboard_fixtures.DashboardTests.seed(helper)
     self.save_visual(client,helper.ids[0],control['generation'],'A <b>red cup</b> stands by a window.',[{'object':'cup','location':'by a window','evidence':'a cup silhouette is visible'}],'OFFLINE scene fixture')
     self.control(client,False)
     result['generation']=self.state(client).generation
    return result,credential,age
  memory=Fixtures(MySQLMemoryStore(db,Path(folder)/'data/live_memory',wall_clock=lambda:now()+timedelta(days=2 if flags['expire'] else 0)))
  engine=Mock()
  def execute(read,mime,deadline):
   data=read()
   with Image.open(io.BytesIO(data)) as image:w,h=image.size
   return {'status':'ok','raw_text':'<b>ROOM 204</b> & ENTRÉE','decoded_image':{'width':w,'height':h},'inference_seconds':.01,'worker':{'id':0,'models':[{'name':'OFFLINE OCR DOUBLE'}]}}
  engine.execute.side_effect=execute
  class TestHandler(Handler):
   def do_POST(self):
    if self.path=='/fixture' and self.client_address[0]=='127.0.0.1':
     data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
     if set(data)<=set(flags) and all(type(v) is bool for v in data.values()):flags.update(data);self.respond(200,{'status':'fixture updated'})
     else:self.respond(400,{'error':'invalid fixture'})
    else:super().do_POST()
  server=make_server('127.0.0.1',31443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],ocr_service=engine,memory_service=memory,visual_service=VisualService(TestProvider()))
  server.RequestHandlerClass=TestHandler
  def stop():sys.stdin.readline();server.shutdown()
  threading.Thread(target=stop,daemon=True).start();print('Dashboard test ready',flush=True)
  try:server.serve_forever(poll_interval=.05)
  finally:server.server_close()
if __name__=='__main__':main()
