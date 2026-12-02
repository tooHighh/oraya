"""Explicit public-model download ONLY. No hosted inference, key lookup or remote code.
Pins one reviewed publisher revision/export; preserves existing nonmatching files.
"""
import hashlib,json,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
REPO='sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
REVISION='e8f8c211226b894fcb81acc59f3b34ba3efd5f42'
ARTIFACT='onnx/model_quint8_avx2.onnx'
FILES=[ARTIFACT,'tokenizer.json','config.json','tokenizer_config.json','sentence_bert_config.json','1_Pooling/config.json','README.md']
def main():
 directory=ROOT/'models/semantic';directory.mkdir(parents=True,exist_ok=True)
 url='https://huggingface.co/api/models/'+REPO+'/revision/'+REVISION+'?blobs=true'
 with urllib.request.urlopen(url,timeout=30) as response:metadata=json.load(response)
 if metadata['sha']!=REVISION or metadata.get('cardData',{}).get('license')!='apache-2.0':raise ValueError('Publisher revision/license changed; stop for review.')
 entries={f['rfilename']:f for f in metadata['siblings']};record=[]
 for name in FILES:
  entry=entries[name];size=entry['size'];expected=entry.get('lfs',{}).get('sha256');target=directory/name
  if not 0<size<=150*1024**2:raise ValueError('Unexpected artifact size; stop for review.')
  if not target.exists():
   target.parent.mkdir(parents=True,exist_ok=True);part=target.with_suffix(target.suffix+'.part')
   if part.exists():raise ValueError('Partial file exists; inspect before retrying.')
   with urllib.request.urlopen('https://huggingface.co/'+REPO+'/resolve/'+REVISION+'/'+name,timeout=60) as response,part.open('xb') as stream:
    count=0
    while block:=response.read(1024*1024):
     count+=len(block)
     if count>size:raise ValueError('Download exceeds declared size.')
     stream.write(block)
   if count!=size:raise ValueError('Incomplete download.')
   with part.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
   if expected and digest!=expected:raise ValueError('Publisher artifact checksum mismatch.')
   part.rename(target)
  with target.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
  if target.stat().st_size!=size or (expected and digest!=expected):raise ValueError('Existing artifact does not match; preserved without overwriting.')
  record.append({'file':name,'bytes':size,'sha256':digest,'publisher_lfs_sha256':expected});print('Cached:',name,size,'bytes',flush=True)
 output={'identifier':REPO,'revision':REVISION,'license':'apache-2.0','artifact':ARTIFACT,'files':record,'total_bytes':sum(f['bytes'] for f in record),'source':'Public pinned publisher repository; no inference service or credentials.'}
 target=directory/'download_manifest.json'
 if target.exists() and json.loads(target.read_text(encoding='utf-8'))!=output:raise ValueError('Existing download manifest differs; preserved.')
 if not target.exists():target.write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8')
 print('Total local model artifacts:',output['total_bytes'],'bytes',flush=True)
if __name__=='__main__':main()
