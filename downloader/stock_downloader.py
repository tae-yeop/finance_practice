import os
import yfinance as yf
import pandas as pd
import datetime

class StockDataDownloader:
    def __init__(
        self,
        output_dir='../data/raw/stocks'
    ):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    def fetch_and_save(
        self,
        tickers,
        start_date='2010-01-01',
        end_date=None,
        interval='1d'
    ):
        if end_date is None:
            end_date = datetime.datetime.today().strftime('%Y-%m-%d')
        
        for ticker in tickers:
            df = yf.download(ticker, start=start_date, end=end_date, interval=interval)
            if df.empty:
                print(f"No data found for {ticker}")
                continue
            
            df.rename(columns={
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Adj Close': 'adj_close',
                'Volume': 'volume'
            }, inplace=True)


            # CSV 저장
            df.to_csv(os.path.join(self.output_dir, f"{ticker}.csv"))
            print(f"Saved {ticker} to {self.output_dir}")