"""Bounded local-only embedding bridge. No HTTP client or fallback embeddings."""
import json,os,queue,subprocess,threading
from pathlib import Path
from semantic_contract import ModelIdentity,SemanticError,normalized
ROOT=Path(__file__).resolve().parent.parent
class LocalEmbeddingBackend:
 def __init__(self,python=None,directory=None):
  self.python=Path(python or os.environ.get('ORAYA_EMBED_PYTHON',ROOT/'.venv-embed/Scripts/python.exe'))
  self.directory=Path(directory or os.environ.get('ORAYA_EMBED_MODEL_DIR',ROOT/'models/semantic')).resolve()
  self.process=None;self.identity=None;self.inference_verified=False;self.network_policy=None;self.worker_pid=None;self.error=None;self.lock=threading.Lock();self.replies=None
 def describe(self):
  allowed=self.directory.is_relative_to((ROOT/'models').resolve())
  configured=allowed and self.python.is_file() and (self.directory/'model.json').is_file()
  return {'available':configured and self.error is None,'initialized':self.identity is not None,'real_model_verified':self.inference_verified,'verification_scope':'Local vector inference only, not general relevance quality.','network_policy':self.network_policy,'test_double':False,'identity':self.identity.data if self.identity else None,'reason':self.error or (None if configured else 'semantic_backend_missing')}
 def read(self,process,replies):
  try:
   while True:
    line=process.stdout.readline(1024*1024+1)
    if not line or len(line)>1024*1024:raise ValueError()
    replies.put_nowait(json.loads(line))
  except Exception:
   try:replies.put_nowait({'error':'worker ended'})
   except queue.Full:pass
 def receive(self):
  try:reply=self.replies.get(timeout=15)
  except queue.Empty:self.close_worker();self.error='semantic_timeout';raise SemanticError('semantic_timeout','Local embeddings timed out. Literal search is unchanged.') from None
  if not isinstance(reply,dict) or 'error' in reply:
   self.close_worker();self.error='semantic_backend_failed';raise SemanticError('semantic_backend_failed','Local embeddings failed. Check the local model setup; literal search is unchanged.')
  return reply
 def ensure(self):
  if not self.describe()['available']:raise SemanticError('semantic_unavailable','No usable local embedding backend is configured. Literal search remains available.')
  if self.process is None:
   self.replies=queue.Queue(maxsize=2)
   try:self.process=subprocess.Popen([str(self.python),'-B','-u',str(ROOT/'live-demo/semantic_worker.py'),str(self.directory)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   except OSError:self.error='semantic_backend_failed';raise SemanticError() from None
   threading.Thread(target=self.read,args=(self.process,self.replies),daemon=True).start();ready=self.receive()
   if ready.get('kind')!='ready':raise SemanticError()
   self.identity=ModelIdentity(**ready['identity']);self.network_policy=ready.get('network_policy');self.worker_pid=ready.get('worker_pid')
  return self.identity
 def call(self,payload):
  if not self.lock.acquire(False):raise SemanticError('semantic_busy','Embeddings are busy. Try again after camera/OCR work finishes.',429)
  try:
   self.ensure();self.process.stdin.write((json.dumps(payload,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8'));self.process.stdin.flush();return self.receive()
  except (OSError,ValueError,TypeError):self.close_worker();self.error='semantic_backend_failed';raise SemanticError() from None
  finally:self.lock.release()
 def prepare(self,text):return self.call({'op':'prepare','text':text})['ranges']
 def embed(self,texts):
  values=self.call({'op':'embed','texts':texts})['vectors']
  if len(values)!=len(texts):raise SemanticError('semantic_vector','Embedding batch is incomplete.')
  vectors=[normalized(v,self.identity.dimension) for v in values]
  self.inference_verified=not self.identity.test_double;return vectors
 def close_worker(self):
  p=self.process;self.process=None;self.identity=None;self.inference_verified=False;self.worker_pid=None
  if p:
   if p.poll() is None:
    p.terminate()
    try:p.wait(2)
    except subprocess.TimeoutExpired:p.kill();p.wait(2)
   p.stdin.close();p.stdout.close()
 def close(self):self.close_worker()
