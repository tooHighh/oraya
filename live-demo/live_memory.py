'''Opt-in live memory. No database connection/filesystem mutation on import.'''
import hashlib
import json
import math
import re
import secrets
import threading
import time
from contextlib import contextmanager,nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import UUID, uuid4
from visual_memory import canonical_visual

MAX_OBSERVATIONS=300
MAX_SESSION_FILES=MAX_OBSERVATIONS+10
MAX_MANAGED_FILES=1800
MAX_IMAGE=2*1024*1024
MAX_TEXT=16*1024
MAX_DISK=512*1024*1024
TICKET_SECONDS=60
VISUAL_RECEIPT_SECONDS=300
RETENTION_HOURS=24
CLEANUP_BATCH=4
COOKIE_NAME="__Host-OrayaMemory"
CREDENTIAL=re.compile(r"[A-Za-z0-9_-]{43}\Z")
ROOT=Path(__file__).resolve().parent.parent/'data/live_memory'

class MemoryFailure(Exception):
    def __init__(self,code='unavailable',message='Session memory is unavailable. OCR still works.',status=503):
        self.code,self.message,self.status=code,message,status
        super().__init__(message)

def identity(value):
    try:
        if str(UUID(value))!=value: raise ValueError()
    except (ValueError,TypeError,AttributeError): raise MemoryFailure('invalid','Invalid observation identity.',400)
    return value

def utc(value):
    try:
        result=datetime.fromisoformat(value.replace('Z','+00:00'))
        if result.tzinfo is None or not 1970<=result.year<=2100: raise ValueError()
        return result.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError,TypeError,AttributeError): raise MemoryFailure('invalid_time','Use an ISO timestamp with timezone (1970–2100).',400)

def now(): return datetime.now(timezone.utc).replace(tzinfo=None)
def iso(value): return value.isoformat(timespec='microseconds')+'Z'
def encoded(value): return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

@dataclass(frozen=True)
class Scope:
    session:str
    owner:str
    def __post_init__(self):
        identity(self.session)
        if not re.fullmatch(r'[0-9a-f]{64}',self.owner): raise MemoryFailure('scope','Invalid session authorization.',403)

LOCK_SESSION='SELECT session_identity,expires_at_utc FROM live_sessions WHERE session_identity=%s AND owner_digest=%s FOR UPDATE'
FIND_OBSERVATION='''SELECT o.* FROM live_observations o JOIN live_sessions s ON s.session_identity=o.session_identity
WHERE s.session_identity=%s AND s.owner_digest=%s AND o.observation_identity=%s'''
INSERT_OBSERVATION='''INSERT INTO live_observations
(session_identity,observation_identity,browser_capture_at_utc,server_received_at_utc,saved_at_utc,
image_reference,image_sha256,payload_sha256,image_bytes,mime_type,width,height,ocr_status,raw_ocr_text,inference_seconds,engine_json)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)'''
DELETE_OBSERVATIONS='''DELETE o FROM live_observations o JOIN live_sessions s ON s.session_identity=o.session_identity
WHERE s.session_identity=%s AND s.owner_digest=%s'''
OLDEST_LIVE_FRAME="""SELECT observation_identity,mime_type,image_reference FROM live_observations
WHERE session_identity=%s AND JSON_UNQUOTE(JSON_EXTRACT(engine_json,'$.transport'))='native_live_jpeg'
ORDER BY server_received_at_utc,observation_identity LIMIT 1"""
DELETE_LIVE_FRAME='DELETE FROM live_observations WHERE session_identity=%s AND observation_identity=%s'
SAVE_VISUAL='''UPDATE live_observations o JOIN live_sessions s ON s.session_identity=o.session_identity
SET o.scene_description=%s,o.visual_objects=%s,o.visual_sha256=%s,o.visual_saved_at_utc=%s,o.visual_model=%s
WHERE s.session_identity=%s AND s.owner_digest=%s AND o.observation_identity=%s AND o.visual_sha256 IS NULL'''

UPDATE_VISUAL_NOTE=SAVE_VISUAL.removesuffix(' AND o.visual_sha256 IS NULL')

RECOVER_SESSION='SELECT session_identity,owner_digest,expires_at_utc FROM live_sessions WHERE owner_digest=%s'
EXPIRED_SESSIONS='SELECT session_identity,owner_digest,expires_at_utc FROM live_sessions WHERE expires_at_utc<=%s ORDER BY expires_at_utc,session_identity LIMIT %s'
DELETE_SESSION='DELETE FROM live_sessions WHERE session_identity=%s AND owner_digest=%s AND expires_at_utc<=%s'

def credential_digest(credential):
    if not isinstance(credential,str) or not CREDENTIAL.fullmatch(credential):
        raise MemoryFailure('credential','Saved history credential is invalid or expired. Rejoin the phone page.',403)
    return hashlib.sha256(credential.encode('ascii')).hexdigest()


