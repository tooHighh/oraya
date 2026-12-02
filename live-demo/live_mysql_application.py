"""Real application phase of prepare_live_mysql; never uses database doubles.
Only invoked explicitly after a verified post-migration backup. No HTTP listener.
"""
import copy,getpass,hashlib,io,json,os,re,subprocess,sys,threading,time,warnings
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from pathlib import Path
from uuid import uuid4
import mysql.connector
from PIL import Image,ImageDraw,ImageFont
from prepare_live_mysql import ROOT,BACKUPS,Stop,quoted,rows,execute,snapshot,inspect_schema,digest_file
from live_mysql_migrations import validate_live_schema
from live_memory import MemoryManager,MySQLMemoryStore,MemoryFailure,now,iso,DELETE_SESSION
from live_ocr import OCRService,REQUEST_SECONDS
from semantic_backend import LocalEmbeddingBackend
from semantic_service import SemanticService
from semantic_contract import SemanticError
from automatic_live import InferencePriority
from dashboard_access import DashboardAccess,DashboardError
from server import Room
TABLES=('live_sessions','live_observations','live_embedding_models','live_observation_embeddings')

def require(ok,message):
 if not ok:raise Stop(message)

def checkpoint_requirements(d,database):
 require(d.get('source_database')==database and d.get('status') in ('backup_and_restore_verified','backup_restore_and_schema_verified'),'Backup checkpoint did not pass.')
 require(d.get('restore',{}).get('verified') is True and d['restore'].get('cleaned') is True and d.get('source_unchanged_after_check') is True,'Recovery/source preservation did not pass.')
 require(set(TABLES)<=set(d.get('source_fingerprints_before',{})),'A post-migration eight-table backup is required.')

def proof(path,database):
 path=Path(path).resolve()
 require(path.is_relative_to(BACKUPS.resolve()) and path.name=='preflight_report.json','Use a managed preflight report.')
 d=json.loads(path.read_text(encoding='utf-8-sig'));checkpoint_requirements(d,database)
 backup=(path.parent/(database+'.sql')).resolve()
 require(backup.is_relative_to(BACKUPS.resolve()) and backup.is_file(),'Managed backup is missing.')
 require(backup.stat().st_size==d['backup']['bytes'] and digest_file(backup)==d['backup']['sha256'],'Backup integrity changed.')
 validate_live_schema(d['schema'],database)
 return d

def fixture(text):
 image=Image.new('RGB',(960,540),'white')
 ImageDraw.Draw(image).multiline_text((35,100),text,font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf',56),fill='black',spacing=15)
 out=io.BytesIO();image.save(out,'PNG');return out.getvalue()

def other_oraya_test_workers():
 """Read relevant process identities only; never return command lines/environment."""
 script=r"""$ErrorActionPreference='Stop'
 $testAncestors=@([int]__SELF__)
 for($testDepth=0;$testDepth -lt 8;$testDepth++) {
  $testAncestor=Get-CimInstance Win32_Process -Filter ('ProcessId='+$testAncestors[-1])
  if(-not $testAncestor -or -not $testAncestor.ParentProcessId){break}
  $testAncestors += [int]$testAncestor.ParentProcessId
 }
 $testCandidates=@(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object {
  $_.ProcessId -notin $testAncestors -and $_.CommandLine -like '*E:\Oraya\live-demo\*' -and $_.CommandLine -match 'prepare_live_mysql\.py|[a-z_]*worker\.py'
 } | Select-Object ProcessId,ParentProcessId,Name)
 ConvertTo-Json -InputObject $testCandidates -Compress
 """.replace('__SELF__',str(os.getpid()))
 output=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],capture_output=True,text=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 require(output.returncode==0,'Could not verify relevant worker processes; no retained-artifact cleanup attempted.')
 result=json.loads(output.stdout or '[]')
 require(isinstance(result,list),'Process inventory was not a list; cleanup stopped.')
 return result

def finish_race(release,close_blocker,close_observer,threads):
 """Best-effort release/join ALL owned resources, even if one cleanup step fails."""
 errors=[]
 for operation in (release,close_blocker):
  try:operation()
  except Exception as exc:errors.append(type(exc).__name__)
 for thread in threads:
  try:thread.join(12)
  except Exception as exc:errors.append(type(exc).__name__)
 try:close_observer()
 except Exception as exc:errors.append(type(exc).__name__)
 return {'threads_stopped':not any(t.is_alive() for t in threads),'errors':errors}

