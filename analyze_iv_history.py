import argparse
import sqlite3

import pandas as pd
from db_schema import get_db_path, get_iv_percentile


def analyze_iv_history(ticker: str, expiry: str = None):
    """Analyze IV history for a ticker."""
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    
    if expiry:
        query = """
            SELECT snapshot_date, strike, implied_vol, spot_price, mid, days_to_expiry
            FROM snapshots
            WHERE ticker = ? AND expiry = ?
            ORDER BY snapshot_date DESC, strike
        """
        df = pd.read_sql_query(query, conn, params=(ticker, expiry))
    else:
        query = """
            SELECT snapshot_date, expiry, strike, implied_vol, spot_price, mid, days_to_expiry
            FROM snapshots
            WHERE ticker = ?
            ORDER BY snapshot_date DESC, expiry, strike
        """
        df = pd.read_sql_query(query, conn, params=(ticker,))
    
    conn.close()
    
    if df.empty:
        print(f"No data found for {ticker}")
        return
    
    print(f"\nIV History for {ticker}")
    print(f"Total records: {len(df)}")
    print(f"Date range: {df['snapshot_date'].min()} to {df['snapshot_date'].max()}")
    print(f"\nIV Statistics:")
    print(df['implied_vol'].describe())
    
    if not expiry:
        print(f"\nRecords by expiry:")
        print(df.groupby('expiry').size())
    
    # Show recent snapshot
    print(f"\nMost recent snapshot:")
    recent = df[df['snapshot_date'] == df['snapshot_date'].max()]
    print(recent.to_string(index=False))
    
    # IV percentile analysis for ATM-ish strikes
    if not df.empty:
        latest_spot = recent['spot_price'].iloc[0]
        atm_strikes = recent[
            (recent['strike'] >= latest_spot * 0.95) & 
            (recent['strike'] <= latest_spot * 1.05)
        ]
        
        if not atm_strikes.empty:
            print(f"\nIV Percentile Rank (ATM strikes, last 252 days):")
            for _, row in atm_strikes.iterrows():
                percentile = get_iv_percentile(ticker, row['strike'], row['expiry'], row['implied_vol'], 252)
                if percentile is not None:
                    print(f"  Strike {row['strike']:.0f}: {row['implied_vol']:.3f} ({percentile:.1%} percentile)")


def main():
    parser = argparse.ArgumentParser(description="Analyze IV history from database")
    parser.add_argument("--ticker", default="IHF")
    parser.add_argument("--expiry", default=None, help="Specific expiry to analyze")
    args = parser.parse_args()
    
    analyze_iv_history(args.ticker, args.expiry)


if __name__ == "__main__":
    main()
