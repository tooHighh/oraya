"""Reviewed additive live-memory DDL, invoked only after verified backup/restore.
No credential handling, account grants, application startup or test data writes.
"""
from pathlib import Path
import hashlib
from prepare_live_mysql import rows,execute,quoted,inspect_schema,snapshot,migration_state
ROOT=Path(__file__).resolve().parent.parent
REVIEWED={
 '002_live_memory.sql':'d1ce5d8dbd89dc634f816df9a545518331f50d47dccd1e4568ac2e419a670901',
 '003_live_memory_retention.sql':'578d090b1293e3d81f5262e7e806a464236636d63f9d005d60187e06f0b1321c',
 '004_live_semantic.sql':'cd173fc9f3f0859c943513f55d48a1bcc0d11ea543e6a18b8fdbcb783ff23555',
 '005_visual_observation_fields.sql':'693457621ac723497a354cf4ee5b25dda867d981b9e9fa29393c69fff200f932'}
class MigrationBlocked(RuntimeError):pass

def reviewed_statements(name):
 path=ROOT/'migrations'/name;raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=REVIEWED[name]:raise MigrationBlocked('Migration file differs from the reviewed version; stop for review.')
 text='\n'.join(line for line in raw.decode('utf-8-sig').splitlines() if not line.lstrip().startswith('--'))
 statements=[v.strip() for v in text.split(';') if v.strip()]
 if len(statements)!={'002_live_memory.sql':2,'003_live_memory_retention.sql':3,'004_live_semantic.sql':2,'005_visual_observation_fields.sql':1}[name]:raise MigrationBlocked('Unexpected reviewed SQL statement count.')
 return statements

def pending_plan(schema,before):
 state=migration_state(schema,before)
 if any('STOP' in value or 'partial' in value for value in state.values()):raise MigrationBlocked('Partial migration or existing-session backfill requires manual review.')
 return [name for name in REVIEWED if state[name[:3]] in ('pending','after_002','after_004')]

def validate_live_schema(schema,database=None):
 required={
  'live_sessions':{'session_identity','owner_digest','created_at_utc','cleared_at_utc','expires_at_utc'},
  'live_observations':set('id session_identity observation_identity browser_capture_at_utc server_received_at_utc saved_at_utc image_reference image_sha256 payload_sha256 image_bytes mime_type width height ocr_status raw_ocr_text inference_seconds engine_json scene_description visual_objects visual_sha256 visual_saved_at_utc visual_model'.split()),
  'live_embedding_models':set('model_key model_identifier model_revision vector_dimension normalization identity_json created_at_utc'.split()),
  'live_observation_embeddings':set('session_identity observation_identity model_key vector_dimension text_sha256 chunk_count chunk_ranges vectors indexed_at_utc'.split())}
 tables={v['TABLE_NAME']:v for v in schema['tables']};columns={(v['TABLE_NAME'],v['COLUMN_NAME']):v for v in schema['live_columns']}
 for table,names in required.items():
  if table not in tables or tables[table]['ENGINE']!='InnoDB' or tables[table]['TABLE_COLLATION']!='utf8mb4_0900_ai_ci':raise MigrationBlocked('Live table engine/collation is not the reviewed shape.')
  if {key[1] for key in columns if key[0]==table}!=names:raise MigrationBlocked('Live table columns differ from the reviewed shape.')
 for key,metadata in columns.items():
  table,name=key
  if name in ('session_identity','observation_identity','owner_digest','model_key','text_sha256','image_sha256','payload_sha256','visual_sha256'):
   if metadata['CHARACTER_SET_NAME']!='ascii' or metadata['COLLATION_NAME']!='ascii_bin':raise MigrationBlocked('Identity/hash character set or binary collation differs.')
  if name in ('vector_dimension','chunk_count') and metadata['COLUMN_TYPE']!='smallint unsigned':raise MigrationBlocked('Embedding dimension/count SQL type differs.')
 if columns[('live_sessions','expires_at_utc')]['IS_NULLABLE']!='NO':raise MigrationBlocked('Expiry is not enforced as NOT NULL.')
 for name in ('raw_ocr_text','engine_json'):
  if name=='raw_ocr_text' and columns[('live_observations',name)]['CHARACTER_SET_NAME']!='utf8mb4':raise MigrationBlocked('OCR text is not utf8mb4.')
 index={}
 for v in schema['live_indexes']:index.setdefault((v['TABLE_NAME'],v['INDEX_NAME']),(v['NON_UNIQUE'],[]))[1].append(v['COLUMN_NAME'])
 expected={('live_sessions','PRIMARY'):(0,['session_identity']),('live_sessions','uq_live_owner'):(0,['owner_digest']),('live_sessions','ix_live_expiry'):(1,['expires_at_utc','session_identity']),('live_observations','uq_live_observation'):(0,['session_identity','observation_identity']),('live_observations','ix_live_received'):(1,['session_identity','server_received_at_utc','observation_identity']),('live_observations','ix_live_capture'):(1,['session_identity','browser_capture_at_utc']),('live_embedding_models','PRIMARY'):(0,['model_key']),('live_embedding_models','uq_live_embedding_dimension'):(0,['model_key','vector_dimension']),('live_observation_embeddings','PRIMARY'):(0,['session_identity','observation_identity','model_key']),('live_observation_embeddings','ix_live_embedding_model'):(1,['model_key','session_identity'])}
 if any(index.get(key)!=value for key,value in expected.items()):raise MigrationBlocked('Required primary/unique/search indexes differ.')
 checks={'ck_live_dimensions','ck_live_size','ck_live_status','ck_live_inference','ck_live_embedding_dimension','ck_live_embedding_chunks','ck_live_embedding_bytes','ck_live_visual_bundle'}
 found={v['CONSTRAINT_NAME'] for v in schema['live_constraints'] if v['CONSTRAINT_TYPE']=='CHECK' and v['ENFORCED']=='YES'}
 if found!=checks:raise MigrationBlocked('Expected enforced CHECK constraints differ.')
 fk=schema['foreign_keys'];owned=[v for v in fk if v['TABLE_NAME'] in required]
 expected_fk={('live_observations','session_identity','live_sessions','session_identity','NO ACTION'),('live_observation_embeddings','session_identity','live_observations','session_identity','CASCADE'),('live_observation_embeddings','observation_identity','live_observations','observation_identity','CASCADE'),('live_observation_embeddings','model_key','live_embedding_models','model_key','NO ACTION'),('live_observation_embeddings','vector_dimension','live_embedding_models','vector_dimension','NO ACTION')}
 if database is not None and any(v['REFERENCED_TABLE_SCHEMA']!=database for v in owned):raise MigrationBlocked('Live foreign keys reference a different database.')
 actual={(v['TABLE_NAME'],v['COLUMN_NAME'],v['REFERENCED_TABLE_NAME'],v['REFERENCED_COLUMN_NAME'],v['DELETE_RULE']) for v in owned}
 if actual!=expected_fk:raise MigrationBlocked('Foreign keys/cascade rules differ.')
 return {'tables':sorted(required),'indexes':'verified','enforced_checks':sorted(checks),'foreign_keys':'verified','application_privileges':'not_changed_or_checked','ddl_implicit_commits':True}

