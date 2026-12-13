"""Collect ERC-3009 USDC payments on Base over a block window.

Step 1: eth_getLogs for USDC AuthorizationUsed(authorizer, nonce) in chunks.
Step 2: eth_getTransactionReceipt for every transaction found (batched), to get
        the transaction sender (the facilitator) and the matching Transfer.

Usage: fetch_payments.py <root> <start_block> <end_block>
Output: data/raw/authlogs/<from>_<to>.json, data/raw/receipts/<n>.jsonl,
        data/payments.jsonl
Resumable: finished chunks are skipped.
"""
import json
import pathlib
import sys
import time
import urllib.request

root = pathlib.Path(sys.argv[1])
START, END = int(sys.argv[2]), int(sys.argv[3])
RPCS = ["https://base-rpc.publicnode.com"]
JOIN_ONLY = len(sys.argv) > 4 and sys.argv[4] == "join-only"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
T_AUTH = "0x98de503528ee59b575ef0c0a2576a82497bfc029a5685b209e9ec333479b10a5"
T_XFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CHUNK = 2000
BATCH = 40

logdir = root / "data/raw/authlogs"
recdir = root / "data/raw/receipts"
logdir.mkdir(parents=True, exist_ok=True)
recdir.mkdir(parents=True, exist_ok=True)


def rpc(payload, tries=14):
    last = None
    for i in range(tries):
        url = RPCS[i % len(RPCS)]
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode(),
                headers={"content-type": "application/json", "User-Agent": "x402-measurement/0.1"},
            )
            d = json.loads(urllib.request.urlopen(req, timeout=60).read())
            if isinstance(d, list):
                if all("result" in x and x["result"] is not None for x in d):
                    return d
                last = "batch item missing"
            elif "result" in d and d["result"] is not None:
                return d
            else:
                last = d.get("error")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(min(90, 3 * (i + 1)))
    raise RuntimeError(f"rpc failed: {last}")


def get_logs(a, b):
    """Fetch logs for [a, b], splitting the range when a provider refuses it."""
    try:
        return rpc(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "eth_getLogs",
                "params": [{"address": USDC, "topics": [T_AUTH], "fromBlock": hex(a), "toBlock": hex(b)}],
            },
            tries=4,
        )["result"]
    except RuntimeError:
        if a == b:
            raise
        mid = (a + b) // 2
        return get_logs(a, mid) + get_logs(mid + 1, b)


# Step 1
a = START
while a <= END:
    b = min(a + CHUNK - 1, END)
    path = logdir / f"{a}_{b}.json"
    if not path.exists():
        logs = get_logs(a, b)
        slim = [
            {
                "block": int(l["blockNumber"], 16),
                "tx": l["transactionHash"],
                "li": int(l["logIndex"], 16),
                "authorizer": "0x" + l["topics"][1][-40:],
            }
            for l in logs
        ]
        path.write_text(json.dumps(slim))
        print("logs", a, b, len(slim), flush=True)
        time.sleep(0.15)
    a = b + 1

auth = []
for p in sorted(logdir.glob("*.json")):
    lo, hi = (int(x) for x in p.stem.split("_"))
    if lo >= START and hi <= END:
        auth.extend(json.loads(p.read_text()))
txs = sorted({x["tx"] for x in auth})
print("auth logs:", len(auth), "transactions:", len(txs), flush=True)

# Step 2 (parallel, streaming: receipts live on disk, only hashes are kept in memory)
import concurrent.futures
import threading

WORKERS = 2


def slim_receipt(r):
    return {
        "tx": r["transactionHash"],
        "block": int(r["blockNumber"], 16),
        "sender": r["from"].lower(),
        "to": (r["to"] or "").lower(),
        "status": r["status"],
        "logs": [
            {
                "li": int(l["logIndex"], 16),
                "t0": l["topics"][0],
                "a": "0x" + l["topics"][1][-40:] if len(l["topics"]) > 1 else None,
                "b": "0x" + l["topics"][2][-40:] if len(l["topics"]) > 2 else None,
                "v": int(l["data"], 16) if l["topics"][0] == T_XFER and l["data"] != "0x" else None,
            }
            for l in r["logs"]
            if l["address"].lower() == USDC and l["topics"] and l["topics"][0] in (T_AUTH, T_XFER)
        ],
    }


def stored_receipts():
    """Yield stored receipts once each; a line cut off by an interrupted run is skipped."""
    seen = set()
    for p in sorted(recdir.glob("*.jsonl")):
        with p.open() as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r["tx"] not in seen:
                    seen.add(r["tx"])
                    yield r


want = set(txs)
have = {r["tx"] for r in stored_receipts()}
todo = [] if JOIN_ONLY else [t for t in txs if t not in have]
print("receipts stored:", len(have & want), "to fetch:", len(todo), flush=True)
part = recdir / f"part_{int(time.time())}.jsonl"
lock = threading.Lock()
progress = [0]


def work(chunk):
    res = rpc(
        [
            {"jsonrpc": "2.0", "id": n, "method": "eth_getTransactionReceipt", "params": [t]}
            for n, t in enumerate(chunk)
        ]
    )
    rows = [slim_receipt(item["result"]) for item in res]
    if {r["tx"] for r in rows} != set(chunk):
        raise RuntimeError("receipt batch mismatch")
    with lock:
        with part.open("a") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
        progress[0] += len(rows)
        if progress[0] % 20000 < len(rows):
            print("receipts", progress[0], "/", len(todo), flush=True)


with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
    for _ in ex.map(work, [todo[i : i + BATCH] for i in range(0, len(todo), BATCH)]):
        pass

# Join: each AuthorizationUsed is matched to the next unused USDC Transfer from the same authorizer.
n_unmatched = 0
n_rows = 0
with (root / ("data/payments_sample.jsonl" if JOIN_ONLY else "data/payments.jsonl")).open("w") as fh:
    for r in stored_receipts():
        if r["tx"] not in want:
            continue
        logs = sorted(r["logs"], key=lambda l: l["li"])
        used = set()
        for l in logs:
            if l["t0"] != T_AUTH:
                continue
            match = next(
                (
                    x
                    for x in logs
                    if x["t0"] == T_XFER and x["li"] > l["li"] and x["li"] not in used and x["a"] == l["a"]
                ),
                None,
            )
            if match is None:
                n_unmatched += 1
                continue
            used.add(match["li"])
            n_rows += 1
            fh.write(
                json.dumps(
                    {
                        "block": r["block"],
                        "tx": r["tx"],
                        "sender": r["sender"],
                        "tx_to": r["to"],
                        "payer": l["a"],
                        "payee": match["b"],
                        "value": match["v"],
                    }
                )
                + "\n"
            )
print("done. payments:", n_rows, "unmatched auth logs:", n_unmatched)
