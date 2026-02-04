# Covered Call Opportunity Model

This project evaluates covered-call opportunities using free data sources (price history + current options chain).

## What it does
- Pulls current option chain (including IV) and computes per-strike metrics.
- Estimates assignment probability using IV (risk-neutral) and realized stats (real-world drift/sigma).
- Computes expected capped return and downside buffer.
- Adds stress-test returns at the 5th and 1st percentile price outcomes.
- Optional roll analysis from a current short call.
- Exports CSV and optional plots.

## Install

1) Create a virtual environment (optional) and install dependencies:

```
pip install -r requirements.txt
```

## Run

Basic (nearest expiry):

```
python covered_call_model.py --ticker IHF
```

Monthly expiry selection:

```
python covered_call_model.py --ticker IHF --expiry-mode monthly
```

Specific expiry:

```
python covered_call_model.py --ticker IHF --expiry 2026-03-20
```

Add stress tests, plots, and CSV output:

```
python covered_call_model.py --ticker IHF --stress --plots --output-csv ihf_chain.csv
```

Update the risk-free rate (default 4%):

```
python covered_call_model.py --ticker IHF --rf-rate 0.045
```

Roll analysis (net credit vs current short call):

```
python covered_call_model.py --ticker IHF --roll-current-expiry 2026-02-21 --roll-current-strike 165
```

## Expiry selection logic
- `--expiry` takes exact YYYY-MM-DD and overrides everything.
- `--expiry-mode nearest` picks the first available expiry in the chain.
- `--expiry-mode monthly` selects the first Friday expiry with day 15–21 (standard monthly). If none, it falls back to the nearest.

## Outputs
- CSV table with metrics like `premium_yield`, `downside_buffer_%`, `p_assign_iv`, `exp_return_iv`, `exp_return_real`.
- If `--plots` is set, generates `risk_map.png`.

## Notes
- IV is current-only from the live chain; historical IV is not available for free.
- Assignment probabilities from IV are risk-neutral; the “real-world” probability uses realized drift and sigma from price history.
