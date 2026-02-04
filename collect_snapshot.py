import argparse
from datetime import datetime

import pandas as pd
import yfinance as yf

from db_schema import init_database, insert_snapshot


def mid_price(bid, ask, last):
    if pd.notna(bid) and pd.notna(ask) and bid > 0 and ask > 0:
        return (bid + ask) / 2.0
    return last


def collect_snapshot(ticker: str, max_expiries: int = 5, min_oi: int = 0):
    """Collect daily snapshot for a ticker and store in database."""
    print(f"Collecting snapshot for {ticker}...")
    
    tk = yf.Ticker(ticker)
    
    # Get spot
    hist = tk.history(period="5d")
    if hist.empty:
        print(f"No price history for {ticker}")
        return
    
    spot = float(hist["Close"].iloc[-1])
    snapshot_date = pd.to_datetime(hist.index[-1]).tz_localize(None).normalize().strftime("%Y-%m-%d")
    
    print(f"Spot: {spot:.2f} | Date: {snapshot_date}")
    
    # Get available expiries
    expiries = tk.options[:max_expiries]
    
    count = 0
    for expiry in expiries:
        chain = tk.option_chain(expiry)
        calls = chain.calls
        
        # Filter by open interest
        calls = calls[calls["openInterest"].fillna(0) >= min_oi]
        
        exp_date = pd.to_datetime(expiry).tz_localize(None)
        now = pd.to_datetime(snapshot_date)
        days = max((exp_date - now).days, 1)
        
        for _, row in calls.iterrows():
            strike = float(row["strike"])
            bid = float(row["bid"]) if pd.notna(row["bid"]) else None
            ask = float(row["ask"]) if pd.notna(row["ask"]) else None
            last = float(row["lastPrice"]) if pd.notna(row["lastPrice"]) else None
            mid = mid_price(bid, ask, last)
            iv = float(row["impliedVolatility"]) if pd.notna(row["impliedVolatility"]) else None
            volume = float(row["volume"]) if pd.notna(row["volume"]) else None
            oi = float(row["openInterest"]) if pd.notna(row["openInterest"]) else None
            
            # Calculate delta (simple approximation - could use BS)
            delta = None
            if iv and iv > 0:
                try:
                    from covered_call_model import bs_call_delta
                    delta = bs_call_delta(spot, strike, days / 365.0, 0.04, iv)
                except:
                    pass
            
            insert_snapshot(
                snapshot_date=snapshot_date,
                ticker=ticker,
                spot_price=spot,
                expiry=expiry,
                strike=strike,
                bid=bid,
                ask=ask,
                last=last,
                mid=mid,
                implied_vol=iv,
                delta=delta,
                volume=volume,
                open_interest=oi,
                days_to_expiry=days,
            )
            count += 1
    
    print(f"Inserted {count} records for {ticker} on {snapshot_date}")


def main():
    parser = argparse.ArgumentParser(description="Collect daily option chain snapshot")
    parser.add_argument("--ticker", default="IHF")
    parser.add_argument("--max-expiries", type=int, default=5)
    parser.add_argument("--min-oi", type=int, default=0)
    parser.add_argument("--init", action="store_true", help="Initialize database")
    args = parser.parse_args()
    
    if args.init:
        init_database()
    
    collect_snapshot(args.ticker, args.max_expiries, args.min_oi)


if __name__ == "__main__":
    main()
