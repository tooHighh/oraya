"""Pure preflight file/metadata validation only. NO database connection or DB double.
These are NOT live backup/restore/integration verification.
"""
import copy,hashlib,json,tempfile,unittest
from datetime import datetime
from pathlib import Path
from prepare_live_mysql import ROOT,Stop,cell,migration_state,quoted,verify_dump,compare_snapshots,verified_existing_backup,logical_definition,mysql_bin
class StaticPreflightTests(unittest.TestCase):
 def schema(self,names=()):return {'tables':[{'TABLE_NAME':n,'TABLE_TYPE':'BASE TABLE','ENGINE':'InnoDB'} for n in names],'live_columns':[],'live_indexes':[]}
 def test_identifiers_cannot_inject_or_select_an_arbitrary_path(self):
  for name in ('x; DROP TABLE frames','../frames','x`','', 'x'*65):
   with self.assertRaises(Stop):quoted(name)
  self.assertEqual(quoted('oraya_restore_verify_abc'),'`oraya_restore_verify_abc`')
 def test_mysql_dump_client_is_selected_from_the_installed_version(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);v8=root/'8.0';v9=root/'9.0';v8.mkdir();v9.mkdir();(v9/'mysqldump.exe').write_bytes(b'fixture')
   self.assertEqual(mysql_bin((v8,v9)),v9)
   self.assertIsNone(mysql_bin((v8,)))
 def test_empty_metadata_reports_pending_not_applied(self):
  result=migration_state(self.schema(),{});self.assertEqual(result['002'],'pending');self.assertEqual(result['004'],'pending')
 def test_partial_tables_stop_for_review(self):
  result=migration_state(self.schema(['live_sessions','live_embedding_models']),{});self.assertEqual(result['002'],'PARTIAL_STOP');self.assertEqual(result['004'],'PARTIAL_STOP')
 def test_retention_backfill_against_existing_rows_stops(self):
  result=migration_state(self.schema(['live_sessions','live_observations']),{'live_sessions':{'rows':3}});self.assertIn('STOP',result['003'])
 def test_partial_retention_column_does_not_count_as_complete(self):
  schema=self.schema(['live_sessions','live_observations']);schema['live_columns']=[{'TABLE_NAME':'live_sessions','COLUMN_NAME':'expires_at_utc','IS_NULLABLE':'YES'}];self.assertEqual(migration_state(schema,{})['003'],'PARTIAL_STOP')
 def test_row_hash_encoding_contains_no_binary_payload(self):
  result=cell(b'PRIVATE_BINARY_SENTINEL');self.assertNotIn('PRIVATE_BINARY_SENTINEL',str(result));self.assertEqual(result['binary_bytes'],23);self.assertEqual(cell(datetime(2026,1,1)),{'datetime':'2026-01-01T00:00:00'})
 def temporary_dump(self,body):
  managed=ROOT/'tmp';managed.mkdir(exist_ok=True);folder=tempfile.TemporaryDirectory(dir=managed,prefix='mysql_preflight_static_');self.assertTrue(Path(folder.name).resolve().is_relative_to(managed.resolve()));self.addCleanup(folder.cleanup);p=Path(folder.name)/'test.sql';p.write_text(body,encoding='utf-8');return p
 def test_complete_file_inventory_and_hash_does_not_return_record_text(self):
  p=self.temporary_dump('-- MySQL dump fixture\nCREATE TABLE `frames` (id int);\nINSERT INTO `frames` VALUES (1);\n-- Dump completed on fixture\n');r=verify_dump(p,self.schema(['frames']));self.assertEqual(r['base_table_definitions'],['frames']);self.assertEqual(len(r['sha256']),64);self.assertNotIn('VALUES',str(r))
 def test_missing_footer_is_not_verified(self):
  p=self.temporary_dump('-- MySQL dump fixture\nCREATE TABLE `frames` (id int);\n')
  with self.assertRaises(Stop):verify_dump(p,self.schema(['frames']))
 def test_missing_table_is_not_verified(self):
  p=self.temporary_dump('-- MySQL dump fixture\n-- Dump completed on fixture\n')
  with self.assertRaises(Stop):verify_dump(p,self.schema(['frames']))
 def fingerprint(self):return {'frames':{'rows':3,'row_sum_sha256':'a'*64,'row_xor_sha256':'b'*64,'logical_ddl_sha256':'c'*64}}
 def test_restore_diagnostics_distinguish_content_from_schema(self):
  before=self.fingerprint();actual=copy.deepcopy(before);actual['frames']['row_sum_sha256']='d'*64;r=compare_snapshots(before,actual)['frames'];self.assertTrue(r['row_counts_equal']);self.assertFalse(r['row_content_equal']);self.assertTrue(r['logical_ddl_equal'])
 def test_restore_diagnostics_flag_ddl_only_change_without_weakening_it(self):
  before=self.fingerprint();actual=copy.deepcopy(before);actual['frames']['logical_ddl_sha256']='d'*64;r=compare_snapshots(before,actual)['frames'];self.assertTrue(r['row_content_equal']);self.assertFalse(r['logical_ddl_equal'])
 def test_restore_diagnostics_missing_table_fails(self):
  r=compare_snapshots(self.fingerprint(),{})['frames'];self.assertFalse(r['table_present']);self.assertFalse(r['row_content_equal'])
 def existing_fixture(self):
  p=self.temporary_dump('-- MySQL dump fixture\n-- Dump completed on fixture\n');p=p.rename(p.with_name('oraya.sql'));metadata={'source_database':'oraya','source_fingerprints_before':self.fingerprint(),'backup':{'exit_code':0,'completion_marker':True,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}};(p.parent/'preflight_report.json').write_text(json.dumps(metadata),encoding='utf-8');return p
 def test_existing_backup_integrity_validates_without_writing(self):
  p=self.existing_fixture();before=p.read_bytes();result,original=verified_existing_backup(p,'oraya',p.parent);self.assertEqual(result,p.resolve());self.assertEqual(before,p.read_bytes());self.assertEqual(original['source_database'],'oraya')
 def test_existing_backup_corruption_is_rejected(self):
  p=self.existing_fixture();p.write_text('corrupted',encoding='utf-8')
  with self.assertRaises(Stop):verified_existing_backup(p,'oraya',p.parent)
 def test_existing_backup_path_escape_is_rejected(self):
  p=self.existing_fixture()
  with self.assertRaises(Stop):verified_existing_backup(p,'oraya',p.parent/'other-root')

 def test_known_frames_redundant_charset_spelling_is_equivalent(self):
  source="CREATE TABLE `frames` (\n  `image_path` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL,\n  `ocr_text` text COLLATE utf8mb4_unicode_ci NOT NULL,\n  `ocr_language` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'eng'\n) ENGINE=InnoDB"
  restored=source.replace(' COLLATE utf8mb4_unicode_ci',' CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
  self.assertEqual(logical_definition(source,'oraya','frames'),logical_definition(restored,'sandbox','frames'))
 def test_real_charset_collation_type_default_changes_remain_different(self):
  source="CREATE TABLE `frames` (\n  `ocr_language` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'eng'\n) ENGINE=InnoDB"
  for changed in (source.replace('unicode_ci','general_ci'),source.replace('varchar(32)','varchar(64)'),source.replace("'eng'","'fra'"),source.replace('NOT NULL','NULL'),source.replace('COLLATE utf8mb4_unicode_ci','CHARACTER SET ascii COLLATE ascii_bin')):
   self.assertNotEqual(logical_definition(source,'oraya','frames'),logical_definition(changed,'sandbox','frames'))
 def test_charset_normalization_does_not_change_other_table_definitions(self):
  value="CREATE TABLE `other` (\n  `ocr_text` text CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL\n) ENGINE=InnoDB"
  self.assertEqual(logical_definition(value,'oraya','other'),value)


class LiveApplicationGateTests(unittest.TestCase):
    """Pure gate checks only, no MySQL connection/model/doubles."""
    def valid(self):
        from live_mysql_application import TABLES
        return {'source_database':'oraya','status':'backup_and_restore_verified','restore':{'verified':True,'cleaned':True},'source_unchanged_after_check':True,'source_fingerprints_before':dict.fromkeys(TABLES,{})}
    def test_valid_post_migration_checkpoint(self):
        from live_mysql_application import checkpoint_requirements
        checkpoint_requirements(self.valid(),'oraya')
    def test_restore_schema_source_failure_blocks_application_work(self):
        from live_mysql_application import checkpoint_requirements
        for mutate in (lambda d:d.update(status='blocked'),lambda d:d['restore'].update(verified=False),lambda d:d['restore'].update(cleaned=False),lambda d:d.update(source_unchanged_after_check=False),lambda d:d.update(source_database='other'),lambda d:d.update(source_fingerprints_before={})):
            d=self.valid();mutate(d)
            with self.assertRaises(Stop):checkpoint_requirements(d,'oraya')
    def test_nonmanaged_report_path_rejected_before_reading(self):
        from live_mysql_application import proof
        with self.assertRaises(Stop):proof(Path('C:/not-an-Oraya-backup/preflight_report.json'),'oraya')
    def test_synthetic_sign_is_bounded_png(self):
        from live_mysql_application import fixture
        from PIL import Image
        import io
        data=fixture('ROOM 204');self.assertLess(len(data),2097152)
        with Image.open(io.BytesIO(data)) as image:self.assertEqual(image.size,(960,540));self.assertEqual(image.format,'PNG')

class RaceShutdownSafetyTests(unittest.TestCase):
    """Real Python threads/callbacks only; no SQL connection or database double."""
    def test_release_failure_still_joins_thread_and_closes_observer(self):
        import threading
        from live_mysql_application import finish_race
        release=threading.Event();finished=threading.Event();calls=[]
        thread=threading.Thread(target=lambda:(release.wait(1),finished.set()));thread.start()
        def fail_release():release.set();raise OSError('controlled cleanup failure')
        outcome=finish_race(fail_release,lambda:calls.append('blocker'),lambda:calls.append('observer'),[thread])
        self.assertTrue(outcome['threads_stopped']);self.assertTrue(finished.is_set());self.assertEqual(calls,['blocker','observer']);self.assertEqual(outcome['errors'],['OSError'])
    def test_close_failure_does_not_skip_later_cleanup(self):
        from live_mysql_application import finish_race
        calls=[]
        def fail_close():raise OSError('controlled close failure')
        outcome=finish_race(lambda:calls.append('release'),fail_close,lambda:calls.append('observer'),[])
        self.assertEqual(calls,['release','observer']);self.assertTrue(outcome['threads_stopped']);self.assertEqual(outcome['errors'],['OSError'])

if __name__=='__main__':unittest.main()
