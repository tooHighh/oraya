"""OFFLINE dashboard authorization, SQL double and temporary owned-image checks.

No MySQL, OCR models, external requests or physical-camera claims.

"""

import io,json,tempfile,unittest

from pathlib import Path

from datetime import timedelta

from uuid import uuid4

from unittest.mock import patch

from PIL import Image,ImageDraw

from server import Room

from dashboard_access import DashboardAccess,DashboardError

from live_memory import MemoryManager,MySQLMemoryStore,MemoryFailure,now,iso

from test_live_memory import FakeConnection



class DashboardTests(unittest.TestCase):

 def setUp(self):

  self.folder=tempfile.TemporaryDirectory();self.time=[100.];self.wall=[now()];self.db=FakeConnection();self.store=MySQLMemoryStore(self.db,Path(self.folder.name)/'data/live_memory',wall_clock=lambda:self.wall[0]);self.memory=MemoryManager(self.store)

  self.room=Room(clock=lambda:0);self.phone=self.room.join('phone')['clientId'];self.viewer=self.room.join('viewer')['clientId'];self.d=DashboardAccess(self.room,self.memory,clock=lambda:self.time[0]);self.recover();self.ref=self.d.snapshot(self.phone)['viewer_reference']

 def recover(self):

  _,self.cookie,_=self.memory.recover(self.phone);self.memory.control(self.phone,True)

 def tearDown(self):self.memory.close();self.folder.cleanup()

 def approve(self,history=True,activity=False):

  r=self.d.control(self.phone,{'viewer_reference':self.ref,'history':history,'activity':activity},self.cookie);self.rev=r['revision'];return r

 def seed(self,count=12):

  self.ids=[]

  for n in range(count):

   obs=str(uuid4());self.ids.append(obs);image=Image.new('RGB',(640,480),'white');ImageDraw.Draw(image).text((40,90),'ROOM 204',fill='black');b=io.BytesIO();image.save(b,'PNG')

   text='' if n%3==0 else '<b>ROOM 204</b> & ENTRÉE';result={'status':'ok' if text else 'empty','raw_text':text,'decoded_image':{'width':640,'height':480},'inference_seconds':.1,'worker':{'models':[{'name':'OFFLINE-double'}],**({'capture_source':'automatic'} if n%2 else {})}}

   context=self.memory.context(self.phone,self.memory.state(self.phone).generation,obs,iso(self.wall[0]-timedelta(seconds=20-n)));self.memory.stage(context,b.getvalue(),'image/png',result,self.wall[0]-timedelta(seconds=20-n));self.memory.save(self.phone,obs,self.memory.state(self.phone).generation)

 def page(self,**kw):

  self.time[0]+=2;return self.d.history_page(self.viewer,dict(revision=self.rev,keyword='',start=None,end=None,anchor=None,cursor=None)|kw)

 def img(self,obs,kind='thumbnail'):

  self.time[0]+=1;return self.d.image(self.viewer,{'revision':self.rev,'observation':obs,'kind':kind})

 def payload(self,activity=None):

  self.time[0]+=1;self.d.sequence+=0

  return {'sequence':self.d.sequence+1,'revision':self.rev,'history_epoch':self.d.history_epoch,'status':{'camera':'ready','automatic':'processing','manual':'idle','memory':'enabled','captured_at':iso(self.wall[0]),'result_at':None,'processed':0,'empty':0,'dropped':0},'activity':activity}

 def activity(self,kind='ocr',answer='<b>ROOM 204</b> & ENTRÉE'):

  return {'kind':kind,'status':'completed','question':'What does this say?','answer':answer,'submitted_at':iso(self.wall[0]),'captured_at':iso(self.wall[0]),'receipt_at':None,'request_id':str(uuid4())}

 def test_room_and_viewer_nonce_alone_never_grant_history_or_images(self):

  self.seed(1);self.rev=self.d.snapshot(self.viewer)['revision']

  with self.assertRaises(DashboardError):self.page()

  with self.assertRaises(DashboardError):self.img(self.ids[0])

  with self.assertRaises(DashboardError):self.d.control(self.viewer,{'viewer_reference':self.ref,'history':True,'activity':True},self.cookie)

 def test_history_grant_requires_current_phone_cookie_and_exact_viewer(self):

  for credential,reference in [(None,self.ref),('x'*43,self.ref),(self.cookie,str(uuid4()))]:

   with self.assertRaises((DashboardError,MemoryFailure)):self.d.control(self.phone,{'viewer_reference':reference,'history':True,'activity':False},credential)

  self.approve();snap=self.d.snapshot(self.viewer);self.assertTrue(snap['history_allowed']);self.assertNotIn(self.cookie,json.dumps(snap));self.assertNotIn(self.memory.state(self.phone).scope.owner,json.dumps(snap))

 def test_activity_approval_does_not_require_or_enable_memory(self):

  self.d.memory=lambda:MemoryManager();self.approve(False,True);self.assertFalse(self.d.history);self.assertTrue(self.d.activity_allowed);self.assertEqual(self.d.snapshot(self.viewer)['memory'],'unavailable')

 def test_revoke_and_viewer_reconnect_require_fresh_approval(self):

  self.seed(1);self.approve(True,True);self.page();self.d.control(self.phone,{'viewer_reference':self.ref,'history':False,'activity':False},None)

  with self.assertRaises(DashboardError):self.img(self.ids[0])

  self.room.leave(self.viewer);self.viewer=self.room.join('viewer')['clientId'];new=self.d.snapshot(self.viewer);self.assertNotEqual(new['viewer_reference'],self.ref);self.assertFalse(new['history_allowed']);self.assertIsNone(new['activity'])

  with self.assertRaises(DashboardError):self.approve()

 def test_cross_phone_scope_and_foreign_observation_are_rejected(self):

  self.seed(1);old=self.ids[0];self.approve();self.room.leave(self.phone);self.phone=self.room.join('phone')['clientId'];self.recover();self.ref=self.d.snapshot(self.phone)['viewer_reference'];self.assertFalse(self.d.history);self.approve()

  with self.assertRaises(MemoryFailure) as e:self.img(old)

  self.assertEqual(e.exception.code,'deleted')

 def test_chronological_pagination_sources_empty_and_literal_time_filters(self):

  self.seed();self.approve();first=self.page();second=self.page(anchor=first['anchor'],cursor=first['next_cursor']);self.assertEqual([len(first['entries']),len(second['entries'])],[10,2]);self.assertEqual(first['entries'][0]['ocr_status'],'empty');self.assertEqual(first['entries'][0]['capture_source'],'manual');self.assertEqual(first['entries'][1]['capture_source'],'automatic')

  self.assertEqual(len(self.page(keyword='ENTRÉE')['entries']),8);stamp=first['entries'][1]['server_received_at_utc'];self.assertEqual(len(self.page(start=stamp,end=stamp)['entries']),1)

 def test_owned_thumbnail_full_and_missing_image(self):

  self.seed(1);self.approve();data,mime=self.img(self.ids[0]);self.assertEqual(mime,'image/jpeg');self.assertEqual(Image.open(io.BytesIO(data)).size,(240,180));data,mime=self.img(self.ids[0],'full');self.assertEqual(mime,'image/png');self.assertEqual(Image.open(io.BytesIO(data)).size,(640,480))

  self.store.path(self.memory.state(self.phone).scope,self.ids[0],'image/png').unlink();self.assertFalse(self.page()['entries'][0]['thumbnail_available'])

  with self.assertRaises(MemoryFailure):self.img(self.ids[0])

 def test_paths_hashes_and_extra_scope_parameters_fail_closed(self):

  self.seed(1);self.approve();row=next(iter(self.db.rows.values()));reference=row['image_reference'];row['image_reference']='../unrelated-secret.png'

  with self.assertRaises(MemoryFailure) as e:self.img(self.ids[0])

  self.assertEqual(e.exception.code,'path');row['image_reference']=reference

  self.store.path(self.memory.state(self.phone).scope,self.ids[0],'image/png').write_bytes(b'controlled temporary fixture corruption')

  with self.assertRaises(MemoryFailure) as damaged:self.img(self.ids[0])

  self.assertEqual(damaged.exception.code,'image_missing')

  with self.assertRaises((MemoryFailure,DashboardError)):self.img('../other.png')

  with self.assertRaises(DashboardError):self.d.history_page(self.viewer,{'revision':self.rev,'session':'other'})

 def test_clear_and_expiry_invalidate_pages_and_inflight_delivery(self):

  self.seed(1);self.approve();original=self.store.dashboard_asset

  def clear_after_read(*args,**kw):

   result=original(*args,**kw);self.d.history_changed(self.phone,True);return result

  with patch.object(self.store,'dashboard_asset',side_effect=clear_after_read):

   with self.assertRaises(DashboardError):self.img(self.ids[0])

  self.d.history_changed(self.phone,True);self.memory.clear(self.phone);self.assertEqual(self.page()['entries'],[])

  self.wall[0]+=timedelta(days=2);self.assertFalse(self.d.snapshot(self.viewer)['history_allowed'])

  with self.assertRaises((DashboardError,MemoryFailure)):self.page()

 def test_revoke_during_database_work_blocks_late_result(self):

  self.seed(1);self.approve();original=self.store.dashboard_asset

  def revoke(*args,**kw):

   result=original(*args,**kw);self.d.release(self.phone,self.ref);return result

  with patch.object(self.store,'dashboard_asset',side_effect=revoke):

   with self.assertRaises(DashboardError):self.page()

 def test_database_failure_does_not_return_empty_success(self):

  self.seed(1);self.approve()

  with patch.object(self.db,'start_transaction',side_effect=OSError('PRIVATE_NOT_FOR_LOGS')):

   with self.assertRaises(MemoryFailure) as e:self.page()

  self.assertNotIn('PRIVATE',str(e.exception));self.assertEqual(len(self.page()['entries']),1)

 def test_activity_is_explicit_transient_and_bounded_without_event_queue(self):

  self.approve(False,False);activity=self.activity()

  with self.assertRaises(DashboardError):self.d.publish(self.phone,self.payload(activity))

  self.approve(False,True)

  for n in range(100):self.d.publish(self.phone,self.payload(self.activity(answer=str(n))))

  self.assertEqual(self.d.snapshot(self.viewer)['activity']['answer'],'99');self.assertLessEqual(len(self.room.clients['viewer']['events']),1);self.assertEqual(len(self.db.rows),0)

  self.d.release(self.phone,self.ref);self.assertIsNone(self.d.snapshot(self.viewer)['activity'])

 def test_unattested_mocked_and_unavailable_visual_results_never_claim_real(self):

  self.approve(False,True);a=self.activity('visual','A cup');self.d.publish(self.phone,self.payload(a));self.assertEqual(self.d.snapshot(self.viewer)['activity']['status'],'unavailable')

  receipt={'capture_reference':{'request_id':a['request_id'],'captured_at':a['captured_at']},'answer':'A cup','status':'answered','provenance':{'provider':'OFFLINE double','model':'fixture','real_inference':False,'test_double':True,'external':False}}

  self.d.record_visual(self.phone,receipt,a['question']);self.d.publish(self.phone,self.payload(a));shared=self.d.snapshot(self.viewer)['activity'];self.assertTrue(shared['provenance']['test_double']);self.assertFalse(shared['provenance']['real_inference'])

  receipt['status']='provider_unavailable';receipt['answer']='';a['answer']='';self.d.record_visual(self.phone,receipt,a['question']);self.d.publish(self.phone,self.payload(a));self.assertEqual(self.d.snapshot(self.viewer)['activity']['status'],'unavailable')

 def test_shared_payload_limits_and_html_like_question_are_preserved(self):

  self.approve(False,True)

  for key,value in [('question','x'*501),('answer','é'*8193),('captured_at','2026-11-25T10:00:00')]:

   activity=self.activity();activity[key]=value

   with self.subTest(key=key),self.assertRaises((DashboardError,MemoryFailure)):self.d.publish(self.phone,self.payload(activity))

  activity=self.activity();activity['question']='<b>Which room?</b> & café';self.d.publish(self.phone,self.payload(activity));self.assertEqual(self.d.snapshot(self.viewer)['activity']['question'],activity['question'])

 def test_completed_questions_are_scoped_bounded_deduplicated_and_expire(self):
  from dashboard_access import QUESTIONS_TTL
  pending_private=self.d.activity_grant(self.phone)
  self.assertIsNone(pending_private)
  self.approve(False,True)
  approved=self.d.activity_grant(self.phone)
  private={'status':'answered','answer':'Private','request_id':str(uuid4())}
  self.d.record_question_answer(self.phone,private,'Never approved',pending_private,'visual')
  for index in range(11):
   result={'status':'answered','answer':str(index),'request_id':str(uuid4())}
   self.d.record_question_answer(self.phone,result,f'Question {index}',approved,'visual')
  self.d.record_question_answer(self.phone,result,'Duplicate',approved,'visual')
  shared=self.d.snapshot(self.viewer)['questions']
  self.assertEqual([item['answer'] for item in shared],[str(value) for value in range(10,0,-1)])
  self.assertEqual(self.d.snapshot(self.phone)['questions'],[])
  self.time[0]+=QUESTIONS_TTL+1
  self.d.prune_questions()
  self.assertEqual(len(self.d.questions),0)
  self.d.release(self.phone,self.ref)
  self.approve(False,True)
  self.d.record_question_answer(self.phone,result,'Late after fresh approval',approved,'visual')
  self.assertEqual(self.d.snapshot(self.viewer)['questions'],[])

 def test_native_approval_only_shares_during_its_camera_session(self):
  self.room.leave(self.phone)
  self.phone=self.room.join('phone',native=True)['clientId']
  self.recover()
  self.ref=self.d.snapshot(self.phone)['viewer_reference']
  control={'viewer_reference':self.ref,'history':True,'activity':True,'during_native_share':True}
  with self.assertRaises(DashboardError):self.d.control(self.phone,control,self.cookie)
  session=self.room.clients['phone']
  share=str(uuid4())
  session.update(share_id=share,share_seen=0)
  self.d.control(self.phone,control,self.cookie)
  self.assertEqual(self.d.snapshot(self.viewer)['native_camera'],'waiting')
  session['latest_frame']={'seen':0}
  grant=self.d.activity_grant(self.phone)
  self.d.record_question_answer(self.phone,{'status':'insufficient_evidence','request_id':str(uuid4())},'Unknown sign?',grant,'history_generated')
  view=self.d.snapshot(self.viewer)
  self.assertEqual(view['native_camera'],'ready')
  self.assertEqual(view['activity']['status'],'insufficient')
  self.assertEqual(len(view['questions']),1)
  self.d.revoke_history_answers(self.phone)
  self.assertEqual(self.d.snapshot(self.viewer)['questions'],[])
  self.d.stop_native_share(self.phone,share)
  view=self.d.snapshot(self.viewer)
  self.assertFalse(view['history_allowed'])
  self.assertFalse(view['activity_allowed'])
  self.assertIsNone(view['activity'])

 def test_pending_visual_activity_is_processing_without_a_false_inference_claim(self):

  self.approve(False,True);a=self.activity('visual','');a['status']='processing';self.d.publish(self.phone,self.payload(a));shared=self.d.snapshot(self.viewer)['activity'];self.assertEqual(shared['status'],'processing');self.assertFalse(shared['provenance']['real_inference'])

 def test_status_expires_and_stale_sequences_and_rate_are_rejected(self):

  self.approve(False,True);data=self.payload(self.activity());self.d.publish(self.phone,data)

  with self.assertRaises(DashboardError):self.d.publish(self.phone,data)

  data['sequence']+=1

  with self.assertRaises(DashboardError) as e:self.d.publish(self.phone,data)

  self.assertEqual(e.exception.status,429);self.time[0]+=9;s=self.d.snapshot(self.viewer);self.assertFalse(s['fresh']);self.assertIsNone(s['activity']);self.assertIsNone(s['application'])

 def test_image_requests_are_single_slot_and_rate_bounded(self):

  self.seed(1);self.approve();self.d.busy=True

  with self.assertRaises(DashboardError) as e:self.img(self.ids[0])

  self.assertEqual(e.exception.status,429);self.d.busy=False;self.img(self.ids[0])

 def test_late_release_from_old_viewer_cannot_revoke_new_pair(self):

  self.approve();oldref=self.ref;self.room.leave(self.viewer);self.viewer=self.room.join('viewer')['clientId'];self.ref=self.d.snapshot(self.phone)['viewer_reference'];self.approve();self.d.release(self.phone,oldref);self.assertTrue(self.d.history)