def apply_reviewed(connection,database,report):
 result={'status':'blocked','applied':[],'committed_steps':[],'source_record_preservation':'not_yet_checked','privileges_changed':False};report['migration_execution']=result
 if not report.get('restore',{}).get('verified') or not report.get('restore',{}).get('cleaned') or not report.get('source_unchanged_after_check'):result['reason']='Verified restore/cleanup/source-stability gate is not satisfied.';return False
 baseline=report['source_fingerprints_before'];locked=False;projection={}
 try:
  connection.rollback();connection.database=database
  if rows(connection,'SELECT GET_LOCK(%s,10) AS acquired',('oraya_live_schema_'+database,))[0]['acquired']!=1:raise MigrationBlocked('Another reviewed schema operation is active.')
  locked=True;schema=inspect_schema(connection,database);before=snapshot(connection,database,schema)
  if before!=baseline:raise MigrationBlocked('Source changed after backup verification; stop before DDL.')
  plan=pending_plan(schema,before);result['pending_plan']=plan
  scripts={name:reviewed_statements(name) for name in plan}
  altered={'003_live_memory_retention.sql':'live_sessions','005_visual_observation_fields.sql':'live_observations'}
  for name in plan:
   table=altered.get(name)
   if table in baseline:projection[table]=[column['COLUMN_NAME'] for column in schema['live_columns'] if column['TABLE_NAME']==table]
  for name in plan:
   for number,statement in enumerate(scripts[name],1):
    if name=='003_live_memory_retention.sql' and statement.startswith('UPDATE live_sessions'):
     # Preserve existing records: the reviewed backfill may run only while the
     # newly-created session table is empty under a brief local write lock.
     execute(connection,'LOCK TABLES '+quoted(database)+'.`live_sessions` WRITE')
     try:
      if rows(connection,'SELECT COUNT(*) AS n FROM '+quoted(database)+'.`live_sessions`')[0]['n']!=0:raise MigrationBlocked('Existing live sessions appeared; backfill requires review.')
      execute(connection,statement);connection.commit();result['backfill_rows']=0
     finally:execute(connection,'UNLOCK TABLES')
    else:execute(connection,statement)
    result['committed_steps'].append({'migration':name,'statement':number})
   result['applied'].append(name);report['migrations_applied'].append(name)
  schema=inspect_schema(connection,database);result['schema_verification']=validate_live_schema(schema,database);result['actual_schema']=schema;result['status']='schema_verified';return True
 except Exception as error:
  result.update(reason=str(error) if isinstance(error,MigrationBlocked) else 'SQL schema operation failed; applied DDL is not transactionally undone. Inspect committed_steps before retry.',mysql_errno=getattr(error,'errno',None),exception_type=type(error).__name__)
  return False
 finally:
  try:
   connection.rollback();current_schema=inspect_schema(connection,database)
   after=snapshot(connection,database,current_schema,projection=projection) if projection else snapshot(connection,database,current_schema)
   def comparable(name,record):
    return {key:value for key,value in record.items() if name not in projection or key!='logical_ddl_sha256'} if record else None
   unchanged=all(comparable(name,baseline[name])==comparable(name,after.get(name)) for name in baseline)
   result['source_record_preservation']='unchanged' if unchanged else 'CHANGED_OR_MISSING_STOP'
   if result['source_record_preservation']!='unchanged':result['status']='blocked'
  except Exception:result['source_record_preservation']='unverified';result['status']='blocked'
  if locked:
   try:rows(connection,'SELECT RELEASE_LOCK(%s)',('oraya_live_schema_'+database,));connection.rollback()
   except Exception:result['lock_release']='unverified'