def history_query(scope,keyword='',start=None,end=None,limit=50,include_visual=False,observations=None):
    if not isinstance(keyword,str) or len(keyword)>200: raise MemoryFailure('filter','Keyword limit is 200 characters.',400)
    if type(limit) is not int or not 1<=limit<=MAX_OBSERVATIONS: raise MemoryFailure('filter','Invalid history result limit.',400)
    start=utc(start) if start else None;end=utc(end) if end else None
    if start and end and start>end: raise MemoryFailure('filter','From time must not exceed To time.',400)
    clauses=['s.session_identity=%s','s.owner_digest=%s'];params=[scope.session,scope.owner]
    fields='o.ocr_status,o.raw_ocr_text,o.width,o.height'
    if include_visual:fields+=',o.scene_description,o.visual_objects,o.visual_sha256,o.visual_model'
    if keyword:
        if include_visual:
            clauses.append("""(LOCATE(%s,o.raw_ocr_text)>0 OR LOCATE(%s,o.scene_description)>0
                OR EXISTS (SELECT 1 FROM JSON_TABLE(o.visual_objects, '$[*]'
                COLUMNS(object_name VARCHAR(240) PATH '$.object')) AS detected
                WHERE LOCATE(%s,detected.object_name)>0))""")
            params.extend((keyword,keyword,keyword))
        else:clauses.append('LOCATE(%s,o.raw_ocr_text)>0');params.append(keyword)
    if start: clauses.append('o.server_received_at_utc >= %s');params.append(start)
    if end: clauses.append('o.server_received_at_utc <= %s');params.append(end)
    if observations is not None:
        if not observations or len(observations)>MAX_OBSERVATIONS:
            raise MemoryFailure('filter','Invalid saved evidence selection.',400)
        clauses.append('o.observation_identity IN ('+','.join(['%s']*len(observations))+')')
        params.extend(identity(observation) for observation in observations)
    params.append(limit)
    return '''SELECT o.observation_identity,o.browser_capture_at_utc,o.server_received_at_utc,
'''+fields+''' FROM live_observations o
JOIN live_sessions s ON s.session_identity=o.session_identity WHERE '''+' AND '.join(clauses)+' ORDER BY o.server_received_at_utc ASC,o.observation_identity ASC LIMIT %s',tuple(params)

