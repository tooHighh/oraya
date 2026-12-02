"""Private persistent local ONNX embedding worker. Never downloads; stdio only."""
import contextlib,hashlib,json,sys,os
from pathlib import Path
from semantic_contract import ModelIdentity,SemanticError,ranges,BATCH,normalized

def deny_network(event,args):
 if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind'):raise PermissionError('Embedding worker is local-only; Python networking is disabled.')

def main():
 sys.addaudithook(deny_network)
 sys.stdin.reconfigure(encoding="utf-8");sys.stdout.reconfigure(encoding="utf-8")
 protocol=sys.stdout
 def reply(data):protocol.write(json.dumps(data,ensure_ascii=False,allow_nan=False)+'\n');protocol.flush()
 try:
  with contextlib.redirect_stdout(sys.stderr):
   import importlib.metadata as metadata
   import numpy as np
   import onnx
   import onnxruntime as ort
   from tokenizers import Tokenizer
   directory=Path(sys.argv[1]).resolve();manifest=json.loads((directory/'model.json').read_text(encoding='utf-8'))
   for field in ('onnx_file','tokenizer_file'):
    path=(directory/manifest[field]).resolve()
    if not path.is_relative_to(directory) or not path.is_file() or path.stat().st_size>1024**3:raise ValueError('artifact')
    with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
    if actual!=manifest[field+'_sha256']:raise ValueError('artifact checksum')
   graph=onnx.load(str(directory/manifest['onnx_file']),load_external_data=False)
   if any(t.external_data for t in graph.graph.initializer):raise ValueError('external tensors are not supported')
   del graph
   versions={name:metadata.version(name) for name in ('numpy','onnx','onnxruntime','tokenizers')}
   if versions!=manifest['runtime_versions']:raise ValueError('runtime mismatch')
   artifact=hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest()
   identity=ModelIdentity(manifest['identifier'],manifest['revision'],int(manifest['dimension']),artifact,json.dumps(versions,sort_keys=True),pipeline='token-fit-char320-overlap32-v1;pool='+manifest['output_kind']+';query-unit-mean-v1')
   tokenizer=Tokenizer.from_file(str(directory/manifest['tokenizer_file']));tokenizer.no_truncation()
   pad=int(manifest['pad_id'])
   if tokenizer.padding is not None and tokenizer.padding['pad_id']!=pad:raise ValueError('tokenizer padding mismatch')
   tokenizer.enable_padding(pad_id=pad,pad_token=tokenizer.id_to_token(pad))
   options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1;options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
   session=ort.InferenceSession(str(directory/manifest['onnx_file']),sess_options=options,providers=['CPUExecutionProvider'])
   inputs={v.name for v in session.get_inputs()}
   if not {'input_ids','attention_mask'}<=inputs or not inputs<={'input_ids','attention_mask','token_type_ids'}:raise ValueError('unsupported inputs')
   output=manifest['output_name'];kind=manifest['output_kind'];maximum=int(manifest['max_tokens'])
   if not 8<=maximum<=512 or kind not in ('tokens','sentence'):raise ValueError('model contract')
   metadata_output=next(v for v in session.get_outputs() if v.name==output)
   if len(metadata_output.shape)!=(3 if kind=='tokens' else 2) or metadata_output.shape[-1]!=identity.dimension:raise ValueError('model output contract')
  reply({'kind':'ready','identity':identity.data,'network_policy':'python_socket_denied','worker_pid':os.getpid()})
  for line in sys.stdin:
   try:
    if len(line.encode('utf-8'))>150000:raise ValueError('request bound')
    request=json.loads(line)
    with contextlib.redirect_stdout(sys.stderr):
     if request['op']=='prepare':
      tokenizer.no_padding();result=ranges(request['text'],lambda value:len(tokenizer.encode(value).ids)<=maximum)
      tokenizer.enable_padding(pad_id=pad,pad_token=tokenizer.id_to_token(pad));reply({'ranges':result});continue
     texts=request['texts']
     if request['op']!='embed' or not isinstance(texts,list) or not 1<=len(texts)<=BATCH or any(not isinstance(t,str) or len(t)>320 for t in texts):raise ValueError('batch bound')
     tokens=tokenizer.encode_batch(texts)
     if any(len(t.ids)>maximum for t in tokens):raise ValueError('token bound; no silent truncation')
     arrays={'input_ids':np.asarray([t.ids for t in tokens],dtype=np.int64),'attention_mask':np.asarray([t.attention_mask for t in tokens],dtype=np.int64),'token_type_ids':np.asarray([t.type_ids for t in tokens],dtype=np.int64)}
     values=session.run([output],{k:arrays[k] for k in inputs})[0]
     if kind=='tokens':
      mask=arrays['attention_mask'][...,None];values=(values*mask).sum(axis=1)/mask.sum(axis=1).clip(min=1)
     if values.shape!=(len(texts),identity.dimension):raise ValueError('output shape')
     vectors=[normalized(v.tolist(),identity.dimension) for v in values]
    reply({'vectors':vectors})
   except Exception:reply({'error':'Local embedding operation failed; no content logged.'})
 except Exception:reply({'error':'Local embedding backend is unavailable. Check dependencies, manifest and cached artifacts.'})
if __name__=='__main__':main()
