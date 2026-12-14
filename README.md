# x402 payer linkability on Base: one week, measured

What can an observer reconstruct about x402 payers from public data? This repository holds the scripts, the
aggregate results and the figures for a seven-day measurement on Base.

**Disclosure.** The author is the founder of SubEtha, which builds shielded settlement for x402. The scripts were
written with AI assistance and the numbers were re-derived by an independent review before publication.

## Scope

Everything below is about one cohort:

> USDC ERC-3009 transfers on Base in blocks 65,645,000–68,668,999 (inclusive; 2026-12-03 17:36:15 UTC to
> 2026-12-10 17:36:15 UTC) whose transaction sender is an address in the x402scan facilitator registry at commit
> `306ec1717e8d6ece0eee479a5a99dda40ab1bb1b` (31 facilitators, 129 Base addresses).

The observer uses on-chain data plus public discovery metadata (the CDP Bazaar listing). Units are addresses, not
people or businesses.

## Results

| | All | Excl. 10 busiest payer addresses | Excl. 10 busiest payee addresses | Facilitators other than Coinbase |
|---|---|---|---|---|
| Transfers | 1,703,691 | 1,171,434 | 294,208 | 162,984 |
| To a catalog-listed address **and** from a payer address seen at least twice | 85.71% | 79.22% | 53.96% | 2.03% |
| From a payer address seen at least twice | 99.76% | 99.65% | 98.67% | 99.59% |
| To a catalog-listed address | 85.89% | 79.47% | 54.90% | 2.06% |

- 10,215 payer addresses, 5,499 payee addresses, 181,997 USDC, median transfer 0.0185 USDC.
- 40.51% of payer addresses appear once; they account for 0.24% of transfers.
- 27.63% of payer addresses paid two or more payee addresses.
- 85.89% of transfers but 19.15% of value go to a catalog-listed address; 32.42% of payee addresses are listed.
- Matching by payee and amount rarely narrows a transfer to one endpoint: for 4.79% of transfers exactly one
  catalog URL fits both, and that is a candidate, not proof of which call was made.

Full output: [`data/results.json`](data/results.json). Figures: [`figures/`](figures/).

![Payments per payer address](figures/fig1_payments_per_payer.svg)

![Seller A, USDC received per 24 hours](figures/fig2_seller_a_daily.svg)

## Limits

- **Concentration.** One payee address receives 57.74% of transfers, the ten busiest 82.73%. Coinbase-registered
  senders are 90.43% of the cohort, and the catalog is Coinbase's. Repeat payer addresses account for more than 98% of
  transfers in every subset shown; whether a payee has a name depends on catalog coverage.
- **Classifier.** Registry membership of the sender is an operational test, not proof that a transfer settled an
  x402 request. Transfers from unregistered senders (11.45% of all ERC-3009 USDC transfers in the window) are not
  counted.
- **ERC-3009 only.** Permit2 settlements (16,726 transactions in the window, about 1% of the cohort) are excluded.
- **Catalog.** The listing is a crawl taken on 2026-12-10 around 17:40 UTC by offset pagination, not a historical snapshot.
  Rows repeated across pages are deduplicated by resource URL.
- **Completeness.** Logs and receipts come from one public RPC. A random sample of 30 block ranges across the
  window (38,021 logs) was re-fetched from a second provider with no mismatch ([`data/checks.json`](data/checks.json)).
  This is a sample, not a full independent check.
- **Seven days.** "Appears once" means once in this window.

## Reproduce

Python 3.9+, standard library only. Public endpoints, no keys. The full run fetches about 1.9 million receipts
and takes roughly a day on a free public RPC.

```bash
# 1. facilitator registry -> data/facilitators_base.json (already included)
#    put x402scan's packages/external/facilitators/src/**/*.ts at the pinned commit in data/raw/facilitators/
python3 scripts/extract_facilitators.py .

# 2. catalog -> data/raw/bazaar/
python3 scripts/fetch_bazaar.py .

# 3. logs, receipts and the join -> data/payments.jsonl (resumable)
python3 scripts/fetch_payments.py . 65645000 68668999

# 4. aggregates -> data/results.json
python3 scripts/analyze.py . data/payments.jsonl data/window.json data/results.json

# 5. Permit2 count and second-provider sample -> data/checks.json
python3 scripts/checks.py . 65645000 68668999 30

# 6. figures -> figures/
python3 scripts/figures.py .
```

The catalog changes over time, so a fresh crawl will not match the published catalog-dependent numbers exactly.
The on-chain numbers (transfer counts, address reuse) do not depend on it.

## What is not published

Row-level data and individual payer addresses are not in this repository. Payee addresses are shown only as
pseudonymous labels (Seller A, B, …); these can be linked back to public addresses by anyone who repeats the
measurement. No off-chain identity is inferred.

## License

MIT. See [LICENSE](LICENSE).
