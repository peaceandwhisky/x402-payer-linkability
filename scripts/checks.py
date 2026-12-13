"""Robustness checks requested by the independent review.

1. Permit2 settlement volume: logs emitted by the x402 Permit2 proxies over a block range.
2. Log completeness: re-fetch a random sample of cached chunks from a different provider,
   in 100-block sub-ranges, and compare the set of (tx, logIndex).

Usage: checks.py <root> <start_block> <end_block> [sample_size]
"""
import json
import pathlib
import random
import sys
import time
import urllib.request

root = pathlib.Path(sys.argv[1])
START, END = int(sys.argv[2]), int(sys.argv[3])
SAMPLE = int(sys.argv[4]) if len(sys.argv) > 4 else 12
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
T_AUTH = "0x98de503528ee59b575ef0c0a2576a82497bfc029a5685b209e9ec333479b10a5"
PROXIES = {
    "exact_permit2": "0x402085c248EeA27D92E8b30b2C58ed07f9E20001",
    "upto_permit2": "0x4020A4f3b7b90ccA423B9fabCc0CE57C6C240002",
}


def logs(url, flt):
    for i in range(6):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [flt]}).encode(),
                headers={"content-type": "application/json", "User-Agent": "x402-measurement/0.1"},
            )
            d = json.loads(urllib.request.urlopen(req, timeout=60).read())
            if d.get("result") is not None:
                return d["result"]
            err = d.get("error")
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


out = {"range": [START, END]}
for name, addr in PROXIES.items():
    txs = set()
    a = START
    while a <= END:
        b = min(a + 49999, END)
        for l in logs("https://base-rpc.publicnode.com", {"address": addr, "fromBlock": hex(a), "toBlock": hex(b)}):
            txs.add(l["transactionHash"])
        a = b + 1
        time.sleep(0.2)
    out[name + "_txs"] = len(txs)

random.seed(402)
chunks = sorted(
    p
    for p in (root / "data/raw/authlogs").glob("*.json")
    if START <= int(p.stem.split("_")[0]) and int(p.stem.split("_")[1]) <= END
)
mismatch = []
checked = 0
for p in random.sample(chunks, min(SAMPLE, len(chunks))):
    lo, hi = (int(x) for x in p.stem.split("_"))
    cached = {(x["tx"], x["li"]) for x in json.loads(p.read_text())}
    fresh = set()
    a = lo
    while a <= hi:
        b = min(a + 99, hi)
        for l in logs(
            "https://base.drpc.org",
            {"address": USDC, "topics": [T_AUTH], "fromBlock": hex(a), "toBlock": hex(b)},
        ):
            fresh.add((l["transactionHash"], int(l["logIndex"], 16)))
        a = b + 1
        time.sleep(0.2)
    checked += len(cached)
    if cached != fresh:
        mismatch.append({"chunk": p.stem, "cached": len(cached), "fresh": len(fresh)})
out["reconcile_chunks"] = min(SAMPLE, len(chunks))
out["reconcile_logs_checked"] = checked
out["reconcile_mismatches"] = mismatch
(root / "data/checks.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
