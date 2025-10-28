# https://wikidocs.net/227292

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

import FinanceDataReader as fdr
price_df = fdr.DataReader('069500, 229200')

# plt.figure(figsize=(10, 6))
# price_df.plot()

# # 이미지 저장 코드 추가
# plt.savefig('stock_price.png', dpi=300, bbox_inches='tight')

price_df