# I'll create a fully self-contained Python script that backtests the "short bounce" strategy
# (RSI(2) oversold & bounce + Volume spike + IV stability or ATR-proxy),
# with optional flow confirmation via CSVs. The user can download and run it locally.
#
# The script will be saved to /mnt/data/bounce_backtest.py

# -*- coding: utf-8 -*-
"""
Short Bounce Backtester
=======================

A self-contained backtesting script for a short-term mean-reversion ("bounce") strategy:
- Entry requires ALL of:
  (R) RSI(2) oversold & upward reversal,
  (V) Volume spike (>= N x 20-day average),
  (I) IV stability (<= X percentage-points change d/d) OR ATR/Bollinger-bandwidth proxy.

Optional confirmation via options flow CSV (e.g., call_net_delta > 0).

Exit rules (choose one):
- time: fixed holding period (e.g., T+2)
- rsi80: exit when RSI(2) >= 80 (or user threshold)
- hybrid: first of (time OR rsi threshold) with optional ATR take-profit/stop-loss

Data sources
------------
- From Yahoo Finance via yfinance (internet required) by passing --ticker
- OR from a local CSV via --csv_path (must include Date,Open,High,Low,Close,Volume columns)
- Optional IV CSV via --iv_csv with columns: Date,IV (as % like 35.2 for 35.2%)
- Optional Flow CSV via --flow_csv with columns: Date,call_net_delta (positive for bullish)

Usage examples
--------------
1) With Yahoo Finance (internet required):
   python bounce_backtest.py --ticker LULU --start 2018-01-01 --end 2025-08-20 --exit_mode hybrid

2) With your own OHLCV CSV:
   python bounce_backtest.py --csv_path path/to/ohlcv.csv --exit_mode time --hold_days 2

3) Add IV CSV (percentage values) and Flow CSV:
   python bounce_backtest.py --ticker LULU --iv_csv iv_lulu.csv --flow_csv flow_lulu.csv --use_iv iv

Parameters (key ones)
---------------------
--rsi_period        (default 2) RSI lookback for entry/exit
--rsi_oversold      (default 10) Oversold threshold for entry
--rsi_exit          (default 80) Exit RSI threshold if using rsi-based/hybrid exit
--vol_mult          (default 1.8) Volume spike multiple vs 20-day average
--use_iv            (default atr_proxy) Options: "iv" or "atr_proxy"
--iv_change_pp      (default 2.0) Max absolute d/d change (percentage-points) for IV stability
--atr_period        (default 14) ATR lookback
--atr_proxy_window  (default 5) Window for ATR/Bandwidth stability proxy
--atr_stability_band(default 0.05) +/- band for stability (e.g., 0.05 => within ±5% of 5d mean)
--exit_mode         (default hybrid) Options: time, rsi80, hybrid
--hold_days         (default 2) Days to hold for time/hybrid exit
--tp_atr            (default 1.5) Take-profit in ATR multiples (hybrid only; set 0 to disable)
--sl_atr            (default 1.0) Stop-loss in ATR multiples (hybrid only; set 0 to disable)
--fees_bps          (default 1) Commission in basis points per trade leg
--slip_bps          (default 5) Slippage in basis points per trade leg

Outputs
-------
- Console summary metrics
- trades_{TICKER or CSV}.csv in the same folder as this script
- equity_{TICKER or CSV}.csv equity curve (1 unit per trade, sequential, no overlap)
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Optional, Tuple, List

import numpy as np
import pandas as pd

# yfinance is optional (only if fetching data by ticker)
try:
    import yfinance as yf
except Exception:
    yf = None

# plotly is optional (only if generating HTML report)
try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    import plotly.io as pio
except Exception:
    go = None
    make_subplots = None
    pio = None

# -----------------------------
# Indicator utilities
# -----------------------------
def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Classic Wilder RSI implementation."""
    s = series.astype(float)
    delta = s.diff()
    up = delta.clip(lower=0.0)
    down = -delta.clip(upper=0.0)

    # Wilder's smoothing
    roll_up = up.ewm(alpha=1/period, adjust=False).mean()
    roll_down = down.ewm(alpha=1/period, adjust=False).mean()

    rs = roll_up / (roll_down.replace(0, np.nan))
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    tr1 = (high - low).abs()
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1/period, adjust=False).mean()


