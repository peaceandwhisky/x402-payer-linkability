#!/usr/bin/env python3
"""Draw the article figures as static SVG (standard library only).

usage: figures.py <root>
reads  data/payments.jsonl, data/window.json, data/facilitators_base.json, data/raw/bazaar/
writes figures/fig1_payments_per_payer.svg (+ .csv)
       figures/fig2_seller_a_daily.svg (+ .csv)
No address is written to any output.
"""
import collections
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
out = root / "figures"
out.mkdir(exist_ok=True)
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
BLOCK_SECONDS = 0.2
INK, INK2, GRID, SURFACE, SERIES = "#191919", "#666666", "#e6e6e6", "#ffffff", "#257de0"
FONT = "font-family=\"-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\""

window = json.loads((root / "data/window.json").read_text())
fac = json.loads((root / "data/facilitators_base.json").read_text())
pay = []
with (root / "data/payments.jsonl").open() as f:
    for line in f:
        x = json.loads(line)
        assert window["start_block"] <= x["block"] <= window["end_block"], "payment outside window"
        if x["sender"] in fac:
            pay.append((x["block"], x["payer"], x["payee"], x["value"]))

listed = set()
for p in (root / "data/raw/bazaar").glob("page_*.json"):
    for it in json.loads(p.read_text())["items"]:
        for acc in it.get("accepts") or []:
            if acc.get("network") in ("eip155:8453", "base") and (acc.get("asset") or "").lower() == USDC:
                if acc.get("payTo"):
                    listed.add(acc["payTo"].lower())


def text(x, y, s, size=13, fill=INK, anchor="start", weight="400"):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
        f'font-weight="{weight}" {FONT}>{s}</text>'
    )


def svg(w, h, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{title}"><rect width="{w}" height="{h}" fill="{SURFACE}"/>' + "".join(body) + "</svg>\n"
    )


# ---- Figure 1: payments per payer address, share of addresses vs share of payments
counts = collections.Counter(p[1] for p in pay)
BINS = [("1", 1, 1), ("2–9", 2, 9), ("10–99", 10, 99), ("100–999", 100, 999), ("1,000–9,999", 1000, 9999),
        ("10,000+", 10000, 10**12)]
n_addr, n_pay = len(counts), len(pay)
rows = []
for label, lo, hi in BINS:
    sel = [c for c in counts.values() if lo <= c <= hi]
    rows.append((label, len(sel), sum(sel), 100 * len(sel) / n_addr, 100 * sum(sel) / n_pay))
(out / "fig1_payments_per_payer.csv").write_text(
    "payments_per_address,addresses,payments,pct_of_addresses,pct_of_payments\n"
    + "".join(f'"{r[0]}",{r[1]},{r[2]},{r[3]:.2f},{r[4]:.2f}\n' for r in rows)
)
W, H, LEFT, TOP, ROW, BAR, PW, GAP = 760, 352, 150, 104, 34, 20, 250, 70
t1 = "Payments per payer address: share of addresses and share of payments"
b = [
    text(20, 30, t1, 16, weight="600"),
    text(20, 52, f"{n_pay:,} USDC transfers sent by registered x402 facilitators on Base, "
                 f"{n_addr:,} payer addresses, 7 days", 12, INK2),
    text(LEFT - 12, TOP - 14, "Payments in 7 days", 12, INK2, "end"),
]
for k, (ptitle, col) in enumerate((("% of payer addresses", 3), ("% of payments", 4))):
    x0 = LEFT + k * (PW + GAP)
    b.append(text(x0, TOP - 14, ptitle, 12, INK, weight="600"))
    b.append(f'<line x1="{x0}" y1="{TOP - 4}" x2="{x0}" y2="{TOP + ROW * len(rows)}" stroke="{GRID}"/>')
    for i, r in enumerate(rows):
        y = TOP + i * ROW + (ROW - BAR) / 2
        wbar = max(PW * r[col] / 100, 1)
        b.append(f'<rect x="{x0}" y="{y:.1f}" width="{wbar:.1f}" height="{BAR}" rx="{min(4, wbar / 2):.1f}" '
                 f'fill="{SERIES}"/>')
        b.append(text(x0 + wbar + 6, y + BAR - 5, f"{r[col]:.1f}%", 12))
