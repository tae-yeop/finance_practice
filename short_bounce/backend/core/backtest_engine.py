"""
Core backtesting engine - refactored from original script
"""
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass
import logging

from .indicators import rsi, atr, bollinger_bandwidth
from .utils import apply_slip_fee

logger = logging.getLogger(__name__)


@dataclass
class Trade:
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_px: float
    exit_px: float
    hold_days: int
    ret_pct: float
    reason: str


class BacktestEngine:
    """Core backtesting engine"""
    
    def __init__(self):
        self.logger = logger
    
    def backtest_single_ticker(
        self,
        df: pd.DataFrame,
        rsi_period: int = 2, 
        rsi_oversold: float = 10.0, 
        rsi_exit: float = 80.0,
        vol_mult: float = 1.8,
        atr_period: int = 14, 
        atr_proxy_window: int = 5, 
        atr_stability_band: float = 0.05,
        exit_mode: str = "hybrid", 
        hold_days: int = 2, 
        tp_atr: float = 1.5, 
        sl_atr: float = 1.0,
        fees_bps: float = 1.0, 
        slip_bps: float = 5.0,
        min_price: float = 2.0, 
        min_dollar_vol_mn: float = 5.0,
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Run backtest on single ticker
        
        Returns:
            Tuple of (trades_df, equity_df)
        """
        try:
            df = df.copy()
            
            # Liquidity filter
            dollar_vol = (df['Close'] * df['Volume']) / 1e6
            liquid = (df['Close'] >= min_price) & (dollar_vol.rolling(20).mean() >= min_dollar_vol_mn)

            # RSI bounce condition
            rsi_ser = rsi(df['Close'], period=rsi_period)
            rsi_prev = rsi_ser.shift(1)
            rsi_bounce = (rsi_prev <= rsi_oversold) & (rsi_ser > rsi_prev)

            # Volume spike condition
            vol_ma20 = df['Volume'].rolling(20).mean()
            vol_spike = (df['Volume'] / vol_ma20) >= vol_mult

            # Volatility stability conditions
            atr_ser = atr(df['High'], df['Low'], df['Close'], period=atr_period)
            bb_bw = bollinger_bandwidth(df['Close'], period=20, n_std=2.0)

            # ATR stability
            atr_ma = atr_ser.rolling(atr_proxy_window).mean()
            atr_ratio = atr_ser / atr_ma.replace(0, np.nan)
            atr_stable = (atr_ratio >= (1.0 - atr_stability_band)) & (atr_ratio <= (1.0 + atr_stability_band))

            # Bollinger bandwidth stability
            bw_ma = bb_bw.rolling(atr_proxy_window).mean()
            bw_ratio = bb_bw / bw_ma.replace(0, np.nan)
            bw_stable = (bw_ratio >= (1.0 - atr_stability_band)) & (bw_ratio <= (1.0 + atr_stability_band))

            # Combined IV stability
            iv_stable = atr_stable & bw_stable

            # Final entry signal
            entry_signal = rsi_bounce & vol_spike & iv_stable & liquid

            # Convert boolean Series to numpy arrays to avoid pandas ambiguity warnings
            entry_signal = entry_signal.values

            # Initialize trade tracking
            trades: List[Trade] = []
            in_pos = False
            entry_px = None
            entry_date = None
            bars_held = 0
            stop_lvl = None
            tp_lvl = None
            equity = []
            cash = 0.0
            idx = df.index

            # Main backtest loop
            for i, d in enumerate(idx):
                close_i = df['Close'].iloc[i]
                high_i = df['High'].iloc[i]
                low_i = df['Low'].iloc[i]

                # Exit logic
                if in_pos:
                    bars_held += 1
                    reason = None
                    px_exit = None

                    # Stop loss check
                    if (sl_atr is not None) and (sl_atr != 0) and (stop_lvl is not None):
                        if float(low_i) <= float(stop_lvl):
                            reason = f"stop_{sl_atr}ATR"
                            px_exit = stop_lvl

                    # Take profit check
                    if (reason is None) and (tp_atr is not None) and (tp_atr != 0) and (tp_lvl is not None):
                        if float(high_i) >= float(tp_lvl):
                            reason = f"take_{tp_atr}ATR"
                            px_exit = tp_lvl

                    # RSI exit check
                    if (reason is None) and (exit_mode in ("hybrid", "rsi80")):
                        if i < len(rsi_ser) and not pd.isna(rsi_ser.iloc[i]):
                            rsi_val = float(rsi_ser.iloc[i])
                            if rsi_val >= rsi_exit:
                                reason = f"rsi>={rsi_exit}"
                                px_exit = close_i

                    # Time-based exit check
                    if (reason is None) and (exit_mode in ("hybrid", "time")) and (bars_held >= hold_days):
                        reason = f"time_{hold_days}d"
                        px_exit = close_i

                    # Execute exit
                    if reason is not None:
                        sell_px = apply_slip_fee(px_exit, slip_bps, fees_bps, side='sell')
                        ret = (sell_px - entry_px) / entry_px * 100.0
                        trades.append(Trade(entry_date, d, entry_px, sell_px, bars_held, ret, reason))
                        in_pos = False
                        entry_px = None
                        entry_date = None
                        bars_held = 0
                        stop_lvl = None
                        tp_lvl = None
                        cash += ret

                # Entry logic
                if not in_pos and i < len(entry_signal):
                    if entry_signal[i] and not pd.isna(entry_signal[i]) and i + 1 < len(idx):
                        nxt_open = df['Open'].iloc[i + 1]
                        buy_px = apply_slip_fee(nxt_open, slip_bps, fees_bps, side='buy')
                        in_pos = True
                        entry_px = buy_px
                        entry_date = idx[i + 1]
                        bars_held = 0

                        # Set stop and take profit levels
                        if i + 1 < len(atr_ser):
                            atr_now = atr_ser.iloc[i + 1]
                            if (sl_atr is not None) and (sl_atr != 0) and (not pd.isna(atr_now)) and (float(atr_now) > 0):
                                stop_lvl = buy_px - sl_atr * float(atr_now)
                            else:
                                stop_lvl = None
                            if (tp_atr is not None) and (tp_atr != 0) and (not pd.isna(atr_now)) and (float(atr_now) > 0):
                                tp_lvl = buy_px + tp_atr * float(atr_now)
                            else:
                                tp_lvl = None

                # Equity tracking
                eq = cash + ((close_i - entry_px) / entry_px * 100.0 if in_pos and entry_px is not None else 0.0)
                equity.append(eq)

            # Handle final position if still open
            if in_pos and entry_px is not None:
                sell_px = apply_slip_fee(df['Close'].iloc[-1], slip_bps, fees_bps, side='sell')
                ret = (sell_px - entry_px) / entry_px * 100.0
                trades.append(Trade(entry_date, idx[-1], entry_px, sell_px, bars_held, ret, "eod_close"))

            # Create result DataFrames
            trades_df = pd.DataFrame([t.__dict__ for t in trades])
            equity_df = pd.DataFrame({'equity_%': equity}, index=idx)
            
            return trades_df, equity_df

        except Exception as e:
            self.logger.error(f"Error in backtest_single_ticker: {e}")
            raise e

    def summarize_trades(self, trades: pd.DataFrame) -> Dict[str, float]:
        """Summarize trade statistics"""
        if trades is None or trades.empty:
            return {
                'trades': 0, 'win_rate_%': 0.0, 'avg_ret_%': 0.0, 'median_ret_%': 0.0,
                'avg_win_%': np.nan, 'avg_loss_%': np.nan, 'profit_factor': np.nan,
                'expectancy_%': 0.0
            }
        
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
        
        return {
            'trades': int(n), 'win_rate_%': win_rate, 'avg_ret_%': avg_ret,
            'median_ret_%': med_ret, 'avg_win_%': avg_win, 'avg_loss_%': avg_loss,
            'profit_factor': profit_factor, 'expectancy_%': expectancy
        }

    def run_universe_backtest(
        self,
        tickers: List[str],
        meta_df: Optional[pd.DataFrame],
    request,  # BacktestRequest object
    engine_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, pd.DataFrame]:
        """
        Run backtest on universe of tickers
        
        Args:
            tickers: List of ticker symbols
            meta_df: Optional metadata DataFrame with ticker info
            request: BacktestRequest with parameters
            
        Returns:
            Dictionary with 'per_ticker_results' and 'group_results' DataFrames
        """
        from .data_manager import DataManager
        
        data_manager = DataManager()
        results = []
        
        for ticker in tickers:
            try:
                # Load data for ticker
                df = data_manager.get_ticker_data(
                    ticker=ticker,
                    start_date=request.start_date,
                    end_date=request.end_date,
                    data_source=request.data_source.value,
                    csv_dir=request.csv_dir,
                    cache_dir=request.cache_dir,
                    yf_retries=request.yf_retries,
                    yf_pause=request.yf_pause,
                    yf_backoff=request.yf_backoff
                )
                
                if df is None or df.empty:
                    self.logger.warning(f"{ticker}: No data available")
                    continue
                
                # Run backtest
                # Choose params: merged strategy params or request fields
                p = engine_params or {
                    "rsi_period": request.rsi_period,
                    "rsi_oversold": request.rsi_oversold,
                    "rsi_exit": request.rsi_exit,
                    "vol_mult": request.vol_mult,
                    "atr_period": request.atr_period,
                    "atr_proxy_window": request.atr_proxy_window,
                    "atr_stability_band": request.atr_stability_band,
                    "exit_mode": request.exit_mode.value,
                    "hold_days": request.hold_days,
                    "tp_atr": request.tp_atr,
                    "sl_atr": request.sl_atr,
                    "fees_bps": request.fees_bps,
                    "slip_bps": request.slip_bps,
                    "min_price": request.min_price,
                    "min_dollar_vol_mn": request.min_dollar_vol_mn,
                }

                trades, equity = self.backtest_single_ticker(
                    df=df,
                    rsi_period=p.get("rsi_period", 2),
                    rsi_oversold=p.get("rsi_oversold", 10.0),
                    rsi_exit=p.get("rsi_exit", 80.0),
                    vol_mult=p.get("vol_mult", 1.8),
                    atr_period=p.get("atr_period", 14),
                    atr_proxy_window=p.get("atr_proxy_window", 5),
                    atr_stability_band=p.get("atr_stability_band", 0.05),
                    exit_mode=p.get("exit_mode", "hybrid"),
                    hold_days=p.get("hold_days", 2),
                    tp_atr=p.get("tp_atr", 1.5),
                    sl_atr=p.get("sl_atr", 1.0),
                    fees_bps=p.get("fees_bps", 1.0),
                    slip_bps=p.get("slip_bps", 5.0),
                    min_price=p.get("min_price", 2.0),
                    min_dollar_vol_mn=p.get("min_dollar_vol_mn", 5.0),
                )
                
                # Summarize results
                summary = self.summarize_trades(trades)
                summary['Ticker'] = ticker
                
                # Add metadata if available
                if meta_df is not None and ticker in meta_df.index:
                    row = meta_df.loc[ticker]
                    for col in meta_df.columns:
                        summary[col] = row[col]
                
                results.append(summary)
                
            except Exception as e:
                self.logger.error(f"{ticker}: Backtest failed - {e}")
                continue
        
        # Create results DataFrames
        per_ticker_results = pd.DataFrame(results)
        
        if per_ticker_results.empty:
            return {
                "per_ticker_results": per_ticker_results,
                "group_results": pd.DataFrame()
            }
        
        # Group results
        group_field = request.group_field
        if group_field not in per_ticker_results.columns:
            per_ticker_results[group_field] = 'Unknown'
        
        # Aggregate by group
        def agg_group(g: pd.DataFrame) -> pd.Series:
            trades = g['trades'].sum()
            gain = (g['avg_win_%'].fillna(0.0) * g['trades'] * (g['win_rate_%'] / 100.0)).sum()
            loss = (g['avg_loss_%'].fillna(0.0) * g['trades'] * (1 - g['win_rate_%'] / 100.0)).sum()
            profit_factor = (gain / abs(loss)) if loss != 0 else np.nan
            win_rate = (g['win_rate_%'] * g['trades']).sum() / max(1, trades)
            avg_ret = (g['avg_ret_%'] * g['trades']).sum() / max(1, trades)
            expectancy = (g['expectancy_%'] * g['trades']).sum() / max(1, trades)
            
            return pd.Series({
                'tickers': len(g),
                'trades': trades,
                'win_rate_%': win_rate,
                'avg_ret_%': avg_ret,
                'expectancy_%': expectancy,
                'profit_factor': profit_factor
            })
        
        group_series = per_ticker_results[group_field]
        data_no_groupcol = per_ticker_results.drop(columns=[group_field], errors='ignore')
        group_results = data_no_groupcol.groupby(group_series, dropna=False, group_keys=False).apply(agg_group).reset_index()
        group_results = group_results.rename(columns={'index': group_field})
        
        return {
            "per_ticker_results": per_ticker_results,
            "group_results": group_results
        }
