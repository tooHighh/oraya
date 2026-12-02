"""Local browser harness: REAL adapter/consent, MOCK OpenAI HTTP, no live API."""
import json
import sys
import threading
from pathlib import Path
from unittest.mock import Mock,patch
from openai_visual import Settings
from server import make_server

def main():
    base=Path(__file__).parent
    with patch('openai_visual.http.client.HTTPSConnection',side_effect=AssertionError('LIVE API FORBIDDEN')):
        server=make_server('127.0.0.1',27443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],hosted_settings=Settings(True,'gpt-5.4-mini','OFFLINE_TEST_SECRET_SENTINEL'))
        def fake_http(body,headers,deadline,cancelled,permit):
            with permit.send_guard():
                payload=json.loads(body)
                assert payload['model']=='gpt-5.4-mini' and payload['store'] is False
                assert len(payload['input'][0]['content'])==2
            result={'status':'completed','usage':{'input_tokens':120,'output_tokens':15,'total_tokens':135},'output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':json.dumps({'status':'answered','answer':'<b>A fixture cup</b> & spoon','limitations':['Offline HTTP fixture, not real visual inference.'],'visual_observations':[]})}]}]}
            return 200,json.dumps(result).encode()
        server.visual.provider.transport=Mock(side_effect=fake_http)
        server.visual.provider.provenance={**server.visual.provider.provenance,'real_inference':False,'test_double':True}
        def stop():sys.stdin.readline();server.shutdown()
        threading.Thread(target=stop,daemon=True).start();print('Test ready',flush=True)
        try:server.serve_forever(poll_interval=.05)
        finally:server.server_close()
if __name__=='__main__':main()
