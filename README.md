# 데이터 소스


## NLP 데이터셋
https://github.com/chancefocus/PIXIU


# 데이터 전처리 및 피처 얻기

주가 데이터 노이즈 심한 이유
- 비차익 거래 실현


전처리할 수 있는 라이브러리가 굉장히 많은데 뭘 써야하지

FinRL-Meta 이런거 전처리하는걸 다 구현해놓은게 있는듯

로우 레벨 : pd, np로 밑바닥부터 구현
중간 레벨 : ta-lib, stockstats
하이레벨 : FinRL-Meta

## TA-LIB

라이브러리 설치법
[ta-lib](https://ta-lib.github.io/ta-lib-python/install.html)

```
wget https://prdownloads.sourceforge.net/ta-lib/ta-lib-0.4.0-src.tar.gz
tar xvzf ta-lib-0.4.0-src.tar.gz
cd ta-lib
./configure --prefix=/usr
make
make install
cd ..
pip install TA-Lib
```

## Stockstats
- 다음 indicator들을 쉽게 계산할 수 있도록 해줌
- close, high, low, open, volume 형태로 원본이 있어야 함
```
'ao': (5, 34),
'aroon': 25,
'atr': 14,
'boll': 20,
'cci': 14,
'change': 1,
'chop': 14,
'cmo': 14,
'coppock': (10, 11, 14),
'cr': 26,
'cti': 12,
'dma': (10, 50),
'eri': 13,
'eribear': 13,
'eribull': 13,
'ichimoku': (9, 26, 52),
'inertia': (20, 14),
'ftr': 9,
'kama': (10, 5, 34),  # window, fast, slow
'kdjd': 9,
'kdjj': 9,
'kdjk': 9,
'ker': 10,
'macd': (12, 26, 9),  # short, long, signal
'mfi': 14,
'ndi': 14,
'pdi': 14,
'pgo': 14,
'ppo': (12, 26, 9),  # short, long, signal
'pvo': (12, 26, 9),  # short, long, signal
'psl': 12,
'qqe': (14, 5),  # rsi, rsi ema
'rsi': 14,
'rsv': 9,
'rvgi': 14,
'stochrsi': 14,
'supertrend': 14,
'tema': 5,
'trix': 12,
'wr': 14,
'wt': (10, 21),
'vr': 26,
'vwma': 14,
'num': 0,
```


