"""Bounded per-phone automatic OCR permission, validation and manual priority.
No engine, credentials, network or database connection is created here.
"""
import json
import math
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass,field
from uuid import UUID
from live_ocr import LiveOCRError
from live_memory import MemoryFailure,utc

MIN_SECONDS=2.0
MAX_PER_MINUTE=20

def fail(status,code,message,retry=None):
    return LiveOCRError(status,code,message,{'retry_after_seconds':retry} if retry is not None else None)
def uuid(value):
    try:
        if not isinstance(value,str) or str(UUID(value))!=value:raise ValueError()
    except (ValueError,TypeError,AttributeError):raise fail(400,'auto_metadata','Invalid automatic capture metadata.') from None
    return value

def metadata(value):
    if not isinstance(value,dict) or set(value)!={'run_id','selection_index','elapsed_seconds','interval_start_seconds','interval_end_seconds','width','height','sharpness','brightness','dhash'}:raise fail(400,'auto_metadata','Invalid automatic capture metadata.')
    uuid(value['run_id'])
    for key in ('selection_index','width','height'):
        if type(value[key]) is not int:raise fail(400,'auto_metadata','Invalid automatic capture metadata.')
    if not 1<=value['selection_index']<=2**53-1 or not 1<=value['width']<=1600 or not 1<=value['height']<=1600:raise fail(400,'auto_metadata','Invalid automatic capture metadata.')
    for key in ('elapsed_seconds','interval_start_seconds','interval_end_seconds','sharpness','brightness'):
        if type(value[key]) not in (int,float) or not math.isfinite(value[key]):raise fail(400,'auto_metadata','Invalid automatic capture metadata.')
    start,end=value['interval_start_seconds'],value['interval_end_seconds']
    if not 0<=start<=value['elapsed_seconds']<end or not .5<=end-start<=30 or value['sharpness']<0 or not 0<=value['brightness']<=255 or not isinstance(value['dhash'],str) or not re.fullmatch('[0-9a-f]{16}',value['dhash']):raise fail(400,'auto_metadata','Invalid automatic capture metadata.')
    return dict(value)

@dataclass
class State:
    enabled:bool=False
    generation:int=0
    run_id:object=None
    index:int=0
    observation:object=None
    memory_generation:object=None
    blocked_memory:object=None
    starts:object=field(default_factory=deque)
    lock:object=field(default_factory=threading.RLock)

class AutomaticAccess:
    def __init__(self,clock=time.monotonic):self.clock=clock;self.states={};self.lock=threading.Lock()
    def state(self,client):
        with self.lock:
            if client not in self.states:
                if len(self.states)>=128:raise fail(503,'auto_sessions','Automatic session limit reached. Restart the server locally.')
                self.states[client]=State()
            return self.states[client]
    def control(self,client,enabled,run_id=None,cancel=None):
        if type(enabled) is not bool:raise fail(400,'auto_control','Automatic capture must be on or off.')
        if enabled:uuid(run_id)
        elif run_id is not None:raise fail(400,'auto_control','Invalid automatic capture control.')
        s=self.state(client)
        with s.lock:
            previous=s.observation
            changed=s.enabled!=enabled or (enabled and s.run_id!=run_id)
            if changed:s.generation+=1
            if enabled and s.run_id!=run_id:s.index=0
            s.enabled=enabled;s.run_id=run_id if enabled else None
            if changed or not enabled:s.observation=None
            result={'enabled':s.enabled,'generation':s.generation,'run_id':s.run_id,'minimum_seconds':MIN_SECONDS,'maximum_per_minute':MAX_PER_MINUTE}
        if not enabled and previous and cancel:cancel(previous)
        return result
    def revoke(self,client):
        with self.lock:s=self.states.get(client)
        if s:
            with s.lock:s.enabled=False;s.generation+=1;s.observation=None
    def interrupt(self,client):
        with self.lock:s=self.states.get(client)
        if s:
            with s.lock:s.observation=None
    def check(self,client,generation,observation):
        s=self.state(client)
        with s.lock:
            if not s.enabled or str(s.generation)!=str(generation) or s.observation!=observation:raise fail(409,'auto_cancelled','Automatic work stopped or was superseded.')
    def accept(self,client,generation,observation,captured,selection,memory_generation):
        uuid(observation)
        try:utc(captured)
        except MemoryFailure:raise fail(400,'auto_metadata','Invalid automatic capture metadata.') from None
        selection=metadata(selection);s=self.state(client)
        with s.lock:
            if not s.enabled or str(s.generation)!=str(generation) or s.run_id!=selection['run_id']:raise fail(403,'auto_disabled','Automatic local OCR is off or its session changed.')
            if selection['selection_index']<=s.index or observation==s.observation:raise fail(409,'auto_duplicate','This automatic selection was already processed or superseded.')
            now=self.clock()
            while s.starts and s.starts[0]<=now-60:s.starts.popleft()
            retry=max(0,MIN_SECONDS-(now-s.starts[-1])) if s.starts else 0
            if len(s.starts)>=MAX_PER_MINUTE:retry=max(retry,60-(now-s.starts[0]))
            if retry>0:raise fail(429,'auto_rate','Automatic OCR rate limit reached; this selection was dropped.',max(1,math.ceil(retry)))
            s.starts.append(now);s.index=selection['selection_index'];s.observation=observation;s.memory_generation=memory_generation
            return selection
    def memory_allowed(self,client,generation,session=None):
        s=self.state(client)
        with s.lock:return generation is not None and s.blocked_memory!=(session,str(generation))
    def storage_failure(self,client,observation,generation,session=None):
        s=self.state(client)
        with s.lock:
            if s.observation==observation:s.blocked_memory=(session,str(generation))
    def is_automatic(self,client,observation):
        with self.lock:s=self.states.get(client)
        if s is None:return False
        with s.lock:return s.observation==observation
    @contextmanager
    def save_guard(self,client,generation,observation):
        s=self.state(client)
        with s.lock:
            try:self.check(client,generation,observation)
            except LiveOCRError:raise MemoryFailure('cancelled','Automatic capture stopped; this observation was not saved.',409) from None
            yield

class InferencePriority:
    """One automatic slot; at most one manual waiter; automatic work never queues."""
    def __init__(self):self.condition=threading.Condition();self.automatic=False;self.manual=False;self.waiting=False
    @contextmanager
    def automatic_job(self):
        with self.condition:
            if self.automatic or self.manual or self.waiting:raise fail(429,'auto_busy','Automatic selection dropped while processing is busy.',2)
            self.automatic=True
        try:yield
        finally:
            with self.condition:self.automatic=False;self.condition.notify_all()
    @contextmanager
    def manual_job(self,deadline,interrupt=lambda:None):
        with self.condition:
            if self.manual or self.waiting:raise fail(429,'busy','Another text read is still finishing. Wait a moment, then tap Read text again.')
            self.waiting=True
            try:
                interrupt()
                while self.automatic:
                    remaining=deadline-time.monotonic()
                    if remaining<=0:raise fail(504,'timeout','Waiting for automatic OCR timed out. Try the manual request again.')
                    self.condition.wait(min(.1,remaining))
                self.manual=True
            finally:self.waiting=False
        try:yield
        finally:
            with self.condition:self.manual=False;self.condition.notify_all()
