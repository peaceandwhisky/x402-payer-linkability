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
# Sized for a phone: the canvas is 600 wide, so 20-26 px text stays readable at a 360 px display width.
W, LEFT, ROW, BAR, PW = 600, 170, 40, 24, 340
t1 = "A small share of addresses makes most payments"
b = [
    text(20, 40, "A small share of addresses", 26, weight="600"),
    text(20, 72, "makes most payments", 26, weight="600"),
    text(20, 102, "Payments per payer address in 7 days", 18, INK2),
]
y0 = 166
for ptitle, col in (("Share of payer addresses", 3), ("Share of payments", 4)):
    b.append(text(20, y0 - 16, ptitle, 20, INK, weight="600"))
    b.append(f'<line x1="{LEFT}" y1="{y0 - 4}" x2="{LEFT}" y2="{y0 + ROW * len(rows)}" stroke="{GRID}"/>')
    for i, r in enumerate(rows):
        y = y0 + i * ROW + (ROW - BAR) / 2
        wbar = max(PW * r[col] / 100, 1)
        b.append(f'<rect x="{LEFT}" y="{y:.1f}" width="{wbar:.1f}" height="{BAR}" rx="{min(4, wbar / 2):.1f}" '
                 f'fill="{SERIES}"/>')
        b.append(text(LEFT + wbar + 8, y + BAR - 5, f"{r[col]:.1f}%", 20))
        b.append(text(LEFT - 12, y + BAR - 5, r[0], 20, INK, "end"))
    y0 += ROW * len(rows) + 66
H = y0 - 66 + 78
b.append(text(20, H - 40, f"{n_pay:,} USDC transfers sent by registered x402", 16, INK2))
b.append(text(20, H - 18, f"facilitators on Base. {n_addr:,} payer addresses, not people.", 16, INK2))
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
W, H, L, T, PH, PWID = 600, 548, 70, 150, 280, 510
top = max(value)
step = next(s for s in (100, 200, 500, 1000, 2000, 5000, 10000) if top / s <= 5)
ymax = step * (int(top / step) + 1)
t2 = f"Seller A received {sum(value):,.0f} USDC in seven days"
b = [
    text(20, 40, f"Seller A received {sum(value):,.0f} USDC", 26, weight="600"),
    text(20, 72, "in seven days", 26, weight="600"),
    text(20, 102, f"One catalog-listed address, {sum(cnt):,} payments", 18, INK2),
]
g = 0
while g <= ymax:
    y = T + PH - PH * g / ymax
    b.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L + PWID}" y2="{y:.1f}" stroke="{GRID}"/>')
    b.append(text(L - 8, y + 6, f"{g:,}", 16, INK2, "end"))
    g += step
slot = PWID / n_days
bw = min(44, slot * 0.6)
for i in range(n_days):
    hbar = PH * value[i] / ymax
    x = L + i * slot + (slot - bw) / 2
    y = T + PH - hbar
    b.append(f'<path d="M{x:.1f},{T + PH} V{y + 4:.1f} Q{x:.1f},{y:.1f} {x + 4:.1f},{y:.1f} H{x + bw - 4:.1f} '
             f'Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + 4:.1f} V{T + PH} Z" fill="{SERIES}"/>')
    b.append(text(x + bw / 2, y - 8, f"{value[i]:,.0f}", 19, INK, "middle"))
    b.append(text(x + bw / 2, T + PH + 24, f"Day {i + 1}", 17, INK2, "middle"))
b.append(text(20, H - 40, "USDC received per 24 hours from 2026-12-03 17:36 UTC.", 16, INK2))
b.append(text(20, H - 18, "Only the transfers in this dataset. Read from public data.", 16, INK2))
(out / "fig2_seller_a_daily.svg").write_text(svg(W, H, b, t2))
print("fig1 rows:", rows)
print("fig2 days:", list(zip(cnt, [round(v, 2) for v in value])))