def bollinger_bandwidth(close: pd.Series, period: int = 20, n_std: float = 2.0) -> pd.Series:
    ma = close.rolling(period).mean()
    std = close.rolling(period).std(ddof=0)
    upper = ma + n_std * std
    lower = ma - n_std * std
    bandwidth = (upper - lower) / ma
    return bandwidth


def zscore(series: pd.Series, window: int) -> pd.Series:
    mean = series.rolling(window).mean()
    std = series.rolling(window).std(ddof=0)
    return (series - mean) / std


# -----------------------------
# Data loaders
# -----------------------------
def load_ohlcv_from_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    # Expect columns: Date,Open,High,Low,Close,Volume
    # Normalize names
    cols = {c.lower(): c for c in df.columns}
    rename = {}
    for need in ['date', 'open', 'high', 'low', 'close', 'volume']:
        if need not in cols:
            # try title-case
            for c in df.columns:
                if c.lower() == need:
                    rename[c] = need.capitalize() if need != 'date' else 'Date'
        else:
            orig = cols[need]
            rename[orig] = need.capitalize() if need != 'date' else 'Date'
    if rename:
        df = df.rename(columns=rename)

    if 'Date' not in df.columns:
        raise ValueError("CSV must include a 'Date' column.")
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.sort_values('Date').set_index('Date')

    # Final column presence checks
    required = ['Open', 'High', 'Low', 'Close', 'Volume']
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"CSV missing columns: {missing}")
    return df


def load_ohlcv_from_yf(ticker: str, start: str, end: Optional[str]) -> pd.DataFrame:
    if yf is None:
        raise RuntimeError("yfinance is not installed. Install with: pip install yfinance")
    data = yf.download(ticker, start=start, end=end, auto_adjust=False, progress=False)
    if data is None or data.empty:
        raise RuntimeError(f"No data returned for ticker {ticker}.")
    data.index.name = 'Date'
    # Normalize columns
    keep = ['Open', 'High', 'Low', 'Close', 'Volume']
    df = data[keep].copy()
    return df


def load_iv_csv(path: str) -> pd.Series:
    """Load IV in PERCENT (e.g., 35.2 means 35.2%). Must have columns Date, IV"""
    ivdf = pd.read_csv(path)
    if 'Date' not in ivdf.columns:
        raise ValueError("IV CSV must have 'Date' column.")
    # Try to find IV column
    iv_col = None
    for c in ivdf.columns:
        if c.lower() in ('iv', 'iv30', 'impliedvol', 'implied_vol'):
            iv_col = c
            break
    if iv_col is None:
        raise ValueError("IV CSV must have 'IV' (percentage) column.")
    ivdf['Date'] = pd.to_datetime(ivdf['Date'])
    ivdf = ivdf.sort_values('Date').set_index('Date')
    iv = ivdf[iv_col].astype(float)
    return iv


def load_flow_csv(path: str) -> pd.DataFrame:
    """Load options flow with columns Date and at least call_net_delta (positive for bullish)."""
    fdf = pd.read_csv(path)
    if 'Date' not in fdf.columns:
        raise ValueError("Flow CSV must have 'Date' column.")
    fdf['Date'] = pd.to_datetime(fdf['Date'])
    fdf = fdf.sort_values('Date').set_index('Date')
    # Normalize likely columns
    candidates = [c for c in fdf.columns if c.lower() in ('call_net_delta','callnetdelta','call_delta_net','call_delta_notional')]
    if not candidates:
        raise ValueError("Flow CSV must include a 'call_net_delta' like column (see docstring).")
    fdf = fdf.rename(columns={candidates[0]: 'call_net_delta'})
    fdf['call_net_delta'] = fdf['call_net_delta'].astype(float)
    return fdf[['call_net_delta']]


# -----------------------------
# Backtest core
# -----------------------------
@dataclass
class Trade:
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_px: float
    exit_px: float
    hold_days: int
    ret_pct: float
    reason: str


