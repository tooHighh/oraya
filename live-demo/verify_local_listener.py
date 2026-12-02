"""Verify the existing HTTPS listener before the launcher may replace it."""

import argparse
import ipaddress
import json
import ssl
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener


def verify(host, certificate, room_file):
    address = ipaddress.IPv4Address(host)
    if not address.is_private:
        return False
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca = certificate.read_bytes()
    context.load_verify_locations(cadata=ca.decode("ascii") if ca.startswith(b"-----BEGIN") else ca)
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context))
    origin = f"https://{address}:8443"
    with opener.open(origin + "/health", timeout=5) as response:
        if response.status != 200 or json.loads(response.read(4096)).get("status") != "ok":
            return False
    token = room_file.read_text(encoding="ascii").strip()
    # Authorization is checked before role validation. This probe never joins a room.
    request = Request(
        origin + "/api/join",
        data=b'{"role":"launcher-check"}',
        headers={
            "X-Oraya-Native": "react-native",
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
    )
    try:
        with opener.open(request, timeout=5):
            return False
    except HTTPError as response:
        with response:
            return response.code == 400 and json.loads(response.read(4096)) == {"error": "Unknown role."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--cert-dir", required=True, type=Path)
    parser.add_argument("--room-file", required=True, type=Path)
    args = parser.parse_args()
    try:
        verified = verify(args.host, args.cert_dir / "oraya-local-ca.crt", args.room_file)
    except (OSError, ValueError, AttributeError):
        verified = False
    if not verified:
        print("The existing Oraya listener could not be authenticated.")
        return 2
    print("The existing listener passed the Oraya TLS and pairing checks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