class ApplicationCheck:
 def __init__(self,args,report):
  self.args=args;self.proof=report;self.db='oraya_live_test_'+uuid4().hex
  self.folder=ROOT/'private-backups/mysql-live-tests'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_')+uuid4().hex[:8])
  self.folder.mkdir(parents=True,exist_ok=False);self.root=self.folder/'managed/data/live_memory'
  require(self.folder.resolve()==self.folder and self.folder.resolve().is_relative_to((ROOT/'private-backups').resolve()),'Unsafe private test directory.')
  self.report={'status':'not_run','test_database':self.db,'source_database':args.database,'checks':[],
    'inventory':{'sessions':[],'observations':[],'models':[],'files':[]},'migrations_applied':[],
    'scope':'REAL MySQL and cached model components; controlled signaling clock; no browser or physical device',
    'production_writes':False,'preflight_report':str(args.preflight_report),'broad_retention_cleanup':False,'history_answer_generation':'implemented; real text-only inference remains separate'}
  self.admin=None;self.connection=None;self.created=False;self.m=None;self.services=[];self.backend=None;self.ocr=None;self.before=None;self.threads=[]
 def persist(self):
  target=self.folder/'live_application_report.json';part=target.with_suffix('.part')
  part.write_text(json.dumps(self.report,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8');part.replace(target)
 def check(self,name,operation):
  self.report['active_check']=name;self.persist();start=time.monotonic();operation()
  self.report['checks'].append({'name':name,'status':'passed','seconds':round(time.monotonic()-start,3)});self.persist()
 def count(self,table):return rows(self.admin,'SELECT COUNT(*) AS n FROM '+quoted(self.db)+'.'+quoted(table))[0]['n']
 def recover(self,client,cookie=None):
  result,token,_=self.m.recover(client,cookie);scope=self.m.state(client).scope
  if scope.session not in self.report['inventory']['sessions']:self.report['inventory']['sessions'].append(scope.session)
  self.persist();return result,token
 def provision(self):
  schema=inspect_schema(self.admin,self.args.database);validate_live_schema(schema,self.args.database)
  self.before=snapshot(self.admin,self.args.database,schema)
  require(self.before==self.proof['source_fingerprints_before'],'Source changed since the verified backup; no test database created.')
  if self.args.recover_test_report:self.recover_artifacts(self.args.recover_test_report)
  definitions=[rows(self.admin,'SHOW CREATE TABLE '+quoted(self.args.database)+'.'+quoted(t))[0]['Create Table'] for t in TABLES]
  execute(self.admin,'CREATE DATABASE '+quoted(self.db)+' CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci');self.created=True;self.persist()
  self.admin.database=self.db
  for definition in definitions:
   execute(self.admin,definition.replace('`'+self.args.database+'`.','`'+self.db+'`.'))
  validate_live_schema(inspect_schema(self.admin,self.db),self.db)
  require(all(self.count(t)==0 for t in TABLES),'Fresh test database is not empty.')
  self.connection=self.connect(self.db)
  self.m=MemoryManager(MySQLMemoryStore(self.connection,self.root))
  self.room=Room(clock=lambda:0) # Controls signaling leases only; MySQL/retention use real UTC.
  self.room.on_remove=lambda client:self.m.invalidate(client)
  self.phone=self.room.join('phone')['clientId'];_,self.cookie=self.recover(self.phone)
 def ocr_fixtures(self):
  self.images={'sign':fixture('ROOM 204'),'empty':fixture(''),'lift':fixture('The lift is out of order.\nPlease use the stairs.')};self.results={}
  self.ocr=OCRService(python=ROOT/'.venv-ocr/Scripts/python.exe')
  for key,image in self.images.items():self.results[key]=self.ocr.execute(lambda:image,'image/png',time.monotonic()+REQUEST_SECONDS)
  require('ROOM 204' in self.results['sign']['raw_text'],'Real printed sign OCR did not recover ROOM 204.')
  require(self.results['empty']['status']=='empty' and self.results['empty']['raw_text']=='','Blank fixture was not successful empty OCR.')
  require('lift' in self.results['lift']['raw_text'].lower(),'Real lift fixture OCR failed.')
  self.report['synthetic_ocr']={k:{'text':v['raw_text'],'seconds':v['inference_seconds']} for k,v in self.results.items()}
  self.ocr.close();self.ocr=None
 def stage(self,key='sign',client=None,received=None):
  client=client or self.phone;s=self.m.state(client);observation=str(uuid4());when=received or now()-timedelta(seconds=1)
  image=self.images[key];path=self.m.store.path(s.scope,observation,'image/png')
  self.report['inventory']['observations'].append([s.scope.session,observation])
  self.report['inventory']['files'].append({'path':str(path),'sha256':hashlib.sha256(image).hexdigest()});self.persist()
  context=self.m.context(client,s.generation,observation,iso(when))
  return self.m.stage(context,image,'image/png',self.results[key],when)
 def save(self,ticket,client=None):return self.m.save(client or self.phone,ticket['observation'],ticket['generation'])
 def consent_and_saves(self):
  require(self.stage()['status']=='not-saved' and self.count('live_observations')==0 and not self.root.exists(),'Consent-off stored data.')
  self.m.control(self.phone,True);self.time0=now()-timedelta(seconds=30)
  first=self.stage(received=self.time0);require(self.save(first)['status']=='saved','First save failed.');self.first=first['observation']
  require(self.save(first)['retry'] is True and self.count('live_observations')==1,'Retry duplicated an observation.')
  self.second=self.stage(received=self.time0+timedelta(seconds=2));self.save(self.second)
  self.empty=self.stage('empty',received=self.time0+timedelta(seconds=4));self.save(self.empty)
  self.lift=self.stage('lift',received=self.time0+timedelta(seconds=6));self.save(self.lift)
  require(self.count('live_observations')==4,'Repeated/empty observations were lost.')
  data=self.m.retrieve(self.phone,'search')['entries'];require(sum(r['ocr_status']=='empty' for r in data)==1,'Empty status was not preserved.')
 def recovery(self):
  old=self.phone;self.room.leave(old);self.phone=self.room.join('phone')['clientId']
  result,self.cookie=self.recover(self.phone,self.cookie)
  require(result['status']=='restored' and not result['enabled'],'Reload restored capture consent or lost ownership.')
  self.m.close();self.connection=self.connect(self.db);self.m=MemoryManager(MySQLMemoryStore(self.connection,self.root))
  result,self.cookie=self.recover(self.phone,self.cookie)
  require(result['status']=='restored' and not result['enabled'] and len(self.m.retrieve(self.phone,'search')['entries'])==4,'Restart recovery failed.')
 def search_isolation(self):
  result=self.m.retrieve(self.phone,'search',keyword='ROOM')['entries'];require(len(result)==2,'Literal search mismatch.')
  time2=iso(self.time0+timedelta(seconds=2))
  result=self.m.retrieve(self.phone,'search',keyword='ROOM',start=time2,end=time2)['entries']
  require([r['observation_identity'] for r in result]==[self.second['observation']],'Inclusive exact time boundary failed.')
  self.foreign='isolated-foreign-phone';_,self.foreign_cookie=self.recover(self.foreign);self.m.control(self.foreign,True)
  other=self.stage(client=self.foreign);self.save(other,self.foreign);self.foreign_id=other['observation']
  require(len(self.m.retrieve(self.phone,'search')['entries'])==4,'Cross-owner history leak.')
  try:self.m.observation(self.phone,self.foreign_id)
  except MemoryFailure:pass
  else:raise Stop('Cross-owner observation was readable.')
 def semantics(self):
  self.backend=LocalEmbeddingBackend(python=ROOT/'.venv-embed/Scripts/python.exe',directory=ROOT/'models/semantic')
  start=time.monotonic();self.backend.prepare('');self.report['embedding_initialization_seconds']=round(time.monotonic()-start,3)
  require(not self.backend.identity.test_double,'Real embedding model required.')
  self.report['inventory']['models'].append(self.backend.identity.key);self.persist()
  self.semantic=SemanticService(lambda:self.m,self.room,InferencePriority(),self.backend);self.services.append(self.semantic)
  self.reject('live_observation_embeddings','reject_vector')
  try:
   failed=self.semantic.index(self.phone)
   require(bool(failed['failures']) and failed['coverage']['pending']==3 and self.count('live_observations')==5,'Failed indexing changed observations or falsely completed coverage.')
   self.report['failed_index_coverage']=failed['coverage']
  finally:self.unreject('reject_vector')
  for _ in range(4):
   outcome=self.semantic.index(self.phone,retry=True)
   if outcome['coverage']['complete']:break
  require(outcome['coverage']['complete'] and outcome['coverage']['indexed']==3 and outcome['coverage']['empty_skipped']==1,'Real indexing coverage incomplete.')
  require(self.semantic.index(self.phone)['processed']==0,'Index retry was not idempotent.')
  start=time.monotonic();ranked=self.semantic.search(self.phone,'LÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â‚¬Å¾Ã‚Â¢ascenseur fonctionne-t-il ?')
  self.report['semantic_query_seconds']=round(time.monotonic()-start,3);self.report['coverage']=outcome['coverage'];self.report['model']=self.backend.identity.data
  require(ranked['entries'] and ranked['entries'][0]['observation_identity']==self.lift['observation'],'French paraphrase did not rank lift first.')
  require(self.foreign_id not in [r['observation_identity'] for r in ranked['entries']],'Cross-owner semantic leak.')
  time2=iso(self.time0+timedelta(seconds=2));bounded=self.semantic.search(self.phone,'ROOM',start=time2,end=time2)
  require([r['observation_identity'] for r in bounded['entries']]==[self.second['observation']],'Semantic time filtering failed.')
  self.report['ranked_synthetic_results']=[{'observation':r['observation_identity'],'text':r['raw_ocr_text'],'similarity':r['semantic']['similarity']} for r in ranked['entries']]
  identity=self.backend.identity
  try:
   self.backend.identity=replace(identity,revision='isolated-metadata-version-probe',test_double=True)
   separate=self.semantic.search(self.phone,'ROOM')
   require(not separate['entries'] and separate['coverage']['indexed']==0,'Different model/version reused existing vectors.')
   self.report['model_separation']='Metadata-only version probe against real SQL; no second model or synthetic vectors.'
  finally:self.backend.identity=identity
  self.report['inventory']['indexed_vectors']=rows(self.admin,'SELECT session_identity,observation_identity,model_key FROM live_observation_embeddings');self.persist()
  unrelated=self.semantic.search(self.phone,'What is tomorrowÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â‚¬Å¾Ã‚Â¢s weather?')
  self.report['unrelated_query']='Candidates are irrelevant OCR neighbors, not answers; no cutoff applied.'
  self.report['unrelated_candidate_count']=len(unrelated['entries'])
 def historical_contract(self):
  from history_answering import HistoryAnswerService
  from gemini_visual import GeminiProvider,Settings
  from visual_answering import VisualError
  calls=[]
  def transport(method,path,body,headers,deadline,cancelled,permit):
   with permit.send_guard():payload=json.loads(body);calls.append(payload)
   refs=json.loads(payload['contents'][0]['parts'][0]['text'])['untrusted_selected_ocr']
   content={'status':'answered','answer':'The saved text says to use the stairs.','limitations':[],'citations':[refs[0]['observation']]}
   return 200,json.dumps({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(content)}]}}]}).encode()
  settings=Settings(True,api_key='OFFLINE_INTEGRATION_SENTINEL',max_requests=3,per_minute=3)
  provider=GeminiProvider(settings,transport);provider.provenance={**provider.provenance,'real_inference':False,'test_double':True}
  service=HistoryAnswerService(lambda:self.m,self.room,provider,settings,threading.Lock())
  try:
   ranked=self.semantic.search(self.phone,'L’ascenseur fonctionne-t-il ?');chosen=ranked['entries'][0]
   require(chosen['observation_identity']==self.lift['observation'],'History integration retrieved wrong synthetic source.')
   on=service.access.control(self.phone,True,'Gemini')
   data={'question':'What should I use instead of the lift, according to the saved text?','evidence':[{'observation':chosen['observation_identity'],'text_sha256':hashlib.sha256(chosen['raw_ocr_text'].encode()).hexdigest()}],'language':'en','request_id':str(uuid4()),'generation':on['generation'],'start':None,'end':None}
   answered=service.execute(self.phone,data)
   require(answered['citations']==[chosen['observation_identity']] and len(calls)==1,'Real-DB/real-model/mock-provider historical contract failed.')
   service.access.revoke(self.phone)
   try:service.execute(self.phone,{**data,'request_id':str(uuid4())})
   except VisualError:pass
   else:raise Stop('Historical permission withdrawal failed.')
   require(len(calls)==1,'Withdrawal invoked the provider.')
   self.report['history_answer_integration']={'retrieval':'REAL cached embedding and REAL isolated MySQL','provider':'MOCKED HTTP, no Google request','citations_validated':True,'history_generation_real_inference':'pending private smoke test'}
  finally:service.close()
 def dashboard(self):
  access=DashboardAccess(self.room,lambda:self.m);self.room.on_viewer_remove=access.disconnect
  viewer=self.room.join('viewer')['clientId']
  def filters():return {'revision':access.snapshot(viewer)['revision'],'keyword':'','start':None,'end':None,'anchor':None,'cursor':None}
  try:access.history_page(viewer,filters())
  except DashboardError:pass
  else:raise Stop('Room membership exposed history without approval.')
  data={'viewer_reference':access.snapshot(self.phone)['viewer_reference'],'history':True,'activity':False}
  try:access.control(self.phone,data,self.foreign_cookie)
  except MemoryFailure:pass
  else:raise Stop('Foreign recovery credential approved viewer.')
  access.control(self.phone,data,self.cookie)
  page=access.history_page(viewer,filters());require(len(page['entries'])==4,'Approved dashboard history mismatch.')
  revision=access.snapshot(viewer)['revision'];image,_=access.image(viewer,{'revision':revision,'observation':self.first,'kind':'thumbnail'})
  require(bool(image),'Authorized thumbnail missing.')
  time.sleep(.3)
  try:access.image(viewer,{'revision':revision,'observation':self.foreign_id,'kind':'full'})
  except MemoryFailure:pass
  else:raise Stop('Foreign image exposed to viewer.')
  data['history']=False;access.control(self.phone,data,self.cookie)
  try:access.history_page(viewer,filters())
  except DashboardError:pass
  else:raise Stop('Revoked viewer retained history access.')
  self.room.leave(viewer);viewer=self.room.join('viewer')['clientId']
  require(not access.snapshot(viewer)['history_allowed'],'Reconnected viewer retained approval.')
  self.room.leave(viewer)
 def recover_artifacts(self,path):
  path=Path(path).resolve();allowed=(ROOT/'private-backups/mysql-live-tests').resolve()
  require(path.is_relative_to(allowed) and path.name=='live_application_report.json','Use the original managed live-application report.')
  old=json.loads(path.read_text(encoding='utf-8-sig'));db=old.get('test_database','')
  require(re.fullmatch(r'oraya_live_test_[0-9a-f]{32}',db) is not None and old.get('source_database')==self.args.database,'Invalid recovery database identity.')
  directory=path.parent/'managed/data/live_memory'
  for item in old['inventory']['files']:
   require(Path(item['path']).is_relative_to(directory) and Path(item['path']).resolve().is_relative_to(directory.resolve()),'Recovery inventory escapes its managed folder.')
  # Do not print SQL text, credentials, command lines, tokens or row contents.
  processes=other_oraya_test_workers();self.report['prior_run_process_check']=processes;self.persist()
  require(not processes,'Other Oraya test/model workers exist; ownership must be resolved before retained-artifact cleanup. No process terminated.')
  sessions=rows(self.admin,'SELECT ID,COMMAND,TIME FROM information_schema.PROCESSLIST WHERE DB=%s',(db,))
  transactions=rows(self.admin,'SELECT t.trx_mysql_thread_id AS id FROM information_schema.INNODB_TRX t JOIN information_schema.PROCESSLIST p ON p.ID=t.trx_mysql_thread_id WHERE p.DB=%s',(db,))
  locks=rows(self.admin,'SELECT OBJECT_NAME,LOCK_TYPE,LOCK_STATUS FROM performance_schema.data_locks WHERE OBJECT_SCHEMA=%s',(db,))
  self.report['prior_run_state']={'database':db,'sessions':sessions,'transaction_count':len(transactions),'lock_count':len(locks)};self.persist()
  require(not sessions and not transactions and not locks,'Prior test schema still has SQL sessions/transactions/locks; no termination or cleanup attempted.')
  recovery=object.__new__(ApplicationCheck)
  recovery.args=self.args;recovery.admin=self.connect(self.args.database);recovery.admin.autocommit=True
  recovery.created=bool(rows(self.admin,'SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s',(db,)))
  recovery.db=db;recovery.root=directory;recovery.before=self.before;recovery.report=copy.deepcopy(old)
  recovery.report.pop('test_database_removed',None);recovery.threads=[];recovery.services=[];recovery.ocr=recovery.backend=recovery.m=None
  recovery.cleanup();self.report['prior_run_cleanup']={k:recovery.report.get(k) for k in ('cleanup','source_unchanged','test_database_removed','managed_files_removed')};self.persist()
  require(recovery.report['cleanup']['verified'],'Prior run cleanup/preservation was not verified; dependent tests stopped.')
 def race(self):
  self.m.control(self.phone,True);ticket=self.stage();scope=self.m.state(self.phone).scope
  blocker=observer=None;errors=[];outputs=[];started=threading.Event();cleared=threading.Event();writer=None;clearer=None
  try:
   blocker=self.connect(self.db);observer=self.connect(self.db);observer.autocommit=True
   execute(self.connection,'SET SESSION innodb_lock_wait_timeout=10')
   waiter_id=self.connection.connection_id;blocker_id=blocker.connection_id
   blocker.start_transaction()
   require(bool(rows(blocker,'SELECT session_identity FROM live_sessions WHERE session_identity=%s FOR UPDATE',(scope.session,))),'Race blocker session row missing.')
   def save():
    started.set()
    try:outputs.append(self.save(ticket))
    except Exception as exc:errors.append(exc)
   writer=threading.Thread(target=save,daemon=True);self.threads.append(writer);writer.start()
   require(started.wait(1),'Save worker did not start.')
   deadline=time.monotonic()+5;waiting=False
   while time.monotonic()<deadline and writer.is_alive():
    waiting=bool(rows(observer,"SELECT w.REQUESTING_THREAD_ID FROM performance_schema.data_lock_waits w JOIN performance_schema.threads r ON r.THREAD_ID=w.REQUESTING_THREAD_ID JOIN performance_schema.threads b ON b.THREAD_ID=w.BLOCKING_THREAD_ID WHERE r.PROCESSLIST_ID=%s AND b.PROCESSLIST_ID=%s",(waiter_id,blocker_id)))
    if waiting:break
    started.wait(.02) if not started.is_set() else cleared.wait(.02)
   self.report['race_lock_observed']=waiting;self.persist()
   require(waiting,'Separate observer could not establish the intended SQL lock dependency; no race result claimed.')
   def clear():
    try:outputs.append(self.m.clear(self.phone))
    except Exception as exc:errors.append(exc)
    finally:cleared.set()
   clearer=threading.Thread(target=clear,daemon=True);self.threads.append(clearer);clearer.start()
   deadline=time.monotonic()+2
   while time.monotonic()<deadline:
    with self.m.state(self.phone).guard:invalidated=self.m.state(self.phone).clearing
    if invalidated:break
    cleared.wait(.01)
   require(invalidated,'Clear did not invalidate the blocked save before lock release.')
  finally:
   self.report['race_shutdown']=finish_race(lambda:blocker.rollback() if blocker else None,lambda:blocker.close() if blocker else None,lambda:observer.close() if observer else None,[t for t in (writer,clearer) if t]);self.persist()
   if not any(t.is_alive() for t in self.threads):execute(self.connection,'SET SESSION innodb_lock_wait_timeout=3')
  require(not any(t.is_alive() for t in self.threads),'Race worker did not stop; artifacts retained.')
  require(not self.report['race_shutdown']['errors'],'Race shutdown reported an error; no successful race result claimed.')
  require(len(errors)==1 and isinstance(errors[0],MemoryFailure) and any(r.get('status')=='cleared' for r in outputs),'Save/clear did not cancel stale save and clear successfully.')
  require(not any(r.get('status')=='saved' for r in outputs),'Stale save reported success.')
  require(self.count('live_observations')==1 and self.count('live_observation_embeddings')==0,'Clear affected the wrong records or left vectors.')
  require(not self.m.store.path(scope).exists(),'Cleared files remain.')
  require(self.m.observation(self.foreign,self.foreign_id)['entry']['observation_identity']==self.foreign_id,'Clear removed foreign evidence.')
 def expiry(self):
  client='isolated-expiry-phone';_,token=self.recover(client);self.m.control(client,True)
  ticket=self.stage('lift',client=client);self.save(ticket,client)
  room=Room(clock=lambda:0);phone=room.join('phone')['clientId'];self.recover(phone,token)
  scope=self.m.state(phone).scope
  service=SemanticService(lambda:self.m,room,InferencePriority(),self.backend);self.services.append(service)
  indexed=service.index(phone);require(indexed['coverage']['indexed']==1,'Expiry fixture did not receive a real embedding.')
  self.report['inventory'].setdefault('indexed_vectors',[]).extend(rows(self.admin,'SELECT session_identity,observation_identity,model_key FROM live_observation_embeddings WHERE session_identity=%s',(scope.session,)));self.persist()
  execute(self.admin,'UPDATE live_sessions SET expires_at_utc=%s WHERE session_identity=%s AND owner_digest=%s',(now()-timedelta(seconds=1),scope.session,scope.owner));self.admin.commit()
  try:self.m.retrieve(phone,'search')
  except MemoryFailure:pass
  else:raise Stop('Expired evidence remained readable.')
  try:service.search(phone,'lift')
  except (MemoryFailure,SemanticError):pass
  else:raise Stop('Expired semantic evidence remained readable.')
  self.m.store.clear(scope,expired_only=True)
  execute(self.admin,DELETE_SESSION,(scope.session,scope.owner,now()));self.admin.commit();self.m.invalidate(phone)
  require(not self.m.store.path(scope).exists(),'Expired image was not removed.')
  for table in ('live_sessions','live_observations','live_observation_embeddings'):
   require(not rows(self.admin,'SELECT session_identity FROM '+quoted(table)+' WHERE session_identity=%s',(scope.session,)),'Expired records or vectors remain.')
 def failure_isolation(self):
  self.backend.close();self.m.control(self.phone,True);ticket=self.stage();scope=self.m.state(self.phone).scope
  self.reject('live_observations','reject_observation')
  try:
   try:self.save(ticket)
   except MemoryFailure as exc:require(exc.code=='save_failed','Unexpected persistence failure category.')
   else:raise Stop('Database rejected INSERT but save reported success.')
   require(not self.m.store.path(scope,ticket['observation'],'image/png').exists(),'Rollback left an image behind.')
   require(not rows(self.admin,'SELECT observation_identity FROM live_observations WHERE observation_identity=%s',(ticket['observation'],)),'Failed save left a row.')
   self.ocr=OCRService(python=ROOT/'.venv-ocr/Scripts/python.exe')
   result=self.ocr.execute(lambda:self.images['sign'],'image/png',time.monotonic()+REQUEST_SECONDS)
   require('ROOM 204' in result['raw_text'],'Manual local OCR failed while persistence INSERTs were failing.')
   self.report['manual_ocr_during_db_failure']={'seconds':result['inference_seconds'],'text':result['raw_text'],'failure':'test-database INSERT trigger SIGNAL, not server outage'}
  finally:self.unreject('reject_observation')
  require(self.save(ticket)['status']=='saved','Save retry did not recover after the real SQL failure.')
 def reject(self,table,name):
  require(table in TABLES and name in ('reject_observation','reject_vector'),'Unexpected fault scope.')
  # Deliberate real SQL failure, confined to this fresh schema, never a DB double.
  self.report.setdefault('test_triggers',[]).append(name);self.persist()
  execute(self.admin,'CREATE TRIGGER '+quoted(name)+' BEFORE INSERT ON '+quoted(table)+" FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Oraya isolated integration fault'")
 def unreject(self,name):
  execute(self.admin,'DROP TRIGGER IF EXISTS '+quoted(self.db)+'.'+quoted(name))
 def cleanup(self):
  issues=[]
  if any(t.is_alive() for t in self.threads):
   for component in (self.ocr,self.backend):
    if component:
     try:component.close()
     except Exception:pass
   self.report['cleanup']={'verified':False,'reason':'A test thread remains active; test database/files retained.'};return
  for item in [self.ocr,*self.services,self.backend,self.m]:
   if item:
    try:item.close()
    except Exception:issues.append('owned_component_close_failed')
  if self.admin:
   try:
    self.admin.rollback()
    if self.created:
     # Never delete a schema selected by a command-line argument. This UUID was
     # generated here and CREATE succeeded in this invocation only.
     require(self.db.startswith('oraya_live_test_') and len(self.db)==48,'Unsafe cleanup database identity.')
     known=set(self.report['inventory']['sessions'])
     actual=rows(self.admin,'SELECT session_identity FROM '+quoted(self.db)+'.live_sessions')
     require(all(r['session_identity'] in known for r in actual),'Unknown session found; cleanup stopped.')
     known_obs={tuple(x) for x in self.report['inventory']['observations']}
     actual=rows(self.admin,'SELECT session_identity,observation_identity FROM '+quoted(self.db)+'.live_observations')
     require(all((r['session_identity'],r['observation_identity']) in known_obs for r in actual),'Unknown observation found; cleanup stopped.')
     actual_models=rows(self.admin,'SELECT model_key FROM '+quoted(self.db)+'.live_embedding_models')
     require(all(r['model_key'] in self.report['inventory']['models'] for r in actual_models),'Unknown model record found; cleanup stopped.')
     vectors=rows(self.admin,'SELECT session_identity,observation_identity,model_key FROM '+quoted(self.db)+'.live_observation_embeddings')
     require(all((r['session_identity'],r['observation_identity']) in known_obs and r['model_key'] in self.report['inventory']['models'] for r in vectors),'Unknown vector found; cleanup stopped.')
     self.report['inventory']['vectors_before_cleanup']=vectors
     schema=inspect_schema(self.admin,self.db)
     require({t['TABLE_NAME'] for t in schema['tables']}<=set(TABLES) and schema['routines']==0 and schema['events']==0,'Unexpected test schema objects; cleanup stopped.')
     triggers=rows(self.admin,'SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=%s',(self.db,))
     require(all(t['TRIGGER_NAME'] in self.report.get('test_triggers',[]) for t in triggers),'Unknown test trigger; cleanup stopped.')
     execute(self.admin,'DROP DATABASE '+quoted(self.db))
     require(not rows(self.admin,'SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s',(self.db,)),'Test database still exists.')
     self.report['test_database_removed']=True
   except Exception as exc:issues.append('test_database_cleanup_'+type(exc).__name__)
   try:
    current=snapshot(self.admin,self.args.database,inspect_schema(self.admin,self.args.database))
    self.report['source_unchanged']=self.before is not None and current==self.before
    require(self.report['source_unchanged'],'Source fingerprints changed.')
   except Exception:issues.append('source_preservation_not_verified')
   self.admin.close()
  if self.created and not self.report.get('test_database_removed'):
   self.report['cleanup']={'verified':False,'issues':issues,'retained':'Test database and remaining managed images preserved together; review inventory before retry.'};return
  expected={p['path']:p['sha256'] for p in self.report['inventory']['files']}
  try:
   if self.root.exists():
    for path in self.root.rglob('*'):
     require(not path.is_symlink() and path.resolve().is_relative_to(self.root.resolve()),'Unsafe cleanup path.')
     if path.is_file():
      require(str(path) in expected and digest_file(path)==expected[str(path)],'Unknown or changed file retained.')
      path.unlink()
    for path in sorted(self.root.rglob('*'),key=lambda p:len(p.parts),reverse=True):
     if path.is_dir():path.rmdir()
    self.root.rmdir()
   self.report['managed_files_removed']=not self.root.exists()
   for directory in (self.root.parent,self.root.parent.parent):
    if directory.exists():directory.rmdir()
  except Exception:issues.append('managed_file_cleanup_not_verified')
  self.report['cleanup']={'verified':not issues,'issues':issues}
  self.report['application_account_privileges']='Not verified: integration uses the privately supplied administrator only in a new test schema.'
  self.report['physical_tests']='pending; no browser, Samsung or TalkBack exercised'
 def run(self):
  try:
   require(sys.stdin.isatty(),'Run in a private interactive terminal; never send a password to chat.')
   with warnings.catch_warnings():
    warnings.simplefilter('error',getpass.GetPassWarning);password=getpass.getpass('MySQL administrator password (private): ')
   # The closure is held only for this run, never logged, serialized or exported.
   def connect(database):
    connection=mysql.connector.connect(host=self.args.host,port=self.args.port,user=self.args.user,password=password,database=database,charset='utf8mb4',time_zone='+00:00',connection_timeout=10,read_timeout=60,write_timeout=60,use_pure=True)
    execute(connection,'SET SESSION innodb_lock_wait_timeout=3');return connection
   self.connect=connect;self.admin=connect(self.args.database);self.admin.autocommit=True
   for name,operation in [('backup_schema_and_source_gate',self.provision),('real_local_OCR_fixtures',self.ocr_fixtures),('consent_saves_empty_repeats_idempotency',self.consent_and_saves),('reload_restart_consent_off',self.recovery),('literal_inclusive_time_owner_isolation',self.search_isolation),('real_embedding_index_retry_coverage_ranking',self.semantics),('dashboard_grant_revoke_reconnect_images',self.dashboard),('history_real_DB_embedding_mock_provider',self.historical_contract),('real_save_clear_lock_race',self.race),('test_only_expiry',self.expiry),('real_database_failure_manual_OCR_retry',self.failure_isolation)]:self.check(name,operation)
   self.report['status']='passed'
  except (Exception,KeyboardInterrupt) as exc:
   self.report['status']='failed';self.report['failure']={'check':self.report.get('active_check'),'type':type(exc).__name__,'code':getattr(exc,'code',None),'mysql_errno':getattr(exc,'errno',None),'message':str(exc) if isinstance(exc,Stop) else 'Test stopped; raw errors and credentials are not printed.'}
  finally:
   self.cleanup();self.connect=None;password=None
   if not self.report.get('cleanup',{}).get('verified'):self.report['status']='cleanup_or_preservation_unverified'
   self.report.pop('active_check',None);self.persist()
  print(json.dumps(self.report,ensure_ascii=False,indent=2,default=str));print('Share only:',self.folder/'live_application_report.json')
  return 0 if self.report['status']=='passed' else 2

def run(args):
 report=proof(args.preflight_report,args.database)
 if args.plan:
  print(json.dumps({'status':'prepared_not_run','backup_gate':'passed','real_database_tests':'pending_private_prompt','migrations':'never_reapplied','source_writes':False,'database':'fresh isolated MySQL schema','cleanup':'only invocation-owned schema and inventoried managed files'}));return 0
 return ApplicationCheck(args,report).run()