class MySQLMemoryStore:
    '''Serial connection. Commit uncertainty retains images for safe reconciliation.'''
    def __init__(self,connection,root=ROOT,retention_hours=RETENTION_HOURS,wall_clock=now):
        if type(retention_hours) is not int or not 1<=retention_hours<=168:raise ValueError('Retention must be 1–168 whole hours')
        self.retention_hours=retention_hours;self.wall_clock=wall_clock
        self.connection=connection;self.root=Path(root).absolute();self.lock=threading.RLock();self.closed=False
    def path(self,scope,observation=None,mime=None):
        if self.root.exists() and self.root.resolve()!=self.root: raise MemoryFailure('path','Managed memory directory is not safe.')
        directory=self.root/scope.session
        if directory.resolve()!=directory: raise MemoryFailure('path','Session memory directory is not safe.')
        if observation is None:return directory
        identity(observation)
        if mime not in ('image/jpeg','image/png'):raise MemoryFailure('format','Unsupported stored image format.',400)
        path=directory/(observation+('.jpg' if mime=='image/jpeg' else '.png'))
        if path.resolve()!=path:raise MemoryFailure('path','Stored image path is not safe.')
        return path
    def begin(self):
        if self.closed:raise MemoryFailure("closed","Session memory is stopping.")
        if hasattr(self.connection,'is_connected') and not self.connection.is_connected():
            self.connection.reconnect(attempts=1,delay=0)
            setup=self.connection.cursor()
            try:setup.execute('SET SESSION innodb_lock_wait_timeout=3')
            finally:setup.close()
        self.connection.start_transaction(isolation_level='READ COMMITTED')
        return self.connection.cursor(dictionary=True)
    def authorize(self,c,scope,allow_expired=False):
        c.execute(LOCK_SESSION,(scope.session,scope.owner));row=c.fetchone()
        if row is None:raise MemoryFailure('scope','This live session is not authorized.',403)
        if not allow_expired and row['expires_at_utc']<=self.wall_clock():
            raise MemoryFailure('expired','Saved history expired. Rejoin to start a new session; OCR still works.',410)
        return row
    def recover(self,digest):
        with self.lock:
            c=None
            try:
                c=self.begin();c.execute(RECOVER_SESSION,(digest,));row=c.fetchone();self.connection.rollback()
                return row
            except Exception:
                self.rollback();raise MemoryFailure('unavailable','Cannot recover saved history. Check MySQL and migration 003 locally; OCR still works.') from None
            finally:
                if c:c.close()
    def rollback(self):
        try:self.connection.rollback();return True
        except Exception:return False
    def ensure(self,scope,expires=None):
        if expires and expires<=self.wall_clock():raise MemoryFailure('expired','Saved history expired. Rejoin before enabling memory.',410)
        with self.lock:
            c=None
            try:
                c=self.begin();c.execute(LOCK_SESSION,(scope.session,scope.owner));row=c.fetchone()
                if row is None:c.execute('INSERT INTO live_sessions(session_identity,owner_digest,created_at_utc,expires_at_utc) VALUES (%s,%s,%s,%s)',(scope.session,scope.owner,self.wall_clock(),expires or self.wall_clock()+timedelta(hours=self.retention_hours)))
                elif row['expires_at_utc']<=self.wall_clock():raise MemoryFailure('expired','Saved history expired. Rejoin before enabling memory again.',410)
                self.connection.commit()
            except MemoryFailure:self.rollback();raise
            except Exception:
                self.rollback();raise MemoryFailure('unavailable','Cannot enable memory. Apply the live-memory migration and check MySQL locally.') from None
            finally:
                if c:c.close()
    def save(self,scope,record,commit_guard,visual=None):
        path=self.path(scope,record['id'],record['mime']);owned_file=False;committing=False;c=None;retired=None
        with self.lock:
            try:
                c=self.begin();self.authorize(c,scope)
                c.execute(FIND_OBSERVATION,(scope.session,scope.owner,record['id']));old=c.fetchone()
                reference=path.relative_to(self.root.parent.parent).as_posix()
                if old:
                    # A phone re-upload gets a new receipt time and OCR duration. Compare the capture and its evidence.
                    same_capture = (old['image_sha256'], old['browser_capture_at_utc'], old['mime_type'],
                                    old['width'], old['height'], old['ocr_status'], old['raw_ocr_text']) == (
                                        record['image_sha256'], record['captured'], record['mime'],
                                        record['width'], record['height'], record['status'], record['text'])
                    if not same_capture:raise MemoryFailure('conflict','Observation retry conflicts with saved content.',409)
                    if old['image_reference']!=reference or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=record['image_sha256']:raise MemoryFailure('image_missing','Saved image needs local repair; no overwrite was attempted.')
                    if visual is None or old.get('visual_sha256') == visual[2]:
                        self.connection.rollback();return {'status':'saved','retry':True}
                    if old.get('visual_sha256') is not None:
                        raise MemoryFailure('visual_conflict','A different visual summary is already saved for this capture.',409)
                    self.write_visual(c,scope,record['id'],*visual)
                    with commit_guard():
                        self.authorize(c,scope)
                        committing=True;self.connection.commit()
                    return {'status':'saved','retry':False}
                c.execute('SELECT COUNT(*) AS n FROM live_observations o JOIN live_sessions s ON s.session_identity=o.session_identity WHERE s.session_identity=%s AND s.owner_digest=%s',(scope.session,scope.owner))
                if c.fetchone()['n']>=MAX_OBSERVATIONS:
                    c.execute(OLDEST_LIVE_FRAME,(scope.session,))
                    oldest=c.fetchone()
                    if oldest is None:
                        raise MemoryFailure('limit',f'The session has {MAX_OBSERVATIONS} protected captures. Clear saved captures to make space.',409)
                    retired=self.path(scope,oldest['observation_identity'],oldest['mime_type'])
                    if retired.relative_to(self.root.parent.parent).as_posix()!=oldest['image_reference']:
                        raise MemoryFailure('path','The oldest frame has an invalid managed image path.',409)
                    c.execute(DELETE_LIVE_FRAME,(scope.session,oldest['observation_identity']))

                files=list(self.root.glob('*/*')) if self.root.exists() else []
                if any(p.resolve()!=p for p in files):raise MemoryFailure('path','Managed image paths are not safe.')
                files=[p for p in files if p.is_file() and p!=retired]
                if not path.exists() and (len(files)>=MAX_MANAGED_FILES or sum(p.parent==path.parent for p in files)>=MAX_SESSION_FILES):raise MemoryFailure('limit',f'Managed image count is full ({MAX_MANAGED_FILES} total, {MAX_SESSION_FILES} per session including cleanup files).',409)
                total=sum(p.stat().st_size for p in files)
                if total+len(record['image'])>MAX_DISK:raise MemoryFailure('limit','Managed live-memory storage is full (512 MiB).',409)
                path.parent.mkdir(parents=True,exist_ok=True);self.path(scope,record['id'],record['mime'])
                if path.exists():
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=record['image_sha256']:raise MemoryFailure('conflict','Stored image conflicts with this observation.',409)
                    owned_file=True
                else:
                    import os
                    with path.open('xb') as f:
                        owned_file=True;f.write(record['image']);f.flush();os.fsync(f.fileno())
                c.execute(INSERT_OBSERVATION,(scope.session,record['id'],record['captured'],record['received'],now(),reference,record['image_sha256'],record['payload_sha256'],len(record['image']),record['mime'],record['width'],record['height'],record['status'],record['text'],record['seconds'],record['engine']))
                if visual is not None:self.write_visual(c,scope,record['id'],*visual)
                with commit_guard():
                    self.authorize(c,scope)  # Expiry may pass while writing the snapshot.
                    committing=True;self.connection.commit()
                if retired is not None:
                    try:retired.unlink(missing_ok=True)
                    except OSError:pass  # An orphan stays bounded by the existing disk limits.
                return {'status':'saved','retry':False}
            except Exception as error:
                confirmed=self.rollback()
                if owned_file and not committing and confirmed:
                    try:path.unlink(missing_ok=True)
                    except OSError:raise MemoryFailure('cleanup','Text read, but not saved; image cleanup needs Clear session memory.') from None
                if committing or not confirmed:raise MemoryFailure('uncertain','Text read, but saving could not be confirmed. Retry saving or inspect history; the image was retained safely.') from None
                if isinstance(error,MemoryFailure):raise
                raise MemoryFailure('save_failed','Text read, but not saved. Check MySQL and retry saving this capture.') from None
            finally:
                if c:c.close()
    def history(self,scope,include_visual=False,**filters):
        query,params=history_query(scope,include_visual=include_visual,**filters)
        with self.lock:
            c=None
            try:
                c=self.begin();self.authorize(c,scope)
                try:c.execute(query,params)
                except Exception as error:
                    if not include_visual or getattr(error,'errno',None)!=1054:raise
                    # Databases awaiting migration 005 still support OCR history.
                    c.execute(*history_query(scope,**filters))
                rows=c.fetchall();self.connection.rollback()
                for row in rows:
                    row['browser_capture_at_utc']=iso(row['browser_capture_at_utc']);row['server_received_at_utc']=iso(row['server_received_at_utc'])
                    if isinstance(row.get('visual_objects'),str):row['visual_objects']=json.loads(row['visual_objects'])
                return rows
            except MemoryFailure:self.rollback();raise
            except Exception:self.rollback();raise MemoryFailure('history','Could not load session history. Check MySQL locally.') from None
            finally:
                if c:c.close()
    def observation(self,scope,observation):
        identity(observation)
        with self.lock:
            c=None
            try:
                c=self.begin();self.authorize(c,scope)
                c.execute(FIND_OBSERVATION,(scope.session,scope.owner,observation));row=c.fetchone()
                if row is None:raise MemoryFailure('deleted','This saved observation is no longer available. Search history again.',410)
                result={key:row[key] for key in ('observation_identity','browser_capture_at_utc','server_received_at_utc','ocr_status','raw_ocr_text','width','height')}
                for key in ('scene_description','visual_objects','visual_sha256','visual_saved_at_utc','visual_model'):
                    result[key]=row.get(key)
                if isinstance(result['visual_objects'],str):result['visual_objects']=json.loads(result['visual_objects'])
                for key in ('browser_capture_at_utc','server_received_at_utc'):result[key]=iso(result[key])
                if result['visual_saved_at_utc'] is not None:result['visual_saved_at_utc']=iso(result['visual_saved_at_utc'])
                self.connection.rollback();return result
            except MemoryFailure:self.rollback();raise
            except Exception:self.rollback();raise MemoryFailure('database','Saved text could not be fetched from MySQL. Try again; OCR still works.') from None
            finally:
                if c:c.close()
    def write_visual(self,c,scope,observation,description,objects,visual_hash,model):
        c.execute(SAVE_VISUAL,(description,encoded(objects),visual_hash,self.wall_clock(),model,scope.session,scope.owner,observation))
        if getattr(c,'rowcount',1)!=1:raise MemoryFailure('deleted','This saved observation changed; retrieve it again.',409)

    def save_visual(self,scope,observation,description,objects,visual_hash,model,commit_guard):
        identity(observation)
        with self.lock:
            c=None;committing=False
            try:
                c=self.begin();self.authorize(c,scope)
                c.execute(FIND_OBSERVATION+' FOR UPDATE',(scope.session,scope.owner,observation));row=c.fetchone()
                if row is None:raise MemoryFailure('deleted','This saved observation is no longer available.',410)
                current=row.get('visual_sha256')
                if current==visual_hash:self.connection.rollback();return {'status':'saved','retry':True}
                if current is not None:raise MemoryFailure('visual_conflict','A different visual summary is already saved for this capture. Clear session memory before replacing it.',409)
                self.write_visual(c,scope,observation,description,objects,visual_hash,model)
                with commit_guard():
                    self.authorize(c,scope)
                    committing=True;self.connection.commit()
                return {'status':'saved','retry':False}
            except Exception as error:
                rolled_back=self.rollback()
                if committing or not rolled_back:
                    raise MemoryFailure('visual_save_uncertain','Saving the description could not be confirmed. Check Memories or retry Save this observation.') from None
                if isinstance(error,MemoryFailure):raise
                if getattr(error,'errno',None)==1054:
                    raise MemoryFailure('visual_schema','MySQL is missing a visual memory field. Check migration 005 locally.') from None
                raise MemoryFailure('visual_save_failed','MySQL could not save the description. Retry Save this observation.') from None
            finally:
                if c:c.close()
    def append_photo_note(self,scope,observation,expected_hash,note,model,commit_guard):
        identity(observation)
        with self.lock:
            c=None
            try:
                c=self.begin();self.authorize(c,scope)
                c.execute(FIND_OBSERVATION+' FOR UPDATE',(scope.session,scope.owner,observation));row=c.fetchone()
                if not row or row.get('visual_sha256')!=expected_hash:
                    self.rollback();return False
                engine=json.loads(row['engine_json'])
                if engine.get('transport')!='native_live_jpeg':
                    self.rollback();return False
                prior=row.get('scene_description') or ''
                annotation='Gemini photo observation: '+note.strip()
                if annotation in prior.splitlines():
                    self.rollback();return False
                objects=row.get('visual_objects') or []
                if isinstance(objects,str):objects=json.loads(objects)
                description,objects,digest=canonical_visual('\n'.join(filter(None,(prior,annotation))),objects)
                c.execute(UPDATE_VISUAL_NOTE,(description,encoded(objects),digest,self.wall_clock(),model,
                                             scope.session,scope.owner,observation))
                with commit_guard():self.connection.commit()
                return True
            except Exception:
                self.rollback()
                raise
            finally:
                if c:c.close()

    def dashboard_asset(self,scope,observation,kind=None):
        """Authorized bounded image read; no public paths and no persistent thumbnail cache."""
        identity(observation)
        with self.lock:
            c=None
            try:
                c=self.begin();self.authorize(c,scope);c.execute(FIND_OBSERVATION,(scope.session,scope.owner,observation));row=c.fetchone()
                if row is None:raise MemoryFailure('deleted','This saved observation is no longer available.',410)
                engine=json.loads(row['engine_json']);source=engine.get('capture_source','manual')
                if source not in ('manual','automatic'):source='unknown'
                if kind=='history_photo' and engine.get('transport')!='native_live_jpeg':
                    raise MemoryFailure('photo_privacy','Only redacted native archive frames are eligible.',403)
                path=self.path(scope,observation,row['mime_type']);expected=path.relative_to(self.root.parent.parent).as_posix()
                if row['image_reference']!=expected:raise MemoryFailure('path','Stored image reference is not owned by this session.',403)
                available=path.is_file() and 0<path.stat().st_size<=MAX_IMAGE
                result={'capture_source':source,'available':available}
                if kind:
                    if not available:raise MemoryFailure('image_missing','This saved image is unavailable.',410)
                    data=path.read_bytes()
                    if len(data)>MAX_IMAGE or hashlib.sha256(data).hexdigest()!=row['image_sha256']:raise MemoryFailure('image_missing','Stored image needs local repair.',410)
                    import io
                    from PIL import Image
                    with Image.open(io.BytesIO(data)) as image:
                        w,h=image.size
                        if not 0<w<=4096 or not 0<h<=4096 or w*h>4000000 or image.format not in ('JPEG','PNG') or getattr(image,'n_frames',1)!=1:raise MemoryFailure('image_format','Stored image exceeds its limits.',413)
                        if kind in ('thumbnail','history_photo'):
                            size=240 if kind=='thumbnail' else 640
                            image.load();image.thumbnail((size,size));output=io.BytesIO();image.convert('RGB').save(output,'JPEG',quality=80);data=output.getvalue()
                    result.update(bytes=data,mime='image/jpeg' if kind in ('thumbnail','history_photo') else row['mime_type'])
                self.connection.rollback();return result
            except MemoryFailure:self.rollback();raise
            except Exception:self.rollback();raise MemoryFailure('dashboard_image','Saved image or provenance could not be read.') from None
            finally:
                if c:c.close()

    def clear(self,scope,expired_only=False):
        with self.lock:
            c=None
            try:
                c=self.begin();row=self.authorize(c,scope,allow_expired=expired_only)
                if expired_only and row['expires_at_utc']>self.wall_clock():raise MemoryFailure('active','Active session cannot be expired.',409)
                directory=self.path(scope)
                paths=[]
                if directory.exists():
                    for candidate in directory.iterdir():
                        paths.append(candidate)
                        if len(paths)>MAX_SESSION_FILES:raise MemoryFailure('cleanup','Session file count exceeds cleanup bound; inspect locally.')
                for p in paths:
                    if not re.fullmatch(r'[0-9a-f-]{36}\.(jpg|png)',p.name):raise MemoryFailure('cleanup','Unexpected session file was left untouched. Inspect locally before retrying Clear.')
                    self.path(scope,p.stem,'image/jpeg' if p.suffix=='.jpg' else 'image/png')
                c.execute(DELETE_OBSERVATIONS,(scope.session,scope.owner))
                c.execute('UPDATE live_sessions SET cleared_at_utc=%s WHERE session_identity=%s AND owner_digest=%s',(now(),scope.session,scope.owner))
                self.connection.commit()  # Remove references BEFORE images.
            except MemoryFailure:self.rollback();raise
            except Exception:self.rollback();raise MemoryFailure('clear_failed','Clear could not be confirmed. Images were retained; retry Clear safely.') from None
            finally:
                if c:c.close()
            try:
                for p in paths:p.unlink(missing_ok=True)
                if directory.exists():directory.rmdir()
            except OSError:raise MemoryFailure('cleanup','Database observations cleared, but some owned images remain. Retry Clear session memory.') from None
            return {'status':'cleared'}
    def cleanup_expired(self,limit=CLEANUP_BATCH):
        # Only fixed-expiry sessions. Same store lock serializes save/clear/cleanup.
        if type(limit) is not int or not 1<=limit<=CLEANUP_BATCH:raise ValueError('Cleanup batch must be 1–4')
        with self.lock:
            c=None
            try:
                c=self.begin();c.execute(EXPIRED_SESSIONS,(self.wall_clock(),limit));rows=c.fetchall();self.connection.rollback()
            except Exception:
                self.rollback();raise MemoryFailure('cleanup','Expired-history cleanup unavailable; will retry.') from None
            finally:
                if c:c.close()
            removed=failed=0
            for row in rows:
                scope=Scope(row['session_identity'],row['owner_digest'])
                try:
                    self.clear(scope,expired_only=True)
                    c=None
                    try:
                        c=self.begin();self.authorize(c,scope,allow_expired=True)
                        c.execute(DELETE_SESSION,(scope.session,scope.owner,self.wall_clock()));self.connection.commit()
                    except Exception:self.rollback();raise
                    finally:
                        if c:c.close()
                    removed+=1
                except Exception:failed+=1  # Retain metadata for a safe bounded retry. Never log content.
            return {'removed':removed,'failed':failed}
    def close(self):
        with self.lock:self.closed=True;self.connection.close()

