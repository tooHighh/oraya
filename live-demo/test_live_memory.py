'''OFFLINE database doubles; not proof of live MySQL syntax/transactions/locks.'''
import copy
import io
import json
import ssl
import tempfile
import threading
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from uuid import uuid4
from PIL import Image
from live_memory import *
from server import make_server
import server as live_server

class FakeConnection:
    def __init__(self):
        self.sessions={};self.expiries={};self.rows={};self.calls=[];self.fail_insert=False;self.commit_failure=None;self.rollback_failure=False;self.insert_hook=None
    def start_transaction(self,**kwargs): self.work_sessions=copy.deepcopy(self.sessions);self.work_expiries=copy.deepcopy(self.expiries);self.work_rows=copy.deepcopy(self.rows)
    def cursor(self,**kwargs):return FakeCursor(self)
    def commit(self):
        mode=self.commit_failure;self.commit_failure=None
        if mode=='before':raise OSError('offline failure')
        self.sessions=self.work_sessions;self.expiries=self.work_expiries;self.rows=self.work_rows
        if mode=='after':raise OSError('offline uncertain acknowledgement')
    def rollback(self):
        if self.rollback_failure:raise OSError('offline rollback failure')
    def close(self):pass

class FakeCursor:
    def __init__(self,c):self.c=c;self.result=None
    def execute(self,q,p=()):
        c=self.c;c.calls.append((q,p));self.result=None
        if q.startswith('SET SESSION '):pass
        elif q==LOCK_SESSION:self.result={'session_identity':p[0],'expires_at_utc':c.work_expiries[p[0]]} if c.work_sessions.get(p[0])==p[1] else None
        elif q==RECOVER_SESSION:
            self.result=next(({'session_identity':sid,'owner_digest':owner,'expires_at_utc':c.work_expiries[sid]} for sid,owner in c.work_sessions.items() if owner==p[0]),None)
        elif q==EXPIRED_SESSIONS:
            self.result=[{'session_identity':sid,'owner_digest':c.work_sessions[sid],'expires_at_utc':expires} for sid,expires in sorted(c.work_expiries.items(),key=lambda pair:(pair[1],pair[0])) if expires<=p[0]][:p[1]]
        elif q==DELETE_SESSION:
            if c.work_sessions.get(p[0])==p[1] and c.work_expiries[p[0]]<=p[2]:
                assert not any(k[0]==p[0] for k in c.work_rows)
                del c.work_sessions[p[0]];del c.work_expiries[p[0]]
        elif q.startswith('INSERT INTO live_sessions'):
            if p[0] in c.work_sessions:raise ValueError('duplicate')
            c.work_sessions[p[0]]=p[1];c.work_expiries[p[0]]=p[3]
        elif q.startswith(FIND_OBSERVATION):self.result=c.work_rows.get((p[0],p[2])) if c.work_sessions.get(p[0])==p[1] else None
        elif q.startswith('SELECT COUNT'):
            self.result={'n':sum(1 for k in c.work_rows if k[0]==p[0]) if c.work_sessions.get(p[0])==p[1] else 0}
        elif q==OLDEST_LIVE_FRAME:
            rows=(v for k,v in c.work_rows.items() if k[0]==p[0] and json.loads(v['engine_json']).get('transport')=='native_live_jpeg')
            self.result=min(rows,key=lambda row:(row['server_received_at_utc'],row['observation_identity']),default=None)
        elif q==DELETE_LIVE_FRAME:
            c.work_rows.pop((p[0],p[1]),None)
        elif q==INSERT_OBSERVATION:
            if c.fail_insert:raise OSError('offline insert failure')
            names=('session_identity','observation_identity','browser_capture_at_utc','server_received_at_utc','saved_at_utc','image_reference','image_sha256','payload_sha256','image_bytes','mime_type','width','height','ocr_status','raw_ocr_text','inference_seconds','engine_json')
            key=(p[0],p[1])
            if key in c.work_rows:raise ValueError('duplicate observation')
            c.work_rows[key]=dict(zip(names,p))|{'scene_description':None,'visual_objects':None,'visual_sha256':None,'visual_saved_at_utc':None,'visual_model':None}
            if c.insert_hook:c.insert_hook()
        elif q.startswith('UPDATE live_observations o JOIN live_sessions'):
            row=c.work_rows.get((p[5],p[7])) if c.work_sessions.get(p[5])==p[6] else None
            if row is not None and (q==UPDATE_VISUAL_NOTE or row.get('visual_sha256') is None):
                row.update(scene_description=p[0],visual_objects=p[1],visual_sha256=p[2],visual_saved_at_utc=p[3],visual_model=p[4]);self.rowcount=1
            else:self.rowcount=0
        elif q==DELETE_OBSERVATIONS:
            if c.work_sessions.get(p[0])==p[1]:c.work_rows={k:v for k,v in c.work_rows.items() if k[0]!=p[0]}
        elif q.startswith('UPDATE live_sessions'):pass
        elif q.startswith('SELECT o.observation_identity'):
            rows=[copy.deepcopy(v) for k,v in c.work_rows.items() if k[0]==p[0] and c.work_sessions.get(p[0])==p[1]];i=2
            if 'JSON_TABLE' in q:
                rows=[v for v in rows if p[i].casefold() in v['raw_ocr_text'].casefold() or
                      p[i+1].casefold() in (v.get('scene_description') or '').casefold() or
                      any(p[i+2].casefold() in item['object'].casefold()
                          for item in json.loads(v.get('visual_objects') or '[]'))];i+=3
            elif 'LOCATE' in q:rows=[v for v in rows if p[i].lower() in v['raw_ocr_text'].lower()];i+=1
            if '>=' in q:rows=[v for v in rows if v['server_received_at_utc']>=p[i]];i+=1
            if '<=' in q:rows=[v for v in rows if v['server_received_at_utc']<=p[i]];i+=1
            if 'o.observation_identity IN (' in q:
                rows=[v for v in rows if v['observation_identity'] in p[i:-1]]
            names=('observation_identity','browser_capture_at_utc','server_received_at_utc','ocr_status','raw_ocr_text','width','height')
            if 'o.scene_description,o.visual_objects' in q:names+=('scene_description','visual_objects')
            if 'o.scene_description,o.visual_objects,o.visual_sha256' in q:names+=('visual_sha256',)
            if 'o.visual_sha256,o.visual_model' in q:names+=('visual_model',)
            self.result=[{n:v[n] for n in names} for v in sorted(rows,key=lambda x:(x['server_received_at_utc'],x['observation_identity']))[:p[-1]]]
        else:raise AssertionError('Unexpected SQL in offline double')
    def fetchone(self):return self.result
    def fetchall(self):return self.result
    def close(self):pass

