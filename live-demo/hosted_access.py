"""Separate, in-memory per-phone hosted consent. No cookies/storage/DB reuse."""
import threading
from contextlib import contextmanager
from dataclasses import dataclass,field
from visual_answering import VisualError

@dataclass
class ConsentState:
    enabled:bool=False
    generation:int=0
    lock:object=field(default_factory=threading.RLock)
    active:list=field(default_factory=list)

class Permit:
    def __init__(self,state,generation,provider='OpenAI',binding=None):self.state=state;self.generation=generation;self.provider=provider;self.binding=binding;self.cancelled=threading.Event()
    def check(self):
        with self.state.lock:
            if (self.binding is not None and self.binding()!=self.provider) or not self.state.enabled or self.state.generation!=self.generation or self.cancelled.is_set():raise VisualError(403,'consent_revoked','Hosted permission is off or changed. No new request is authorized.')
    @contextmanager
    def send_guard(self):
        # Withdrawal acknowledgement serializes with request transmission, not response wait.
        with self.state.lock:self.check();yield
    def close(self):
        self.cancelled.set()
        with self.state.lock:
            if self in self.state.active:self.state.active.remove(self)

class HostedAccess:
    def __init__(self,settings):self.settings=settings;self.states={};self.lock=threading.Lock();self.identity=self.current_identity()
    def current_identity(self):
        return getattr(self.settings,'provider','OpenAI')+':'+self.settings.model+':'+str(self.settings.configured)
    def state(self,client):
        with self.lock:
            identity=self.current_identity()
            if identity!=self.identity:
                self.identity=identity
                for old in self.states.values():
                    with old.lock:
                        old.enabled=False;old.generation+=1
                        for permit in old.active:permit.cancelled.set()
                        old.active.clear()
            if client not in self.states:
                if len(self.states)>=128:raise VisualError(503,'session_limit','Hosted session limit reached. Restart the server before another session.')
                self.states[client]=ConsentState()
            return self.states[client]
    def describe(self,client):
        state=self.state(client)
        with state.lock:return {'enabled':self.settings.enabled,'configured':self.settings.configured,'consent':state.enabled,'generation':state.generation,'provider':getattr(self.settings,'provider','OpenAI'),'model':self.settings.model if self.settings.enabled else None,'requests_per_minute':self.settings.per_minute,'requests_per_server_run':self.settings.max_requests}
    def control(self,client,enabled,provider=None):
        if type(enabled) is not bool:raise VisualError(400,'consent','Hosted permission must be on or off.')
        state=self.state(client)
        if enabled and getattr(self.settings,'provider','OpenAI')=='Gemini' and provider!='Gemini':raise VisualError(403,'provider_consent','Review Google/Gemini privacy and explicitly opt in. Other provider permission is not valid.')
        with state.lock:
            if enabled and not self.settings.configured:raise VisualError(503,'configuration_missing','Hosted visual answering is disabled or missing server configuration. OCR and history still work.')
            state.enabled=enabled;state.generation+=1
            for permit in state.active:permit.cancelled.set()
            state.active.clear()
        return self.describe(client)
    def revoke(self,client):
        with self.lock:state=self.states.get(client)
        if state:
            with state.lock:
                state.enabled=False;state.generation+=1
                for permit in state.active:permit.cancelled.set()
                state.active.clear()
    def permit(self,client,generation,*,use_session_generation=False):
        if not self.settings.configured:raise VisualError(503,'configuration_missing','Hosted visual answering is missing server configuration. No external request was made.')
        state=self.state(client)
        with state.lock:
            if use_session_generation and generation is None:generation=state.generation
            if not state.enabled or str(state.generation)!=str(generation):raise VisualError(403,'consent_required','Enable the selected hosted provider permission before a request. Memory consent does not authorize this.')
            if len(state.active)>=1:raise VisualError(409,'busy','A hosted request is already pending.')
            permit=Permit(state,state.generation,self.identity,lambda:self.current_identity());state.active.append(permit);return permit
