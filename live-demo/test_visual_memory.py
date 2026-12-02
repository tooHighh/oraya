"""OFFLINE visual-memory tests using synthetic images and SQL doubles only."""
import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from live_memory import MemoryManager, MySQLMemoryStore, MemoryFailure, iso, now
from test_live_memory import FakeConnection, image, result
from visual_memory import VisualMemoryError, canonical_visual, semantic_observation_text


class VisualMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = MySQLMemoryStore(FakeConnection(), Path(self.temp.name) / 'data/live_memory')
        self.memory = MemoryManager(self.store)
        self.phone = 'visual-test-phone'
        self.memory.recover(self.phone)
        self.control = self.memory.control(self.phone, True)
        self.observation = str(uuid4())
        self.memory.stage(self.memory.context(self.phone, self.control['generation'], self.observation, iso(now())), image(), 'image/png', result('KEYS beside a blue cup.'), now())
        self.memory.save(self.phone, self.observation, self.control['generation'])

    def tearDown(self):
        self.memory.close()
        self.temp.cleanup()

    def test_visual_fields_are_explicit_idempotent_and_do_not_change_ocr(self):
        before = self.memory.observation(self.phone, self.observation)['entry']
        self.assertIsNone(before['scene_description'])
        self.assertEqual(before['raw_ocr_text'], 'KEYS beside a blue cup.')
        summary = 'A keyring rests beside a blue cup on a table.'
        objects = [{'object': 'keyring', 'location': 'beside a blue cup on a table', 'evidence': 'A metal keyring is visible next to the cup.'}]
        first = self.memory.save_visual(self.phone, self.observation, self.control['generation'], summary, objects, 'Google/Gemini/test-model')
        retry = self.memory.save_visual(self.phone, self.observation, self.control['generation'], summary, objects, 'Google/Gemini/test-model')
        self.assertFalse(first['retry']);self.assertTrue(retry['retry'])
        entry = self.memory.observation(self.phone, self.observation)['entry']
        self.assertEqual(entry['raw_ocr_text'], before['raw_ocr_text'])
        self.assertEqual(entry['scene_description'], summary)
        self.assertEqual(entry['visual_objects'], objects)
        self.assertIsNotNone(entry['visual_saved_at_utc'])

    def test_different_visual_update_cannot_overwrite_evidence(self):
        self.memory.save_visual(self.phone, self.observation, self.control['generation'], 'Keys on the desk.', [], 'Google/Gemini/test-model')
        with self.assertRaises(MemoryFailure) as error:
            self.memory.save_visual(self.phone, self.observation, self.control['generation'], 'Keys in a drawer.', [], 'Google/Gemini/test-model')
        self.assertEqual(error.exception.code, 'visual_conflict')

    def test_commit_acknowledgement_loss_can_be_retried(self):
        self.store.connection.commit_failure = 'after'
        args = (self.phone, self.observation, self.control['generation'], 'Keys on the desk.', [], 'Google/Gemini/test-model')
        with self.assertRaises(MemoryFailure) as error:
            self.memory.save_visual(*args)
        self.assertEqual(error.exception.code, 'visual_save_uncertain')
        self.assertTrue(self.memory.save_visual(*args)['retry'])
        self.assertEqual(self.memory.observation(self.phone, self.observation)['entry']['scene_description'], 'Keys on the desk.')

    def test_capture_retrieval_includes_visual_metadata_and_searches_object_labels(self):
        summary = 'A small item on the table.'
        objects = [{'object':'keyring','location':'table','evidence':'Metal loops are visible.'}]
        self.memory.save_visual(self.phone,self.observation,self.control['generation'],summary,objects,'Google/Gemini/test-model')
        recent=self.memory.retrieve(self.phone,'last')['entries'][0]
        self.assertEqual(recent['scene_description'],summary)
        self.assertEqual(recent['visual_objects'],objects)
        for keyword in ('keyring','small item','KEYS'):
            matches=self.memory.retrieve(self.phone,'search',keyword=keyword)['entries']
            self.assertEqual([row['observation_identity'] for row in matches],[self.observation])
        self.assertEqual(self.memory.retrieve(self.phone,'search',keyword='%')['entries'],[])
        self.assertEqual(self.memory.history(self.phone,keyword='keyring')['entries'],[])

    def test_memory_off_or_wrong_owner_cannot_attach_visual_information(self):
        self.memory.control(self.phone, False)
        with self.assertRaises(MemoryFailure):
            self.memory.save_visual(self.phone, self.observation, self.control['generation'], 'A wallet on a desk.', [], 'Google/Gemini/test-model')
        other = 'other-visual-session';self.memory.recover(other);other_generation=self.memory.control(other, True)['generation']
        with self.assertRaises(MemoryFailure):
            self.memory.save_visual(other, self.observation, other_generation, 'A wallet on a desk.', [], 'Google/Gemini/test-model')

    def test_canonicalization_deduplicates_facts_and_bounds_untrusted_provider_output(self):
        facts = [{'object':'keys','location':'table','evidence':'metal ring visible'},{'object':'Keys','location':'TABLE','evidence':'duplicate model claim'}]
        description, clean, digest = canonical_visual('  Keys on the table.  ', facts)
        self.assertEqual(description, 'Keys on the table.')
        self.assertEqual(len(clean), 1);self.assertEqual(len(digest), 64)
        with self.assertRaises(VisualMemoryError):canonical_visual('x' * 12000, [])
        with self.assertRaises(VisualMemoryError):canonical_visual('A scene.', [{'object':'x','location':'y','evidence':'z','confidence':0.99}])

    def test_semantic_payload_combines_actual_ocr_scene_and_structured_evidence(self):
        row={'raw_ocr_text':'OPEN 9 AM','scene_description':'A keyring rests on a wooden table.','visual_objects':json.dumps([{'object':'keys','location':'on a table','evidence':'metal keyring visible'}])}
        content=semantic_observation_text(row)
        self.assertIn('OPEN 9 AM',content);self.assertIn('A keyring',content);self.assertIn('metal keyring visible',content)


if __name__ == '__main__':unittest.main()
