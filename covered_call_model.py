import argparse
import math
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import norm


@dataclass
class RealizedStats:
    mu_ann: float
    sigma_ann: float


@dataclass
class StressLevels:
    p05: float
    p01: float


def mid_price(bid, ask, last):
    if pd.notna(bid) and pd.notna(ask) and bid > 0 and ask > 0:
        return (bid + ask) / 2.0
    return last


def bs_prob_itm_call(S, K, T, r, sigma):
    if sigma is None or np.isnan(sigma) or sigma <= 0 or T <= 0:
        return np.nan
    d2 = (math.log(S / K) + (r - 0.5 * sigma**2) * T) / (sigma * math.sqrt(T))
    return norm.cdf(d2)


def bs_call_delta(S, K, T, r, sigma):
    if sigma is None or np.isnan(sigma) or sigma <= 0 or T <= 0:
        return np.nan
    d1 = (math.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * math.sqrt(T))
    return norm.cdf(d1)


def get_realized_stats(prices: pd.Series) -> RealizedStats:
    rets = np.log(prices / prices.shift(1)).dropna()
    mu_ann = float(rets.mean() * 252)
    sigma_ann = float(rets.std(ddof=1) * np.sqrt(252))
    return RealizedStats(mu_ann=mu_ann, sigma_ann=sigma_ann)


def stress_price_levels(spot: float, stats: RealizedStats, T: float) -> StressLevels:
    if T <= 0:
        return StressLevels(p05=spot, p01=spot)
    z05 = norm.ppf(0.05)
    z01 = norm.ppf(0.01)
    mu = stats.mu_ann
    sigma = stats.sigma_ann
    drift = (mu - 0.5 * sigma**2) * T
    diffusion = sigma * math.sqrt(T)
    p05 = spot * math.exp(drift + diffusion * z05)
    p01 = spot * math.exp(drift + diffusion * z01)
    return StressLevels(p05=p05, p01=p01)


def pick_expiry(expiries, mode: str) -> str:
    if not expiries:
        raise ValueError("No expiries available for this ticker.")
    if mode == "nearest":
        return expiries[0]
    if mode == "monthly":
        for exp in expiries:
            dt = pd.to_datetime(exp)
            if dt.weekday() == 4 and 15 <= dt.day <= 21:
                return exp
        return expiries[0]
    raise ValueError(f"Unknown expiry mode: {mode}")


def get_spot_and_today(tk: yf.Ticker) -> Tuple[float, pd.Timestamp]:
    hist = tk.history(period="5d")
    if hist.empty:
        raise ValueError("No price history available for this ticker.")
    spot = float(hist["Close"].iloc[-1])
    now = pd.to_datetime(hist.index[-1]).tz_localize(None).normalize()
    return spot, now


