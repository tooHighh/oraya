"""Private-terminal MySQL verification; migrations require an explicit gated flag.
Opt-in --live-tests uses a verified backup and fresh isolated real-MySQL schema.
Optional restore check creates/deletes only this invocation's isolated sandbox.
Never starts the application or retention cleanup. Never reads credential files.
"""
import argparse,decimal,getpass,hashlib,json,os,re,subprocess,sys,warnings
from datetime import date,datetime,time,timezone,timedelta
from pathlib import Path
from uuid import uuid4
import mysql.connector
from mysql.connector.constants import ClientFlag
ROOT=Path(__file__).resolve().parent.parent
BACKUPS=ROOT/'private-backups/mysql'
class Stop(Exception):pass

def mysql_bin(candidates=None):
 candidates=candidates or (Path('C:/Program Files/MySQL/MySQL Server 9.0/bin'),Path('C:/Program Files/MySQL/MySQL Server 8.0/bin'))
 for directory in candidates:
  if (directory/'mysqldump.exe').is_file():return directory
 return None

BIN=mysql_bin() or Path('C:/Program Files/MySQL/MySQL Server 9.0/bin')

def quoted(name):
 if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,64}',name):raise Stop('Unsupported SQL identifier; stop for local review.')
 return '`'+name+'`'
def rows(connection,sql,params=()):
 cursor=connection.cursor(dictionary=True)
 try:cursor.execute(sql,params);return cursor.fetchall()
 finally:cursor.close()
def execute(connection,sql,params=()):
 cursor=connection.cursor()
 try:cursor.execute(sql,params)
 finally:cursor.close()
def digest_file(path):
 with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def cell(value):
 if isinstance(value,(bytes,bytearray,memoryview)):return {'binary_bytes':len(value),'sha256':hashlib.sha256(value).hexdigest()}
 if isinstance(value,(datetime,date,time)):return {type(value).__name__:value.isoformat()}
 if isinstance(value,(decimal.Decimal,timedelta)):return {type(value).__name__:str(value)}
 if isinstance(value,set):return {'set':sorted(value)}
 return value

def inspect_schema(connection,database):
 data={}
 data['tables']=rows(connection,'SELECT TABLE_NAME,TABLE_TYPE,ENGINE,TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME',(database,))
 data['live_columns']=rows(connection,"SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,CHARACTER_SET_NAME,COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME IN ('live_sessions','live_observations','live_embedding_models','live_observation_embeddings') ORDER BY TABLE_NAME,ORDINAL_POSITION",(database,))
 data['live_indexes']=rows(connection,"SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s AND TABLE_NAME IN ('live_sessions','live_observations','live_embedding_models','live_observation_embeddings') ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX",(database,))
 data['live_constraints']=rows(connection,"SELECT TABLE_NAME,CONSTRAINT_NAME,CONSTRAINT_TYPE,ENFORCED FROM information_schema.TABLE_CONSTRAINTS WHERE CONSTRAINT_SCHEMA=%s AND TABLE_NAME IN ('live_sessions','live_observations','live_embedding_models','live_observation_embeddings') ORDER BY TABLE_NAME,CONSTRAINT_NAME",(database,))
 data['live_check_clauses']=rows(connection,"SELECT t.TABLE_NAME,t.CONSTRAINT_NAME,c.CHECK_CLAUSE FROM information_schema.TABLE_CONSTRAINTS t JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME WHERE t.CONSTRAINT_SCHEMA=%s AND t.TABLE_NAME IN ('live_sessions','live_observations','live_embedding_models','live_observation_embeddings') ORDER BY t.TABLE_NAME,t.CONSTRAINT_NAME",(database,))
 data['foreign_keys']=rows(connection,'SELECT k.TABLE_NAME,k.CONSTRAINT_NAME,k.COLUMN_NAME,k.REFERENCED_TABLE_SCHEMA,k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME,r.DELETE_RULE FROM information_schema.KEY_COLUMN_USAGE k JOIN information_schema.REFERENTIAL_CONSTRAINTS r ON r.CONSTRAINT_SCHEMA=k.CONSTRAINT_SCHEMA AND r.CONSTRAINT_NAME=k.CONSTRAINT_NAME AND r.TABLE_NAME=k.TABLE_NAME WHERE k.TABLE_SCHEMA=%s AND k.REFERENCED_TABLE_NAME IS NOT NULL ORDER BY k.TABLE_NAME,k.CONSTRAINT_NAME,k.ORDINAL_POSITION',(database,))
 for kind,sql in [('routines','SELECT COUNT(*) AS n FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=%s'),('events','SELECT COUNT(*) AS n FROM information_schema.EVENTS WHERE EVENT_SCHEMA=%s'),('triggers','SELECT COUNT(*) AS n FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s')]:data[kind]=rows(connection,sql,(database,))[0]['n']
 return data

