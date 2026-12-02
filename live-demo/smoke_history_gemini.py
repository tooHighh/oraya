"""Explicit at-most-two Gemini text-only synthetic-evidence checks. No DB/images.
Only launch via run-gemini.ps1 -HistorySmokeTest after private free-tier confirmation.
"""
import argparse,json,time
from datetime import datetime,timezone
from gemini_visual import Settings,GeminiProvider,https_request,parse_json
from hosted_access import HostedAccess
from history_answering import HistoryRequest
from visual_answering import VisualError

EVIDENCE=[{'observation':'00000000-0000-0000-0000-000000000001','captured_at':'2026-11-26T10:00:00Z','received_at':'2026-11-26T10:00:01Z','ocr_status':'ok','text':'ROOM 204. Library book returns at reception.'},{'observation':'00000000-0000-0000-0000-000000000002','captured_at':'2026-11-26T10:00:02Z','received_at':'2026-11-26T10:00:03Z','ocr_status':'ok','text':'Lift out of order. Please use the stairs.'}]

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--confirm-free-tier',action='store_true');args=parser.parse_args()
 report={'status':'not_run','scope':'REAL text-only adapter on public synthetic OCR; not MySQL/browser/physical verification','text_requests':0,'image_requests':0,'results':[],'free_tier':'Confirmed privately by user in AI Studio; API metadata cannot verify billing/quota.','physical_tests':'pending'};permit=None
 try:
  if not args.confirm_free_tier:raise VisualError(400,'tier_confirmation','Confirm Free tier, available quota and no billing before this explicit test.')
  settings=Settings.from_environment()
  if not settings.configured:raise VisualError(503,'configuration_missing','Private Gemini configuration is missing; no request sent.')
  if settings.max_requests!=2 or settings.per_minute!=2:raise VisualError(400,'smoke_limits','Use the private HistorySmokeTest launcher with exactly two permitted requests.')
  provider=GeminiProvider(settings);access=HostedAccess(settings);on=access.control('synthetic-history-smoke',True,'Gemini');permit=access.permit('synthetic-history-smoke',on['generation'])
  code,raw=https_request('GET','/v1beta/models/'+settings.model,None,{'x-goog-api-key':settings.api_key},time.monotonic()+settings.timeout,permit.cancelled,permit)
  if code!=200:raise VisualError(503,'model_access','Configured model metadata was inaccessible. No inference or fallback attempted.')
  metadata=parse_json(raw)
  if not isinstance(metadata,dict) or 'generateContent' not in metadata.get('supportedGenerationMethods',[]):raise VisualError(503,'model_access','Configured model lacks verified generateContent access.')
  report['model']={'name':metadata.get('name'),'version':metadata.get('version')}
  for question,expected in [('What does the saved text say to use instead of the lift?','stairs'),('What color was the lift?','insufficient_evidence')]:
   report['text_requests']+=1;start=time.monotonic()
   result=provider.answer_history(HistoryRequest(question,EVIDENCE,'en',start+settings.timeout,permit.cancelled,permit))
   ids={r['observation'] for r in EVIDENCE};citations=result['citations']
   if len(set(citations))!=len(citations) or any(c not in ids for c in citations) or (result['status']=='answered' and not citations):raise VisualError(502,'history_citations','Returned references failed membership checks.')
   expected_behavior=(result['status']=='answered' and 'stairs' in result['answer'].lower()) if expected=='stairs' else result['status']=='insufficient_evidence' and not result['answer']
   report['results'].append({'question':question,'expected':expected,'actual':result,'latency_seconds':round(time.monotonic()-start,3),'basic_expected_behavior':expected_behavior})
  report['status']='succeeded' if all(r['basic_expected_behavior'] for r in report['results']) else 'evaluation_failed'
  report['limitation']='Two synthetic requests do not establish general accuracy; reference membership does not prove factual correctness.'
 except VisualError as exc:report.update(status='blocked',error_code=exc.code,error_message=exc.message)
 except Exception as exc:report.update(status='blocked',error_code='history_smoke_failed',exception_type=type(exc).__name__,error_message='Stopped without retry/fallback; do not share traceback or environment.')
 finally:
  if permit:permit.close()
 print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report['status']=='succeeded' else 2
if __name__=='__main__':raise SystemExit(main())