@dataclass
class State:
    scope:Scope
    expires:object=None
    enabled:bool=False
    generation:int=0
    clearing:bool=False
    registered:bool=False
    tickets:dict=field(default_factory=dict)
    cancelled:set=field(default_factory=set)
    timer:object=None
    visual_receipt:object=None
    visual_timer:object=None
    guard:object=field(default_factory=threading.RLock)
    operations:object=field(default_factory=threading.Lock)

class MemoryManager:
    def __init__(self,store=None,clock=time.monotonic):
        self.store=store;self.clock=clock;self.states={};self.revoked=set();self.lock=threading.RLock()
        self.maintenance_stop=threading.Event();self.maintenance_thread=None;self.cleanup_warning=False
    @property
    def retention_hours(self):return self.store.retention_hours if self.store else RETENTION_HOURS
    def start_maintenance(self):
        self.available()
        if self.maintenance_thread:return
        def run():
            while not self.maintenance_stop.wait(60):
                try:self.cleanup_warning=bool(self.store.cleanup_expired()['failed'])
                except Exception:self.cleanup_warning=True
        self.maintenance_thread=threading.Thread(target=run,name='live-memory-retention',daemon=True);self.maintenance_thread.start()
    def recover(self,client,credential=None):
        self.available();outcome='new';row=None
        digest=None
        if credential:
            try:digest=credential_digest(credential)
            except MemoryFailure:outcome='expired'
            if digest:
                row=self.store.recover(digest)
                if row is None or row['expires_at_utc']<=self.store.wall_clock():row=None;outcome='expired'
        if row:
            scope=Scope(row['session_identity'],row['owner_digest']);expires=row['expires_at_utc'];outcome='restored'
        else:
            credential=secrets.token_urlsafe(32);scope=Scope(str(uuid4()),credential_digest(credential))
            expires=self.store.wall_clock()+timedelta(hours=self.retention_hours)
        with self.lock:
            if client in self.states:self.invalidate(client)
            old=next((s for s in self.states.values() if s.scope==scope),None)
            if old:
                # Share the lock/generation with pending work, then revoke every old binding.
                for key in [key for key,s in self.states.items() if s is old]:self.invalidate(key);self.revoked.add(key)
                state=old
                with state.guard:state.registered=bool(row);state.expires=expires
            else:
                if len(self.states)>=128:raise MemoryFailure('limit','Session limit reached. Restart before another memory session.')
                state=State(scope,expires=expires,registered=bool(row))
            if client not in self.states and len(self.states)>=128:raise MemoryFailure('limit','Session limit reached. Restart before another memory session.')
            self.states[client]=state;self.revoked.discard(client)
        self.invalidate(client)  # Recovery never restores capture consent or staged images.
        return ({'status':outcome,'enabled':False,'generation':state.generation,'session_identity':scope.session,
                 'expires_at_utc':iso(expires),'retention_hours':self.retention_hours,'cleanup_warning':self.cleanup_warning},credential,
                 max(1,int((expires-self.store.wall_clock()).total_seconds())))
    def check_credential(self,client,credential):
        digest=credential_digest(credential)
        with self.lock:s=self.states.get(client)
        if client in self.revoked or s is None or not secrets.compare_digest(s.scope.owner,digest):raise MemoryFailure('credential','Rejoin this phone page to recover authorized history.',403)
        if s.expires and s.expires<=self.store.wall_clock():
            self.invalidate(client);raise MemoryFailure('expired','Saved history expired. Rejoin to start a new session; OCR still works.',410)
        return s
    def state(self,client):
        with self.lock:
            if client in self.revoked:raise MemoryFailure('credential','This old phone connection was replaced. Rejoin the phone page.',403)
            if client not in self.states:
                if len(self.states)>=128:raise MemoryFailure('limit','Session limit reached. Restart before another memory session.')
                self.states[client]=State(Scope(str(uuid4()),hashlib.sha256(client.encode()).hexdigest()))
            return self.states[client]
    def available(self):
        if self.store is None:raise MemoryFailure('unavailable','Session memory is unavailable. Configure live memory after migration; OCR still works.')
    def invalidate(self,client):
        s=self.states.get(client)
        if s:
            with s.guard:
                s.enabled=False;s.generation+=1;s.tickets.clear();s.cancelled.clear()
                if s.timer:s.timer.cancel()
                s.visual_receipt=None
                if s.visual_timer:s.visual_timer.cancel()
    def control(self,client,enabled):
        if type(enabled) is not bool:raise MemoryFailure('invalid','Remember must be on or off.',400)
        s=self.state(client)
        if not enabled:
            self.invalidate(client)
            with s.operations:pass
        else:
            self.available()
            with s.operations:
                self.state(client)  # A prior request may have waited while this binding was replaced.
                with s.guard:
                    if s.clearing:raise MemoryFailure('clearing','Retry Clear before enabling memory again.',409)
                    before=s.generation
                self.store.ensure(s.scope,s.expires)
                with s.guard:
                    s.registered=True
                    if s.generation==before and not s.clearing:
                        s.generation+=1;s.enabled=True;s.tickets.clear();s.cancelled.clear()
        return {'enabled':s.enabled,'generation':s.generation,'session_identity':s.scope.session,'retention_hours':self.retention_hours}
    def context(self,client,generation,observation,captured):
        s=self.state(client);identity(observation);captured=utc(captured)
        with s.guard:
            if not s.enabled or s.clearing or str(s.generation)!=str(generation):return None
            return s,s.generation,observation,captured
    def visual_context(self,client,credential):
        self.available()
        s=self.check_credential(client,credential)
        with s.guard:
            if s.enabled and s.registered and not s.clearing:return s,s.generation
        return None

    def remember_visual(self,context,result,model):
        """Hold one answer for a matching explicit capture save. No image is retained here."""
        if context is None or result['status']!='answered':return
        s,generation=context
        ref=result['capture_reference']
        capture=(ref['request_id'],ref['image_sha256'],utc(ref['captured_at']))
        visual=(*canonical_visual(result['answer'],result['visual_observations']),model)
        receipt=(self.clock()+VISUAL_RECEIPT_SECONDS,generation,capture,visual)
        with s.guard:
            if not s.enabled or s.generation!=generation or s.clearing or capture[0] in s.cancelled:return
            if s.visual_timer:s.visual_timer.cancel()
            s.visual_receipt=receipt
            def expire():
                with s.guard:
                    if s.visual_receipt is receipt:s.visual_receipt=None
            s.visual_timer=threading.Timer(VISUAL_RECEIPT_SECONDS,expire)
            s.visual_timer.daemon=True;s.visual_timer.start()
    @staticmethod
    def frame_record(observation,captured,image,mime,result,received):
        text=result.get('raw_text');dims=result.get('decoded_image') or {};seconds=result.get('inference_seconds')
        if result.get('status') not in ('ok','empty') or not isinstance(text,str) or len(text.encode('utf-8'))>MAX_TEXT or (result['status']=='empty' and text) or (result['status']=='ok' and not text):raise MemoryFailure('invalid_result','Text read, but not saved: invalid or oversized result.')
        width,height=dims.get('width'),dims.get('height')
        if type(width) is not int or type(height) is not int or not 0<width<=4096 or not 0<height<=4096 or width*height>4000000 or type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<0:raise MemoryFailure('invalid_result','Text read, but not saved: invalid measurements.')
        if mime not in ('image/jpeg','image/png') or not image or len(image)>MAX_IMAGE:raise MemoryFailure('invalid_image','Text read, but not saved: image exceeds limits.')
        engine=encoded(result.get('worker',{}))
        if len(engine.encode('utf-8'))>128*1024:raise MemoryFailure('limit','Text read, but not saved: engine details exceed limits.')
        sha=hashlib.sha256(image).hexdigest()
        payload=hashlib.sha256(encoded([sha,iso(captured),iso(received),width,height,result['status'],text,seconds,engine]).encode()).hexdigest()
        return dict(id=observation,image=image,mime=mime,captured=captured,received=received,width=width,height=height,status=result['status'],text=text,seconds=seconds,engine=engine,image_sha256=sha,payload_sha256=payload)

    def stage(self,context,image,mime,result,received,capture_guard=None):
        if context is None:return {'status':'not-saved','message':'Memory was off or changed; this capture was not saved.'}
        s,generation,observation,captured=context
        record=self.frame_record(observation,captured,image,mime,result,received)
        if capture_guard is not None:record['_capture_guard']=capture_guard
        with s.guard:
            if not s.enabled or s.generation!=generation or s.clearing or observation in s.cancelled:return {'status':'not-saved','message':'Memory changed; this capture was not saved.'}
            with (capture_guard() if capture_guard else nullcontext()):
                s.tickets={observation:(self.clock()+TICKET_SECONDS,generation,record)}
                if s.timer:s.timer.cancel()
                def expire():
                    with s.guard:
                        if s.generation==generation:s.tickets.pop(observation,None)
                s.timer=threading.Timer(TICKET_SECONDS,expire);s.timer.daemon=True;s.timer.start()
        return {'status':'ready','observation':observation,'generation':generation,'expires_seconds':TICKET_SECONDS}
    def save(self,client,observation,generation):
        self.available();s=self.state(client);identity(observation)
        if type(generation) is not int or generation<0:raise MemoryFailure('invalid','Invalid memory generation.',400)
        with s.operations:
            with s.guard:
                ticket=s.tickets.get(observation)
                if not s.enabled or s.clearing or not ticket or ticket[0]<self.clock() or s.generation!=generation or ticket[1]!=generation:
                    s.tickets.pop(observation,None);raise MemoryFailure('expired','Capture expired or memory changed. Take another capture; nothing new was saved.',409)
                record=ticket[2]
                receipt=s.visual_receipt
                visual=None
                if receipt and receipt[0]>=self.clock() and receipt[1:3]==(generation,(observation,record['image_sha256'],record['captured'])):
                    visual=receipt[3]
            @contextmanager
            def guard():
                with s.guard:
                    if not s.enabled or s.clearing or s.generation!=generation or s.tickets.get(observation) is not ticket:raise MemoryFailure('cancelled','Memory changed; this capture was not saved.',409)
                    extra=record.get('_capture_guard')
                    if extra is None:yield
                    else:
                        with extra():yield
            if visual is None:return self.store.save(s.scope,record,guard)
            return self.store.save(s.scope,record,guard,visual=visual)
    def save_stream_frame(self, client, context, image, result, received, objects, model, capture_guard):
        """Save selected live-stream evidence atomically without evicting a manual OCR ticket."""
        self.available()
        state, generation, observation, captured = context
        record = self.frame_record(observation, captured, image, 'image/jpeg', result, received)
        visual = None
        if objects:
            description = "Local object detections from one frame."
            visual = (*canonical_visual(description, objects), model)

        @contextmanager
        def commit_guard():
            with state.guard:
                if not state.enabled or state.clearing or state.generation != generation:
                    raise MemoryFailure('cancelled', 'Memory changed before the frame could be saved.', 409)
                with capture_guard():
                    yield

        with state.operations:
            if self.state(client) is not state:
                raise MemoryFailure('cancelled', 'Memory ownership changed before saving.', 409)
            with commit_guard():
                pass
            return self.store.save(state.scope, record, commit_guard, visual=visual)

    def save_visual(self,client,observation,generation,description,objects,model):
        self.available();s=self.state(client);identity(observation)
        if type(generation) is not int or generation<0:raise MemoryFailure('invalid','Invalid memory generation.',400)
        try:description,objects,digest=canonical_visual(description,objects)
        except ValueError as error:raise MemoryFailure(getattr(error,'code','visual_invalid'),getattr(error,'message','Visual observation is invalid.'),getattr(error,'status',400)) from None
        with s.operations:
            with s.guard:
                if not s.enabled or s.clearing or s.generation!=generation:raise MemoryFailure('consent_required','Enable session memory before saving visual information.',403)
                registered=s.registered
            if not registered:raise MemoryFailure('consent_required','Save the capture to session memory before adding its visual description.',403)
            @contextmanager
            def guard():
                with s.guard:
                    if not s.enabled or s.clearing or s.generation!=generation:raise MemoryFailure('cancelled','Memory consent changed; visual information was not saved.',409)
                    yield
            return self.store.save_visual(s.scope,observation,description,objects,digest,model,guard)
    def cancel(self,client,observation):
        s=self.state(client);identity(observation)
        with s.guard:
            s.tickets.pop(observation,None);s.cancelled.add(observation)
            if len(s.cancelled)>256:self.invalidate(client)
        return {'status':'cancelled'}
    def history(self,client,**filters):
        self.available();s=self.state(client)
        with s.operations:
            self.state(client)
            history_query(s.scope,**filters)
            return {'entries':self.store.history(s.scope,**filters) if s.registered else []}
    def retrieve(self,client,mode,keyword='',start=None,end=None,anchor=None,cursor=None):
        # The repository is capped per session; paginate its authorized
        # parameterized-filter result in memory, never an unbounded database scan.
        self.available();s=self.state(client)
        if mode not in ('last','previous','search','window'):raise MemoryFailure('filter','Unsupported saved-text selection.',400)
        history_query(s.scope,keyword,start,end)
        cutoff=utc(anchor) if anchor else (self.store.wall_clock() if self.store else now())
        if cutoff>(self.store.wall_clock() if self.store else now()):raise MemoryFailure('filter','History anchor cannot be in the future.',400)
        if mode!='search' and (keyword or start or end):raise MemoryFailure('filter','Unexpected filters for this history request.',400)
        if mode in ('last','previous') and cursor:raise MemoryFailure('filter','Single-capture requests cannot be paginated.',400)
        if cursor is not None:
            if not isinstance(cursor,dict) or set(cursor)!= {'time','observation'}:raise MemoryFailure('filter','Invalid history cursor.',400)
            utc(cursor['time']);identity(cursor['observation'])
        if mode=='window':start=iso(cutoff-timedelta(minutes=5))
        end=iso(min(utc(end),cutoff)) if end else iso(cutoff)
        # Validate the effective interval too; it may be wholly after the cutoff.
        history_query(s.scope,keyword,start,end)
        with s.operations:
            self.state(client)
            with s.guard:
                if s.clearing:raise MemoryFailure('history_changed','History is being cleared. Search again after it finishes.',409)
                generation=s.generation
            if s.registered:
                with self.store.lock:
                    all_rows=self.store.history(s.scope,limit=1)
                    rows=self.store.history(s.scope,keyword=keyword,start=start,end=end,include_visual=True,limit=MAX_OBSERVATIONS)
            else:all_rows=rows=[]
            rows=sorted(rows,key=lambda row:(row['server_received_at_utc'],row['observation_identity']))
            if mode in ('last','previous'):
                index=1 if mode=='last' else 2
                page=[rows[-index]] if len(rows)>=index else []
                more=None
            else:
                if cursor:rows=[r for r in rows if (r['server_received_at_utc'],r['observation_identity'])>(iso(utc(cursor['time'])),cursor['observation'])]
                page=rows[:10];more={'time':page[-1]['server_received_at_utc'],'observation':page[-1]['observation_identity']} if len(rows)>10 else None
            with s.guard:
                if s.expires and s.expires<=self.store.wall_clock():raise MemoryFailure('expired','Saved history expired. Rejoin to start a new session.',410)
                if generation!=s.generation or s.clearing:raise MemoryFailure('history_changed','History changed during the request. Search again.',409)
            return {'status':'no_history' if not all_rows else 'ok' if page else 'no_match','entries':page,'next_cursor':more,
                    'anchor':iso(cutoff),'generation':generation}
    def observation(self,client,observation):
        self.available();s=self.state(client);identity(observation)
        with s.operations:
            self.state(client)
            with s.guard:
                if s.clearing:raise MemoryFailure('history_changed','History is being cleared. Search again after it finishes.',409)
                generation=s.generation
            if not s.registered:raise MemoryFailure('deleted','This saved observation is no longer available.',410)
            entry=self.store.observation(s.scope,observation)
            with s.guard:
                if s.expires and s.expires<=self.store.wall_clock():raise MemoryFailure('expired','Saved history expired. Rejoin to start a new session.',410)
                if generation!=s.generation or s.clearing:raise MemoryFailure('history_changed','History changed during the request. Search again.',409)
            return {'entry':entry,'generation':generation}
    def clear(self,client):
        self.available();s=self.state(client)
        with s.guard:
            s.clearing=True;s.enabled=False;s.generation+=1;s.tickets.clear();s.visual_receipt=None
            if s.visual_timer:s.visual_timer.cancel()
        with s.operations:
            self.state(client)
            result=self.store.clear(s.scope) if s.registered else {'status':'cleared'}
            with s.guard:s.enabled=False;s.clearing=False;s.generation+=1;s.tickets.clear()
        return {**result,'enabled':False,'generation':s.generation}
    def close(self):
        self.maintenance_stop.set()
        if self.maintenance_thread:self.maintenance_thread.join(6)
        for client in list(self.states):self.invalidate(client)
        if self.store:self.store.close()
