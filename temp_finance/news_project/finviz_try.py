
#%%
import finviz
stock_data = finviz.get_stock('AAPL')

# %%
finviz.get_insider('AAPL')

# %%
from finviz.screener import Screener

filters = ['exch_nasd', 'idx_sp500']
stock_list = Screener(filters=filters, table='Performance', order='price')  # Get the performance table and sort it by price ascending

# Export the screener results to .csv 
stock_list.to_csv("stock.csv")

for stock in stock_list[9:19]:  # Loop through 10th - 20th stocks
    print(stock['Ticker'], stock['Price'])

# %%
stock_list.add(filters=['fa_div_high'])  # Show stocks with high dividend yield
print(stock_list)
# %%
# Individual Stock
import finviz
stock_data = finviz.get_stock('AAPL')
print(stock_data )

# %%
news = finviz.get_news('AAPL')
# %%
