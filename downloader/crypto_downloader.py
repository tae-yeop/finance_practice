import os
import requests
import pandas as pd

class CryptoDataDownloader:
    def __init__(self, output_dir="../data/raw/crypto"):
        
        os.makedirs(output_dir, exist_ok=True)
        self.output_dir = output_dir

        self.coingecko_api_base_url = "https://api.coingecko.com/api/v3"

    def download_from_coingecko(
        self,
        coin_id,
        interval="daily",
        vs_currency="usd",
        days=30,
    ):
        """
         CoinGecko에서 특정 코인(coin_id)의 최근 days 일간 시세(OHLC)를 수집 후 CSV 저장.
        """
        url = f"{self.coingecko_api_base_url}/coins/{coin_id}/ohlc"
        params = {"vs_currency": vs_currency, "days": days}

        resp = requests.get(url, params=params)

        # 1) HTTP 응답 코드 확인
        if resp.status_code != 200:
            print(f"[Crypto] Failed request. Status code={resp.status_code}, reason={resp.reason}")
            print(f"         Response body: {resp.text}")
            return

        data = resp.json()

        # 2) data가 dict인지 list인지에 따라 처리
        #    /ohlc 성공 시 보통 list 형태.
        if isinstance(data, dict):
            # 보통 에러가 발생하면 {"error": "..."} 형태의 dict가 올 수 있음
            if "error" in data:
                print(f"[Crypto] Error response: {data['error']}")
            else:
                print(f"[Crypto] Unexpected dict response: {data}")
            return
        
        # data가 빈 리스트일 수 있으니 체크
        if not data:
            print(f"[Crypto] No data for {coin_id} over {days} days.")
            return

        # 3) OHLC 데이터프레임 생성
        # data: [[timestamp, open, high, low, close], ...]
        df = pd.DataFrame(data, columns=["timestamp", "open", "high", "low", "close"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")

        # 4) CSV 저장
        output_file = os.path.join(self.output_dir, f"{coin_id}_{days}d.csv")
        df.to_csv(output_file, index=False)
        print(f"[Crypto] {coin_id} {days}d OHLC data saved to {output_file}")