def image():
    b=io.BytesIO();Image.new('RGB',(32,24),'white').save(b,'PNG');return b.getvalue()

def result(text='ROOM 204'):
    return {'status':'ok' if text else 'empty','raw_text':text,'decoded_image':{'width':32,'height':24},'inference_seconds':.1,'worker':{'models':[{'name':'cached-model','providers':['CPUExecutionProvider']}]}}

class OfflineMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'data/live_memory';self.db=FakeConnection();self.store=MySQLMemoryStore(self.db,self.root)
        self.clock=0;self.manager=MemoryManager(self.store,clock=lambda:self.clock);self.client='test-phone-secret';self.control=self.manager.control(self.client,True)
    def tearDown(self):self.manager.close();self.temp.cleanup()
    def stage(self,client=None,text='ROOM 204',observation=None):
        client=client or self.client;s=self.manager.state(client);observation=observation or str(uuid4())
        ctx=self.manager.context(client,s.generation,observation,'2026-11-23T10:00:00Z')
        return self.manager.stage(ctx,image(),'image/png',result(text),now())
    def save(self,ticket,client=None):return self.manager.save(client or self.client,ticket['observation'],ticket['generation'])
    def test_default_off_no_db_and_enable_unavailable(self):
        m=MemoryManager();self.assertFalse(m.state('x').enabled)
        with self.assertRaises(MemoryFailure):m.control('x',True)
        self.assertFalse(m.state('x').enabled)
    def test_migration_additive_constraints(self):
        sql=(Path(__file__).parent.parent/'migrations/002_live_memory.sql').read_text()
        self.assertEqual(sql.count('CREATE TABLE'),2);self.assertNotIn('ALTER TABLE',sql);self.assertNotIn('video_frame_observations',sql)
        for word in ('uq_live_observation','FOREIGN KEY','utf8mb4','browser_capture_at_utc','server_received_at_utc','owner_digest'):self.assertIn(word,sql)
    def test_save_after_ocr_only_and_exact_retry_no_insert(self):
        t=self.stage();self.assertEqual(len(self.db.rows),0);self.assertEqual(self.save(t)['status'],'saved');self.assertEqual(len(self.db.rows),1)
        before=sum(q==INSERT_OBSERVATION for q,p in self.db.calls);self.assertTrue(self.save(t)['retry']);self.assertEqual(sum(q==INSERT_OBSERVATION for q,p in self.db.calls),before)
        self.assertEqual(len(list(self.root.glob('*/*.png'))),1)
    def test_full_session_rotates_only_oldest_native_frame_after_commit(self):
        self.save(self.stage(text='Manual'))
        state=self.manager.state(self.client)
        old=str(uuid4())
        context=self.manager.context(self.client,state.generation,old,iso(now()))
        automatic=result('Older frame')
        automatic['worker']['transport']='native_live_jpeg'
        self.save(self.manager.stage(context,image(),'image/png',automatic,now()))
        old_path=self.store.path(state.scope,old,'image/png')
        with patch('live_memory.MAX_OBSERVATIONS',2):
            self.db.fail_insert=True
            with self.assertRaises(MemoryFailure):self.save(self.stage(text='New frame'))
            self.assertTrue(old_path.exists())
            self.assertIn((state.scope.session,old),self.db.rows)
            self.db.fail_insert=False
            self.save(self.stage(text='New frame'))
        self.assertEqual({row['raw_ocr_text'] for row in self.db.rows.values()},{'Manual','New frame'})
        self.assertFalse(old_path.exists())
    def test_repeated_imagery_at_distinct_ids_is_preserved(self):
        self.save(self.stage());self.save(self.stage());self.assertEqual(len(self.db.rows),2)
    def test_reupload_after_lost_save_acknowledgement_reuses_existing_capture(self):
        first=self.stage()
        self.db.commit_failure='after'
        with self.assertRaises(MemoryFailure) as error:self.save(first)
        self.assertEqual(error.exception.code,'uncertain')
        reuploaded=self.stage(observation=first['observation'])
        self.assertTrue(self.save(reuploaded)['retry'])
        self.assertEqual(len(self.db.rows),1)
    def test_conflicting_identity_rejected(self):
        t=self.stage();self.save(t);other=self.stage(text='DIFFERENT',observation=t['observation'])
        with self.assertRaises(MemoryFailure) as e:self.save(other)
        self.assertEqual(e.exception.code,'conflict');self.assertEqual(len(self.db.rows),1)
    def test_empty_success_and_processing_failure(self):
        self.save(self.stage(text=''));self.assertEqual(next(iter(self.db.rows.values()))['ocr_status'],'empty')
        s=self.manager.state(self.client);ctx=self.manager.context(self.client,s.generation,str(uuid4()),'2026-11-23T10:00:00Z')
        with self.assertRaises(MemoryFailure):self.manager.stage(ctx,image(),'image/png',{'status':'error','raw_text':None},now())
        self.assertEqual(len(self.db.rows),1)
    def test_insert_failure_rolls_back_and_removes_image(self):
        self.db.fail_insert=True
        with self.assertRaises(MemoryFailure):self.save(self.stage())
        self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_commit_uncertainty_retains_image_and_retry_reconciles(self):
        for mode in ('before','after'):
            with self.subTest(mode=mode):
                t=self.stage();self.db.commit_failure=mode
                with self.assertRaises(MemoryFailure) as e:self.save(t)
                self.assertEqual(e.exception.code,'uncertain');self.assertTrue(list(self.root.glob('*/*.png')))
                self.assertEqual(self.save(t)['status'],'saved')
        self.assertEqual(len(self.db.rows),2)
    def test_rollback_failure_retains_image(self):
        self.db.fail_insert=True;self.db.rollback_failure=True
        with self.assertRaises(MemoryFailure) as e:self.save(self.stage())
        self.assertEqual(e.exception.code,'uncertain');self.assertTrue(list(self.root.glob('*/*.png')))
        self.db.rollback_failure=False
    def test_owner_isolation_for_all_operations(self):
        t=self.stage();self.save(t);s=self.manager.state(self.client).scope;wrong=Scope(s.session,'0'*64)
        for operation in (lambda:self.store.history(wrong),lambda:self.store.clear(wrong)):
            with self.assertRaises(MemoryFailure) as e:operation()
            self.assertEqual(e.exception.status,403)
        self.manager.control('another-phone',True);self.assertEqual(self.manager.history('another-phone')['entries'],[])
        with self.assertRaises(MemoryFailure):self.save(t,'another-phone')
        self.manager.clear('another-phone');self.assertEqual(len(self.db.rows),1)
    def test_off_and_clear_revoke_tickets_and_late_ocr(self):
        t=self.stage();s=self.manager.state(self.client);ctx=self.manager.context(self.client,s.generation,str(uuid4()),'2026-11-23T10:00:00Z')
        self.manager.control(self.client,False)
        with self.assertRaises(MemoryFailure):self.save(t)
        self.assertEqual(self.manager.stage(ctx,image(),'image/png',result(),now())['status'],'not-saved')
        self.manager.control(self.client,True);t=self.stage();self.manager.clear(self.client)
        with self.assertRaises(MemoryFailure):self.save(t)
        self.assertEqual(self.db.rows,{})
    def test_cancel_before_stage_prevents_ticket(self):
        s=self.manager.state(self.client);oid=str(uuid4());ctx=self.manager.context(self.client,s.generation,oid,'2026-11-23T10:00:00Z')
        self.manager.cancel(self.client,oid);self.assertEqual(self.manager.stage(ctx,image(),'image/png',result(),now())['status'],'not-saved')
    def test_clear_commit_uncertainty_retains_images_until_retry(self):
        self.save(self.stage());owned=list(self.root.glob('*/*.png'))[0];self.db.commit_failure='after'
        with self.assertRaises(MemoryFailure) as e:self.manager.clear(self.client)
        self.assertEqual(e.exception.code,'clear_failed');self.assertTrue(owned.exists())
        self.manager.clear(self.client);self.assertFalse(owned.exists());self.assertEqual(self.db.rows,{})
    def test_failed_image_write_does_not_create_database_reference(self):
        with patch.object(Path,'open',side_effect=OSError('offline disk failure')):
            with self.assertRaises(MemoryFailure):self.save(self.stage())
        self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_observation_quota_and_expiry_release(self):
        self.save(self.stage());ticket=self.stage()
        with patch('live_memory.MAX_OBSERVATIONS',1):
            with self.assertRaises(MemoryFailure) as e:self.save(ticket)
        self.assertEqual(e.exception.code,'limit');self.assertEqual(len(list(self.root.glob('*/*.png'))),1)
        self.manager.state(self.client).timer.function();self.assertFalse(self.manager.state(self.client).tickets)

    def test_enable_in_progress_cannot_override_disable_or_clear(self):
        for clear in (False,True):
            with self.subTest(clear=clear):
                client='enabling-'+str(clear);entered,release=threading.Event(),threading.Event();original=self.store.ensure
                def delayed(scope,expires=None):entered.set();release.wait(3);return original(scope,expires)
                with patch.object(self.store,'ensure',side_effect=delayed):
                    enable=threading.Thread(target=lambda:self.manager.control(client,True));enable.start();self.assertTrue(entered.wait(2))
                    end=threading.Thread(target=lambda:self.manager.clear(client) if clear else self.manager.control(client,False));end.start()
                    for _ in range(100):
                        if self.manager.state(client).generation>0:break
                        time.sleep(.005)
                    release.set();enable.join(3);end.join(3)
                self.assertFalse(self.manager.state(client).enabled);self.assertFalse(enable.is_alive());self.assertFalse(end.is_alive())
    def test_exclusive_file_creation_collision_preserves_existing_file(self):
        ticket=self.stage();state=self.manager.state(self.client);record=state.tickets[ticket['observation']][2]
        target=self.store.path(state.scope,record['id'],record['mime']);original=Path.open
        def race(path,mode='r',*args,**kwargs):
            if path==target and mode=='xb':
                with original(path,'wb') as f:f.write(b'other-writer')
                raise FileExistsError('offline file race')
            return original(path,mode,*args,**kwargs)
        with patch.object(Path,'open',race):
            with self.assertRaises(MemoryFailure):self.save(ticket)
        self.assertEqual(target.read_bytes(),b'other-writer');self.assertEqual(self.db.rows,{})

    def test_reconnect_reapplies_bounded_lock_wait(self):
        self.db.is_connected=lambda:False
        def reconnect(**kwargs):self.db.is_connected=lambda:True
        self.db.reconnect=Mock(side_effect=reconnect)
        self.save(self.stage());self.db.reconnect.assert_called_once_with(attempts=1,delay=0)
        self.assertTrue(any(q=='SET SESSION innodb_lock_wait_timeout=3' for q,p in self.db.calls))

    def test_ticket_expiry_and_limits(self):
        t=self.stage();self.clock=61
        with self.assertRaises(MemoryFailure):self.save(t)
        s=self.manager.state(self.client);ctx=self.manager.context(self.client,s.generation,str(uuid4()),'2026-11-23T10:00:00Z')
        for bad in (result('x'*(MAX_TEXT+1)),{**result(),'inference_seconds':float('nan')},{**result(),'decoded_image':{'width':4097,'height':1}}):
            with self.assertRaises(MemoryFailure):self.manager.stage(ctx,image(),'image/png',bad,now())
        t=self.stage()
        with patch('live_memory.MAX_DISK',1):
            with self.assertRaises(MemoryFailure):self.save(t)
    def test_invalid_identifiers_time_and_paths(self):
        for value in ('../x','not-uuid','',None):
            with self.assertRaises(MemoryFailure):identity(value)
        for value in ('nan','2026-11-23T10:00:00','9999-01-01T00:00:00Z'):
            with self.assertRaises(MemoryFailure):utc(value)
        s=self.manager.state(self.client).scope
        with self.assertRaises(MemoryFailure):self.store.path(s,'../sentinel','image/png')
    def test_literal_parameterized_filters_inclusive_and_ordered(self):
        t=self.stage(text='ROOM %_ 204');self.save(t);s=self.manager.state(self.client).scope;row=next(iter(self.db.rows.values()));stamp=iso(row['server_received_at_utc'])
        query,params=history_query(s,keyword="%_' OR 1=1 --",start=stamp,end=stamp)
        self.assertNotIn("OR 1=1",query);self.assertIn('>= %s',query);self.assertIn('<= %s',query);self.assertEqual(params[:2],(s.session,s.owner))
        self.assertEqual(len(self.manager.history(self.client,keyword='%_',start=stamp,end=stamp)['entries']),1)
        with self.assertRaises(MemoryFailure):history_query(s,start='2027-01-01T00:00:00Z',end=stamp)
    def test_clear_only_owned_files_partial_cleanup_retry(self):
        self.save(self.stage());self.manager.control('other',True);self.save(self.stage(client='other'),'other')
        owned=list(self.store.path(self.manager.state(self.client).scope).glob('*.png'))[0];original=Path.unlink
        def fail(path,*a,**kw):
            if path==owned:raise OSError('offline file busy')
            return original(path,*a,**kw)
        with patch.object(Path,'unlink',fail):
            with self.assertRaises(MemoryFailure) as e:self.manager.clear(self.client)
        self.assertEqual(e.exception.code,'cleanup');self.assertEqual(len(self.db.rows),1);self.assertTrue(owned.exists())
        with self.assertRaises(MemoryFailure):self.manager.control(self.client,True)
        self.manager.clear(self.client);self.assertFalse(owned.exists());self.assertEqual(len(self.db.rows),1)
    def test_unknown_file_and_unrelated_reference_never_deleted(self):
        self.save(self.stage());directory=self.store.path(self.manager.state(self.client).scope);sentinel=directory/'notes.txt';sentinel.write_text('keep')
        with self.assertRaises(MemoryFailure):self.manager.clear(self.client)
        self.assertTrue(sentinel.exists());self.assertEqual(len(self.db.rows),1);sentinel.unlink()
        outside=Path(self.temp.name)/'still-image.png';outside.write_bytes(b'keep');next(iter(self.db.rows.values()))['image_reference']='../../still-image.png'
        self.manager.clear(self.client);self.assertEqual(outside.read_bytes(),b'keep')
    def race(self,clear):
        entered,release=threading.Event(),threading.Event();errors=[]
        self.db.insert_hook=lambda:(entered.set(),release.wait(3))
        t=self.stage()
        def save():
            try:self.save(t)
            except MemoryFailure as e:errors.append(e.code)
        writer=threading.Thread(target=save);writer.start();self.assertTrue(entered.wait(2))
        action=threading.Thread(target=lambda:self.manager.clear(self.client) if clear else self.manager.control(self.client,False));action.start()
        for _ in range(100):
            if not self.manager.state(self.client).enabled:break
            time.sleep(.005)
        release.set();writer.join(3);action.join(3);self.assertFalse(writer.is_alive());self.assertFalse(action.is_alive())
        self.assertIn('cancelled',errors);self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_disable_during_save_before_commit(self):self.race(False)
    def test_clear_serializes_with_pending_save(self):self.race(True)

