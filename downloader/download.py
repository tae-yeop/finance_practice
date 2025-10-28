import os
from stock_downloader import StockDataDownloader
# from news_downloader import NewsDataDownloader
from crypto_downloader import CryptoDataDownloader


if __name__ == "__main__":
    # 1) 주식 데이터 다운로드
    # stock_downloader = StockDataDownloader(output_dir="../data/raw/stocks")
    # tickers = ["AAPL", "MSFT"]
    # stock_downloader.fetch_and_save(tickers, start_date='2020-01-01', end_date='2023-01-01')


    # 2) 뉴스 데이터 다운로드
    #    News API 키는 환경 변수나 별도 파일에서 관리하는 것이 좋음
    # api_key = os.environ.get("NEWS_API_KEY", "YOUR_NEWS_API_KEY")
    # news_downloader = NewsDataDownloader(api_key=api_key, output_dir="../data/raw/news")
    # news_downloader.fetch_and_save(query="stock market", from_date="2022-12-01", to_date="2023-01-01")

    # 3) 크립토 데이터 다운로드
    crypto_downloader = CryptoDataDownloader(output_dir="../data/raw/crypto")
    crypto_downloader.download_from_coingecko(coin_id="bitcoin", days=30, vs_currency="usd")

    # 4) 이후 Preprocessor로 각각의 raw 데이터를 전처리
    #    (주가 데이터 → features, 뉴스 → 텍스트 전처리, 크립토 → feature scaling 등)
    # preprocessor = Preprocessor(...)
    # preprocessor.run([...])

    # 5) 전처리된 데이터를 RL Env에 넣어서 학습
    # env = TradingEnv(...)
    # ...