"""
Technical indicators for trading strategies
"""
import pandas as pd
import numpy as np


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """
    Calculate Relative Strength Index (RSI)
    
    Args:
        series: Price series (typically close prices)
        period: RSI calculation period
        
    Returns:
        RSI values as pandas Series
    """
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
    """
    Calculate True Range
    
    Args:
        high: High prices
        low: Low prices  
        close: Close prices
        
    Returns:
        True Range values
    """
    prev_close = close.shift(1)
    tr1 = (high - low).abs()
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    return pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    """
    Calculate Average True Range (ATR)
    
    Args:
        high: High prices
        low: Low prices
        close: Close prices
        period: ATR calculation period
        
    Returns:
        ATR values
    """
    tr = true_range(high, low, close)
    return tr.ewm(alpha=1/period, adjust=False).mean()


def bollinger_bandwidth(close: pd.Series, period: int = 20, n_std: float = 2.0) -> pd.Series:
    """
    Calculate Bollinger Bands Bandwidth
    
    Args:
        close: Close prices
        period: Moving average period
        n_std: Number of standard deviations
        
    Returns:
        Bollinger Bandwidth values
    """
    ma = close.rolling(period).mean()
    std = close.rolling(period).std(ddof=0)
    upper = ma + n_std * std
    lower = ma - n_std * std
    return (upper - lower) / ma
