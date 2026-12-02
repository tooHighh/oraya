"""REAL cached local bilingual evaluation. Fixed public fixtures only; no DB/network.
Scores/ranks are written only for this public evaluation, never application queries.
"""
import argparse,hashlib,json,math,statistics,subprocess,sys,time
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from semantic_backend import LocalEmbeddingBackend
from semantic_contract import BATCH,normalized,validate_ranges
from semantic_worker import deny_network
ROOT=Path(__file__).resolve().parent.parent

def embed(backend,text):
 spans=backend.prepare(text);validate_ranges(text,spans);vectors=[]
 for i in range(0,len(spans),BATCH):vectors.extend(backend.embed([text[a:b] for a,b in spans[i:i+BATCH]]))
 return vectors

def memory(pid):
 if sys.platform!='win32':return {'unavailable':'Windows process counters not available.'}
 try:
  cmd='Get-Process -Id '+str(int(pid))+' | Select-Object WorkingSet64,PeakWorkingSet64,PrivateMemorySize64 | ConvertTo-Json -Compress'
  raw=subprocess.run(['powershell.exe','-NoProfile','-Command',cmd],capture_output=True,text=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
  return json.loads(raw.stdout)
 except Exception:return {'unavailable':'Process memory counter could not be sampled.'}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture',type=Path,default=Path(__file__).with_name('semantic_eval_fixture.json'));args=p.parse_args()
 sys.stdout.reconfigure(encoding='utf-8');raw=args.fixture.read_bytes();fixture=json.loads(raw.decode('utf-8-sig'))
 # No network is required in this parent or the model worker. These hooks deny
 # Python DNS/socket calls; this is not an OS firewall/native packet capture.
 sys.addaudithook(deny_network)
 backend=LocalEmbeddingBackend()
 report={'real_model_evaluation':False,'fixture_sha256':hashlib.sha256(raw).hexdigest(),'fixture_version':fixture['version'],'network_policy':'Python socket/DNS operations denied in evaluator and worker; no system settings changed.','persistence':'Public fixed-fixture evaluation only; no real MySQL or application query storage.'}
 try:
  if not backend.describe()['available']:raise RuntimeError('Local backend unavailable')
  started=time.perf_counter();backend.prepare('');report['initialization_seconds']=time.perf_counter()-started;pid=backend.worker_pid
  model=backend.identity
  if model.test_double:raise RuntimeError('Test doubles are not real model evaluation')
  report['model']=model.data;report['worker_pid']=pid;report['controller_pid']=backend.process.pid;report['memory_after_initialization']=memory(pid)
  observations={};started=time.perf_counter()
  # Keep each native model call <= eight bounded chunks.
  for row in fixture['observations']:observations[row['id']]={'text':row['text'],'vectors':embed(backend,row['text'])}
  report['corpus_embedding_seconds']=time.perf_counter()-started;results=[]
  for item in fixture['queries']:
   started=time.perf_counter();pieces=embed(backend,item['text']);q=normalized([sum(v[i] for v in pieces)/len(pieces) for i in range(model.dimension)],model.dimension)
   ranked=[{'observation':key,'text':row['text'],'similarity':max(sum(a*b for a,b in zip(q,v)) for v in row['vectors'])} for key,row in observations.items()];ranked.sort(key=lambda row:(-row['similarity'],row['observation']))
   seconds=time.perf_counter()-started;relevant=set(item['relevant']);results.append({**item,'top3':ranked[:3],'top1_hit':ranked[0]['observation'] in relevant if item['scored'] else None,'top3_hit':bool({v['observation'] for v in ranked[:3]}&relevant) if item['scored'] else None,'warm_query_seconds':seconds})
  scored=[r for r in results if r['scored']];timings=[r['warm_query_seconds'] for r in results]
  report.update(real_model_evaluation=True,status='evaluated',results=results,metrics={'scored_queries':len(scored),'top1_hits':sum(r['top1_hit'] for r in scored),'top3_hits':sum(r['top3_hit'] for r in scored),'top1_fraction':sum(r['top1_hit'] for r in scored)/len(scored),'top3_fraction':sum(r['top3_hit'] for r in scored)/len(scored),'excluded':'Ambiguous/unrelated cases are reported, not assigned a false single ground truth. No rejection threshold.'},warm_query_seconds={'median':statistics.median(timings),'min':min(timings),'max':max(timings),'p95_nearest_rank':sorted(timings)[math.ceil(.95*len(timings))-1]},worker_reused=backend.worker_pid==pid,memory_after_queries=memory(pid),backend=backend.describe())
  # A fresh child must initialize and reproduce a vector with the same local files
  # under network denial, without leaving two copies loaded simultaneously.
  reference=embed(backend,'Bonjour, entrée réservée au personnel.')[0];backend.close();started=time.perf_counter();fresh=LocalEmbeddingBackend()
  try:
   second=embed(fresh,'Bonjour, entrée réservée au personnel.')[0]
   report['offline_fresh_cache_check']={'seconds':time.perf_counter()-started,'cosine_to_previous':sum(a*b for a,b in zip(reference,second)),'model_key_unchanged':fresh.identity.key==model.key,'network_policy':fresh.describe()['network_policy']}
  finally:fresh.close()
 except Exception as exc:report.update(status='failed',error_code=getattr(exc,'code',type(exc).__name__),reason='Real local evaluation failed; no test-vector or hosted fallback used.')
 finally:backend.close()
 folder=ROOT/'output/semantic_evaluation'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')+'_'+uuid4().hex[:8]);folder.mkdir(parents=True);target=folder/'results.json';target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps({'status':report['status'],'report':str(target),'initialization_seconds':report.get('initialization_seconds'),'metrics':report.get('metrics'),'warm_query_seconds':report.get('warm_query_seconds'),'error_code':report.get('error_code')},ensure_ascii=False,indent=2));return 0 if report.get('status')=='evaluated' else 2
if __name__=='__main__':raise SystemExit(main())
