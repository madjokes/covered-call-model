import argparse
import time
from typing import List

from collect_snapshot import collect_snapshot
from db_schema import init_database


def collect_multiple_tickers(tickers: List[str], max_expiries: int = 5, min_oi: int = 0, delay: int = 2):
    """Collect snapshots for multiple tickers with delay between requests."""
    print(f"Collecting snapshots for {len(tickers)} tickers...")
    
    for i, ticker in enumerate(tickers, 1):
        print(f"\n[{i}/{len(tickers)}] Processing {ticker}...")
        try:
            collect_snapshot(ticker, max_expiries, min_oi)
        except Exception as e:
            print(f"Error collecting {ticker}: {e}")
        
        # Add delay to avoid rate limiting (except for last ticker)
        if i < len(tickers):
            time.sleep(delay)
    
    print(f"\nCompleted collection for {len(tickers)} tickers")


def main():
    parser = argparse.ArgumentParser(description="Collect snapshots for multiple tickers")
    parser.add_argument("--tickers", nargs="+", required=True, help="List of tickers to collect")
    parser.add_argument("--max-expiries", type=int, default=5)
    parser.add_argument("--min-oi", type=int, default=0)
    parser.add_argument("--delay", type=int, default=2, help="Delay in seconds between tickers")
    parser.add_argument("--init", action="store_true", help="Initialize database first")
    args = parser.parse_args()
    
    if args.init:
        init_database()
    
    collect_multiple_tickers(args.tickers, args.max_expiries, args.min_oi, args.delay)


if __name__ == "__main__":
    main()