def build_covered_call_risk_table(
    ticker: str,
    expiry: Optional[str],
    expiry_mode: str,
    rf_rate: float,
    use_put_iv_if_missing: bool,
    min_open_interest: int,
    min_volume: int,
    stress: bool,
    roll_current_expiry: Optional[str],
    roll_current_strike: Optional[float],
) -> Tuple[float, str, int, pd.DataFrame, Optional[StressLevels]]:
    tk = yf.Ticker(ticker)

    spot, now = get_spot_and_today(tk)

    expiries = tk.options
    if expiry is None:
        expiry = pick_expiry(expiries, expiry_mode)
    if expiry not in expiries:
        raise ValueError(f"Expiry {expiry} not found. Available: {expiries[:10]} ...")

    chain = tk.option_chain(expiry)
    calls = chain.calls.copy()
    puts = chain.puts.copy()

    exp = pd.to_datetime(expiry).tz_localize(None)
    now = now.tz_localize(None) if hasattr(now, "tz_localize") else now
    days = max((exp - now).days, 1)
    T = days / 365.0

    puts_iv = puts[["strike", "impliedVolatility"]].rename(columns={"impliedVolatility": "putIV"})
    df = calls.merge(puts_iv, on="strike", how="left")

    df["mid"] = df.apply(lambda r: mid_price(r.get("bid"), r.get("ask"), r.get("lastPrice")), axis=1)
    df["callIV"] = df["impliedVolatility"]
    if use_put_iv_if_missing:
        df["sigma_iv"] = df["callIV"].where(df["callIV"].notna(), df["putIV"])
    else:
        df["sigma_iv"] = df["callIV"]

    df = df[(df["openInterest"].fillna(0) >= min_open_interest) & (df["volume"].fillna(0) >= min_volume)]

    df["spot"] = spot
    df["T"] = T
    df["premium"] = df["mid"]
    df["premium_yield"] = df["premium"] / spot
    df["downside_buffer_%"] = 100 * df["premium_yield"]

    df["p_assign_iv"] = df.apply(
        lambda r: bs_prob_itm_call(spot, r["strike"], T, rf_rate, r["sigma_iv"]), axis=1
    )
    df["delta_iv"] = df.apply(
        lambda r: bs_call_delta(spot, r["strike"], T, rf_rate, r["sigma_iv"]), axis=1
    )

    prices = tk.history(period="3y")["Close"]
    stats = get_realized_stats(prices)
    df["p_assign_real"] = df.apply(
        lambda r: bs_prob_itm_call(spot, r["strike"], T, stats.mu_ann, stats.sigma_ann), axis=1
    )

    df["ret_if_called"] = (df["strike"] - spot + df["premium"]) / spot
    df["ret_if_not_called"] = df["premium"] / spot

    df["exp_return_iv"] = df["p_assign_iv"] * df["ret_if_called"] + (1 - df["p_assign_iv"]) * df[
        "ret_if_not_called"
    ]
    df["exp_return_real"] = df["p_assign_real"] * df["ret_if_called"] + (1 - df["p_assign_real"]) * df[
        "ret_if_not_called"
    ]

    stress_levels = None
    if stress:
        stress_levels = stress_price_levels(spot, stats, T)
        df["stress_ret_p05"] = (
            np.minimum(stress_levels.p05, df["strike"]) - spot + df["premium"]
        ) / spot
        df["stress_ret_p01"] = (
            np.minimum(stress_levels.p01, df["strike"]) - spot + df["premium"]
        ) / spot

    if roll_current_expiry and roll_current_strike is not None:
        if roll_current_expiry not in expiries:
            raise ValueError(f"Current expiry {roll_current_expiry} not found in chain.")
        current_chain = tk.option_chain(roll_current_expiry)
        current_calls = current_chain.calls
        current_row = current_calls[current_calls["strike"] == roll_current_strike]
        if current_row.empty:
            raise ValueError("Current strike not found in current expiry chain.")
        current_mid = mid_price(
            float(current_row["bid"].iloc[0]),
            float(current_row["ask"].iloc[0]),
            float(current_row["lastPrice"].iloc[0]),
        )
        df["roll_net_credit"] = df["premium"] - current_mid

    out_cols = [
        "contractSymbol",
        "strike",
        "premium",
        "sigma_iv",
        "delta_iv",
        "p_assign_iv",
        "p_assign_real",
        "premium_yield",
        "downside_buffer_%",
        "ret_if_called",
        "exp_return_iv",
        "exp_return_real",
        "openInterest",
        "volume",
        "bid",
        "ask",
    ]
    if stress:
        out_cols += ["stress_ret_p05", "stress_ret_p01"]
    if roll_current_expiry and roll_current_strike is not None:
        out_cols += ["roll_net_credit"]

    out = df[out_cols].sort_values("strike")
    return spot, expiry, days, out, stress_levels


