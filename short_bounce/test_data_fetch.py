#!/usr/bin/env python3
"""
Test script to verify data fetching and basic visualization
"""
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from backend.core.data_manager import DataManager
import pandas as pd
import matplotlib.pyplot as plt

def test_data_fetch():
    """Test fetching data from Yahoo Finance"""
    print("Testing data fetch...")
    
    dm = DataManager()
    
    # Test Yahoo Finance data fetch
    tickers = ['NVDA', 'TSLA', 'AMD']
    start_date = '2024-01-01'
    end_date = '2024-12-31'
    
    for ticker in tickers:
        print(f"\nFetching {ticker}...")
        try:
            df = dm.get_ticker_data(
                ticker=ticker,
                start_date=start_date,
                end_date=end_date,
                data_source='yahoo',
                cache_dir='./cache_test'
            )
            
            if df is not None and not df.empty:
                print(f"✅ {ticker}: Successfully fetched {len(df)} rows")
                print(f"   Date range: {df.index.min()} to {df.index.max()}")
                print(f"   Columns: {list(df.columns)}")
                print(f"   Sample data:")
                print(df.head(3))
                
                # Create simple price chart
                plt.figure(figsize=(10, 6))
                plt.plot(df.index, df['Close'], label=f'{ticker} Close Price')
                plt.title(f'{ticker} Stock Price')
                plt.xlabel('Date')
                plt.ylabel('Price ($)')
                plt.legend()
                plt.xticks(rotation=45)
                plt.tight_layout()
                plt.savefig(f'/home/tyk/finance/short_bounce/{ticker}_price_chart.png', dpi=150)
                plt.close()
                print(f"   📊 Chart saved as {ticker}_price_chart.png")
                
            else:
                print(f"❌ {ticker}: No data retrieved")
                
        except Exception as e:
            print(f"❌ {ticker}: Error - {e}")

if __name__ == "__main__":
    test_data_fetch()
