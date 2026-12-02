"""Isolated browser-test harness: SQL/OCR doubles, real HTTPS, temporary files only."""
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import Mock
from live_memory import MemoryManager,MySQLMemoryStore
from test_live_memory import FakeConnection,result
from server import make_server

def main():
    with tempfile.TemporaryDirectory(prefix='oraya_recovery_browser_') as folder:
        base=Path(__file__).parent
        engine=Mock();engine.execute.side_effect=lambda body,kind,deadline:(body() and result())
        memory=MemoryManager(MySQLMemoryStore(FakeConnection(),Path(folder)/'data/live_memory'))
        server=make_server('127.0.0.1',24443,'127.0.0.1',base/'certs/server.pem',base/'certs/server-key.pem',sys.argv[1],ocr_service=engine,memory_service=memory)
        def stop():
            sys.stdin.readline();server.shutdown()
        threading.Thread(target=stop,daemon=True).start()
        print('Test ready',flush=True)
        try:server.serve_forever(poll_interval=.05)
        finally:server.server_close()
if __name__=='__main__':main()
