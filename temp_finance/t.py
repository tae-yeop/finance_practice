import yfinance as yf
import pandas as pd
import requests
from bs4 import BeautifulSoup
from transformers import BertTokenizer, BertForTokenClassification
from transformers import BartTokenizer, BartForSequenceClassification
from transformers import TextClassificationPipeline

from transformers import pipeline
from finvizfinance.news import News

import torch


tokenizer = BertTokenizer.from_pretrained('dbmdz/bert-large-cased-finetuned-conll03-english', cache_dir='/home/tyk/tmp')
model = BertForTokenClassification.from_pretrained('dbmdz/bert-large-cased-finetuned-conll03-english', cache_dir='/home/tyk/tmp')
nlp = pipeline('ner', model=model, tokenizer=tokenizer)
print(type(nlp))
# tokenizer = BartTokenizer.from_pretrained("facebook/bart-large-mnli", cache_dir='/home/tyk/tmp')
# model = BartForSequenceClassification.from_pretrained("facebook/bart-large-mnli", cache_dir='/home/tyk/tmp')
# classifier = TextClassificationPipeline(model=model, tokenizer=tokenizer, framework='pt', task='zero-shot-classification')
# text = "Apple Inc. designs, manufactures, and markets smartphones, personal computers, tablets, wearables, and accessories worldwide."
# candidate_labels = ["technology", "healthcare", "finance", "energy", "consumer goods"]

# hypotheses = [f"This text is about {label}." for label in candidate_labels]

# inputs = tokenizer([text]*len(candidate_labels), hypotheses, padding=True, truncation=True, return_tensors="pt")


# def get_recent_news():
#     url = 'https://finance.yahoo.com/news/'
#     headers = {'User-Agent': 'Mozilla/5.0'}
#     response = requests.get(url, headers=headers)
#     soup = BeautifulSoup(response.content, 'html.parser')
#     articles = soup.find_all('h3', class_='Mb(5px)')
    
#     news = []
#     for article in articles[:10]:
#         title = article.text
#         link = article.find('a')['href']
#         news.append({'title': title, 'link': 'https://finance.yahoo.com' + link})
    
#     return news

# def get_news_finviz():
#     fnews = News()
#     all_news = fnews.get_news() # news, blogs 키를 줌
#     return all_news


# def get_stock_data(tickers):
#     data = {}
#     for ticker in tickers:
#         stock = yf.Ticker(ticker)
#         try:
#             info = stock.info
#             hist = stock.history(period='1mo')
#             if hist.empty:
#                 print(f"No data found for {ticker}, symbol may be delisted or invalid")
#                 continue
#             avg_volume = hist['Volume'][-7:].mean()
#             avg_price = hist[]
#         except Exception as e:
#             print(f'Error')


# if __name__ == '__main__':
#     news = get_news_finviz()
#     print(news.keys())
#     text = " ".join(news['news']['Title'])
#     print(text)
#     ner_results = nlp(text)
#     print(ner_results)