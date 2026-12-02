"""Explicit one-shot local Gemini smoke test. No live request on import/help.
Run only from run-gemini.ps1 after checking AI Studio Free tier/model quota.
"""
import argparse,hashlib,io,json,os,sys,time
from dataclasses import replace
from datetime import datetime,timezone
from uuid import uuid4
from PIL import Image,ImageDraw
from gemini_visual import Settings,GeminiProvider,https_request,parse_json,DEFAULT_MODEL,ConfigurationError
from hosted_access import HostedAccess
from visual_answering import VisualService,VisualError

def fixture():
 image=Image.new('RGB',(600,360),'white');draw=ImageDraw.Draw(image)
 draw.ellipse((70,90,250,270),fill=(230,0,0));draw.rectangle((350,90,530,270),fill=(0,70,230))
 data=io.BytesIO();image.save(data,'PNG');return data.getvalue()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--confirm-free-tier',action='store_true');p.add_argument('--check-configuration',action='store_true');a=p.parse_args()
 if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
 report={'stage':'configuration','real_inference':'not_run','image_requests':0,'model':None,'expected':'One red circle on the left and one blue square on the right, on white.','free_tier':'User must verify in AI Studio; the model endpoint cannot verify billing tier/quota.','physical_tests':'pending'}
 permit=None;service=None
 try:
  if not a.confirm_free_tier:raise VisualError(400,'tier_confirmation','Confirm AI Studio Free tier, no billing, and available quota for the configured model before running.')
  settings=Settings.from_environment();report['model']=settings.model
  if not settings.configured:raise VisualError(503,'configuration_missing','Gemini is disabled or its private process key is missing.')
  if a.check_configuration:
   report.update(configuration='valid',network_requests=0);print(json.dumps(report,ensure_ascii=False,indent=2));return 0
  report['stage']='model_lookup'
  settings=replace(settings,max_requests=1,per_minute=1,max_output_tokens=512)
  access=HostedAccess(settings);on=access.control('local-explicit-smoke',True,'Gemini');permit=access.permit('local-explicit-smoke',on['generation'])
  # Metadata GET is not inference. It proves model lookup/generateContent support,
  # not image quality, available free quota or an account-wide no-charge guarantee.
  code,raw=https_request('GET','/v1beta/models/'+settings.model,None,{'x-goog-api-key':settings.api_key},time.monotonic()+settings.timeout,permit.cancelled,permit)
  if code!=200:raise VisualError(502,'model_access','Configured model lookup failed (HTTP '+str(code)+'). Check AI Studio/key locally. No image request or fallback was made.')
  metadata=parse_json(raw)
  if not isinstance(metadata,dict) or metadata.get('name')!='models/'+settings.model or 'generateContent' not in metadata.get('supportedGenerationMethods',[]):raise VisualError(502,'model_capability','This key/model did not advertise generateContent. No inference or fallback was attempted.')
  report['model_metadata']={'name':metadata['name'],'version':metadata.get('version'),'generateContent':True}
  report['stage']='image_answer'
  image=fixture();provider=GeminiProvider(settings)
  native=provider.transport
  def counted(*args):report['image_requests']+=1;return native(*args)
  provider.transport=counted;service=VisualService(provider,allow_external=True);started=time.monotonic()
  try:r=service.execute(lambda:image,'image/png','What shapes and colors are in this image?',str(uuid4()),datetime.now(timezone.utc).isoformat(),started+settings.timeout,authorize_send=permit)
  finally:report['latency_seconds']=round(time.monotonic()-started,3)
  report.update(real_inference='succeeded' if r['status']=='answered' else r['status'],answer=r['answer'],limitations=r['limitations'],usage=r.get('usage',{}),provenance=r['provenance'])
  answer=r['answer'].lower();report['basic_expected_words_present']=all(word in answer for word in ('red','circle','blue','square')) if r['status']=='answered' else False
  report['assessment']='Check the actual answer against expected contents. This word check and one image do not establish general accuracy.'
 except ConfigurationError as e:report.update(error_code=e.code,error_message=str(e))
 except VisualError as e:report.update(error_code=e.code,error_message=e.message)
 except Exception as e:report.update(exception_type=type(e).__name__,error_code='smoke_failed',error_message='Smoke test failed. No retry or alternate model was attempted. Do not send a traceback or environment dump.')
 finally:
  if permit:permit.close()
  if service:service.close()
 print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report['real_inference']=='succeeded' else 2
if __name__=='__main__':raise SystemExit(main())
