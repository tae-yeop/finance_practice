"""
Data management module for fetching and caching market data
"""
import os
import time
import pandas as pd
import numpy as np
from typing import Optional, List
import logging

# Optional imports
try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    from pandas_datareader import data as pdr
except ImportError:
    pdr = None

logger = logging.getLogger(__name__)


class DataManager:
    """Manages data fetching, caching, and loading for different sources"""
    
    def __init__(self):
        self.logger = logger
    
    def cache_path(self, cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> Optional[str]:
        """Generate cache file path"""
        if not cache_dir:
            return None
        d = os.path.join(cache_dir, source)
        os.makedirs(d, exist_ok=True)
        end_sfx = end if end else "latest"
        fn = f"{ticker}_{start}_{end_sfx}.csv".replace(':', '-')
        return os.path.join(d, fn)
    
    def save_cache(self, df: pd.DataFrame, cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> None:
        """Save DataFrame to cache"""
        cp = self.cache_path(cache_dir, source, ticker, start, end)
        if cp:
            df.to_csv(cp)
    
    def load_cache(self, cache_dir: Optional[str], source: str, ticker: str, start: str, end: Optional[str]) -> Optional[pd.DataFrame]:
        """Load DataFrame from cache"""
        cp = self.cache_path(cache_dir, source, ticker, start, end)
        if cp and os.path.exists(cp):
            try:
                df = pd.read_csv(cp, parse_dates=['Date']).set_index('Date')
                return df[['Open', 'High', 'Low', 'Close', 'Volume']].astype(float)
            except Exception as e:
                self.logger.warning(f"Failed to load cache for {ticker}: {e}")
                return None
        return None
    
    def fetch_yahoo(
        self, 
        ticker: str, 
        start: str, 
        end: Optional[str], 
        retries: int = 6,
        pause: float = 1.0, 
        backoff: float = 1.8,
        cache_dir: Optional[str] = None
    ) -> pd.DataFrame:
        """Fetch data from Yahoo Finance"""
        if yf is None:
            raise RuntimeError("yfinance not installed. pip install yfinance")
        
        # Check cache first
        cached = self.load_cache(cache_dir, 'yahoo', ticker, start, end)
        if cached is not None:
            return cached
        
        wait = max(0.2, pause)
        last_err = None
        
        for k in range(retries):
            try:
                data = yf.download(
                    ticker, 
                    start=start, 
                    end=end, 
                    auto_adjust=False, 
                    progress=False, 
                    threads=False
                )
                
                if data is not None and not data.empty:
                    data.index.name = 'Date'
                    out = data[['Open', 'High', 'Low', 'Close', 'Volume']].copy().astype(float)
                    self.save_cache(out, cache_dir, 'yahoo', ticker, start, end)
                    return out
                    
                last_err = RuntimeError("Empty data")
                
            except Exception as e:
                last_err = e
                self.logger.warning(f"Yahoo fetch attempt {k+1} failed for {ticker}: {e}")
                
            time.sleep(wait * (backoff ** k) * (1 + 0.25 * np.random.rand()))
        
        raise RuntimeError(f"Yahoo fetch failed for {ticker} after {retries} attempts: {last_err}")
    
    def fetch_stooq(
        self, 
        ticker: str, 
        start: str, 
        end: Optional[str],
        cache_dir: Optional[str] = None
    ) -> pd.DataFrame:
        """Fetch data from Stooq"""
        if pdr is None:
            raise RuntimeError("pandas-datareader not installed. pip install pandas-datareader")
        
        # Check cache first
        cached = self.load_cache(cache_dir, 'stooq', ticker, start, end)
        if cached is not None:
            return cached
        
        last_err = None
        for tk in (ticker, f"{ticker}.US"):
            try:
                df = pdr.DataReader(tk, 'stooq', start=start, end=end)
                if df is not None and not df.empty:
                    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].copy().astype(float)
                    df.index.name = 'Date'
                    df = df.sort_index()
                    self.save_cache(df, cache_dir, 'stooq', ticker, start, end)
                    return df
            except Exception as e:
                last_err = e
        
        raise RuntimeError(f"Stooq fetch failed for {ticker}: {last_err}")
    
    def load_csv_dir(self, csv_dir: str, ticker: str) -> pd.DataFrame:
        """Load data from CSV directory"""
        path = os.path.join(csv_dir, f"{ticker}.csv")
        if not os.path.exists(path):
            raise FileNotFoundError(f"CSV file not found: {path}")
            
        df = pd.read_csv(path, parse_dates=['Date']).set_index('Date')
        return df[['Open', 'High', 'Low', 'Close', 'Volume']].astype(float)
    
    def get_ticker_data(
        self,
        ticker: str,
        start_date: str,
        end_date: Optional[str],
        data_source: str,
        csv_dir: Optional[str] = None,
        cache_dir: Optional[str] = None,
        yf_retries: int = 8,
        yf_pause: float = 1.5,
        yf_backoff: float = 2.0
    ) -> Optional[pd.DataFrame]:
        """
        Get data for a ticker from specified source
        
        Args:
            ticker: Ticker symbol
            start_date: Start date string
            end_date: End date string (optional)
            data_source: Data source ('yahoo', 'stooq', 'hybrid', 'csv_folder')
            csv_dir: CSV directory path (for csv_folder source)
            cache_dir: Cache directory path
            yf_retries: Yahoo Finance retry attempts
            yf_pause: Yahoo Finance pause between requests
            yf_backoff: Yahoo Finance backoff multiplier
            
        Returns:
            DataFrame with OHLCV data or None if failed
        """
        df = None
        last_err = None
        
        # Determine sources to try
        if data_source == 'hybrid':
            sources = ['yahoo', 'stooq']
        else:
            sources = [data_source]
        
        for source in sources:
            try:
                if source == 'yahoo':
                    df = self.fetch_yahoo(
                        ticker, start_date, end_date,
                        retries=yf_retries, pause=yf_pause, backoff=yf_backoff,
                        cache_dir=cache_dir
                    )
                elif source == 'stooq':
                    df = self.fetch_stooq(ticker, start_date, end_date, cache_dir=cache_dir)
                elif source == 'csv_folder':
                    if not csv_dir:
                        raise ValueError("csv_dir must be provided for csv_folder source")
                    df = self.load_csv_dir(csv_dir, ticker)
                else:
                    raise ValueError(f"Unknown data source: {source}")
                
                if df is not None and not df.empty:
                    break
                    
            except Exception as e:
                last_err = e
                self.logger.warning(f"{ticker}: Failed to fetch from {source} - {e}")
                df = None
        
        if df is None:
            self.logger.error(f"{ticker}: All data sources failed. Last error: {last_err}")
        
        return df
