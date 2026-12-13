"""Pilot analysis: what an on-chain observer can reconstruct from x402 payments.

Inputs: data/payments.jsonl, data/facilitators_base.json, data/raw/bazaar/page_*.json
Output: data/results.json and a printed summary (aggregates only, no addresses).
"""
import collections
import json
import pathlib
import statistics
import sys
import urllib.parse

root = pathlib.Path(sys.argv[1])
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
fac = json.loads((root / "data/facilitators_base.json").read_text())
PAYMENTS = sys.argv[2] if len(sys.argv) > 2 else "data/payments.jsonl"
WINDOW = json.loads((root / (sys.argv[3] if len(sys.argv) > 3 else "data/window.json")).read_text())
OUT = sys.argv[4] if len(sys.argv) > 4 else "data/results.json"
DAYS = (WINDOW["end_ts"] - WINDOW["start_ts"]) / 86400
pay_all = [json.loads(l) for l in (root / PAYMENTS).open()]
assert all(WINDOW["start_block"] <= x["block"] <= WINDOW["end_block"] for x in pay_all), "payment outside window"

# ---- Bazaar listing: payTo -> resources (Base USDC only)
listing = collections.defaultdict(list)  # payee -> [(resource, host, amount, scheme)]
base_only_calls = collections.Counter()  # payee -> 30d calls of listings that accept only Base USDC
n_items = 0
calls_payers = []
# The crawl is offset-paginated over a moving catalog, so a resource can appear twice.
# Keep one row per resource URL: the one with the larger 30-day call count.
items = {}
n_rows = 0
for p in sorted((root / "data/raw/bazaar").glob("page_*.json")):
    for it in json.loads(p.read_text())["items"]:
        n_rows += 1
        key = it.get("resource") or f"_row{n_rows}"
        calls = (it.get("quality") or {}).get("l30DaysTotalCalls") or 0
        if key not in items or calls > ((items[key].get("quality") or {}).get("l30DaysTotalCalls") or 0):
            items[key] = it
if True:
    for it in items.values():
        n_items += 1
        q = it.get("quality") or {}
        if q.get("l30DaysTotalCalls"):
            calls_payers.append((q["l30DaysTotalCalls"], q.get("l30DaysUniquePayers") or 0))
        host = urllib.parse.urlparse(it.get("resource") or "").netloc.lower()
        accs = it.get("accepts") or []
        if accs and all(
            a.get("network") in ("eip155:8453", "base") and (a.get("asset") or "").lower() == USDC for a in accs
        ):
            pts = {a["payTo"].lower() for a in accs if a.get("payTo")}
            if len(pts) == 1:
                base_only_calls[next(iter(pts))] += q.get("l30DaysTotalCalls") or 0
        for acc in it.get("accepts") or []:
            if acc.get("network") not in ("eip155:8453", "base"):
                continue
            if (acc.get("asset") or "").lower() != USDC or not acc.get("payTo"):
                continue
            amt = acc.get("amount") or acc.get("maxAmountRequired")
            listing[acc["payTo"].lower()].append((it.get("resource"), host, str(amt), acc.get("scheme")))


def pct(a, b):
    return round(100 * a / b, 2) if b else None