def apply_slip_fee(price: float, slip_bps: float, fees_bps: float, side: str) -> float:
    """
    Apply slippage and fees in basis points to a trade price.
    side: 'buy' or 'sell'
    """
    # Total bps per leg
    adj = 1.0 + (slip_bps + fees_bps) / 10000.0
    if side == 'buy':
        return price * adj
    else:
        # on sell, we reduce received price
        return price / adj


def backtest(
    df: pd.DataFrame,
    rsi_period: int = 2,
    rsi_oversold: float = 10.0,
    rsi_exit: float = 80.0,
    vol_mult: float = 1.8,
    use_iv: str = "atr_proxy",  # "iv" or "atr_proxy"
    iv_series: Optional[pd.Series] = None,
    iv_change_pp: float = 2.0,
    atr_period: int = 14,
    atr_proxy_window: int = 5,
    atr_stability_band: float = 0.05,
    flow_df: Optional[pd.DataFrame] = None,
    require_flow_positive: bool = False,
    exit_mode: str = "hybrid",  # "time", "rsi80", "hybrid"
    hold_days: int = 2,
    tp_atr: float = 1.5,
    sl_atr: float = 1.0,
    fees_bps: float = 1.0,
    slip_bps: float = 5.0,
) -> Tuple[pd.DataFrame, pd.DataFrame, List[Trade]]:

    o = df['Open'].astype(float).copy()
    h = df['High'].astype(float).copy()
    l = df['Low'].astype(float).copy()
    c = df['Close'].astype(float).copy()
    v = df['Volume'].astype(float).copy()

    # Indicators
    rsi_ser = rsi(c, period=rsi_period)
    rsi_prev = rsi_ser.shift(1)
    rsi_bounce = (rsi_prev <= rsi_oversold) & (rsi_ser > rsi_prev)

    vol_ma20 = v.rolling(20).mean()
    vol_spike = (v / vol_ma20) >= vol_mult

    atr_ser = atr(h, l, c, period=atr_period)
    # Proxy stability via ATR and/or Bollinger bandwidth
    bb_bw = bollinger_bandwidth(c, period=20, n_std=2.0)
    if use_iv == "iv" and iv_series is not None:
        aligned_iv = iv_series.reindex(df.index).interpolate().ffill().bfill()
        iv_change = (aligned_iv - aligned_iv.shift(1)).abs()  # percentage points
        iv_stable = iv_change <= iv_change_pp
    else:
        # ATR stable around its short mean AND band-width stable
        atr_ratio = atr_ser / atr_ser.rolling(atr_proxy_window).mean()
        atr_stable = atr_ratio.between(1.0 - atr_stability_band, 1.0 + atr_stability_band)
        bw_ratio = bb_bw / bb_bw.rolling(atr_proxy_window).mean()
        bw_stable = bw_ratio.between(1.0 - atr_stability_band, 1.0 + atr_stability_band)
        iv_stable = atr_stable & bw_stable

    # Optional flow confirmation
    if flow_df is not None and require_flow_positive:
        flow = flow_df.reindex(df.index).ffill()
        flow_ok = flow['call_net_delta'] > 0
    else:
        flow_ok = pd.Series(True, index=df.index)

    # Final entry signal
    entry_signal = rsi_bounce & vol_spike & iv_stable & flow_ok

    # Backtest loop (no overlap trades, 1 unit per trade, enter at next day's open)
    trades: List[Trade] = []
    in_trade = False
    entry_idx = None
    entry_px = None
    stop_level = None
    tp_level = None
    entry_date = None
    bars_held = 0

    equity = []
    position = 0  # 0 or 1 (long)
    cash = 0.0
    last_price = c.iloc[0] if len(c) else 0.0

    for i, date in enumerate(df.index):
        price_close = c.iloc[i]

        # Evaluate exit if in trade
        if in_trade:
            bars_held += 1
            # Check intraday stop/tp using High/Low
            today_high = h.iloc[i]
            today_low = l.iloc[i]

            exit_reason = None
            exit_px = None

            # Hybrid/tp/sl: only if configured (>0) and we have atr
            if exit_mode in ("hybrid", "time", "rsi80"):
                # Stop-loss check (intra-day)
                if sl_atr and stop_level is not None and today_low <= stop_level:
                    exit_reason = f"stop_{sl_atr}ATR"
                    exit_px = stop_level  # assume stop executed at level
                # Take-profit check (intra-day)
                if exit_reason is None and tp_atr and tp_level is not None and today_high >= tp_level:
                    exit_reason = f"take_{tp_atr}ATR"
                    exit_px = tp_level

                # RSI exit
                if exit_reason is None and exit_mode in ("hybrid", "rsi80"):
                    if rsi_ser.iloc[i] >= rsi_exit:
                        exit_reason = f"rsi>={rsi_exit}"
                        exit_px = price_close

                # Time exit
                if exit_reason is None and exit_mode in ("hybrid", "time"):
                    if bars_held >= hold_days:
                        exit_reason = f"time_{hold_days}d"
                        exit_px = price_close

            if exit_reason is not None:
                # Apply fees & slippage
                sell_px = apply_slip_fee(exit_px, slip_bps, fees_bps, side='sell')
                ret_pct = (sell_px - entry_px) / entry_px * 100.0
                trades.append(Trade(entry_date, date, entry_px, sell_px, bars_held, ret_pct, exit_reason))
                in_trade = False
                entry_idx = None
                entry_px = None
                stop_level = None
                tp_level = None
                entry_date = None
                bars_held = 0
                position = 0
                cash += ret_pct  # for a synthetic equity metric (sum of %), not monetary

        # Evaluate entry (only when not in trade)
        if not in_trade:
            if entry_signal.iloc[i]:
                # Enter at next day's open (if available)
                if i + 1 < len(df.index):
                    nxt_open = o.iloc[i + 1]
                    # Apply buy slippage & fees
                    buy_px = apply_slip_fee(nxt_open, slip_bps, fees_bps, side='buy')
                    in_trade = True
                    entry_idx = i + 1
                    entry_px = buy_px
                    entry_date = df.index[i + 1]
                    bars_held = 0

                    # Set ATR-based stop/tp at entry
                    atr_at_entry = atr_ser.iloc[i + 1]
                    if sl_atr and atr_at_entry > 0:
                        stop_level = entry_px - sl_atr * atr_at_entry
                    else:
                        stop_level = None
                    if tp_atr and atr_at_entry > 0:
                        tp_level = entry_px + tp_atr * atr_at_entry
                    else:
                        tp_level = None

                    position = 1

        # Track a naive equity: sum of realized % + unrealized on current bar
        if in_trade and entry_px is not None:
            unreal = (price_close - entry_px) / entry_px * 100.0
            equity_val = cash + unreal
        else:
            equity_val = cash
        equity.append(equity_val)
        last_price = price_close

    # If still in trade at the end, close at last close
    if in_trade and entry_px is not None:
        sell_px = apply_slip_fee(last_price, slip_bps, fees_bps, side='sell')
        ret_pct = (sell_px - entry_px) / entry_px * 100.0
        trades.append(Trade(entry_date, df.index[-1], entry_px, sell_px, bars_held, ret_pct, "eod_close"))

    equity_series = pd.Series(equity, index=df.index, name='equity_%')

    # Compile trades DataFrame
    trades_df = pd.DataFrame([t.__dict__ for t in trades])
    if not trades_df.empty:
        trades_df['ret_mult'] = 1.0 + trades_df['ret_pct'] / 100.0
        stats = summary_stats(trades_df)
    else:
        stats = pd.Series(dtype=float)

    return trades_df, equity_series.to_frame(), trades


