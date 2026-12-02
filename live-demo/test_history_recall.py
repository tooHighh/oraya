"""OFFLINE deterministic retrieval: temporary files/SQL doubles, never live MySQL."""
import threading
import unittest
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID
import test_memory_recovery as recovery
from test_live_memory import image,result
import test_live_memory as memory_tests
from live_memory import MemoryFailure,iso

class RetrievalTests(unittest.TestCase):
    setUp=recovery.RecoveryTests.setUp
    tearDown=recovery.RecoveryTests.tearDown
    def add(self,index,seconds=0,text='LIBRARY'):
        s=self.manager.state('first');oid=str(UUID(int=index));at=self.time+timedelta(seconds=seconds)
        ctx=self.manager.context('first',s.generation,oid,'2099-01-01T00:00:00Z')
        ticket=self.manager.stage(ctx,image(),'image/png',result(text),at);self.manager.save('first',oid,ticket['generation']);return oid
    def test_last_previous_use_receipt_order_and_uuid_ties(self):
        low=self.add(1,-30);high=self.add(2,-30);old=self.add(3,-60)
        self.assertEqual(self.manager.retrieve('first','last')['entries'][0]['observation_identity'],high)
        self.assertEqual(self.manager.retrieve('first','previous')['entries'][0]['observation_identity'],low)
    def test_no_history_no_match_and_no_previous_are_distinct(self):
        self.assertEqual(self.manager.retrieve('first','last')['status'],'no_history')
        self.add(1)
        self.assertEqual(self.manager.retrieve('first','previous')['status'],'no_match')
        self.assertEqual(self.manager.retrieve('first','search',keyword='absent')['status'],'no_match')
    def test_empty_ocr_is_a_successful_observation(self):
        oid=self.add(1,text='');page=self.manager.retrieve('first','last')
        self.assertEqual(page['status'],'ok');self.assertEqual(page['entries'][0]['ocr_status'],'empty')
        self.assertEqual(self.manager.observation('first',oid)['entry']['raw_ocr_text'],'')
    def test_keyword_is_literal_parameter_and_bounds_inclusive(self):
        self.add(1,-10,'100%_ Library');self.add(2,0,'LIBRARY');self.add(3,-11,'LIBRARY')
        page=self.manager.retrieve('first','search',keyword='library',start=iso(self.time-timedelta(seconds=10)),end=iso(self.time))
        self.assertEqual(len(page['entries']),2)
        self.assertEqual(len(self.manager.retrieve('first','search',keyword='%_')['entries']),1)
        q,p=next((q,p) for q,p in reversed(self.db.calls) if 'LOCATE' in q)
        self.assertNotIn('%_',q);self.assertIn('%_',p)
    def test_five_minutes_uses_server_anchor_inclusive(self):
        self.add(1,-300);self.add(2,0);self.add(3,-301)
        page=self.manager.retrieve('first','window');self.assertEqual(len(page['entries']),2)
        self.assertEqual(page['anchor'],iso(self.time))
    def test_keyset_pages_have_stable_order_and_no_duplicates(self):
        for i in range(1,26):self.add(i,-1)
        first=self.manager.retrieve('first','search');self.assertEqual(len(first['entries']),10)
        second=self.manager.retrieve('first','search',anchor=first['anchor'],cursor=first['next_cursor'])
        third=self.manager.retrieve('first','search',anchor=first['anchor'],cursor=second['next_cursor'])
        ids=[row['observation_identity'] for page in (first,second,third) for row in page['entries']]
        self.assertEqual(len(ids),25);self.assertEqual(ids,sorted(set(ids)));self.assertIsNone(third['next_cursor'])
    def test_five_minute_pages_keep_the_original_anchor(self):
        for i in range(1,13):self.add(i,-299)
        first=self.manager.retrieve('first','window');self.time+=timedelta(minutes=4)
        second=self.manager.retrieve('first','window',anchor=first['anchor'],cursor=first['next_cursor'])
        self.assertEqual(len(first['entries']),10);self.assertEqual(len(second['entries']),2)
        self.assertEqual(second['anchor'],first['anchor']);self.assertIsNone(second['next_cursor'])
    def test_camera_and_memory_consent_not_required(self):
        self.add(1);self.manager.recover('reload',self.credential)
        self.assertFalse(self.manager.state('reload').enabled)
        self.assertEqual(self.manager.retrieve('reload','last')['status'],'ok')
        self.assertFalse(self.manager.state('reload').enabled)
    def test_scope_isolation_including_observation_reference(self):
        oid=self.add(1);self.manager.recover('other')
        self.assertEqual(self.manager.retrieve('other','last')['status'],'no_history')
        with self.assertRaises(MemoryFailure):self.manager.observation('other',oid)
        self.assertEqual(len(self.db.rows),1)
    def test_deleted_expired_and_database_failures_not_empty(self):
        oid=self.add(1);self.manager.clear('first')
        with self.assertRaises(MemoryFailure) as error:self.manager.observation('first',oid)
        self.assertEqual(error.exception.code,'deleted')
        with patch.object(self.store,'begin',side_effect=OSError('offline DB failure')):
            with self.assertRaises(MemoryFailure):self.manager.retrieve('first','last')
        self.time+=timedelta(days=1)
        with self.assertRaises(MemoryFailure) as error:self.manager.retrieve('first','last')
        self.assertEqual(error.exception.code,'expired')
    def test_rejects_bad_modes_filters_cursors_and_timestamps(self):
        for kw in ({'mode':'object'},{'mode':'last','keyword':'library'},{'mode':'search','keyword':'x'*201},{'mode':'search','start':'nan'},{'mode':'search','start':iso(self.time),'end':iso(self.time-timedelta(seconds=1))},{'mode':'search','cursor':{'time':iso(self.time),'observation':'bad'}},{'mode':'search','anchor':iso(self.time+timedelta(days=1))}):
            with self.subTest(kw=kw),self.assertRaises(MemoryFailure):self.manager.retrieve('first',**kw)
    def test_clear_during_pending_lookup_rejects_result(self):
        self.add(1);entered,release=threading.Event(),threading.Event();errors=[];original=self.store.history
        def held(*a,**kw):entered.set();release.wait(3);return original(*a,**kw)
        def lookup():
            try:self.manager.retrieve('first','last')
            except MemoryFailure as error:errors.append(error.code)
        with patch.object(self.store,'history',side_effect=held):
            reader=threading.Thread(target=lookup);reader.start();self.assertTrue(entered.wait(2))
            clearer=threading.Thread(target=lambda:self.manager.clear('first'));clearer.start()
            for _ in range(100):
                if self.manager.state('first').clearing:break
                threading.Event().wait(.005)
            release.set();reader.join(3);clearer.join(3)
        self.assertFalse(reader.is_alive());self.assertFalse(clearer.is_alive());self.assertEqual(errors,['history_changed'])
        self.assertEqual(self.db.rows,{})
    def test_clear_during_evidence_fetch_rejects_late_result(self):
        oid=self.add(1);entered,release=threading.Event(),threading.Event();errors=[];original=self.store.observation
        def held(*args):
            entry=original(*args);entered.set();release.wait(3);return entry
        def fetch():
            try:self.manager.observation('first',oid)
            except MemoryFailure as error:errors.append(error.code)
        with patch.object(self.store,'observation',side_effect=held):
            reader=threading.Thread(target=fetch);reader.start();self.assertTrue(entered.wait(2))
            clearer=threading.Thread(target=lambda:self.manager.clear('first'));clearer.start()
            for _ in range(100):
                if self.manager.state('first').clearing:break
                threading.Event().wait(.005)
            release.set();reader.join(3);clearer.join(3)
        self.assertFalse(reader.is_alive());self.assertFalse(clearer.is_alive());self.assertEqual(errors,['history_changed'])
    def test_expiry_during_lookup_or_fetch_rejects_result(self):
        oid=self.add(1);original=self.store.observation
        def expiring(*args):
            row=original(*args);self.time+=timedelta(days=1);return row
        with patch.object(self.store,'observation',side_effect=expiring):
            with self.assertRaises(MemoryFailure) as error:self.manager.observation('first',oid)
        self.assertEqual(error.exception.code,'expired')

# Reuse the real isolated HTTPS fixture; inherited endpoint tests also remain valid.
class RetrievalEndpointTests(unittest.TestCase):
    setUp=memory_tests.MemoryEndpointTests.setUp
    tearDown=memory_tests.MemoryEndpointTests.tearDown
    post=memory_tests.MemoryEndpointTests.post
    def test_retrieval_routes_require_cookie_and_reject_scope_injection(self):
        data={'mode':'last','keyword':'','start':None,'end':None,'anchor':None,'cursor':None}
        self.assertEqual(self.post('/api/memory/retrieve',data)['status'],'no_history')
        from urllib.error import HTTPError
        for path,body,headers,status in (('/api/memory/retrieve',data,{'Cookie':''},403),('/api/memory/retrieve',{**data,'session':'other'}, {},400),('/api/memory/observation',{'observation':str(UUID(int=1))},{'Cookie':''},403)):
            with self.assertRaises(HTTPError) as error:self.post(path,body,**headers)
            self.assertEqual(error.exception.code,status);error.exception.close()

if __name__=='__main__':unittest.main()
