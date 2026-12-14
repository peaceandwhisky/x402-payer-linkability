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
# One series identity for every image: navy ink, one signal blue, paper background.
INK, BLUE, INK2, PAPER, NEUTRAL, HAIR, BAND = "#0B1628", "#125BD6", "#52647A", "#F8FAFC", "#C9D6E6", "#D8E1EC", "#EAF2FF"
FONT = 'font-family="Arial, Helvetica, sans-serif"'
W = 1600  # every image is 1600 wide; text sizes are chosen to stay readable at a 375 px display width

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


def text(x, y, s, size=44, fill=INK, anchor="start", weight="400", spacing=None):
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
        f'font-weight="{weight}"{ls} {FONT}>{s}</text>'
    )


def svg(w, h, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{title}"><rect width="{w}" height="{h}" fill="{PAPER}"/>' + "".join(body) + "</svg>\n"
    )


def header(number, section, headline, support):
    """The recurring device: accent bar, series label, numbered section, then the finding as the headline."""
    return [
        f'<rect x="72" y="58" width="14" height="32" fill="{BLUE}"/>',
        f'<text x="104" y="86" font-size="34" font-weight="700" {FONT}><tspan fill="{BLUE}">x402 / BASE</tspan>'
        f'<tspan fill="{INK2}" dx="28">{number}</tspan><tspan fill="{INK2}" dx="28">{section}</tspan></text>',
        text(72, 190, headline, 76, weight="700", spacing="-1.1"),
        text(72, 262, support, 50, INK2),
    ]


def footer(y, lines):
    out = [f'<line x1="72" y1="{y}" x2="1528" y2="{y}" stroke="{NEUTRAL}" stroke-width="3" stroke-dasharray="12 10"/>']
    for i, line in enumerate(lines):
        out.append(text(72, y + 62 + i * 54, line, 40, INK2))
    return out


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
# Back-to-back bars: the same six bins on a centre axis, addresses to the left, payments to the right.
top_bin, one_bin = rows[-1], rows[0]
t1 = f"{top_bin[1]} addresses made {top_bin[4]:.0f}% of payments"
b = header("02", "PAYER REUSE", t1, f"One-time addresses made just {one_bin[4]:.2f}%.")
LZ, RZ, HALF, BARH = 622, 978, 400, 66  # zero lines of the two halves; 400 px is 50%
b.append(text(LZ, 395, "Share of addresses", 46, INK, "end", "700"))
b.append(text(RZ, 395, "Share of payments", 46, INK, "start", "700"))
b.append(text(800, 378, "Payments", 34, INK2, "middle"))
b.append(text(800, 416, "per address", 34, INK2, "middle"))
for i in (0, len(rows) - 1):
    b.append(f'<rect x="40" y="{535 + i * 143 - 62}" width="1520" height="124" fill="{BAND}"/>')
for zx in (LZ, RZ):
    b.append(f'<line x1="{zx}" y1="455" x2="{zx}" y2="1330" stroke="{HAIR}" stroke-width="2"/>')
for i, r in enumerate(rows):
    cy = 535 + i * 143
    edge = i in (0, len(rows) - 1)
    fill = BLUE if edge else NEUTRAL
    wl, wr = HALF * r[3] / 50, HALF * r[4] / 50
    b.append(f'<rect x="{LZ - wl:.2f}" y="{cy - BARH / 2}" width="{wl:.2f}" height="{BARH}" fill="{fill}"/>')
    b.append(f'<rect x="{RZ}" y="{cy - BARH / 2}" width="{wr:.2f}" height="{BARH}" fill="{fill}"/>')
    wt = "700" if edge else "400"
    b.append(text(205, cy + 15, f"{r[3]:.2f}%", 43, INK, "end", wt))
    b.append(text(1395, cy + 15, f"{r[4]:.2f}%", 43, INK, "start", wt))
    last = i == len(rows) - 1
    b.append(text(800, cy + (0 if last else 15), r[0], 43, INK, "middle", "700" if edge else "400"))
    if last:
        b.append(text(800, cy + 42, f"{r[1]} addresses", 34, BLUE, "middle", "700"))
H = 1540
b += footer(1380, [f"{n_addr:,} payer addresses · {n_pay:,} transfers · 7 days on Base",
                   "An address is not a person. Bars are drawn to scale, 0–50% each side."])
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
payers_a = len({p[1] for p in pay if p[2] == seller_a})
H, L, T, PH, PWID = 1470, 155, 570, 610, 1375
top = max(value)
ymax = 500 * (int(top / 500) + 1)
t2 = "Seller A’s daily receipts were visible"
b = header("01", "SELLER RECEIPTS", t2, "")[:-1]
b.append(f'<text x="72" y="359" {FONT}><tspan font-size="144" font-weight="800" fill="{BLUE}" '
         f'letter-spacing="-2.5">{sum(value):,.0f}</tspan><tspan font-size="72" font-weight="700" fill="{INK}" '
         f'dx="22">USDC</tspan></text>')
b.append(text(72, 439, f"One listed address · {payers_a:,} payer addresses · 7 days", 47, INK2))
g = 0
while g <= ymax:
    y = T + PH - PH * g / ymax
    if g % 1000 == 0:
        b.append(f'<line x1="{L}" y1="{y:.1f}" x2="{L + PWID}" y2="{y:.1f}" stroke="{INK2 if g == 0 else HAIR}" '
                 f'stroke-width="{3 if g == 0 else 2}"/>')
        b.append(text(L - 16, y + 14, f"{g:,}", 40, INK2, "end"))
    g += 500
slot = PWID / n_days
bw = 122
hi = value.index(top)
for i in range(n_days):
    hbar = PH * value[i] / ymax
    x = L + i * slot + (slot - bw) / 2
    y = T + PH - hbar
    b.append(f'<rect x="{x:.1f}" y="{y:.2f}" width="{bw}" height="{hbar:.2f}" fill="{BLUE if i == hi else NEUTRAL}"/>')
    if i == hi:
        b.append(text(x + bw / 2, y - 20, f"{value[i]:,.0f}", 54, BLUE, "middle", "700"))
        b.append(text(x + bw / 2, y - 84, "Highest day", 40, BLUE, "middle", "700"))
    else:
        b.append(text(x + bw / 2, y - 18, f"{value[i]:,.0f}", 46, INK, "middle"))
    b.append(text(x + bw / 2, T + PH + 58, f"Day {i + 1}", 44, INK2, "middle"))
b += footer(1300, ["USDC per 24-hour period from Dec 3, 2026, 17:36 UTC.",
                   "Measured transfers only. Daily amounts rounded independently."])
(out / "fig2_seller_a_daily.svg").write_text(svg(W, H, b, t2))
print("fig1 rows:", rows)
print("fig2 days:", list(zip(cnt, [round(v, 2) for v in value])))
