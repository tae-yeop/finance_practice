import yfinance as yf

def get_dividend_yield(ticker):
    stock = yf.Ticker(ticker)
    info = stock.info
    dividend_yield = info.get('dividendYield', 0)  # 배당률을 가져옴
    dividend_yield = dividend_yield * 100 if dividend_yield else 0  # 퍼센트로 변환
    return dividend_yield

def get_dividend_yields(tickers):
    dividend_yields = {}
    for ticker in tickers:
        yield_ = get_dividend_yield(ticker)
        dividend_yields[ticker] = yield_
        print(f"{ticker}: {yield_}%")
    return dividend_yields

def sort_by_dividend_yield(dividend_yields):
    return sorted(dividend_yields.items(), key=lambda x: x[1], reverse=True)

tickers = ["AAPL", "MSFT", "TSLA", "KO", "PFE"]

dividend_yields = get_dividend_yields(tickers)

sorted_dividend_yields = sort_by_dividend_yield(dividend_yields)

print("\nSorted by Dividend Yield:")
for ticker, yield_ in sorted_dividend_yields:
    print(f"{ticker}: {yield_}%")