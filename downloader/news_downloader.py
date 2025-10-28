import os
import requests
import pandas as pd
from datetime import datetime, timedelta


from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By


class NewsDataDownloader:
    def __init__(
        self,
        read_path: str = "../data/raw",    # 예: NASDAQ_RSS_IFO.7z 위치
        output_path: str = "../data/raw",  # 크롤링된 기사 CSV/PKL 저장 위치
        selenium_driver_path: str = "chromedriver",  # Selenium이 사용할 크롬드라이버 경로
        headless: bool = True
    ):

        self.api_key = api_key
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

        # News API를 통해 원하는 키워드/기간의 뉴스를 수집
        self.news_api_base_url = "https://newsapi.org/v2/everything"


        chrome_options = Options()
        chrome_options.add_argument("--headless")  # GUI 없이 동작

        # 경로 지정 없이 webdriver.Chrome() 만으로 드라이버를 자동 설치/사용
        driver = webdriver.Chrome(options=chrome_options)

        driver.get("https://www.google.com")
        element = driver.find_element(By.NAME, "q")
        element.send_keys("Hello Selenium Manager\n")


     def download_news_api(
        self, 
        query="stock market",
        from_date=None,
        to_date=None,
        language="en",
        page_size=100,
        sort_by="publishedAt",
        save_as="csv"
     ):
        """
        News API에서 query(검색어)에 해당하는 기사를 수집 후 파일 저장.

        :param query: 검색 키워드
        :param from_date: 시작 날짜 (YYYY-MM-DD). None이면 오늘로부터 일주일 전
        :param to_date: 종료 날짜. None이면 오늘
        :param language: 뉴스 언어
        :param page_size: 페이지당 기사 수 (무료 플랜 최대 100)
        :param sort_by: "relevancy", "popularity", "publishedAt"
        :param save_as: 'csv' 또는 'json'
        """

        if to_date is None:
            to_date = datetime.today().strftime("%Y-%m-%d")
        if from_date is None:
            # 1주일전 날짜
            from_date = (datetime.today() - timedelta(days=7)).strftime("%Y-%m-%d")

        # News API는 페이지마다 최대 page_size개씩 받아와야 하므로 반복 수집할 필요가 있음.
        all_articles = []
        page = 1

        while True:
            params = {
                "q": query,
                "from": from_date,
                "to": to_date,
                "language": language,
                "sortBy": sort_by,
                "pageSize": page_size,
                "page": page,
                "apiKey": self.api_key
            }

            resp = requests.get(self.BASE_URL, params=params)
            data = resp.json()

            if data.get("status") != "ok":
                print(f"[News] Bad response: {data}")
                break

            articles = data.get("articles", [])
            if not articles:
                print(f"[News] No articles found for {query} from {from_date} to {to_date}")
                break

            all_articles.extend(articles)
            print(f"[News] Fetched {len(articles)} articles at page {page}. total={len(all_articles)}")
            
            # News API 제한(100개/page)을 넘어가려면 page+1
            # 만약 기사 수가 적으면 다음 page에서 빈 데이터가 올 것이므로 반복 중단
            page += 1
            if page > 5:  # 예시: 5페이지(최대 500개)까지만 수집
                print("[News] Reached page limit=5. Stop.")
                break

        if not all_articles:
            print("[News] No articles found. Please check your query and date range.")
            return

        # pandas DataFrame으로 변환
        df = pd.DataFrame(all_articles)
        # 기사 본문, 제목, URL, 날짜 등이 들어있음
        # 필요하면 source, author 등 추가 전처리 가능

        # 파일로 저장
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{query.replace(' ', '_')}_{timestamp}"
        output_file = os.path.join(self.output_dir, filename)

        if save_as == "csv":
            df.to_csv(output_file + ".csv", index=False)
            logger.info(f"[News] Saved {len(df)} articles to {output_file}.csv")
        else:
            df.to_json(output_file + ".json", orient="records")
            logger.info(f"[News] Saved {len(df)} articles to {output_file}.json")

            
    def download_cnbc_articles(
        self,
        start_date: str = "1/1/2023",
        end_date: str = "8/31/2023",
        step_days: int = 7,
        max_pages: int = 5,
        checkpoint_interval: int = 50
    ):
        """
        CNBC 기사(구글 뉴스 검색) 다운로드
        """

        