for i, r in enumerate(rows):
    b.append(text(LEFT - 12, TOP + i * ROW + ROW / 2 + 4, r[0], 12, INK, "end"))
b.append(text(20, H - 14, "An address is not a person. Scope: ERC-3009 USDC transfers whose sender is in the "
                          "x402scan facilitator registry.", 11, INK2))
(out / "fig1_payments_per_payer.svg").write_text(svg(W, H, b, t1))

# ---- Figure 2: Seller A (busiest catalog-listed payee address), USDC received per 24 hours
by_payee = collections.Counter(p[2] for p in pay)
seller_a = next(k for k, _ in by_payee.most_common() if k in listed)
day_blocks = int(86400 / BLOCK_SECONDS)
n_blocks = window["end_block"] - window["start_block"] + 1
assert n_blocks % day_blocks == 0, "window is not a whole number of days"
n_days = n_blocks // day_blocks
value = [0] * n_days
cnt = [0] * n_days
for blk, _, payee, v in pay:
    if payee == seller_a:
        d = min((blk - window["start_block"]) // day_blocks, n_days - 1)
        value[d] += v
        cnt[d] += 1
value = [v / 1e6 for v in value]
(out / "fig2_seller_a_daily.csv").write_text(
    "day,payments,usdc_received\n" + "".join(f"{i + 1},{cnt[i]},{value[i]:.2f}\n" for i in range(n_days))
)
W, H, L, T, PH, PWID = 760, 360, 60, 84, 200, 670
top = max(value)
step = next(s for s in (100, 200, 500, 1000, 2000, 5000, 10000) if top / s <= 5)
ymax = step * (int(top / step) + 1)
t2 = "Seller A: USDC received per 24 hours"
b = [
    text(20, 30, t2, 16, weight="600"),
    text(20, 52, f"Busiest catalog-listed payee address: {sum(cnt):,} payments, {sum(value):,.0f} USDC in 7 days. "
                 "Read from public data only.", 12, INK2),
]
g = 0
while g <= ymax:
    y = T + PH - PH * g / ymax
    b.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L + PWID}" y2="{y:.1f}" stroke="{GRID}"/>')
    b.append(text(L - 8, y + 4, f"{g:,}", 11, INK2, "end"))
    g += step
slot = PWID / n_days
bw = min(48, slot * 0.6)
for i in range(n_days):
    hbar = PH * value[i] / ymax
    x = L + i * slot + (slot - bw) / 2
    y = T + PH - hbar
    b.append(f'<path d="M{x:.1f},{T + PH} V{y + 4:.1f} Q{x:.1f},{y:.1f} {x + 4:.1f},{y:.1f} H{x + bw - 4:.1f} '
             f'Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + 4:.1f} V{T + PH} Z" fill="{SERIES}"/>')
    b.append(text(x + bw / 2, y - 6, f"{value[i]:,.0f}", 12, INK, "middle"))
    b.append(text(x + bw / 2, T + PH + 18, f"Day {i + 1}", 12, INK2, "middle"))
b.append(text(20, H - 30, "Days are 24-hour spans counted from the window start (2026-12-03 17:36:15 UTC), "
                          "by block number at 0.2 s per block.", 11, INK2))
b.append(text(20, H - 14, "The address is not named here; an observer can read its catalog listing.", 11, INK2))
(out / "fig2_seller_a_daily.svg").write_text(svg(W, H, b, t2))
print("fig1 rows:", rows)
print("fig2 days:", list(zip(cnt, [round(v, 2) for v in value])))
