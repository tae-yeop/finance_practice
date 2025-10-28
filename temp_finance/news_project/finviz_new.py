from finvizfinance.quote import finvizfinance

stock = finvizfinance('tsla')

# stock.ticker_charts()
stock_fundament = stock.ticker_fundament()
# print(stock_fundament)

stock_description = stock.ticker_description()
# print(stock_description)


news_df = stock.ticker_news()
print(type(news_df))

from finvizfinance.news import News
fnews = News()
all_news = fnews.get_news()

print(all_news)

print(all_news['news'].head())