def linkability(pay, label):
    n = len(pay)
    by_payer = collections.defaultdict(list)
    for x in pay:
        by_payer[x["payer"]].append(x)
    counts = sorted((len(v) for v in by_payer.values()), reverse=True)
    multi_payee = {k for k, v in by_payer.items() if len({x["payee"] for x in v}) >= 2}
    named = [x for x in pay if x["payee"] in listing]
    readable = [x for x in named if len(by_payer[x["payer"]]) >= 2]
    exact_amount = 0
    endpoint_unique = 0
    for x in named:
        rs = [r for r in listing[x["payee"]] if r[2] == str(x["value"])]
        if rs:
            exact_amount += 1
            if len({r[0] for r in rs}) == 1:
                endpoint_unique += 1
    payees = {x["payee"] for x in pay}
    payees_named = {p for p in payees if p in listing}
    single_host = {p for p in payees_named if len({r[1] for r in listing[p]}) == 1}
    vol = sum(x["value"] for x in pay)
    return {
        "label": label,
        "payments": n,
        "volume_usdc": round(vol / 1e6, 2),
        "median_value_usdc": statistics.median(x["value"] for x in pay) / 1e6 if pay else None,
        "payers": len(by_payer),
        "payees": len(payees),
        "q1_payers_single_payment_pct": pct(sum(1 for c in counts if c == 1), len(counts)),
        "q1_payments_from_payers_ge2_pct": pct(sum(c for c in counts if c >= 2), n),
        "q1_payments_from_payers_ge5_pct": pct(sum(c for c in counts if c >= 5), n),
        "q1_payers_with_ge2_payees_pct": pct(len(multi_payee), len(by_payer)),
        "q1_payments_from_payers_with_ge2_payees_pct": pct(
            sum(len(by_payer[k]) for k in multi_payee), n
        ),
        "q1_top10_payers_share_pct": pct(sum(counts[:10]), n),
        "q2_payments_to_named_payee_pct": pct(len(named), n),
        "q2_volume_to_named_payee_pct": pct(sum(x["value"] for x in named), vol),
        "q2_payees_named_pct": pct(len(payees_named), len(payees)),
        "q2_named_payees_single_host_pct": pct(len(single_host), len(payees_named)),
        "q3_named_payments_amount_matches_listing_pct": pct(exact_amount, len(named)),
        "q3_named_payments_single_catalog_url_for_amount_pct": pct(endpoint_unique, len(named)),
        "headline_payments_named_and_payer_repeats_pct": pct(len(readable), n),
        # same, but "repeats" judged on the whole registered-facilitator cohort, not inside this subset
        "headline_repeat_judged_on_full_cohort_pct": pct(
            sum(1 for x in named if FULL_COUNTS.get(x["payer"], 0) >= 2), n
        ),
        "payments_from_payers_repeating_in_full_cohort_pct": pct(
            sum(1 for x in pay if FULL_COUNTS.get(x["payer"], 0) >= 2), n
        ),
        "single_catalog_url_pct_of_all_payments": pct(endpoint_unique, n),
    }


x402 = [x for x in pay_all if x["sender"] in fac]
other = [x for x in pay_all if x["sender"] not in fac]
by_payer = collections.Counter(x["payer"] for x in x402)
FULL_COUNTS = by_payer
top10 = {k for k, _ in by_payer.most_common(10)}
by_payee = collections.Counter(x["payee"] for x in x402)
top10_payee = {k for k, _ in by_payee.most_common(10)}

res = {
    "window": WINDOW,
    "window_days": round(DAYS, 3),
    "erc3009_transfers_total": len(pay_all),
    "via_registered_facilitator": len(x402),
    "via_registered_facilitator_pct": pct(len(x402), len(pay_all)),
    "unregistered_sender_to_named_payee": sum(1 for x in other if x["payee"] in listing),
    "by_facilitator": collections.Counter(fac[x["sender"]] for x in x402).most_common(),
    "catalog_vs_chain": {
        "payees": len(base_only_calls),
        "catalog_calls_30d_scaled_to_window": round(sum(base_only_calls.values()) * DAYS / 30),
        "chain_payments_in_window": sum(1 for x in x402 if x["payee"] in base_only_calls),
    },
    "bazaar_rows_crawled": n_rows,
    "bazaar_items": n_items,
    "bazaar_base_usdc_payees": len(listing),
    "bazaar_items_with_calls": len(calls_payers),
    "bazaar_sum_calls_30d": sum(c for c, _ in calls_payers),
    "bazaar_sum_unique_payers_30d": sum(p for _, p in calls_payers),
    "bazaar_items_payers_eq_calls_pct": pct(
        sum(1 for c, p in calls_payers if c >= 20 and p >= 0.95 * c),
        sum(1 for c, p in calls_payers if c >= 20),
    ),
    "all": linkability(x402, "x402 (registered facilitators)"),
    "excl_top10_payers": linkability([x for x in x402 if x["payer"] not in top10], "excluding top-10 payers"),
    "excl_top10_both": linkability(
        [x for x in x402 if x["payer"] not in top10 and x["payee"] not in top10_payee],
        "excluding top-10 payers and top-10 payees",
    ),
    "excl_coinbase": linkability(
        [x for x in x402 if fac[x["sender"]] != "coinbase"], "facilitators other than Coinbase"
    ),
    "excl_top10_payees": linkability(
        [x for x in x402 if x["payee"] not in top10_payee], "excluding top-10 payees"
    ),
}
# Seller view (anonymised): what an observer reads about the busiest named sellers.
sellers = []
for i, (payee, n) in enumerate(c for c in by_payee.most_common(40) if c[0] in listing):
    rows = [x for x in x402 if x["payee"] == payee]
    sellers.append(
        {
            "seller": f"Seller {chr(65 + i)}" if i < 26 else f"Seller {i}",
            "payments": n,
            "unique_payers": len({x["payer"] for x in rows}),
            "revenue_usdc": round(sum(x["value"] for x in rows) / 1e6, 2),
            "listed_endpoints": len({r[0] for r in listing[payee]}),
        }
    )
    if len(sellers) == 10:
        break
res["top_named_sellers"] = sellers
(root / OUT).write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
