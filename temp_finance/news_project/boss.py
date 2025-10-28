import yfinance as yf
import pandas as pd

def get_trending_themes():
    url = 'https://finance.yahoo.com/trending-tickers'
    headers = {'User-Agent': 'Mozilla/5.0'}
    

def get_stock_data(tickers):
    data = {}
    for ticker in tickers:
        stock = yf.Ticker(ticker)
        try:
            info = stock.info
            hist = stock.history(period="1y")
            if hist.empty:
                print(f"No data found for {ticker}, symbol may be delisted or invalid")
                continue

            avg_volume = hist['Volume'].mean()
            avg_price = hist['Close'].mean()
            avg_trading_value = avg_volume * avg_price

            data[ticker] = {
                'market_cap': info.get('marketCap', 0),
                'revenue': info.get('totalRevenue', 0),
                'net_income': info.get('netIncomeToCommon', 0),
                'roe': info.get('returnOnEquity', 0),
                'dividend_yield': info.get('dividendYield', 0),
                'price_change_1y': (hist['Close'][-1] - hist['Close'][0]) / hist['Close'][0],
                'avg_trading_value': avg_trading_value,
                'eps': info.get('trailingEps', 0),
                'pe_ratio': info.get('trailingPE', 0),
                'roa': info.get('returnOnAssets', 0),
                'net_profit_margin': info.get('netProfitMargin', 0)
            }
        except Exception as e:
            print(f"Error retrieving data for {ticker}: {e}")

    return pd.DataFrame(data).T

def get_leader_stock(df):
    df['score'] = (
        df['market_cap'] * 0.2 + 
        df['revenue'] * 0.15 + 
        df['net_income'] * 0.1 + 
        df['roe'] * 0.1 + 
        df['price_change_1y'] * 0.1 +
        df['avg_trading_value'] * 0.1 +
        df['eps'] * 0.1 +
        df['pe_ratio'] * 0.05 +
        df['roa'] * 0.05 +
        df['net_profit_margin'] * 0.05
    )
    return df.sort_values(by='score', ascending=False).head(1)

themes = {
    'technology': ['AAPL', 'MSFT', 'GOOGL', 'AMZN'],
    'healthcare': ['JNJ', 'PFE', 'MRK', 'ABBV'],
    'finance': ['JPM', 'BAC', 'C', 'WFC'],
    'energy': ['XOM', 'CVX', 'BP', 'TTE'],
    'materials': ['SCCO', 'FCX', 'NEM', 'RIO']
}

# 테마별 대장주 선정
theme_leaders = {}
for theme, tickers in themes.items():
    print(f"Analyzing {theme} sector...")
    df = get_stock_data(tickers)
    leader = get_leader_stock(df)
    theme_leaders[theme] = leader

# 결과 출력
for theme, leader in theme_leaders.items():
    print(f"Top stock in {theme} sector:")
    print(leader)