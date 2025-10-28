"""
Bounce Strategy – Universe Backtester (Multi-Data-Source, Fix4)
- Additional fixes for "The truth value of a Series is ambiguous" errors
- All Series boolean evaluations are now explicitly handled
"""
from __future__ import annotations

import argparse, os, time, random
from dataclasses import dataclass
from typing import Optional, List, Tuple, Dict

import numpy as np
import pandas as pd

# Optional imports
try:
    import yfinance as yf
except Exception:
    yf = None

try:
    from pandas_datareader import data as pdr
except Exception:
    pdr = None


# ---------------- Indicators ----------------
def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    s = series.astype(float)
    delta = s.diff()
    up = delta.clip(lower=0.0)
    down = -delta.clip(upper=0.0)
    roll_up = up.ewm(alpha=1/period, adjust=False).mean()
    roll_down = down.ewm(alpha=1/period, adjust=False).mean()
    rs = roll_up / (roll_down.replace(0, np.nan))
    out = 100.0 - (100.0 / (1.0 + rs))
    return out.fillna(50.0)


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    tr1 = (high - low).abs()
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1/period, adjust=False).mean()


def bollinger_bandwidth(close: pd.Series, period: int = 20, n_std: float = 2.0) -> pd.Series:
    ma = close.rolling(period).mean()
    std = close.rolling(period).std(ddof=0)
    upper = ma + n_std * std
    lower = ma - n_std * std
    return (upper - lower) / ma


def apply_slip_fee(price: float, slip_bps: float, fees_bps: float, side: str) -> float:
    adj = 1.0 + (slip_bps + fees_bps)/10000.0
    return price*adj if side=='buy' else price/adj


