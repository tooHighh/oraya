"""Reproduce printed EN/FR OCR evidence using installed Arial and cached CPU models.
No downloads/network allowed; output is synthetic test material, never phone data.
"""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import socket
import sys
from datetime import datetime,timezone
from importlib.metadata import version
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parent

def main():
    sys.path.insert(0,str(ROOT.parent))
    from ocr_worker import check_cached_models
    from ocr_engine import OCREngine
    output=ROOT/'test-output'/'bilingual-ocr'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8])
    font_path=Path('C:/Windows/Fonts/arialbd.ttf')
    if not font_path.is_file():raise SystemExit('Required installed font missing: '+str(font_path))
    font=ImageFont.truetype(str(font_path),72)
    # Block outbound connections even if a dependency unexpectedly requests a model.
    def no_network(*args,**kwargs):raise RuntimeError('Network forbidden in cached OCR verification')
    socket.socket.connect=no_network
    socket.create_connection=no_network
    check_cached_models()
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):engine=OCREngine()
    assert not engine.details['initialization_includes_downloads']
    output.mkdir(parents=True)
    rec=engine._engine._load_rec_model()
    metadata=rec.session.session.get_modelmeta().custom_metadata_map
    # Report actual model character vocabulary if embedded, rather than a global model catalog.
    vocab=metadata.get('character','') or metadata.get('characters','')
    if not vocab:
        post=getattr(rec,'postprocess_op',None)
        vocab=''.join(getattr(post,'character',[]))
    report={'font':str(font_path),'font_sha256':hashlib.sha256(font_path.read_bytes()).hexdigest(),
            'packages':{name:version(name) for name in ('rapidocr','onnxruntime','Pillow')},
            'models':engine.details['models'],'initialization_seconds':engine.details['initialization_seconds'],
            'network_blocked':True,'downloads':False,'model_metadata_keys':list(metadata),
            'accent_vocabulary':{ch:ch in vocab for ch in 'éèêàçùœÉÈÊÀÇÙŒ'},'vocabulary_available':bool(vocab),'fixtures':[]}
    fixtures=[('en','ROOM 204'),('en','LIBRARY OPEN'),('fr','ENTRÉE'),('fr','SORTIE DE SECOURS'),('fr','CAFÉ OUVERT'),('fr','ÉCOLE À DROITE'),('fr','BIBLIOTHÈQUE'),('fr',"DÉFENSE D’ENTRER")]
    for i,(lang,text) in enumerate(fixtures):
        image=Image.new('RGB',(1100,260),'white');draw=ImageDraw.Draw(image)
        box=draw.textbbox((0,0),text,font=font)
        draw.text(((1100-(box[2]-box[0]))//2,90),text,font=font,fill='black')
        path=output/f'{i+1:02d}_{lang}.png';image.save(path)
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):result=engine.read_image(path)
        report['fixtures'].append({'language':lang,'image':path.name,'expected':text,'recognized':result['raw_text'],'status':result['status'],'inference_seconds':result['inference_seconds'],'error':result['error']})
    path=output/'results.json';path.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    print('RESULTS',path)
    for row in report['fixtures']:print(json.dumps(row,ensure_ascii=True))
    print('ACCENT_VOCABULARY',json.dumps(report['accent_vocabulary'],ensure_ascii=True))
    for model in report['models']:print('MODEL',model['name'],'configured_language',model['configured_language'],'CPU',model['session_providers'])
if __name__=='__main__':main()
