"""OFFLINE ONLY: actual local TLS, fake OCR and SQL double; no MySQL connection."""
import copy,json,threading,time,tempfile,unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import quote
from uuid import uuid4
from unittest.mock import Mock
from automatic_live import AutomaticAccess,InferencePriority,metadata
from live_ocr import LiveOCRError
from live_memory import MemoryManager,MySQLMemoryStore,MemoryFailure
from test_live_memory import FakeConnection
import test_read_text as endpoint_tests

def selection(run,index=1):return {'run_id':run,'selection_index':index,'elapsed_seconds':.5+(index-1)*2,'interval_start_seconds':(index-1)*2,'interval_end_seconds':index*2,'width':32,'height':24,'sharpness':12.5,'brightness':128,'dhash':'0123456789abcdef'}
def result(text='ROOM 204'):return {'status':'ok' if text else 'empty','raw_text':text,'decoded_image':{'width':32,'height':24},'inference_seconds':.01,'worker':{'id':123,'models':[{'name':'fake-fixture'}]}}
class AccessTests(unittest.TestCase):
 def test_default_off_limits_replay_and_no_toggle_budget_reset(self):
  now=[0];a=AutomaticAccess(lambda:now[0]);run=str(uuid4());obs=str(uuid4())
  with self.assertRaises(LiveOCRError):a.accept('p',0,obs,'2026-11-25T10:00:00Z',selection(run),None)
  g=a.control('p',True,run)['generation'];a.accept('p',g,obs,'2026-11-25T10:00:00Z',selection(run),None)
  self.assertEqual(a.control('p',True,run)['generation'],g);a.check('p',g,obs)
  with self.assertRaises(LiveOCRError):a.accept('p',g,str(uuid4()),'2026-11-25T10:00:00Z',selection(run,2),None)
  a.control('p',False);run2=str(uuid4());g2=a.control('p',True,run2)['generation']
  with self.assertRaises(LiveOCRError):a.accept('p',g2,str(uuid4()),'2026-11-25T10:00:00Z',selection(run2),None)
  now[0]=2;a.accept('p',g2,str(uuid4()),'2026-11-25T10:00:00Z',selection(run2),None)
 def test_rolling_minute_budget_is_server_enforced(self):
  now=[0];a=AutomaticAccess(lambda:now[0]);run=str(uuid4());g=a.control('p',True,run)['generation']
  for index in range(1,21):
   now[0]=(index-1)*2;a.accept('p',g,str(uuid4()),'2026-11-25T10:00:00Z',selection(run,index),None)
  now[0]=40
  with self.assertRaises(LiveOCRError) as e:a.accept('p',g,str(uuid4()),'2026-11-25T10:00:00Z',selection(run,21),None)
  self.assertEqual(e.exception.code,'auto_rate');now[0]=60;a.accept('p',g,str(uuid4()),'2026-11-25T10:00:00Z',selection(run,21),None)
 def test_client_disconnect_does_not_emit_a_transport_traceback(self):
  from server import Handler
  handler=Handler.__new__(Handler);handler.path='/automatic_ocr.js';handler.send_response=Mock();handler.send_header=Mock();handler.end_headers=Mock();handler.wfile=Mock();handler.wfile.write.side_effect=ConnectionAbortedError('controlled disconnect')
  handler.respond(200,b'fixture','text/javascript');handler.wfile.write.assert_called_once()
 def test_validation_nonfinite_dimensions_hash_and_time(self):
  good=selection(str(uuid4()))
  for key,value in [('sharpness',float('nan')),('brightness',256),('width',1601),('width',True),('dhash','bad'),('elapsed_seconds',2),('run_id','bad')]:
   with self.subTest(key=key),self.assertRaises(LiveOCRError):metadata(good|{key:value})
 def test_manual_waiter_blocks_new_automatic_and_waits_for_finish(self):
  c=InferencePriority();entered=threading.Event();manual=threading.Event();release=threading.Event()
  def auto():
   with c.automatic_job():entered.set();release.wait(3)
  def explicit():
   with c.manual_job(time.monotonic()+3):manual.set()
  a=threading.Thread(target=auto);a.start();self.assertTrue(entered.wait(2));m=threading.Thread(target=explicit);m.start()
  for _ in range(100):
   if c.waiting:break
   time.sleep(.005)
  self.assertFalse(manual.is_set())
  with self.assertRaises(LiveOCRError):
   with c.automatic_job():pass
  release.set();a.join(3);m.join(3);self.assertTrue(manual.is_set())

