"""Pure semantic contracts. No models, credentials, database or network access."""
import hashlib,json,math,struct
from dataclasses import dataclass

MAX_TEXT=16384
MAX_CHUNKS=128
CHUNK_CHARS=320
OVERLAP=32
BATCH=8
PAGE=10

class SemanticError(Exception):
 def __init__(self,code='semantic_unavailable',message='Semantic search is unavailable. Literal search is unchanged.',status=503):
  self.code,self.message,self.status=code,message,status;super().__init__(message)

def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()

@dataclass(frozen=True)
class ModelIdentity:
 identifier:str
 revision:str
 dimension:int
 artifact_sha256:str
 runtime:str
 test_double:bool=False
 normalization:str='l2'
 pipeline:str='token-fit-char320-overlap32-v1;mean-pool-mask;query-unit-mean-v1'
 def __post_init__(self):
  if not self.identifier or len(self.identifier)>200 or not self.revision or len(self.revision)>128 or type(self.dimension) is not int or not 1<=self.dimension<=1024 or self.normalization!='l2' or len(self.artifact_sha256)!=64:raise SemanticError('semantic_model','Invalid embedding identity.')
 @property
 def data(self):return dict(self.__dict__)
 @property
 def key(self):return sha(canonical(self.data))

def normalized(vector,dimension):
 if len(vector)!=dimension or any(type(x) not in (int,float) or not math.isfinite(x) for x in vector):raise SemanticError('semantic_vector','Invalid embedding vector.')
 norm=math.sqrt(sum(x*x for x in vector))
 if not math.isfinite(norm) or norm<=1e-12:raise SemanticError('semantic_vector','Embedding vector has no usable norm.')
 return [float(x/norm) for x in vector]

def ranges(text,fits=lambda value:True):
 if not isinstance(text,str) or len(text.encode('utf-8'))>MAX_TEXT:raise SemanticError('semantic_text','Saved OCR exceeds embedding limits.',400)
 if not text.strip():return []
 result=[];start=0
 while start<len(text):
  end=min(len(text),start+CHUNK_CHARS)
  while end>start and not fits(text[start:end]):end=start+(end-start)//2
  if end<=start:raise SemanticError('semantic_chunk','A text unit exceeds the model token budget.')
  if len(result)>=MAX_CHUNKS:raise SemanticError('semantic_chunk','Saved OCR exceeds the 128-chunk budget; index is incomplete.')
  result.append([start,end])
  if end==len(text):break
  start=max(start+1,end-min(OVERLAP,(end-start)//4))
 return result

def validate_ranges(text,spans):
 if not isinstance(spans,list) or not 1<=len(spans)<=MAX_CHUNKS:raise SemanticError('semantic_chunk','Invalid embedding chunks.')
 reached=0;previous=-1
 for pair in spans:
  if not isinstance(pair,list) or len(pair)!=2 or any(type(x) is not int for x in pair):raise SemanticError('semantic_chunk','Invalid embedding chunk offsets.')
  a,b=pair
  if not 0<=a<b<=len(text) or a>reached or a<=previous or b-a>CHUNK_CHARS:raise SemanticError('semantic_chunk','Chunks omit or duplicate an invalid range.')
  reached=max(reached,b);previous=a
 if reached!=len(text):raise SemanticError('semantic_chunk','Chunks do not cover the original OCR text.')
 return spans

def pack(vectors,dimension):
 values=[x for v in vectors for x in normalized(v,dimension)]
 return struct.pack('<'+'f'*len(values),*values)
def unpack(data,count,dimension):
 if type(count) is not int or not 1<=count<=MAX_CHUNKS or len(data)!=count*dimension*4:raise SemanticError('semantic_vector','Stored vector size/model mismatch.')
 values=struct.unpack('<'+'f'*(count*dimension),data)
 return [normalized(values[i*dimension:(i+1)*dimension],dimension) for i in range(count)]
