# Daily Snapshot Collection

This folder includes a database system to track historical IV and option chain data over time.

## Setup

Initialize the database once:

```bash
python collect_snapshot.py --init
```

## Daily Collection

**Single ticker:**

```bash
python collect_snapshot.py --ticker IHF
```

**Multiple tickers:**

```bash
python collect_multiple.py --tickers IHF SPY QQQ --min-oi 5 --delay 2
```

Or edit [tickers.txt](tickers.txt) with your tickers (one per line) and run:

```bash
run_daily_collection.bat
```

**One-liner for quick collection:**

```bash
python collect_multiple.py --tickers IHF SPY QQQ AAPL TSLA --min-oi 10
```

## Analyze History

View IV history and percentiles:

```bash
python analyze_iv_history.py --ticker IHF
```

View specific expiry:

```bash
python analyze_iv_history.py --ticker IHF --expiry 2026-03-20
```

## Automate with Task Scheduler (Windows)

1. Open Task Scheduler
2. Create Basic Task → Name: "Option Snapshot Collection"
3. Trigger: Daily at 4:15 PM
4. Action: Start a program
   - Program: `C:\Users\miked\OneDrive\Desktop\Covered call model\run_daily_collection.bat`
   - Start in: `C:\Users\miked\OneDrive\Desktop\Covered call model`

## Database Schema

SQLite database (`option_snapshots.db`) with table:
- `snapshot_date`: Date of snapshot (YYYY-MM-DD)
- `ticker`: Stock symbol
- `spot_price`: Underlying price
- `expiry`: Option expiry date
- `strike`: Strike price
- `bid`, `ask`, `last`, `mid`: Option prices
- `implied_vol`: IV from chain
- `delta`: Option delta
- `volume`, `open_interest`: Liquidity metrics
- `days_to_expiry`: Days until expiration

## What You Get After 6-12 Months

1. **IV Percentile Rank** — Know if today's IV is historically high (good time to sell calls)
2. **IV Term Structure** — Track how front-month vs back-month IV evolves
3. **Premium Decay Patterns** — Validate theta decay rates
4. **Strike Skew History** — See how OTM vs ATM IV changes over time
