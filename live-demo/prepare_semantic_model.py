"""Later local-only artifact registration. Does not download or install anything.
Run only after trusted model artifacts/dependencies are supplied under models/.
"""
import argparse,hashlib,importlib.metadata,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',required=True,type=Path);p.add_argument('--identifier',required=True);p.add_argument('--revision',required=True);p.add_argument('--onnx-file',default='model.onnx');p.add_argument('--tokenizer-file',default='tokenizer.json');p.add_argument('--dimension',default=384,type=int);p.add_argument('--max-tokens',default=128,type=int);p.add_argument('--pad-id',required=True,type=int);p.add_argument('--output-name',default='last_hidden_state');p.add_argument('--output-kind',choices=('tokens','sentence'),default='tokens');args=p.parse_args()
 directory=args.directory.resolve()
 if not directory.is_relative_to((ROOT/'models').resolve()):p.error('Use a model directory within E:/Oraya/models.')
 manifest={'identifier':args.identifier,'revision':args.revision,'dimension':args.dimension,'max_tokens':args.max_tokens,'pad_id':args.pad_id,'output_name':args.output_name,'output_kind':args.output_kind,'onnx_file':args.onnx_file,'tokenizer_file':args.tokenizer_file}
 try:
  for key in ('onnx_file','tokenizer_file'):
   path=(directory/manifest[key]).resolve()
   if not path.is_relative_to(directory) or not path.is_file() or path.stat().st_size>1024**3:raise ValueError('Required bounded local artifact is missing or unsafe.')
   with path.open('rb') as stream:manifest[key+'_sha256']=hashlib.file_digest(stream,'sha256').hexdigest()
  import onnx,onnxruntime as ort
  from tokenizers import Tokenizer
  graph=onnx.load(str(directory/args.onnx_file),load_external_data=False)
  if any(v.external_data for v in graph.graph.initializer):raise ValueError('Supply a self-contained ONNX model; external tensor files are not supported.')
  del graph
  tok=Tokenizer.from_file(str(directory/args.tokenizer_file))
  if tok.id_to_token(args.pad_id) is None:raise ValueError('Padding token ID is not in the tokenizer.')
  if tok.padding is not None and tok.padding['pad_id']!=args.pad_id:raise ValueError('Use the tokenizer padding ID, not an inconsistent transformer config default.')
  options=ort.SessionOptions();options.intra_op_num_threads=1;options.inter_op_num_threads=1;options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
  session=ort.InferenceSession(str(directory/args.onnx_file),sess_options=options,providers=['CPUExecutionProvider'])
  inputs={v.name for v in session.get_inputs()};output=next(v for v in session.get_outputs() if v.name==args.output_name)
  if not {'input_ids','attention_mask'}<=inputs or not inputs<={'input_ids','attention_mask','token_type_ids'}:raise ValueError('Unsupported ONNX inputs.')
  if len(output.shape)!=(3 if args.output_kind=='tokens' else 2) or output.shape[-1]!=args.dimension or not 1<=args.dimension<=1024 or not 8<=args.max_tokens<=512:raise ValueError('Output dimension/kind or token budget does not match.')
  manifest['runtime_versions']={name:importlib.metadata.version(name) for name in ('numpy','onnx','onnxruntime','tokenizers')}
  target=directory/'model.json'
  if target.exists():p.error('model.json already exists. Preserve it; use a new artifact directory/version.')
  target.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print('Local artifact manifest registered; real bilingual retrieval still requires evaluation.')
 except Exception:p.error('Artifact registration failed. Verify installed dependencies, local files, tensor/input/output contract and chosen model revision. No model downloaded.')
if __name__=='__main__':main()
