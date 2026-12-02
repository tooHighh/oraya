"""Shared bounded camera upload reader; image decoding happens in each service."""
import time
from live_ocr import LiveOCRError,MAX_UPLOAD

def camera_upload(handler,deadline):
    mime=handler.headers.get('Content-Type','').split(';')[0].strip().lower()
    if mime not in ('image/jpeg','image/png'):raise LiveOCRError(415,'image_format','Send a JPEG or PNG camera snapshot.')
    try:length=int(handler.headers.get('Content-Length','0'))
    except ValueError:length=0
    if handler.headers.get('Transfer-Encoding') or not 0<length<=MAX_UPLOAD:raise LiveOCRError(413,'upload_limit','Send one snapshot no larger than 2 MiB.')
    def read():
        until=min(deadline,time.monotonic()+8);data=bytearray()
        while len(data)<length:
            remaining=until-time.monotonic()
            if remaining<=0:raise LiveOCRError(408,'upload_timeout','Snapshot upload timed out. Check Wi-Fi and try again.')
            handler.connection.settimeout(remaining);chunk=handler.rfile.read1(min(65536,length-len(data)))
            if not chunk:raise LiveOCRError(400,'incomplete_upload','Snapshot upload was incomplete. Try again.')
            data.extend(chunk)
        return bytes(data)
    return mime,read
