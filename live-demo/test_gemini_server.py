"""Local browser harness: REAL adapter/consent, MOCK Gemini HTTP, no live API."""
import json
import sys
import threading
from pathlib import Path
from unittest.mock import Mock,patch
from gemini_visual import Settings
from server import make_server

def main():
    base=Path(__file__).parent
    with patch('openai_visual.http.client.HTTPSConnection',side_effect=AssertionError('LIVE API FORBIDDEN')):
        server=make_server('127.0.0.1',35443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],hosted_settings=Settings(True,'gemini-3.5-flash-lite','OFFLINE_TEST_SECRET_SENTINEL',per_minute=6,max_requests=10))
        def fake_http(method,path,body,headers,deadline,cancelled,permit):
            with permit.send_guard():
                payload=json.loads(body)
                assert path=='/v1beta/models/gemini-3.5-flash-lite:generateContent'
                assert len(payload['contents'][0]['parts'])==2
            result={'usageMetadata':{'promptTokenCount':120,'candidatesTokenCount':15,'totalTokenCount':135},'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps({'status':'answered','answer':'<b>A fixture cup</b> & spoon','limitations':['Offline Gemini HTTP fixture, not real inference.'],'visual_observations':[]})}]}}]}
            return 200,json.dumps(result).encode()
        server.visual.provider.transport=Mock(side_effect=fake_http)
        server.visual.provider.provenance={**server.visual.provider.provenance,'real_inference':False,'test_double':True}
        def stop():sys.stdin.readline();server.shutdown()
        threading.Thread(target=stop,daemon=True).start();print('Test ready',flush=True)
        try:server.serve_forever(poll_interval=.05)
        finally:server.server_close()
if __name__=='__main__':main()


