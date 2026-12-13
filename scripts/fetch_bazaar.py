"""Download the full CDP Bazaar discovery listing (public, unauthenticated).

Output: data/raw/bazaar/page_<offset>.json
"""
import json
import pathlib
import sys
import time
import urllib.request

root = pathlib.Path(sys.argv[1])
out = root / "data/raw/bazaar"
out.mkdir(parents=True, exist_ok=True)
BASE = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/resources"
LIMIT = 1000
offset = 0
total = None
while total is None or offset < total:
    path = out / f"page_{offset:06d}.json"
    if not path.exists():
        for attempt in range(6):
            try:
                req = urllib.request.Request(
                    f"{BASE}?limit={LIMIT}&offset={offset}",
                    headers={"User-Agent": "x402-measurement/0.1"},
                )
                body = urllib.request.urlopen(req, timeout=60).read()
                json.loads(body)
                path.write_bytes(body)
                break
            except Exception as e:  # noqa: BLE001
                print("retry", offset, e, flush=True)
                time.sleep(3 * (attempt + 1))
        else:
            raise SystemExit(f"failed at offset {offset}")
        time.sleep(0.5)
    d = json.loads(path.read_text())
    total = d["pagination"]["total"]
    if not d["items"]:
        break
    offset += LIMIT
print("pages:", len(list(out.glob("page_*.json"))), "total reported:", total)