def plot_risk_map(df: pd.DataFrame, output_dir: str):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    axes = axes.ravel()

    axes[0].plot(df["strike"], df["premium_yield"])
    axes[0].set_title("Strike vs Premium Yield")
    axes[0].set_xlabel("Strike")
    axes[0].set_ylabel("Premium / Spot")

    axes[1].plot(df["strike"], df["p_assign_iv"])
    axes[1].set_title("Strike vs Assignment Prob (IV)")
    axes[1].set_xlabel("Strike")
    axes[1].set_ylabel("P(assign)")

    axes[2].plot(df["strike"], df["exp_return_iv"])
    axes[2].set_title("Strike vs Expected Return (IV)")
    axes[2].set_xlabel("Strike")
    axes[2].set_ylabel("Expected Return")

    axes[3].plot(df["strike"], df["downside_buffer_%"])
    axes[3].set_title("Strike vs Downside Buffer (%)")
    axes[3].set_xlabel("Strike")
    axes[3].set_ylabel("Buffer %")

    fig.tight_layout()
    out_path = f"{output_dir}/risk_map.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def parse_args():
    parser = argparse.ArgumentParser(description="Covered call opportunity evaluator")
    parser.add_argument("--ticker", default="IHF")
    parser.add_argument("--expiry", default=None)
    parser.add_argument("--expiry-mode", choices=["nearest", "monthly"], default="nearest")
    parser.add_argument("--rf-rate", type=float, default=0.04)
    parser.add_argument("--use-put-iv", action="store_true")
    parser.add_argument("--min-oi", type=int, default=0)
    parser.add_argument("--min-vol", type=int, default=0)
    parser.add_argument("--stress", action="store_true")
    parser.add_argument("--output-csv", default=None)
    parser.add_argument("--plots", action="store_true")
    parser.add_argument("--output-dir", default=".")
    parser.add_argument("--roll-current-expiry", default=None)
    parser.add_argument("--roll-current-strike", type=float, default=None)
    return parser.parse_args()


def main():
    args = parse_args()

    spot, expiry, days, table, stress_levels = build_covered_call_risk_table(
        ticker=args.ticker,
        expiry=args.expiry,
        expiry_mode=args.expiry_mode,
        rf_rate=args.rf_rate,
        use_put_iv_if_missing=args.use_put_iv,
        min_open_interest=args.min_oi,
        min_volume=args.min_vol,
        stress=args.stress,
        roll_current_expiry=args.roll_current_expiry,
        roll_current_strike=args.roll_current_strike,
    )

    print(f"{args.ticker} spot: {spot:.2f} | Expiry: {expiry} | Days: {days} | Risk-free rate: {args.rf_rate:.2%}")
    if stress_levels:
        print(f"Stress levels: p05={stress_levels.p05:.2f}, p01={stress_levels.p01:.2f}")

    if args.output_csv:
        table.to_csv(args.output_csv, index=False)
        print(f"Saved table to {args.output_csv}")

    if args.plots:
        plot_risk_map(table, args.output_dir)
        print("Saved plots to risk_map.png")

    # Format display table
    display_cols = [
        "strike", "premium", "premium_yield", "downside_buffer_%",
        "p_assign_iv", "p_assign_real", "delta_iv",
        "exp_return_iv", "exp_return_real", "openInterest", "volume"
    ]
    if "stress_ret_p05" in table.columns:
        display_cols.extend(["stress_ret_p05", "stress_ret_p01"])
    if "roll_net_credit" in table.columns:
        display_cols.append("roll_net_credit")
    
    display = table[display_cols].copy()
    
    # Format percentages and decimals
    display["premium"] = display["premium"].map("${:.2f}".format)
    display["premium_yield"] = (display["premium_yield"] * 100).map("{:.2f}%".format)
    display["downside_buffer_%"] = display["downside_buffer_%"].map("{:.2f}%".format)
    display["p_assign_iv"] = (display["p_assign_iv"] * 100).map("{:.1f}%".format)
    display["p_assign_real"] = (display["p_assign_real"] * 100).map("{:.1f}%".format)
    display["delta_iv"] = display["delta_iv"].map("{:.3f}".format)
    display["exp_return_iv"] = (display["exp_return_iv"] * 100).map("{:.2f}%".format)
    display["exp_return_real"] = (display["exp_return_real"] * 100).map("{:.2f}%".format)
    
    if "stress_ret_p05" in display.columns:
        display["stress_ret_p05"] = (display["stress_ret_p05"] * 100).map("{:.2f}%".format)
        display["stress_ret_p01"] = (display["stress_ret_p01"] * 100).map("{:.2f}%".format)
    if "roll_net_credit" in display.columns:
        display["roll_net_credit"] = display["roll_net_credit"].map("${:.2f}".format)
    
    # Rename columns for display
    display.columns = [
        "Strike", "Premium", "Prem%", "Buffer%",
        "P(ITM-IV)", "P(ITM-Real)", "Delta",
        "ExpRet-IV", "ExpRet-Real", "OI", "Vol"
    ] + (["Stress5%", "Stress1%"] if "stress_ret_p05" in table.columns else []) + (["RollCredit"] if "roll_net_credit" in table.columns else [])
    
    print("\n" + display.to_string(index=False))


if __name__ == "__main__":
    main()