class StartupPrivacyTests(unittest.TestCase):
    def test_captured_startup_output_never_contains_pairing_code(self):
        output=io.StringIO();fake=Mock()
        with patch.object(live_server,'make_server',return_value=fake), patch('sys.stdout',output), patch('sys.argv',['server.py','--lan-ip','127.0.0.1','--room','private-pairing-test-value']):
            live_server.main()
        self.assertNotIn('private-pairing-test-value',output.getvalue())
        self.assertIn('Laptop:',output.getvalue());self.assertIn('suppressed',output.getvalue())

class MemoryEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=FakeConnection();self.manager=MemoryManager(MySQLMemoryStore(self.db,Path(self.temp.name)/'data/live_memory'))
        self.ocr=Mock();self.ocr.execute.side_effect=lambda body,kind,deadline:(body() and result())
        base=Path(__file__).parent
        self.server=make_server('127.0.0.1',0,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem','offline-memory-endpoint-test',ocr_service=self.ocr,memory_service=self.manager)
        self.thread=threading.Thread(target=lambda:self.server.serve_forever(poll_interval=.02),daemon=True);self.thread.start();self.base=f'https://127.0.0.1:{self.server.server_port}'
        self.ssl=ssl.create_default_context(cadata=(base/'certs/oraya-local-ca.crt').read_bytes());self.client=self.server.room.join('phone')['clientId'];self.cookie=None;self.post('/api/memory/recover',{})
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join(3);self.temp.cleanup()
    def post(self,path,data=None,client=None,**headers):
        req=Request(self.base+path,data=json.dumps(data or {}).encode(),headers={'Origin':self.base,'Authorization':'Bearer offline-memory-endpoint-test','X-Oraya-Client':client or self.client,'Content-Type':'application/json',**({'Cookie':self.cookie} if self.cookie else {}),**headers})
        with urlopen(req,context=self.ssl,timeout=5) as r:
            if r.headers.get('Set-Cookie'):
                header=r.headers['Set-Cookie'];self.assertIn('Secure',header);self.assertIn('HttpOnly',header);self.assertIn('SameSite=Strict',header);self.assertIn('Path=/',header)
                self.cookie=header.split(';')[0]
            return json.load(r)
    def test_post_ocr_ticket_then_save_history_clear(self):
        on=self.post('/api/memory/control',{'enabled':True});oid=str(uuid4())
        req=Request(self.base+'/api/read-text',data=image(),headers={'Origin':self.base,'Authorization':'Bearer offline-memory-endpoint-test','X-Oraya-Client':self.client,'Content-Type':'image/png','Cookie':self.cookie,'X-Oraya-Request':oid,'X-Oraya-Memory-Generation':str(on['generation']),'X-Oraya-Captured-At':'2099-01-01T00:00:00Z'})
        with urlopen(req,context=self.ssl,timeout=5) as r:read=json.load(r)
        self.assertEqual(read['status'],'ok');self.assertEqual(read['memory']['status'],'ready');self.assertEqual(len(self.db.rows),0)
        self.post('/api/memory/save',{'observation':oid,'generation':on['generation']});self.ocr.execute.assert_called_once()
        rows=self.post('/api/memory/history',{'keyword':'ROOM','start':None,'end':None})['entries'];self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]['browser_capture_at_utc'].startswith('2099'));self.assertFalse(rows[0]['server_received_at_utc'].startswith('2099'))
        self.post('/api/memory/clear',{});self.assertEqual(len(self.db.rows),0)
    def test_role_origin_and_browser_session_injection_rejected(self):
        viewer=self.server.room.join('viewer')['clientId']
        for client,data,headers,status in ((viewer,{}, {},403),(self.client,{'session':'arbitrary'}, {},400),(self.client,{}, {'Origin':'https://wrong.invalid'},403)):
            with self.assertRaises(HTTPError) as e:self.post('/api/memory/clear',data,client=client,**headers)
            self.assertEqual(e.exception.code,status);e.exception.close()
    def test_never_enabled_history_is_empty_without_creating_session_rows(self):
        rows=self.post('/api/memory/history',{'keyword':'','start':None,'end':None})['entries']
        self.assertEqual(rows,[]);self.assertEqual(self.db.sessions,{})
        self.post('/api/memory/clear',{});self.assertEqual(self.db.sessions,{})

    def test_new_phone_cannot_retrieve_or_clear_previous_owner(self):
        self.manager.control(self.client,True);s=self.manager.state(self.client);oid=str(uuid4());ctx=self.manager.context(self.client,s.generation,oid,'2026-11-23T10:00:00Z');self.manager.stage(ctx,image(),'image/png',result(),now());self.manager.save(self.client,oid,s.generation)
        self.server.room.leave(self.client);self.client=self.server.room.join('phone')['clientId'];self.cookie=None;self.post('/api/memory/recover',{});self.manager.control(self.client,True)
        self.assertEqual(self.post('/api/memory/history',{'keyword':'','start':None,'end':None})['entries'],[])
        self.post('/api/memory/clear',{});self.assertEqual(len(self.db.rows),1)

    def test_cookie_required_for_every_memory_operation(self):
        for action,data in (('control',{'enabled':True}),('history',{'keyword':'','start':None,'end':None}),('clear',{}),('save',{'observation':str(uuid4()),'generation':1}),('cancel',{'observation':str(uuid4())})):
            with self.subTest(action=action),self.assertRaises(HTTPError) as error:self.post('/api/memory/'+action,data,Cookie='')
            self.assertEqual(error.exception.code,403);error.exception.close()
        self.assertEqual(self.db.rows,{})
    def test_real_endpoint_rejoin_cookie_restores_and_missing_cookie_is_isolated(self):
        self.manager.control(self.client,True);s=self.manager.state(self.client);oid=str(uuid4())
        self.manager.stage(self.manager.context(self.client,s.generation,oid,'2026-11-23T10:00:00Z'),image(),'image/png',result(),now())
        self.manager.save(self.client,oid,s.generation);old_cookie=self.cookie
        self.server.room.leave(self.client);self.client=self.server.room.join('phone')['clientId']
        recovered=self.post('/api/memory/recover',{})
        self.assertEqual(recovered['status'],'restored');self.assertFalse(recovered['enabled']);self.assertEqual(self.cookie,old_cookie)
        self.assertEqual(len(self.post('/api/memory/history',{'keyword':'','start':None,'end':None})['entries']),1)
        self.post('/api/memory/recover',{},Cookie='__Host-OrayaMemory=not-a-valid-secret')
        self.assertEqual(self.post('/api/memory/history',{'keyword':'','start':None,'end':None})['entries'],[])
        self.post('/api/memory/clear',{});self.assertEqual(len(self.db.rows),1)

if __name__=='__main__':unittest.main()
