"""OFFLINE relocation tests; preserve saved provenance and hash/conflict semantics."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from video_run_validation import validate_run, source_location, LEGACY_PROJECT_ROOT

ROOT=Path(__file__).resolve().parents[1]
RUN='20261104T141631_624524Z_14da05a1'
class VideoRelocationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
        self.folder=self.root/'data/video_runs'/RUN;self.folder.mkdir(parents=True)
        self.doc=json.loads((ROOT/'tests/fixtures/video_run.json').read_text(encoding='utf-8'))
        self.video=self.root/'data/walkthrough.mp4';self.video.write_bytes(b'offline video placeholder')
        self.doc['source_video']['path']=str(LEGACY_PROJECT_ROOT/'data/walkthrough.mp4')
        self.doc['source_video']['sha256']=hashlib.sha256(self.video.read_bytes()).hexdigest()
        for frame in self.doc['frames']:
            p=self.folder/frame['image_path'];p.parent.mkdir(exist_ok=True);p.write_bytes(b'offline image')
        self.manifest=self.folder/'results.json'
    def tearDown(self):self.tmp.cleanup()
    def write(self):self.manifest.write_text(json.dumps(self.doc),encoding='utf-8')
    def test_relocated_access_preserves_document_and_results_hash(self):
        self.write();before=self.manifest.read_bytes();run=validate_run(self.manifest,self.root)
        self.assertEqual(run.source_project_path,'data/walkthrough.mp4')
        self.assertEqual(run.document,self.doc);self.assertEqual(self.manifest.read_bytes(),before)
        self.assertEqual(run.results_sha256,hashlib.sha256(before).hexdigest())
    def test_missing_relocated_source_rejected(self):
        self.video.unlink();self.write()
        with self.assertRaisesRegex(ValueError,'missing'):validate_run(self.manifest,self.root)
    def test_source_hash_mismatch_rejected(self):
        self.video.write_bytes(b'different content');self.write()
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):validate_run(self.manifest,self.root)
    def test_only_explicit_alias_and_no_traversal(self):
        for value in (str(LEGACY_PROJECT_ROOT/'../outside.mp4'),str(LEGACY_PROJECT_ROOT/'data/../../outside.mp4'),r'C:\Other\walkthrough.mp4',str(self.root.parent/'outside.mp4'),'../outside.mp4'):
            with self.subTest(value=value),self.assertRaises(ValueError):source_location(value,self.root,self.doc['source_video']['sha256'])
    def test_relative_source_hash_is_verified_when_present(self):
        self.doc['source_video']['path']='data/walkthrough.mp4';self.write()
        self.assertEqual(validate_run(self.manifest,self.root).source_project_path,'data/walkthrough.mp4')
        self.video.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):validate_run(self.manifest,self.root)

if __name__=='__main__':unittest.main()