def logical_definition(definition,database,table):
 definition=re.sub(r' AUTO_INCREMENT=\d+','',definition).replace(quoted(database)+'.','')
 if table=='frames':
  # MySQL COLLATE utf8mb4_unicode_ci already implies CHARACTER SET utf8mb4.
  # Restrict this proven SHOW CREATE spelling normalization to the three known
  # legacy columns. Do not remove a different collation/charset, type or default.
  pattern=r'^(  `(?:image_path|ocr_text|ocr_language)` (?:varchar\(\d+\)|text)) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci(?= )'
  definition=re.sub(pattern,r'\1 COLLATE utf8mb4_unicode_ci',definition,flags=re.M)
 return definition

def snapshot(connection,database,schema,column_details=None,projection=None):
 connection.rollback();connection.start_transaction(isolation_level='REPEATABLE READ',consistent_snapshot=True,readonly=True)
 result={};mod=2**256
 try:
  for table in schema['tables']:
   if table['TABLE_TYPE']!='BASE TABLE':continue
   name=table['TABLE_NAME'];cursor=connection.cursor();count=total=xor=0
   try:
    selected=projection.get(name) if projection else None
    fields=', '.join(quoted(column) for column in selected) if selected else '*'
    cursor.execute('SELECT '+fields+' FROM '+quoted(database)+'.'+quoted(name));columns=cursor.column_names
    per_column=[{'sum':0,'xor':0,'types':set()} for _ in columns]
    for record in cursor:
     raw=json.dumps([list(columns),[cell(v) for v in record]],ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8');value=int.from_bytes(hashlib.sha256(raw).digest(),'big');total=(total+value)%mod;xor^=value;count+=1
     if column_details is not None:
      for i,v in enumerate(record):
       digest=int.from_bytes(hashlib.sha256(json.dumps(cell(v),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')).digest(),'big');entry=per_column[i];entry['sum']=(entry['sum']+digest)%mod;entry['xor']^=digest;entry['types'].add(type(v).__name__)
   finally:cursor.close()
   if column_details is not None:column_details[name]={column:{'rows':count,'sum_sha256':format(per_column[i]['sum'],'064x'),'xor_sha256':format(per_column[i]['xor'],'064x'),'python_types':sorted(per_column[i]['types'])} for i,column in enumerate(columns)}
   definition=rows(connection,'SHOW CREATE TABLE '+quoted(database)+'.'+quoted(name))[0]['Create Table']
   # Restore verification compares logical structure/records, not the allocation counter.
   definition=logical_definition(definition,database,name)
   result[name]={'rows':count,'row_sum_sha256':format(total,'064x'),'row_xor_sha256':format(xor,'064x'),'logical_ddl_sha256':hashlib.sha256(definition.encode()).hexdigest()}
  return result
 finally:connection.rollback()

def migration_state(schema,snap):
 names={r['TABLE_NAME'] for r in schema['tables']};columns={(r['TABLE_NAME'],r['COLUMN_NAME']):r for r in schema['live_columns']};indexes={(r['TABLE_NAME'],r['INDEX_NAME']) for r in schema['live_indexes']};out={}
 pair=names&{'live_sessions','live_observations'}
 out['002']='pending' if not pair else 'present_requires_shape_review' if len(pair)==2 else 'PARTIAL_STOP'
 if len(pair)==2:
  expiry=columns.get(('live_sessions','expires_at_utc'))
  out['003']='pending_backfill_changes_existing_metadata_STOP' if expiry is None and snap.get('live_sessions',{}).get('rows',0)>0 else 'pending' if expiry is None else 'present_requires_shape_review' if expiry['IS_NULLABLE']=='NO' and ('live_sessions','ix_live_expiry') in indexes else 'PARTIAL_STOP'
 else:out['003']='after_002' if not pair else 'blocked_by_partial_002'
 embedding=names&{'live_embedding_models','live_observation_embeddings'}
 out['004']='pending' if not embedding else 'present_requires_shape_review' if len(embedding)==2 else 'PARTIAL_STOP'
 visual={'scene_description','visual_objects','visual_sha256','visual_saved_at_utc','visual_model'}
 present={name for table,name in columns if table=='live_observations'}&visual
 out['005']='after_004' if not embedding else 'pending' if not present else 'present_requires_shape_review' if present==visual else 'PARTIAL_STOP'
 return out

def inspect_only(args):
 """Read schema metadata with the same application login the server will use."""
 from live_mysql_migrations import MigrationBlocked, pending_plan, validate_live_schema
 connection=None
 try:
  password=os.environ.get('ORAYA_DB_PASSWORD')
  password_file=os.environ.get('ORAYA_DB_PASSWORD_FILE')
  if password_file:password=Path(password_file).read_text(encoding='utf-8').strip()
  if password is None:
   if not sys.stdin.isatty():raise Stop('Enter the MySQL password in a private interactive terminal.')
   with warnings.catch_warnings():
    warnings.simplefilter('error',getpass.GetPassWarning)
    password=getpass.getpass('MySQL password (private): ')
  options=dict(host=args.host,port=args.port,user=args.user,password=password,database=args.database,connection_timeout=5,read_timeout=5,write_timeout=5,autocommit=False)
  if os.environ.get('ORAYA_DB_SSL_CA'):
   options.update(ssl_ca=os.environ['ORAYA_DB_SSL_CA'],ssl_verify_cert=True,ssl_verify_identity=True)
  try:connection=mysql.connector.connect(**options)
  finally:
   options.pop('password',None);password=None
  schema=inspect_schema(connection,args.database)
  names={row['TABLE_NAME'] for row in schema['tables']}
  counts={}
  if 'live_sessions' in names and not any(row['TABLE_NAME']=='live_sessions' and row['COLUMN_NAME']=='expires_at_utc' for row in schema['live_columns']):
   counts['live_sessions']={'rows':rows(connection,'SELECT EXISTS(SELECT 1 FROM live_sessions) AS present')[0]['present']}
  state=migration_state(schema,counts)
  video={'video_sources','video_processing_runs','video_frame_observations'}
  video_count=len(video & names)
  video_links={(row['TABLE_NAME'],row['COLUMN_NAME'],row['REFERENCED_TABLE_SCHEMA'],
                row['REFERENCED_TABLE_NAME'],row['REFERENCED_COLUMN_NAME']) for row in schema['foreign_keys'] if row['TABLE_NAME'] in video}
  expected_links={('video_processing_runs','source_video_id',args.database,'video_sources','id'),
                  ('video_frame_observations','processing_run_id',args.database,'video_processing_runs','id')}
  state['001']='not_visible_or_missing' if video_count==0 else 'present_relationships_verified' if video_count==3 and video_links==expected_links else 'shape_review'
  indexes=rows(connection,'SELECT TABLE_NAME,INDEX_NAME,NON_UNIQUE,SEQ_IN_INDEX,COLUMN_NAME FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX',(args.database,))
  report={'database':args.database,'access':'verified','tables':schema['tables'],'foreign_keys':schema['foreign_keys'],
          'indexes':indexes,'migration_state':state}
  try:
   pending=pending_plan(schema,counts)
   if pending:raise MigrationBlocked('Pending live-memory migrations: '+', '.join(pending))
   report['live_memory']=validate_live_schema(schema,args.database);report['status']='ready'
   for migration in ('002','003','004','005'):state[migration]='present_shape_verified'
  except MigrationBlocked as error:report.update(status='schema_review',reason=str(error))
  print(json.dumps(report,ensure_ascii=False,default=cell,indent=2))
  return 0 if report['status']=='ready' else 2
 except mysql.connector.Error as error:
  reason='MySQL rejected the account or password before schema checks.' if error.errno==1045 else 'Check the local MySQL account, database and permissions.'
  print(json.dumps({'status':'mysql_error','mysql_errno':error.errno,'user':args.user,'host':args.host,'message':reason}))
 except (Stop,getpass.GetPassWarning,OSError,UnicodeError):
  print(json.dumps({'status':'credential_unavailable','message':'Use the private MySQL prompt or the configured local secret file.'}))
 finally:
  if connection:connection.close()
 return 2

def verify_dump(path,schema):
 if not path.is_file() or path.stat().st_size==0:raise Stop('Backup output is empty/missing.')
 # SQL is not printed; scanning is bounded and streaming, including large dumps.
 names=set();found_insert=set();header=footer=False
 with path.open('r',encoding='utf-8',errors='strict') as stream:
  for line in stream:
   if line.startswith('-- MySQL dump'):header=True
   if line.startswith('-- Dump completed on '):footer=True
   m=re.match(r'CREATE TABLE `([^`]+)`',line)
   if m:names.add(m.group(1))
   m=re.match(r'INSERT INTO `([^`]+)`',line)
   if m:found_insert.add(m.group(1))
 expected={r['TABLE_NAME'] for r in schema['tables'] if r['TABLE_TYPE']=='BASE TABLE'}
 if not header or not footer or names!=expected:raise Stop('Backup completion marker/table definitions do not match source inventory.')
 return {'bytes':path.stat().st_size,'sha256':digest_file(path),'exit_code':0,'completion_marker':True,'base_table_definitions':sorted(names),'tables_with_insert_statements':sorted(found_insert)}

def compare_snapshots(expected,actual):
 result={}
 for table in sorted(set(expected)|set(actual)):
  a=expected.get(table);b=actual.get(table)
  result[table]={'table_present':a is not None and b is not None,'row_counts_equal':bool(a is not None and b is not None and a['rows']==b['rows']),'row_content_equal':bool(a is not None and b is not None and all(a[k]==b[k] for k in ('row_sum_sha256','row_xor_sha256'))),'logical_ddl_equal':bool(a is not None and b is not None and a['logical_ddl_sha256']==b['logical_ddl_sha256'])}
 return result

def verified_existing_backup(path,database,allowed_root=BACKUPS):
 path=path.resolve();allowed_root=allowed_root.resolve()
 if not path.is_relative_to(allowed_root) or path.name!=database+'.sql' or not path.is_file():raise Stop('Existing backup must be the named application SQL file within the managed private backup root.')
 report_path=(path.parent/'preflight_report.json').resolve()
 if not report_path.is_relative_to(allowed_root) or not report_path.is_file():raise Stop('Original backup report is missing or outside the private backup root.')
 original=json.loads(report_path.read_text(encoding='utf-8-sig'));metadata=original.get('backup',{})
 if original.get('source_database')!=database or not original.get('source_fingerprints_before') or metadata.get('exit_code')!=0 or not metadata.get('completion_marker') or metadata.get('bytes')!=path.stat().st_size or metadata.get('sha256')!=digest_file(path):raise Stop('Existing backup/report integrity does not match; no restore attempted.')
 return path,original

def restore_check(connection,source,backup,before,schema,report):
 result={'verified':False,'sandbox':None,'cleaned':False};report['restore']=result
 # Programmable objects, views and external FKs need a separately reviewed restore,
 # so a restored scheduled event/qualified view can never target live records.
 if any(schema[k] for k in ('routines','events','triggers')) or any(t['TABLE_TYPE']!='BASE TABLE' for t in schema['tables']) or any(f['REFERENCED_TABLE_SCHEMA']!=source for f in schema['foreign_keys']):
  result['reason']='Programmable objects/views/cross-database references require a separately reviewed restore. Recovery remains unverified.';return
 if backup.stat().st_size>64*1024**2:result['reason']='Restore exceeds the bounded 64 MiB connector-check limit; use a separately reviewed local restore.';return
 sql=backup.read_text(encoding='utf-8')
 if re.search(r'\bREFERENCES\s+`?'+re.escape(source)+r'`?\s*\.',sql,re.I):result['reason']='Explicit source-qualified FK references require a reviewed isolated restore.';return
 if re.search(r'^\s*(?:USE\s|CREATE\s+DATABASE\b|DROP\s+DATABASE\b|DELIMITER\s)|(?:DATA|INDEX)\s+DIRECTORY\s*=|\bTABLESPACE\s*`',sql,re.M|re.I):result['reason']='Dump has a database-selection/program delimiter directive; restore stopped for review.';return
 sandbox='oraya_restore_verify_'+uuid4().hex;created=False
 try:
  execute(connection,'CREATE DATABASE '+quoted(sandbox)+' CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci');created=True;result['sandbox']=sandbox;connection.database=sandbox
  for response in connection.cmd_query_iter(sql):
   if 'columns' in response:connection.get_rows()
  connection.commit();restored=inspect_schema(connection,sandbox);actual_columns={};actual=snapshot(connection,sandbox,restored,actual_columns)
  result['restored_fingerprints']=actual;result['table_comparison']=compare_snapshots(before,actual)
  result['verified']=actual==before and {t['TABLE_NAME'] for t in restored['tables']}==set(before)
  result['verification']='All base-table row counts, row fingerprints and logical DDL compared.'
  if not result['verified']:
   result['reason']='Restored logical structure or records differ; recovery NOT verified.';result['restored_schema']=restored
   expected_columns={};current=snapshot(connection,source,schema,expected_columns);result['source_still_matches_backup_baseline']=current==before
   result['column_differences']={table:{column:{'source':expected_columns.get(table,{}).get(column),'restored':actual_columns.get(table,{}).get(column)} for column in sorted(set(expected_columns.get(table,{}))|set(actual_columns.get(table,{}))) if expected_columns.get(table,{}).get(column)!=actual_columns.get(table,{}).get(column)} for table in set(expected_columns)|set(actual_columns) if expected_columns.get(table)!=actual_columns.get(table)}
 except mysql.connector.Error as error:result.update(reason='Restore/check permission or SQL operation failed; recovery remains unverified.',mysql_errno=error.errno)
 finally:
  connection.rollback();connection.database=source
  if created:
   # Drop only the unpredictable sandbox created in this invocation, and only if
   # all its current object names are from this exact restored inventory.
   state=inspect_schema(connection,sandbox)
   if re.fullmatch(r'oraya_restore_verify_[0-9a-f]{32}',sandbox) and {t['TABLE_NAME'] for t in state['tables']}<=set(before) and not any(state[k] for k in ('routines','events','triggers')):
    execute(connection,'DROP DATABASE '+quoted(sandbox));result['cleaned']=True
   else:result['cleanup_pending']='Unexpected objects; retained sandbox for local inspection.'

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=3306);parser.add_argument('--user',default='root');parser.add_argument('--database',default='oraya');parser.add_argument('--inspect-only',action='store_true',help='Read database schema and check live-memory readiness without writes.');parser.add_argument('--restore-check',action='store_true');parser.add_argument('--apply-reviewed-migrations',action='store_true',help='Only after successful backup/restore/source checks: apply reviewed pending 002–005; implicit DDL commits.');parser.add_argument('--verify-existing-backup',type=Path,help='Verify/restore an intact managed SQL backup using its saved report; no new dump.');parser.add_argument('--live-tests',action='store_true',help='Real isolated application checks; requires --preflight-report, never reapplies migrations.');parser.add_argument('--preflight-report',type=Path);parser.add_argument('--recover-test-report',type=Path,help='Inspect and clean only an inventoried prior test run before new checks.');parser.add_argument('--plan',action='store_true',help='Validate the live-test backup gate without connecting.');args=parser.parse_args()
 if args.host not in ('127.0.0.1','localhost') or not 1<=args.port<=65535:parser.error('Use the local MySQL server only.')
 if args.apply_reviewed_migrations and not args.restore_check:parser.error('Migration application requires --restore-check in the same run.')
 quoted(args.database)
 if args.database.lower() in ('mysql','sys','performance_schema','information_schema'):parser.error('Only the Oraya application database may be backed up by this helper.')
 if args.inspect_only:
  if any((args.restore_check,args.apply_reviewed_migrations,args.verify_existing_backup,args.live_tests,args.preflight_report,args.plan,args.recover_test_report)):parser.error('--inspect-only cannot be combined with backup, migration or test options.')
  return inspect_only(args)
 if args.live_tests:
  if not args.preflight_report or args.apply_reviewed_migrations or args.restore_check or args.verify_existing_backup:parser.error('Live tests require only --preflight-report; backup/migration flags cannot be combined.')
  from live_mysql_application import run as application_checks
  return application_checks(args)
 if args.preflight_report or args.plan or args.recover_test_report:parser.error('--preflight-report/--plan require --live-tests.')
 if not args.verify_existing_backup and not (BIN/'mysqldump.exe').is_file():parser.error('mysqldump.exe was not found in the supported MySQL installation folders; no backup or database operation was attempted.')
 run=BACKUPS/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')+'_'+uuid4().hex[:8]);run.mkdir(parents=True,exist_ok=False);report={'status':'blocked','source_database':args.database,'backup_directory':str(run),'migrations_applied':[],'application_privileges':'not_checked','live_integration_tests':'not_run','production_records_written':False,'broad_retention_cleanup_started':False,'restore':{'verified':False,'reason':'Not reached; recovery remains unverified.'}};connection=None
 try:
  existing_backup=None;original=None
  if args.verify_existing_backup:
   existing_backup,original=verified_existing_backup(args.verify_existing_backup,args.database);report['reused_backup']=str(existing_backup)
  if not sys.stdin.isatty():raise Stop('Run in your own interactive VS Code terminal for private password prompts; never send the password to chat.')
  with warnings.catch_warnings():
   warnings.simplefilter('error',getpass.GetPassWarning);password=getpass.getpass('MySQL administrator password (private, NOT Gemini key): ')
  try:connection=mysql.connector.connect(host=args.host,port=args.port,user=args.user,password=password,database=args.database,charset='utf8mb4',time_zone='+00:00',connection_timeout=10,read_timeout=60,write_timeout=60,use_pure=True,client_flags=[ClientFlag.MULTI_STATEMENTS],autocommit=False)
  finally:password=None
  report['reviewed_migration_sha256']={name:digest_file(ROOT/'migrations'/name) for name in ('002_live_memory.sql','003_live_memory_retention.sql','004_live_semantic.sql','005_visual_observation_fields.sql')}
  report['server_version']=rows(connection,'SELECT VERSION() AS version')[0]['version'];schema=inspect_schema(connection,args.database);before=snapshot(connection,args.database,schema);report['schema']=schema;report['source_fingerprints_before']=before;report['migration_state']=migration_state(schema,before)
  if any(t['TABLE_TYPE']=='BASE TABLE' and t['ENGINE']!='InnoDB' for t in schema['tables']):raise Stop('Non-InnoDB tables require a reviewed locking backup; no source change was made.')
  if existing_backup is not None:
   if before!=original['source_fingerprints_before']:raise Stop('Current source no longer matches the saved backup baseline. Review/new backup required; no restore was attempted.')
   backup=existing_backup;report['backup']=verify_dump(backup,schema);report['backup']['file']=str(backup)
  else:
   backup=run/(args.database+'.sql')
   if backup.exists():raise Stop('Backup path already exists; refusing overwrite.')
   # No option/login files or password environment are inherited. Native --password
   # prompts on the local console; the password is never an argument or file.
   env={name:os.environ[name] for name in ('PATH','SystemRoot','WINDIR','COMSPEC','TEMP','TMP','PATHEXT') if name in os.environ};env['MYSQL_TEST_LOGIN_FILE']=str(run/'nonexistent-login-file')
   command=[str(BIN/'mysqldump.exe'),'--no-defaults','--protocol=TCP','--host='+args.host,'--port='+str(args.port),'--user='+args.user,'--password','--single-transaction','--quick','--routines','--events','--triggers','--hex-blob','--default-character-set=utf8mb4','--set-gtid-purged=OFF','--no-tablespaces','--skip-add-drop-table','--skip-add-locks','--result-file='+str(backup),args.database]
   print('mysqldump will now privately ask for the SAME MySQL password again. No migration or live test is being run.',flush=True)
   result=subprocess.run(command,env=env)
   if result.returncode!=0:report['dump_exit_code']=result.returncode;raise Stop('mysqldump failed. Any output file is NOT a verified backup; no migration was attempted.')
   report['backup']=verify_dump(backup,schema)
  for name,values in before.items():
   if values['rows'] and name not in report['backup']['tables_with_insert_statements']:raise Stop('Nonempty table has no INSERT statement in the backup.')
  after=snapshot(connection,args.database,inspect_schema(connection,args.database));report['source_stable_across_backup']=before==after
  if before!=after:raise Stop('Source changed during backup; pause known writers and inspect before any migration. No source write was made by this helper.')
  if args.restore_check:restore_check(connection,args.database,backup,before,schema,report)
  else:report['restore']={'verified':False,'reason':'Restore was not requested; recovery remains unverified.'}
  final=snapshot(connection,args.database,inspect_schema(connection,args.database));report['source_unchanged_after_check']=final==before
  if final!=before:raise Stop('Source changed during verification; do not proceed to migration.')
  report['status']='backup_and_restore_verified' if report['restore'].get('verified') and report['restore'].get('cleaned') else 'backup_verified_recovery_unverified'
  if args.apply_reviewed_migrations:
   from live_mysql_migrations import apply_reviewed
   success=apply_reviewed(connection,args.database,report)
   report['status']='backup_restore_and_schema_verified' if success and report['migration_execution']['source_record_preservation']=='unchanged' else 'migration_blocked'
 except mysql.connector.Error as error:report.update(error_code='mysql_error',mysql_errno=error.errno,error_message='MySQL operation failed. Check credentials/privileges locally. No migration or application integration test was run.')
 except (Stop,getpass.GetPassWarning) as error:report.update(error_code='preflight_blocked',error_message=str(error))
 except KeyboardInterrupt:report.update(error_code='cancelled',error_message='Cancelled; inspect any backup/sandbox inventory before retrying.')
 except Exception as error:report.update(error_code='preflight_failed',exception_type=type(error).__name__,error_message='Preflight failed; no raw exception/record/credential is printed. Recovery is not verified.')
 finally:
  if connection:
   try:connection.close()
   except Exception:pass
  target=run/'preflight_report.json';target.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=cell)+'\n',encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2,default=cell));print('Share only preflight_report.json, NEVER the .sql backup or any password.');return 0 if report['status'] in ('backup_and_restore_verified','backup_restore_and_schema_verified') else 2
if __name__=='__main__':raise SystemExit(main())