class AutomaticEndpointTests(unittest.TestCase):
 def setUp(self):
  endpoint_tests.EndpointTests.setUp(self);self.folder=tempfile.TemporaryDirectory();self.db=FakeConnection();self.manager=MemoryManager(MySQLMemoryStore(self.db,Path(self.folder.name)/'memory'));self.server.memory=self.manager
  # Semantic indexing has independent worker tests. Keep this OCR rate-limit
  # endpoint fixture deterministic instead of racing a background index batch.
  self.server.semantic.notify_saved=lambda client:None
  self.phone=self.server.room.join('phone')['clientId'];self.viewer=self.server.room.join('viewer')['clientId'];self.clock=[100.];self.server.automatic.clock=lambda:self.clock[0]
  self.run=str(uuid4());self.g=self.command('/api/automatic/control',{'enabled':True,'run_id':self.run})['generation'];self.cookie=None;self.memgen=None
  self.service.execute.side_effect=lambda read,mime,deadline:(read() and result())
 def tearDown(self):endpoint_tests.EndpointTests.tearDown(self);self.folder.cleanup()
 def command(self,path,data,client=None):
  h={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':client or self.phone,'Content-Type':'application/json'}
  if getattr(self,'cookie',None):h['Cookie']=self.cookie
  with urlopen(Request(self.base+path,data=json.dumps(data).encode(),headers=h),context=self.context,timeout=5) as r:return json.load(r)
 def memory_on(self):
  req=Request(self.base+'/api/memory/recover',data=b'{}',headers={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':self.phone,'Content-Type':'application/json'})
  with urlopen(req,context=self.context,timeout=5) as r:self.cookie=r.headers['Set-Cookie'].split(';')[0];json.load(r)
  self.memgen=self.command('/api/memory/control',{'enabled':True})['generation']
 def auto(self,index=1,**headers):
  h={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':self.phone,'Content-Type':'image/png','X-Oraya-Request':str(uuid4()),'X-Oraya-Captured-At':'2026-11-25T10:00:00Z','X-Oraya-Automatic-Generation':str(self.g),'X-Oraya-Selection':quote(json.dumps(selection(self.run,index)))}
  if self.memgen is not None:h['X-Oraya-Memory-Generation']=str(self.memgen);h['Cookie']=self.cookie
  h.update(headers)
  with urlopen(Request(self.base+'/api/automatic/read-text',data=endpoint_tests.png(),headers=h),context=self.context,timeout=5) as r:return json.load(r)
 def save(self,r):return self.command('/api/memory/save',{'observation':r['memory']['observation'],'generation':r['memory']['generation']})
 def test_memory_off_has_no_persistence_and_source_is_server_assigned(self):
  r=self.auto();self.assertNotIn('memory',r);self.assertEqual(self.db.rows,{});self.assertEqual(r['worker']['capture_source'],'automatic');self.assertFalse(list(Path(self.folder.name).rglob('*.png')))
 def test_authorized_save_empty_and_same_imagery_distinct_observations(self):
  self.memory_on();first=self.auto();self.assertEqual(first['memory']['status'],'ready');self.assertEqual(len(self.db.rows),0);self.save(first)
  self.clock[0]+=3;self.service.execute.side_effect=lambda read,*args:(read() and result(''));second=self.auto(2);self.save(second)
  self.assertEqual(len(self.db.rows),2);self.assertNotEqual(first['request_id'],second['request_id'])
  for row in self.db.rows.values():self.assertEqual(json.loads(row['engine_json'])['capture_source'],'automatic')
 def test_viewer_bad_origin_and_generation_rejected(self):
  for headers in ({'X-Oraya-Client':self.viewer},{'Origin':'https://evil.invalid'},{'X-Oraya-Automatic-Generation':'999'}):
   with self.assertRaises(HTTPError) as e:self.auto(**headers)
   self.assertEqual(e.exception.code,403);e.exception.close()
  self.service.execute.assert_not_called()
 def test_disable_revokes_ticket_and_no_late_save(self):
  self.memory_on();r=self.auto();self.command('/api/automatic/control',{'enabled':False,'run_id':None})
  self.assertEqual(self.manager.state(self.phone).tickets,{})
  with self.assertRaises(HTTPError) as e:self.save(r)
  e.exception.close();self.assertEqual(self.db.rows,{})
 def test_memory_withdraw_and_clear_invalidate_ticket(self):
  self.memory_on();r=self.auto();self.command('/api/memory/control',{'enabled':False})
  with self.assertRaises(HTTPError) as e:self.save(r)
  e.exception.close();self.assertEqual(self.db.rows,{})
  self.memory_on();self.clock[0]+=3;r=self.auto(2);self.command('/api/memory/clear',{})
  with self.assertRaises(HTTPError) as e:self.save(r)
  e.exception.close();self.assertEqual(self.db.rows,{})
 def test_database_failure_latches_automatic_saving_until_memory_generation_changes(self):
  self.memory_on();r=self.auto();self.db.fail_insert=True
  with self.assertRaises(HTTPError) as e:self.save(r)
  self.assertEqual(e.exception.code,503);e.exception.close();self.assertFalse(list(Path(self.folder.name).rglob('*.png')))
  self.clock[0]+=3;r2=self.auto(2);self.assertEqual(r2['memory']['code'],'auto_storage_blocked');self.assertEqual(set(self.manager.state(self.phone).tickets),{r['memory']['observation']})
  self.command('/api/memory/control',{'enabled':False});self.memgen=self.command('/api/memory/control',{'enabled':True})['generation'];self.db.fail_insert=False;self.clock[0]+=3;self.assertEqual(self.auto(3)['memory']['status'],'ready')
 def test_storage_full_is_not_empty_ocr_and_is_latched(self):
  self.memory_on();scope=self.manager.state(self.phone).scope
  self.db.rows={(scope.session,str(uuid4())):{'session_identity':scope.session} for _ in range(50)}
  r=self.auto()
  with self.assertRaises(HTTPError) as e:self.save(r)
  body=json.load(e.exception);e.exception.close();self.assertEqual(body['error']['code'],'limit');self.assertEqual(r['status'],'ok')
  self.clock[0]+=3;self.assertEqual(self.auto(2)['memory']['code'],'auto_storage_blocked');self.assertEqual(len(self.db.rows),50)
 def test_disable_during_commit_rolls_back_and_cleans_image(self):
  self.memory_on();r=self.auto();self.db.insert_hook=lambda:self.server.automatic.control(self.phone,False)
  with self.assertRaises(HTTPError) as e:self.save(r)
  e.exception.close();self.assertEqual(self.db.rows,{});self.assertFalse(list(Path(self.folder.name).rglob('*.png')))
 def test_consent_withdraw_or_clear_while_inference_is_running(self):
  for action in ('withdraw','clear'):
   with self.subTest(action=action):
    self.memory_on();entered=threading.Event();release=threading.Event();responses=[]
    def execute(read,*args):
     read();entered.set();release.wait(3);return result()
    self.service.execute.side_effect=execute
    def request():responses.append(self.auto(1 if action=='withdraw' else 2))
    thread=threading.Thread(target=request);thread.start();self.assertTrue(entered.wait(2))
    self.command('/api/memory/control',{'enabled':False}) if action=='withdraw' else self.command('/api/memory/clear',{})
    release.set();thread.join(4);self.assertEqual(responses[0]['memory']['status'],'not-saved');self.assertEqual(self.db.rows,{})
    self.clock[0]+=3
 def test_disable_while_inference_is_running_discards_result(self):
  self.memory_on();entered=threading.Event();release=threading.Event();errors=[]
  def execute(read,*args):read();entered.set();release.wait(3);return result()
  self.service.execute.side_effect=execute
  def request():
   try:self.auto()
   except HTTPError as e:errors.append(e.code);e.close()
  t=threading.Thread(target=request);t.start();self.assertTrue(entered.wait(2));self.command('/api/automatic/control',{'enabled':False,'run_id':None});release.set();t.join(4)
  self.assertEqual(errors,[409]);self.assertEqual(self.manager.state(self.phone).tickets,{});self.assertEqual(self.db.rows,{})
 def test_manual_endpoint_waits_for_native_auto_then_runs_without_overlap(self):
  entered=threading.Event();release=threading.Event();manual_done=threading.Event();calls=[];responses=[]
  def execute(read,*args):
   read();calls.append('enter')
   if len(calls)==1:entered.set();release.wait(3)
   calls.append('exit');return result()
  self.service.execute.side_effect=execute
  def automatic():
   try:self.auto()
   except HTTPError as e:responses.append(e.code);e.close()
  def manual():
   h={'Origin':self.base,'Authorization':'Bearer oraya-endpoint-test-token','X-Oraya-Client':self.phone,'Content-Type':'image/png','X-Oraya-Request':str(uuid4())}
   with urlopen(Request(self.base+'/api/read-text',data=endpoint_tests.png(),headers=h),context=self.context,timeout=5) as r:self.assertEqual(json.load(r)['status'],'ok')
   manual_done.set()
  a=threading.Thread(target=automatic);a.start();self.assertTrue(entered.wait(2));m=threading.Thread(target=manual);m.start()
  for _ in range(100):
   if self.server.inference_priority.waiting:break
   time.sleep(.005)
  self.clock[0]+=3
  with self.assertRaises(HTTPError) as e:self.auto(2)
  self.assertEqual(e.exception.code,429);e.exception.close();self.assertFalse(manual_done.is_set());release.set();a.join(4);m.join(4)
  self.assertTrue(manual_done.is_set());self.assertEqual(calls,['enter','exit','enter','exit']);self.assertEqual(responses,[409])
 def test_cookie_isolation_and_decoded_dimension_validation(self):
  self.memory_on();r=self.auto();own_cookie=self.cookie;self.cookie='oraya_live_owner=unrelated'
  with self.assertRaises(HTTPError) as e:self.save(r)
  e.exception.close();self.assertEqual(self.db.rows,{})
  self.cookie=own_cookie;self.clock[0]+=3;self.service.execute.side_effect=lambda read,*args:(read() and (result()|{'decoded_image':{'width':99,'height':24}}))
  with self.assertRaises(HTTPError) as e:self.auto(2)
  self.assertEqual(e.exception.code,502);e.exception.close()
 def test_unexpected_worker_failure_returns_generic_error_without_content(self):
  self.service.execute.side_effect=RuntimeError('PRIVATE_FIXTURE_NOT_FOR_LOGS')
  with self.assertRaises(HTTPError) as e:self.auto()
  body=e.exception.read().decode();e.exception.close();self.assertNotIn('PRIVATE_FIXTURE',body);self.assertIn('worker_failed',body);self.assertEqual(self.db.rows,{})
 def test_rate_limit_before_second_inference_and_ocr_failure_distinct(self):
  self.auto()
  with self.assertRaises(HTTPError) as e:self.auto(2)
  self.assertEqual(e.exception.code,429);e.exception.close();self.assertEqual(self.service.execute.call_count,1)
  self.clock[0]+=3;self.service.execute.side_effect=LiveOCRError(502,'inference_failed','Controlled OCR failure')
  with self.assertRaises(HTTPError) as e:self.auto(2)
  self.assertEqual(e.exception.code,502);e.exception.close();self.assertEqual(self.db.rows,{})

if __name__=='__main__':unittest.main()