class DashboardEndpointTests(unittest.TestCase):

 recover=DashboardTests.recover

 seed=DashboardTests.seed

 approve=DashboardTests.approve

 def setUp(self):

  import test_read_text

  DashboardTests.setUp(self);test_read_text.EndpointTests.setUp(self)

  self.server.room=self.room;self.server.memory=self.memory;self.server.dashboard=self.d;self.room.on_remove=self.server.phone_removed;self.room.on_viewer_remove=self.d.disconnect

 def tearDown(self):

  import test_read_text

  test_read_text.EndpointTests.tearDown(self);self.folder.cleanup()

 def post(self,path,data,client=None,cookie=None,origin=None,binary=False):

  from urllib.request import Request,urlopen

  from live_memory import COOKIE_NAME

  headers={'Origin':origin or self.base,'Authorization':'Bearer oraya-endpoint-test-token','Content-Type':'application/json','X-Oraya-Client':client or self.viewer}

  if cookie:headers['Cookie']=COOKIE_NAME+'='+cookie

  with urlopen(Request(self.base+path,data=json.dumps(data).encode(),headers=headers),context=self.context,timeout=5) as response:return (response.read(),response.headers) if binary else json.load(response)

 def test_http_auth_image_and_read_only_endpoints(self):

  from urllib.error import HTTPError

  self.seed(1)

  with self.assertRaises(HTTPError) as e:self.post('/api/dashboard/history',dict(revision=0,keyword='',start=None,end=None,anchor=None,cursor=None))

  self.assertEqual(e.exception.code,403);e.exception.close()

  r=self.post('/api/dashboard/control',{'viewer_reference':self.ref,'history':True,'activity':False},self.phone,self.cookie);self.rev=r['revision']

  page=self.post('/api/dashboard/history',dict(revision=self.rev,keyword='',start=None,end=None,anchor=None,cursor=None));self.assertEqual(len(page['entries']),1)

  self.time[0]+=2;image,headers=self.post('/api/dashboard/image',{'revision':self.rev,'observation':self.ids[0],'kind':'thumbnail'},binary=True);self.assertEqual(headers['Content-Type'],'image/jpeg');self.assertIn('no-store',headers['Cache-Control']);self.assertEqual(Image.open(io.BytesIO(image)).size,(240,180))

  with self.assertRaises(HTTPError) as e:self.post('/api/memory/clear',{})

  self.assertEqual(e.exception.code,403);e.exception.close();self.assertEqual(len(self.db.rows),1)

 def test_http_viewer_cannot_approve_or_cross_origin_publish(self):

  from urllib.error import HTTPError

  for client,origin in ((self.viewer,self.base),(self.phone,'https://evil.invalid')):

   with self.assertRaises(HTTPError) as e:self.post('/api/dashboard/control',{'viewer_reference':self.ref,'history':False,'activity':True},client,self.cookie,origin)

   self.assertEqual(e.exception.code,403);e.exception.close()

 def test_http_clear_notifies_viewer_and_revoked_requests_return_no_content(self):

  from urllib.error import HTTPError

  self.seed(1);self.approve();before=self.d.snapshot(self.viewer)['history_epoch'];self.post('/api/memory/clear',{},self.phone,self.cookie);self.assertGreater(self.d.snapshot(self.viewer)['history_epoch'],before)

  self.post('/api/dashboard/control',{'viewer_reference':self.ref,'history':False,'activity':False},self.phone)

  with self.assertRaises(HTTPError) as e:self.post('/api/dashboard/image',{'revision':self.rev,'observation':self.ids[0],'kind':'full'},binary=True)

  self.assertEqual(e.exception.code,403);self.assertNotIn(b'ROOM',e.exception.read());e.exception.close()



if __name__=='__main__':unittest.main()

