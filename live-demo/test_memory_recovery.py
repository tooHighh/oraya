"""OFFLINE recovery/retention with SQL doubles and temporary files. No real MySQL."""
import hashlib
import tempfile
import threading
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from live_memory import *
from test_live_memory import FakeConnection,image,result

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/'data/live_memory'
        self.db=FakeConnection();self.time=datetime(2026,11,24,10)
        self.store=MySQLMemoryStore(self.db,self.root,retention_hours=24,wall_clock=lambda:self.time)
        self.manager=MemoryManager(self.store)
        self.info,self.credential,self.age=self.manager.recover('first')
        self.manager.control('first',True)
    def tearDown(self):self.manager.close();self.tmp.cleanup()
    def capture(self,client='first',text='ROOM 204'):
        s=self.manager.state(client);obs=str(uuid4())
        ticket=self.manager.stage(self.manager.context(client,s.generation,obs,iso(self.time)),image(),'image/png',result(text),self.time)
        self.manager.save(client,obs,ticket['generation']);return obs
    def test_reload_rejoin_restores_same_scope_with_consent_off(self):
        self.capture();old=self.manager.state('first');oldgen=old.generation
        info,token,age=self.manager.recover('reload',self.credential)
        self.assertEqual(info['status'],'restored');self.assertEqual(info['session_identity'],self.info['session_identity'])
        self.assertEqual(token,self.credential);self.assertEqual(age,self.age);self.assertFalse(old.enabled)
        self.assertGreater(old.generation,oldgen);self.assertEqual(len(self.manager.history('reload')['entries']),1)
        self.assertIsNone(self.manager.context('reload',oldgen,str(uuid4()),iso(self.time)))
    def test_replaced_connection_cannot_reenable_or_reuse_staged_work(self):
        s=self.manager.state('first');obs=str(uuid4());context=self.manager.context('first',s.generation,obs,iso(self.time))
        self.capture();self.manager.recover('reload',self.credential)
        self.assertEqual(self.manager.stage(context,image(),'image/png',result(),self.time)['status'],'not-saved')
        for action in (lambda:self.manager.control('first',True),lambda:self.manager.history('first'),lambda:self.manager.clear('first'),lambda:self.manager.check_credential('first',self.credential)):
            with self.assertRaises(MemoryFailure):action()
        self.assertFalse(self.manager.state('reload').enabled);self.assertEqual(len(self.db.rows),1)
    def test_cleanup_waits_for_save_and_does_not_resurrect_it(self):
        s=self.manager.state('first');obs=str(uuid4());context=self.manager.context('first',s.generation,obs,iso(self.time))
        ticket=self.manager.stage(context,image(),'image/png',result(),self.time)
        entered,release=threading.Event(),threading.Event();errors=[]
        def insert():entered.set();release.wait(3)
        self.db.insert_hook=insert
        def save():
            try:self.manager.save('first',obs,ticket['generation'])
            except MemoryFailure:pass
            except Exception as error:errors.append(error)
        saver=threading.Thread(target=save);saver.start();self.assertTrue(entered.wait(2));self.time+=timedelta(days=1)
        cleaner=threading.Thread(target=self.store.cleanup_expired);cleaner.start();release.set();saver.join(3);cleaner.join(3)
        self.assertFalse(saver.is_alive());self.assertFalse(cleaner.is_alive());self.assertEqual(errors,[])
        self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_cookie_secret_not_stored_and_other_phone_cannot_read_or_clear(self):
        self.capture();self.assertEqual(self.db.sessions[self.info['session_identity']],hashlib.sha256(self.credential.encode()).hexdigest())
        self.assertNotIn(self.credential,str(self.db.calls))
        fresh,other,_=self.manager.recover('other')
        self.assertNotEqual(fresh['session_identity'],self.info['session_identity']);self.assertNotEqual(other,self.credential)
        with self.assertRaises(MemoryFailure):self.manager.check_credential('other',self.credential)
        self.assertEqual(self.manager.history('other')['entries'],[]);self.manager.clear('other');self.assertEqual(len(self.db.rows),1)
    def test_invalid_expired_and_guessed_credentials_do_not_recover(self):
        self.capture()
        for credential in ('bad',self.info['session_identity'],'x'*43):
            info,token,_=self.manager.recover('bad-'+credential,credential)
            self.assertEqual(info['status'],'expired');self.assertNotEqual(info['session_identity'],self.info['session_identity'])
        self.time+=timedelta(hours=24)
        with self.assertRaises(MemoryFailure) as error:self.manager.check_credential('first',self.credential)
        self.assertEqual(error.exception.code,'expired')
        info,_,_=self.manager.recover('late',self.credential);self.assertEqual(info['status'],'expired');self.assertFalse(self.manager.state('late').enabled)
    def test_server_restart_restores_only_persisted_history(self):
        self.capture();self.manager.close()
        self.store=MySQLMemoryStore(self.db,self.root,wall_clock=lambda:self.time);self.manager=MemoryManager(self.store)
        info,_,_=self.manager.recover('restart',self.credential)
        self.assertEqual(info['status'],'restored');self.assertFalse(self.manager.state('restart').enabled)
        self.assertEqual(len(self.manager.history('restart')['entries']),1)
        self.assertEqual(self.manager.state('restart').tickets,{})
    def test_expiry_does_not_slide_with_reload_or_configuration(self):
        expires=self.db.expiries[self.info['session_identity']];self.time+=timedelta(hours=1)
        self.store.retention_hours=48;info,_,age=self.manager.recover('reload',self.credential)
        self.assertEqual(info['expires_at_utc'],iso(expires));self.assertEqual(age,23*3600)
    def test_recovered_history_can_be_cleared_without_new_capture_consent(self):
        self.capture();self.manager.recover('reload',self.credential);self.manager.clear('reload')
        self.assertFalse(self.manager.state('reload').enabled);self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_retention_bounds_and_003_does_not_rewrite_002(self):
        for hours in (0,169,True,1.5):
            with self.assertRaises(ValueError):MySQLMemoryStore(self.db,self.root,retention_hours=hours)
        sql=(Path(__file__).parents[1]/'migrations/003_live_memory_retention.sql').read_text()
        self.assertIn('ALTER TABLE live_sessions',sql);self.assertIn('ix_live_expiry',sql);self.assertNotIn('DROP ',sql)
    def test_scheduled_cleanup_is_bounded_and_reports_retry(self):
        class Steps:
            def __init__(self):self.calls=0
            def wait(self,seconds):
                self.calls+=1
                return self.calls>2
            def set(self):pass
        self.manager.maintenance_stop=Steps()
        with patch.object(self.store,'cleanup_expired',side_effect=[MemoryFailure('cleanup'),{'removed':0,'failed':0}]) as cleanup:
            self.manager.start_maintenance();self.manager.maintenance_thread.join(2)
            self.assertFalse(self.manager.maintenance_thread.is_alive());self.assertEqual(cleanup.call_count,2)
        self.assertFalse(self.manager.cleanup_warning)
    def test_cleanup_removes_only_expired_managed_session(self):
        self.capture();first=self.info['session_identity'];sentinel=Path(self.tmp.name)/'unrelated.png';sentinel.write_bytes(b'keep')
        self.time+=timedelta(hours=23);self.manager.recover('active');self.manager.control('active',True);self.capture('active')
        self.time+=timedelta(hours=1);report=self.store.cleanup_expired()
        self.assertEqual(report,{'removed':1,'failed':0});self.assertNotIn(first,self.db.sessions)
        self.assertEqual(len(self.db.rows),1);self.assertEqual(len(list(self.root.glob('*/*.png'))),1);self.assertEqual(sentinel.read_bytes(),b'keep')
    def test_cleanup_batch_is_bounded(self):
        for i in range(5):
            client='extra'+str(i);self.manager.recover(client);self.manager.control(client,True)
        self.time+=timedelta(days=1);self.assertEqual(self.store.cleanup_expired()['removed'],4)
        self.assertEqual(len(self.db.sessions),2);self.assertEqual(self.store.cleanup_expired()['removed'],2)
    def test_partial_file_cleanup_is_retryable(self):
        self.capture();self.time+=timedelta(days=1);original=Path.unlink
        def fail(path,*a,**kw):
            if path.suffix=='.png':raise OSError('controlled offline cleanup failure')
            return original(path,*a,**kw)
        with patch.object(Path,'unlink',fail):self.assertEqual(self.store.cleanup_expired(),{'removed':0,'failed':1})
        self.assertEqual(self.db.rows,{});self.assertEqual(len(self.db.sessions),1);self.assertEqual(len(list(self.root.glob('*/*.png'))),1)
        self.assertEqual(self.store.cleanup_expired(),{'removed':1,'failed':0});self.assertEqual(list(self.root.glob('*/*.png')),[])
    def test_failed_db_cleanup_keeps_images_then_retries(self):
        self.capture();self.time+=timedelta(days=1);self.db.commit_failure='before'
        self.assertEqual(self.store.cleanup_expired()['failed'],1);self.assertEqual(len(self.db.rows),1);self.assertEqual(len(list(self.root.glob('*/*.png'))),1)
        self.assertEqual(self.store.cleanup_expired()['removed'],1)
    def test_expiry_during_save_rolls_back_and_cannot_resurrect(self):
        self.capture();s=self.manager.state('first');obs=str(uuid4())
        ticket=self.manager.stage(self.manager.context('first',s.generation,obs,iso(self.time)),image(),'image/png',result(),self.time)
        self.db.insert_hook=lambda:setattr(self,'time',self.time+timedelta(days=1))
        with self.assertRaises(MemoryFailure):self.manager.save('first',obs,ticket['generation'])
        self.db.insert_hook=None;self.assertNotIn((s.scope.session,obs),self.db.rows)
        self.store.cleanup_expired()
        with self.assertRaises(MemoryFailure):self.manager.control('first',True)
        self.assertEqual(self.db.rows,{})
    def test_cleanup_serializes_with_save_and_clear(self):
        self.capture();entered=threading.Event();release=threading.Event();errors=[]
        original=self.store.authorize
        def held(cursor,scope,allow_expired=False):
            row=original(cursor,scope,allow_expired)
            if allow_expired and not entered.is_set():entered.set();release.wait(3)
            return row
        self.time+=timedelta(days=1)
        def call(fn):
            try:fn()
            except MemoryFailure:pass
            except Exception as error:errors.append(error)
        with patch.object(self.store,'authorize',side_effect=held):
            cleaner=threading.Thread(target=lambda:call(self.store.cleanup_expired));cleaner.start();self.assertTrue(entered.wait(2))
            clearer=threading.Thread(target=lambda:call(lambda:self.manager.clear('first')));clearer.start()
            release.set();cleaner.join(3);clearer.join(3)
        self.assertFalse(cleaner.is_alive());self.assertFalse(clearer.is_alive());self.assertEqual(errors,[])
        self.assertEqual(self.db.rows,{});self.assertEqual(list(self.root.glob('*/*.png')),[])

if __name__=='__main__':unittest.main()
