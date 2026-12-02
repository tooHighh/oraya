"""Opt-in REAL local embeddings + OFFLINE SQL double/temporary synthetic images.
Run this file alone with ORAYA_RUN_REAL_EMBEDDING_TESTS=1; never real MySQL.
"""
import json,os,tempfile,time,unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from server import Room
from automatic_live import InferencePriority
from live_memory import MemoryManager,MySQLMemoryStore,now,iso,MemoryFailure
from semantic_backend import LocalEmbeddingBackend
from semantic_contract import SemanticError
from semantic_service import SemanticService
from semantic_test_support import SemanticFakeConnection
import test_semantic as helpers

@unittest.skipUnless(os.environ.get('ORAYA_RUN_REAL_EMBEDDING_TESTS')=='1','Opt-in real cached model integration; no downloads/fallback.')
class RealSemanticIntegration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.backend=LocalEmbeddingBackend()
  if not cls.backend.describe()['available']:raise RuntimeError('Real local model is required; no test-vector fallback.')
  cls.backend.prepare('');cls.pid=cls.backend.worker_pid
 @classmethod
 def tearDownClass(cls):cls.backend.close()
 def setUp(self):
  self.folder=tempfile.TemporaryDirectory();self.wall=[now()];self.db=SemanticFakeConnection();self.store=MySQLMemoryStore(self.db,Path(self.folder.name)/'data/live_memory',wall_clock=lambda:self.wall[0]);self.m=MemoryManager(self.store);self.room=Room(clock=lambda:0);self.phone=self.room.join('phone')['clientId'];self.m.recover(self.phone);self.m.control(self.phone,True);self.priority=InferencePriority();self.s=SemanticService(lambda:self.m,self.room,self.priority,self.backend)
 def tearDown(self):self.s.stopping.set();self.s.event.set();self.m.close();self.folder.cleanup()
 def add(self,*args,**kw):return helpers.SemanticTests.add(self,*args,**kw)
 def test_real_vectors_coverage_empty_idempotency_and_reused_worker(self):
  lift=self.add('The lift is out of order. Please use the stairs.');self.add('Paiement par carte uniquement.');self.add('')
  result=self.s.index(self.phone);self.assertEqual(result['coverage']['indexed'],2);self.assertEqual(result['coverage']['empty_skipped'],1);self.assertTrue(result['coverage']['complete']);self.assertEqual(self.s.index(self.phone)['processed'],0)
  result=self.s.search(self.phone,'L’ascenseur fonctionne-t-il ?');self.assertEqual(result['entries'][0]['observation_identity'],lift);self.assertFalse(result['model']['test_double']);self.assertTrue(self.backend.describe()['real_model_verified']);self.assertEqual(self.backend.worker_pid,self.pid)
 def test_owner_time_filters_restrict_candidate_vectors_before_ranking(self):
  permitted=self.add('Library book returns at the counter.',seconds=-10);outside=self.add('Return borrowed books here.',seconds=-30);foreign=self.add('Return borrowed books here.',seconds=-10,client='foreign-offline-phone');self.s.index(self.phone);self.db.calls.clear()
  page=self.s.search(self.phone,'Return borrowed books',start=iso(self.wall[0]-timedelta(seconds=15)),end=iso(self.wall[0]-timedelta(seconds=5)))
  self.assertEqual([r['observation_identity'] for r in page['entries']],[permitted]);loaded=[p[3:] for q,p in self.db.calls if q.startswith('SELECT e.*') and ' IN (' in q];self.assertTrue(loaded);self.assertTrue(all(set(ids)=={permitted} for ids in loaded));self.assertNotIn(outside,[r['observation_identity'] for r in page['entries']]);self.assertNotIn(foreign,[r['observation_identity'] for r in page['entries']])
 def test_simulated_model_revision_mismatch_does_not_mix_real_vectors(self):
  self.add('Entrée réservée au personnel.');self.s.index(self.phone);identity=self.backend.identity
  try:
   # Metadata fault injection, NOT a claim of evaluating a second model revision.
   self.backend.identity=replace(identity,revision='simulated-other-revision')
   page=self.s.search(self.phone,'Entrée');self.assertEqual(page['entries'],[]);self.assertEqual(page['coverage']['indexed'],0);self.assertEqual(page['coverage']['pending'],1)
  finally:self.backend.identity=identity
 def test_clear_cascades_double_vectors_and_does_not_restore_results(self):
  self.add('Emergency exit.');self.s.index(self.phone);self.assertEqual(len(self.db.embeddings),1);self.m.clear(self.phone);self.assertEqual(len(self.db.embeddings),0);self.assertEqual(self.s.search(self.phone,'Emergency exit')['entries'],[])
 def test_clear_during_real_index_inference_cannot_commit(self):
  self.add('Collect orders at reception.');native=self.backend.embed
  def run(texts):result=native(texts);self.m.clear(self.phone);return result
  with patch.object(self.backend,'embed',side_effect=run):
   with self.assertRaises(SemanticError):self.s.index(self.phone)
  self.assertEqual(self.db.embeddings,{})
 def test_expiry_during_real_query_cannot_return_evidence(self):
  self.add('Pharmacie ouverte de neuf heures à dix-huit heures.');self.s.index(self.phone);native=self.backend.embed
  def run(texts):result=native(texts);self.wall[0]+=timedelta(days=2);return result
  with patch.object(self.backend,'embed',side_effect=run):
   with self.assertRaises((SemanticError,MemoryFailure)):self.s.search(self.phone,'Quand ouvre la pharmacie ?')
 def test_manual_priority_blocks_index_without_starting_model_call_then_resumes(self):
  self.add('Wash hands before entering the kitchen.')
  with patch.object(self.backend,'embed',wraps=self.backend.embed) as native:
   with self.priority.manual_job(time.monotonic()+3):
    with self.assertRaises(SemanticError) as e:self.s.index(self.phone)
    self.assertEqual(e.exception.code,'semantic_busy');native.assert_not_called()
  self.assertEqual(self.s.index(self.phone)['coverage']['indexed'],1)
 def test_backend_has_no_inference_backlog(self):
  with self.backend.lock:
   with self.assertRaises(SemanticError) as e:self.backend.embed(['No queued work.'])
   self.assertEqual(e.exception.code,'semantic_busy')
  self.assertEqual(len(self.backend.embed(['Available after the existing work ends.'])[0]),384)
if __name__=='__main__':unittest.main()
