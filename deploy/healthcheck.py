from urllib.request import urlopen

with urlopen("http://127.0.0.1:8080/health", timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
    if b'"status": "ok"' not in response.read(4096):
        raise SystemExit(1)