def summary_stats(trades_df: pd.DataFrame) -> pd.Series:
    n = len(trades_df)
    wins = (trades_df['ret_pct'] > 0).sum()
    win_rate = wins / n * 100.0 if n else 0.0
    avg_ret = trades_df['ret_pct'].mean() if n else 0.0
    med_ret = trades_df['ret_pct'].median() if n else 0.0
    avg_win = trades_df.loc[trades_df['ret_pct'] > 0, 'ret_pct'].mean() if wins else 0.0
    avg_loss = trades_df.loc[trades_df['ret_pct'] <= 0, 'ret_pct'].mean() if wins < n else 0.0
    profit_factor = (trades_df.loc[trades_df['ret_pct'] > 0, 'ret_pct'].sum() /
                     abs(trades_df.loc[trades_df['ret_pct'] <= 0, 'ret_pct'].sum())
                     if (wins and wins < n) else np.nan)
    expectancy = trades_df['ret_pct'].mean()

    out = pd.Series({
        'trades': n,
        'win_rate_%': win_rate,
        'avg_ret_%': avg_ret,
        'median_ret_%': med_ret,
        'avg_win_%': avg_win if not np.isnan(avg_win) else np.nan,
        'avg_loss_%': avg_loss if not np.isnan(avg_loss) else np.nan,
        'profit_factor': profit_factor,
        'expectancy_%': expectancy
    })
    return out