# ---------------- Data helpers ----------------
def cache_path(cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> Optional[str]:
    if not cache_dir:
        return None
    d = os.path.join(cache_dir, source)
    os.makedirs(d, exist_ok=True)
    end_sfx = end if end else "latest"
    fn = f"{ticker}_{start}_{end_sfx}.csv".replace(':','-')
    return os.path.join(d, fn)


def save_cache(df: pd.DataFrame, cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> None:
    cp = cache_path(cache_dir, source, ticker, start, end)
    if cp:
        df.to_csv(cp)


def load_cache(cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> Optional[pd.DataFrame]:
    cp = cache_path(cache_dir, source, ticker, start, end)
    if cp and os.path.exists(cp):
        try:
            df = pd.read_csv(cp, parse_dates=['Date']).set_index('Date')
            return df[['Open','High','Low','Close','Volume']].astype(float)
        except Exception:
            return None
    return None


def fetch_yahoo(ticker: str, start: str, end: Optional[str], retries=6, pause=1.0, backoff=1.8,
                cache_dir: Optional[str]=None) -> pd.DataFrame:
    if yf is None:
        raise RuntimeError("yfinance not installed. pip install yfinance")
    cached = load_cache(cache_dir, 'yahoo', ticker, start, end)
    if cached is not None:
        return cached
    wait = max(0.2, pause); last_err = None
    for k in range(retries):
        try:
            data = yf.download(ticker, start=start, end=end, auto_adjust=False, progress=False, threads=False)
            if data is not None and not data.empty:
                data.index.name = 'Date'
                out = data[['Open','High','Low','Close','Volume']].copy().astype(float)
                save_cache(out, cache_dir, 'yahoo', ticker, start, end)
                return out
            last_err = RuntimeError("Empty data")
        except Exception as e:
            last_err = e
        time.sleep(wait * (backoff ** k) * (1 + 0.25*np.random.rand()))
    raise RuntimeError(f"Yahoo fetch failed for {ticker}: {last_err}")


def fetch_stooq(ticker: str, start: str, end: Optional[str], cache_dir: Optional[str]=None) -> pd.DataFrame:
    if pdr is None:
        raise RuntimeError("pandas-datareader not installed. pip install pandas-datareader")
    cached = load_cache(cache_dir, 'stooq', ticker, start, end)
    if cached is not None:
        return cached
    last_err = None
    for tk in (ticker, f"{ticker}.US"):
        try:
            df = pdr.DataReader(tk, 'stooq', start=start, end=end)
            if df is not None and not df.empty:
                df = df[['Open','High','Low','Close','Volume']].copy().astype(float)
                df.index.name = 'Date'
                df = df.sort_index()
                save_cache(df, cache_dir, 'stooq', ticker, start, end)
                return df
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Stooq fetch failed for {ticker}: {last_err}")


def load_csv_dir(csv_dir: str, ticker: str) -> pd.DataFrame:
    path = os.path.join(csv_dir, f"{ticker}.csv")
    df = pd.read_csv(path, parse_dates=['Date']).set_index('Date')
    return df[['Open','High','Low','Close','Volume']].astype(float)


# ---------------- Backtest (single ticker) ----------------
@dataclass
class Trade:
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_px: float
    exit_px: float
    hold_days: int
    ret_pct: float
    reason: str


def backtest_single(
    df: pd.DataFrame,
    rsi_period: int = 2, rsi_oversold: float = 10.0, rsi_exit: float = 80.0,
    vol_mult: float = 1.8,
    atr_period: int = 14, atr_proxy_window: int = 5, atr_stability_band: float = 0.05,
    exit_mode: str = "hybrid", hold_days: int = 2, tp_atr: float = 1.5, sl_atr: float = 1.0,
    fees_bps: float = 1.0, slip_bps: float = 5.0,
    min_price: float = 2.0, min_dollar_vol_mn: float = 5.0,
) -> Tuple[pd.DataFrame, pd.DataFrame]:

    try:
        df = df.copy()
        dollar_vol = (df['Close'] * df['Volume'])/1e6
        liquid = (df['Close'] >= min_price) & (dollar_vol.rolling(20).mean() >= min_dollar_vol_mn)

        rsi_ser = rsi(df['Close'], period=rsi_period)
        rsi_prev = rsi_ser.shift(1)
        rsi_bounce = (rsi_prev <= rsi_oversold) & (rsi_ser > rsi_prev)

        vol_ma20 = df['Volume'].rolling(20).mean()
        vol_spike = (df['Volume'] / vol_ma20) >= vol_mult

        atr_ser = atr(df['High'], df['Low'], df['Close'], period=atr_period)
        bb_bw = bollinger_bandwidth(df['Close'], period=20, n_std=2.0)

        atr_ma = atr_ser.rolling(atr_proxy_window).mean()
        atr_ratio = atr_ser / atr_ma.replace(0, np.nan)
        atr_stable = (atr_ratio >= (1.0 - atr_stability_band)) & (atr_ratio <= (1.0 + atr_stability_band))

        bw_ma = bb_bw.rolling(atr_proxy_window).mean()
        bw_ratio = bb_bw / bw_ma.replace(0, np.nan)
        bw_stable = (bw_ratio >= (1.0 - atr_stability_band)) & (bw_ratio <= (1.0 + atr_stability_band))

        iv_stable = atr_stable & bw_stable

        entry_signal = rsi_bounce & vol_spike & iv_stable & liquid

        # Convert all boolean Series to numpy arrays to avoid ambiguity
        liquid = liquid.values
        rsi_bounce = rsi_bounce.values
        vol_spike = vol_spike.values
        atr_stable = atr_stable.values
        bw_stable = bw_stable.values
        iv_stable = iv_stable.values
        entry_signal = entry_signal.values

        trades: List[Trade] = []
        in_pos = False
        entry_px = None; entry_date = None; bars_held = 0
        stop_lvl = None; tp_lvl = None
        equity = []; cash = 0.0
        idx = df.index

        for i, d in enumerate(idx):
            close_i = df['Close'].iloc[i]
            high_i  = df['High'].iloc[i]
            low_i   = df['Low'].iloc[i]

            # --- Exit checks ---
            if in_pos:
                bars_held += 1
                reason = None; px_exit = None

                # Stop loss check
                if (sl_atr is not None) and (sl_atr != 0) and (stop_lvl is not None):
                    if float(low_i) <= float(stop_lvl):
                        reason = f"stop_{sl_atr}ATR"; px_exit = stop_lvl

                # Take profit check
                if (reason is None) and (tp_atr is not None) and (tp_atr != 0) and (tp_lvl is not None):
                    if float(high_i) >= float(tp_lvl):
                        reason = f"take_{tp_atr}ATR"; px_exit = tp_lvl

                # RSI exit check
                if (reason is None) and (exit_mode in ("hybrid","rsi80")):
                    if i < len(rsi_ser) and not pd.isna(rsi_ser.iloc[i]):
                        rsi_val = float(rsi_ser.iloc[i])
                        if rsi_val >= rsi_exit:
                            reason = f"rsi>={rsi_exit}"; px_exit = close_i

                # Time-based exit check
                if (reason is None) and (exit_mode in ("hybrid","time")) and (bars_held >= hold_days):
                    reason = f"time_{hold_days}d"; px_exit = close_i

                if reason is not None:
                    sell_px = apply_slip_fee(px_exit, slip_bps, fees_bps, side='sell')
                    ret = (sell_px - entry_px)/entry_px * 100.0
                    trades.append(Trade(entry_date, d, entry_px, sell_px, bars_held, ret, reason))
                    in_pos = False; entry_px = None; entry_date = None; bars_held = 0
                    stop_lvl = None; tp_lvl = None; cash += ret

            # --- Entry check ---
            if not in_pos and i < len(entry_signal):
                # Use numpy array indexing to avoid Series ambiguity
                if entry_signal[i] and not pd.isna(entry_signal[i]) and i + 1 < len(idx):
                    nxt_open = df['Open'].iloc[i+1]
                    buy_px = apply_slip_fee(nxt_open, slip_bps, fees_bps, side='buy')
                    in_pos = True; entry_px = buy_px; entry_date = idx[i+1]; bars_held = 0
                    
                    # Set stop and take profit levels
                    if i+1 < len(atr_ser):
                        atr_now = atr_ser.iloc[i+1]
                        if (sl_atr is not None) and (sl_atr != 0) and (not pd.isna(atr_now)) and (float(atr_now) > 0):
                            stop_lvl = buy_px - sl_atr * float(atr_now)
                        else:
                            stop_lvl = None
                        if (tp_atr is not None) and (tp_atr != 0) and (not pd.isna(atr_now)) and (float(atr_now) > 0):
                            tp_lvl = buy_px + tp_atr * float(atr_now)
                        else:
                            tp_lvl = None

            # Equity bookkeeping
            eq = cash + ((close_i - entry_px)/entry_px * 100.0 if in_pos and entry_px is not None else 0.0)
            equity.append(eq)

        # Handle final position if still open
        if in_pos and entry_px is not None:
            sell_px = apply_slip_fee(df['Close'].iloc[-1], slip_bps, fees_bps, side='sell')
            ret = (sell_px - entry_px)/entry_px * 100.0
            trades.append(Trade(entry_date, idx[-1], entry_px, sell_px, bars_held, ret, "eod_close"))

        trades_df = pd.DataFrame([t.__dict__ for t in trades])
        equity_df = pd.DataFrame({'equity_%': equity}, index=idx)
        return trades_df, equity_df
        
    except Exception as e:
        print(f"[DEBUG] Error in backtest_single: {e}")
        import traceback
        traceback.print_exc()
        raise e


def summarize_trades(trades: pd.DataFrame) -> Dict[str, float]:
    if trades is None or trades.empty:
        return {'trades': 0, 'win_rate_%': 0.0, 'avg_ret_%': 0.0, 'median_ret_%': 0.0,
                'avg_win_%': np.nan, 'avg_loss_%': np.nan, 'profit_factor': np.nan,
                'expectancy_%': 0.0}
    n = len(trades)
    wins = (trades['ret_pct'] > 0).sum()
    win_rate = wins / n * 100.0
    avg_ret = trades['ret_pct'].mean()
    med_ret = trades['ret_pct'].median()
    avg_win = trades.loc[trades['ret_pct'] > 0, 'ret_pct'].mean() if wins else np.nan
    avg_loss = trades.loc[trades['ret_pct'] <= 0, 'ret_pct'].mean() if wins < n else np.nan
    gain_sum = trades.loc[trades['ret_pct'] > 0, 'ret_pct'].sum()
    loss_sum = trades.loc[trades['ret_pct'] <= 0, 'ret_pct'].sum()
    profit_factor = (gain_sum / abs(loss_sum)) if (wins and wins < n and loss_sum != 0) else np.nan
    expectancy = avg_ret
    return {'trades': int(n), 'win_rate_%': win_rate, 'avg_ret_%': avg_ret,
            'median_ret_%': med_ret, 'avg_win_%': avg_win, 'avg_loss_%': avg_loss,
            'profit_factor': profit_factor, 'expectancy_%': expectancy}


# ---------------- Universe runner ----------------
def run_universe(
    tickers: List[str],
    meta_df: Optional[pd.DataFrame],
    start: str, end: Optional[str],
    data_source: str, csv_dir: Optional[str],
    group_field: str,
    rsi_period: int, rsi_oversold: float, rsi_exit: float,
    vol_mult: float, atr_period: int, atr_proxy_window: int, atr_stability_band: float,
    exit_mode: str, hold_days: int, tp_atr: float, sl_atr: float,
    fees_bps: float, slip_bps: float, min_price: float, min_dollar_vol_mn: float,
    cache_dir: Optional[str], yf_retries: int, yf_pause: float, yf_backoff: float,
) -> Tuple[pd.DataFrame, pd.DataFrame]:

    results = []

    for t in tickers:
        df = None; last_err = None
        sources = ['yahoo','stooq'] if data_source == 'hybrid' else [data_source]
        for src in sources:
            try:
                if src == 'yahoo':
                    df = fetch_yahoo(t, start, end, retries=yf_retries, pause=yf_pause, backoff=yf_backoff, cache_dir=cache_dir)
                elif src == 'stooq':
                    df = fetch_stooq(t, start, end, cache_dir=cache_dir)
                elif src == 'csv_folder':
                    df = load_csv_dir(csv_dir, t)
                else:
                    raise RuntimeError(f"Unknown data source: {src}")
                break
            except Exception as e:
                last_err = e; df = None
        if df is None or df.empty:
            print(f"[WARN] {t}: data load failed: {last_err}")
            continue

        try:
            trades, equity = backtest_single(
                df=df,
                rsi_period=rsi_period, rsi_oversold=rsi_oversold, rsi_exit=rsi_exit,
                vol_mult=vol_mult, atr_period=atr_period,
                atr_proxy_window=atr_proxy_window, atr_stability_band=atr_stability_band,
                exit_mode=exit_mode, hold_days=hold_days, tp_atr=tp_atr, sl_atr=sl_atr,
                fees_bps=fees_bps, slip_bps=slip_bps,
                min_price=min_price, min_dollar_vol_mn=min_dollar_vol_mn,
            )
            summ = summarize_trades(trades)
            summ['Ticker'] = t
            if meta_df is not None and t in meta_df.index:
                row = meta_df.loc[t]
                for col in meta_df.columns:
                    summ[col] = row[col]
            results.append(summ)
        except Exception as e:
            print(f"[WARN] {t}: backtest failed: {e}")
            continue

    per_ticker_results = pd.DataFrame(results)
    if per_ticker_results.empty:
        return per_ticker_results, pd.DataFrame()

    if group_field not in per_ticker_results.columns:
        per_ticker_results[group_field] = 'Unknown'

    def agg_group(g: pd.DataFrame) -> pd.Series:
        trades = g['trades'].sum()
        gain = (g['avg_win_%'].fillna(0.0) * g['trades'] * (g['win_rate_%']/100.0)).sum()
        loss = (g['avg_loss_%'].fillna(0.0) * g['trades'] * (1 - g['win_rate_%']/100.0)).sum()
        profit_factor = (gain / abs(loss)) if loss != 0 else np.nan
        win_rate = (g['win_rate_%'] * g['trades']).sum() / max(1, trades)
        avg_ret = (g['avg_ret_%'] * g['trades']).sum() / max(1, trades)
        expectancy = (g['expectancy_%'] * g['trades']).sum() / max(1, trades)
        return pd.Series({'tickers': len(g), 'trades': trades, 'win_rate_%': win_rate,
                          'avg_ret_%': avg_ret, 'expectancy_%': expectancy, 'profit_factor': profit_factor})

    # Compatibility-safe groupby apply (no FutureWarning):
    # Drop the grouping column from data before apply, and group by its Series in parallel.
    group_series = per_ticker_results[group_field]
    data_no_groupcol = per_ticker_results.drop(columns=[group_field], errors='ignore')
    group_results = data_no_groupcol.groupby(group_series, dropna=False, group_keys=False).apply(agg_group).reset_index()
    group_results = group_results.rename(columns={'index': group_field})
    return per_ticker_results, group_results


def main():
    ap = argparse.ArgumentParser(description="Bounce Strategy – Universe Backtester (Multi-Data-Source, Fix4)")

    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument('--tickers', type=str)
    src.add_argument('--universe_csv', type=str, help='CSV with columns: Ticker[,Sector,Industry,Theme,...]')

    ap.add_argument('--data_source', type=str, choices=['hybrid','yahoo','stooq','csv_folder'], default='yahoo')
    ap.add_argument('--csv_dir', type=str, default=None)
    ap.add_argument('--start', type=str, default='2015-01-01')
    ap.add_argument('--end', type=str, default=None)

    ap.add_argument('--group_field', type=str, default='Sector')

    ap.add_argument('--rsi_period', type=int, default=2)
    ap.add_argument('--rsi_oversold', type=float, default=10.0)
    ap.add_argument('--rsi_exit', type=float, default=80.0)
    ap.add_argument('--vol_mult', type=float, default=1.8)
    ap.add_argument('--atr_period', type=int, default=14)
    ap.add_argument('--atr_proxy_window', type=int, default=5)
    ap.add_argument('--atr_stability_band', type=float, default=0.05)
    ap.add_argument('--exit_mode', type=str, choices=['time','rsi80','hybrid'], default='hybrid')
    ap.add_argument('--hold_days', type=int, default=2)
    ap.add_argument('--tp_atr', type=float, default=1.5)
    ap.add_argument('--sl_atr', type=float, default=1.0)
    ap.add_argument('--fees_bps', type=float, default=1.0)
    ap.add_argument('--slip_bps', type=float, default=5.0)

    ap.add_argument('--min_price', type=float, default=2.0)
    ap.add_argument('--min_dollar_vol_mn', type=float, default=5.0)

    ap.add_argument('--cache_dir', type=str, default=None)
    ap.add_argument('--yf_retries', type=int, default=8)
    ap.add_argument('--yf_pause', type=float, default=1.5)
    ap.add_argument('--yf_backoff', type=float, default=2.0)

    args = ap.parse_args()

    if args.universe_csv:
        uni = pd.read_csv(args.universe_csv)
        if 'Ticker' not in uni.columns:
            raise ValueError("universe_csv must have a 'Ticker' column")
        meta_cols = [c for c in uni.columns if c != 'Ticker']
        meta_df = uni.set_index('Ticker')[meta_cols] if meta_cols else None
        tickers = uni['Ticker'].astype(str).str.upper().unique().tolist()
    else:
        tickers = [t.strip().upper() for t in args.tickers.split(',') if t.strip()]
        meta_df = None

    per_ticker, group = run_universe(
        tickers=tickers, meta_df=meta_df, start=args.start, end=args.end,
        data_source=args.data_source, csv_dir=args.csv_dir,
        group_field=args.group_field,
        rsi_period=args.rsi_period, rsi_oversold=args.rsi_oversold, rsi_exit=args.rsi_exit,
        vol_mult=args.vol_mult, atr_period=args.atr_period, atr_proxy_window=args.atr_proxy_window, atr_stability_band=args.atr_stability_band,
        exit_mode=args.exit_mode, hold_days=args.hold_days, tp_atr=args.tp_atr, sl_atr=args.sl_atr,
        fees_bps=args.fees_bps, slip_bps=args.slip_bps, min_price=args.min_price, min_dollar_vol_mn=args.min_dollar_vol_mn,
        cache_dir=args.cache_dir, yf_retries=args.yf_retries, yf_pause=args.yf_pause, yf_backoff=args.yf_backoff,
    )

    out1 = 'per_ticker_results.csv'
    out2 = f'group_results_by_{args.group_field}.csv'
    per_ticker.to_csv(out1, index=False)
    group.to_csv(out2, index=False)
    print(f"[OK] Saved: {out1}, {out2}")
    if group is None or group.empty or 'profit_factor' not in group.columns:
        print("\n(No group metrics to display — likely no valid trades or all tickers failed to download.)")
    else:
        print("\nTop groups by profit_factor:")
        print(group.sort_values('profit_factor', ascending=False).head(10).to_string(index=False))


if __name__ == '__main__':
    main()