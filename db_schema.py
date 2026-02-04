import sqlite3
from pathlib import Path
from typing import List, Tuple


def get_db_path() -> Path:
    return Path(__file__).parent / "option_snapshots.db"


def init_database():
    """Initialize the database schema."""
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_date TEXT NOT NULL,
            ticker TEXT NOT NULL,
            spot_price REAL NOT NULL,
            expiry TEXT NOT NULL,
            strike REAL NOT NULL,
            bid REAL,
            ask REAL,
            last REAL,
            mid REAL,
            implied_vol REAL,
            delta REAL,
            volume REAL,
            open_interest REAL,
            days_to_expiry INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(snapshot_date, ticker, expiry, strike)
        )
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ticker_date 
        ON snapshots(ticker, snapshot_date)
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ticker_expiry 
        ON snapshots(ticker, expiry, snapshot_date)
    """)
    
    conn.commit()
    conn.close()
    print(f"Database initialized at {db_path}")


def insert_snapshot(
    snapshot_date: str,
    ticker: str,
    spot_price: float,
    expiry: str,
    strike: float,
    bid: float,
    ask: float,
    last: float,
    mid: float,
    implied_vol: float,
    delta: float,
    volume: float,
    open_interest: float,
    days_to_expiry: int,
):
    """Insert a single option snapshot record."""
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT OR REPLACE INTO snapshots
        (snapshot_date, ticker, spot_price, expiry, strike, bid, ask, last, mid,
         implied_vol, delta, volume, open_interest, days_to_expiry)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        snapshot_date, ticker, spot_price, expiry, strike, bid, ask, last, mid,
        implied_vol, delta, volume, open_interest, days_to_expiry
    ))
    
    conn.commit()
    conn.close()


def get_iv_history(ticker: str, strike: float, expiry: str, lookback_days: int = 252) -> List[Tuple]:
    """Query historical IV for a specific ticker/strike/expiry."""
    db_path = get_db_path()
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT snapshot_date, implied_vol, spot_price, mid
        FROM snapshots
        WHERE ticker = ? AND strike = ? AND expiry = ?
        ORDER BY snapshot_date DESC
        LIMIT ?
    """, (ticker, strike, expiry, lookback_days))
    
    results = cursor.fetchall()
    conn.close()
    return results


def get_iv_percentile(ticker: str, strike: float, expiry: str, current_iv: float, lookback_days: int = 252) -> float:
    """Calculate IV percentile rank for current IV vs history."""
    history = get_iv_history(ticker, strike, expiry, lookback_days)
    if not history:
        return None
    
    ivs = [row[1] for row in history if row[1] is not None]
    if not ivs:
        return None
    
    rank = sum(1 for iv in ivs if iv <= current_iv) / len(ivs)
    return rank


if __name__ == "__main__":
    init_database()