def main():
    p = argparse.ArgumentParser(description="Short Bounce Backtester")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--ticker', type=str, help='Ticker to fetch via yfinance (internet required)')
    src.add_argument('--tickers', type=str, nargs='+', help='Space/comma separated list of tickers (yfinance)')
    src.add_argument('--csv_path', type=str, help='Path to local OHLCV CSV (Date,Open,High,Low,Close,Volume)')
    p.add_argument('--start', type=str, default='2015-01-01', help='Start date (YYYY-MM-DD) for yfinance')
    p.add_argument('--end', type=str, default=None, help='End date (YYYY-MM-DD) for yfinance')
    p.add_argument('--wait_for_debugger', action='store_true', help='Wait for VS Code debugger to attach')

    # Entry params
    p.add_argument('--rsi_period', type=int, default=2)
    p.add_argument('--rsi_oversold', type=float, default=10.0)
    p.add_argument('--vol_mult', type=float, default=1.8)

    # IV/Proxy params
    p.add_argument('--use_iv', type=str, default='atr_proxy', choices=['iv','atr_proxy'])
    p.add_argument('--iv_csv', type=str, default=None, help='CSV with Date,IV (percent) for IV mode')
    p.add_argument('--iv_change_pp', type=float, default=2.0)
    p.add_argument('--atr_period', type=int, default=14)
    p.add_argument('--atr_proxy_window', type=int, default=5)
    p.add_argument('--atr_stability_band', type=float, default=0.05)

    # Flow
    p.add_argument('--flow_csv', type=str, default=None, help='CSV with Date,call_net_delta')
    p.add_argument('--require_flow_positive', action='store_true', help='Require call_net_delta>0 for entry')

    # Exit & risk
    p.add_argument('--exit_mode', type=str, default='hybrid', choices=['time','rsi80','hybrid'])
    p.add_argument('--hold_days', type=int, default=2)
    p.add_argument('--rsi_exit', type=float, default=80.0)
    p.add_argument('--tp_atr', type=float, default=1.5)
    p.add_argument('--sl_atr', type=float, default=1.0)

    # Costs
    p.add_argument('--fees_bps', type=float, default=1.0)
    p.add_argument('--slip_bps', type=float, default=5.0)

    args = p.parse_args()

    # Optional debug attach (moved from top-level)
    if args.wait_for_debugger:
        try:
            import debugpy
            debugpy.listen(('0.0.0.0', 5678))
            print("Waiting for debugger attach")
            debugpy.wait_for_client()
        except Exception as e:
            print(f"Debug attach failed: {e}")

    # Helper to maybe load IV/flow (single set applied to all when multiple tickers)
    def maybe_load_iv_and_flow() -> tuple[Optional[pd.Series], Optional[pd.DataFrame]]:
        iv_ser = None
        if args.use_iv == 'iv':
            if args.iv_csv is None:
                print("Warning: --use_iv iv but no --iv_csv provided. Falling back to ATR proxy.")
                args.use_iv = 'atr_proxy'
            else:
                iv_ser = load_iv_csv(args.iv_csv)
        fl_df = None
        if args.flow_csv:
            fl_df = load_flow_csv(args.flow_csv)
        return iv_ser, fl_df

    # Multi-ticker path
    results = {}
    if args.csv_path:
        df = load_ohlcv_from_csv(args.csv_path)
        name = args.csv_path.split('/')[-1].split('\\')[-1]
        iv_series, flow_df = maybe_load_iv_and_flow()
        trades_df, equity_df, _ = backtest(
            df=df,
            rsi_period=args.rsi_period,
            rsi_oversold=args.rsi_oversold,
            rsi_exit=args.rsi_exit,
            vol_mult=args.vol_mult,
            use_iv=args.use_iv,
            iv_series=iv_series,
            iv_change_pp=args.iv_change_pp,
            atr_period=args.atr_period,
            atr_proxy_window=args.atr_proxy_window,
            atr_stability_band=args.atr_stability_band,
            flow_df=flow_df,
            require_flow_positive=args.require_flow_positive,
            exit_mode=args.exit_mode,
            hold_days=args.hold_days,
            tp_atr=args.tp_atr,
            sl_atr=args.sl_atr,
            fees_bps=args.fees_bps,
            slip_bps=args.slip_bps,
        )
        trades_path = f"trades_{name.replace('.csv','')}.csv"
        equity_path = f"equity_{name.replace('.csv','')}.csv"
        trades_df.to_csv(trades_path, index=False)
        equity_df.to_csv(equity_path)
        results[name] = {
            'trades': trades_df,
            'equity': equity_df,
            'stats': summary_stats(trades_df) if not trades_df.empty else pd.Series(dtype=float)
        }
        print("\n=== Backtest Complete ===")
        print(f"Data source: {name}")
        print(f"Trades saved: {trades_path}")
        print(f"Equity saved: {equity_path}")
        if not trades_df.empty:
            print("\n--- Summary Stats ---")
            print(results[name]['stats'].to_string())
            print("\n--- First 10 trades ---")
            print(trades_df.head(10).to_string(index=False))
        else:
            print("No trades generated with the given parameters. Try relaxing thresholds.")
    elif args.tickers:
        # Flatten tickers (handle comma-separated chunks)
        tickers: List[str] = []
        for token in args.tickers:
            tickers.extend([t.strip().upper() for t in token.split(',') if t.strip()])
        tickers = list(dict.fromkeys(tickers))  # dedupe, preserve order

        iv_series, flow_df = maybe_load_iv_and_flow()
        print(f"Running backtest for {len(tickers)} tickers: {', '.join(tickers)}")
        for tkr in tickers:
            try:
                df = load_ohlcv_from_yf(tkr, start=args.start, end=args.end)
            except Exception as e:
                print(f"[Skip {tkr}] Data load error: {e}")
                continue

            trades_df, equity_df, _ = backtest(
                df=df,
                rsi_period=args.rsi_period,
                rsi_oversold=args.rsi_oversold,
                rsi_exit=args.rsi_exit,
                vol_mult=args.vol_mult,
                use_iv=args.use_iv,
                iv_series=iv_series,
                iv_change_pp=args.iv_change_pp,
                atr_period=args.atr_period,
                atr_proxy_window=args.atr_proxy_window,
                atr_stability_band=args.atr_stability_band,
                flow_df=flow_df,
                require_flow_positive=args.require_flow_positive,
                exit_mode=args.exit_mode,
                hold_days=args.hold_days,
                tp_atr=args.tp_atr,
                sl_atr=args.sl_atr,
                fees_bps=args.fees_bps,
                slip_bps=args.slip_bps,
            )

            trades_path = f"trades_{tkr}.csv"
            equity_path = f"equity_{tkr}.csv"
            trades_df.to_csv(trades_path, index=False)
            equity_df.to_csv(equity_path)
            results[tkr] = {
                'trades': trades_df,
                'equity': equity_df,
                'stats': summary_stats(trades_df) if not trades_df.empty else pd.Series(dtype=float)
            }
            print(f"[{tkr}] Trades saved: {trades_path}; Equity saved: {equity_path}; Trades: {len(trades_df)}")

        # Print compact rollup
        print("\n=== Multi-ticker Backtest Complete ===")
        if results:
            rollup = []
            for tkr, r in results.items():
                st = r['stats']
                trades_n = int(st.get('trades', 0)) if not st.empty else 0
                win_rate = float(st.get('win_rate_%', float('nan'))) if not st.empty else float('nan')
                expct = float(st.get('expectancy_%', float('nan'))) if not st.empty else float('nan')
                pf = float(st.get('profit_factor', float('nan'))) if not st.empty else float('nan')
                rollup.append((tkr, trades_n, win_rate, expct, pf))
            df_roll = pd.DataFrame(rollup, columns=['ticker','trades','win_rate_%','expectancy_%','profit_factor'])
            print(df_roll.to_string(index=False))
        else:
            print("No results generated.")
    else:
        # Single ticker path
        df = load_ohlcv_from_yf(args.ticker, start=args.start, end=args.end)
        name = args.ticker
        iv_series, flow_df = maybe_load_iv_and_flow()
        trades_df, equity_df, _ = backtest(
            df=df,
            rsi_period=args.rsi_period,
            rsi_oversold=args.rsi_oversold,
            rsi_exit=args.rsi_exit,
            vol_mult=args.vol_mult,
            use_iv=args.use_iv,
            iv_series=iv_series,
            iv_change_pp=args.iv_change_pp,
            atr_period=args.atr_period,
            atr_proxy_window=args.atr_proxy_window,
            atr_stability_band=args.atr_stability_band,
            flow_df=flow_df,
            require_flow_positive=args.require_flow_positive,
            exit_mode=args.exit_mode,
            hold_days=args.hold_days,
            tp_atr=args.tp_atr,
            sl_atr=args.sl_atr,
            fees_bps=args.fees_bps,
            slip_bps=args.slip_bps,
        )
        trades_path = f"trades_{name}.csv"
        equity_path = f"equity_{name}.csv"
        trades_df.to_csv(trades_path, index=False)
        equity_df.to_csv(equity_path)
        results[name] = {
            'trades': trades_df,
            'equity': equity_df,
            'stats': summary_stats(trades_df) if not trades_df.empty else pd.Series(dtype=float)
        }
        print("\n=== Backtest Complete ===")
        print(f"Data source: {name}")
        print(f"Trades saved: {trades_path}")
        print(f"Equity saved: {equity_path}")
        if not trades_df.empty:
            print("\n--- Summary Stats ---")
            print(results[name]['stats'].to_string())
            print("\n--- First 10 trades ---")
            print(trades_df.head(10).to_string(index=False))
        else:
            print("No trades generated with the given parameters. Try relaxing thresholds.")

    # Generate HTML report if plotly available
    if go is not None and results:
        try:
            from datetime import datetime
            # Build figure with equity curves and summary table
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                                specs=[[{"type": "xy"}], [{"type": "table"}]])
            # Equity curves
            for name, r in results.items():
                eq = r['equity']
                fig.add_trace(
                    go.Scatter(x=eq.index, y=eq['equity_%'], mode='lines', name=name),
                    row=1, col=1
                )
            fig.update_yaxes(title_text="Equity % (synthetic)", row=1, col=1)

            # Summary table
            rows = []
            for name, r in results.items():
                st = r['stats']
                rows.append([
                    name,
                    int(st.get('trades', 0)) if not st.empty else 0,
                    float(st.get('win_rate_%', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('avg_ret_%', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('median_ret_%', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('avg_win_%', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('avg_loss_%', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('profit_factor', float('nan'))) if not st.empty else float('nan'),
                    float(st.get('expectancy_%', float('nan'))) if not st.empty else float('nan'),
                ])
            headers = [
                "ticker", "trades", "win_rate_%", "avg_ret_%", "median_ret_%",
                "avg_win_%", "avg_loss_%", "profit_factor", "expectancy_%"
            ]
            if rows:
                cols = list(map(list, zip(*rows)))
                fig.add_trace(
                    go.Table(header=dict(values=headers),
                             cells=dict(values=cols)),
                    row=2, col=1
                )

            fig.update_layout(title_text="Short Bounce Backtest Report", height=800)
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            html_path = f"report_short_bounce_{ts}.html"
            pio.write_html(fig, file=html_path, auto_open=False, include_plotlyjs='cdn', full_html=True)
            print(f"HTML report saved: {html_path}")
        except Exception as e:
            print(f"Failed to generate HTML report: {e}")
    else:
        if results and go is None:
            print("Plotly not installed. Install with: pip install plotly")

if __name__ == '__main__':
    main()