import pandas as pd

data = [
    # Ticker, Sector,                    Industry,                           Theme,   Weight
    ["NVDA","Information Technology","Semiconductors","AI",                  1.0],
    ["MSFT","Information Technology","Software","AI",                        1.0],
    ["AMD", "Information Technology","Semiconductors","AI",                  1.0],
    ["AVGO","Information Technology","Semiconductors","AI",                  1.0],
    ["SMCI","Information Technology","Technology Hardware","AI",             1.0],
    ["TSLA","Consumer Discretionary","Automobiles","AI-adj",                 1.0],
    ["GOOGL","Communication Services","Interactive Media & Services","AI",   1.0],
    ["MU",  "Information Technology","Semiconductors & Memory","AI",         1.0],
]

cols = ["Ticker","Sector","Industry","Theme","Weight"]
uni = pd.DataFrame(data, columns=cols)

# Save to disk
path = "/home/tyk/finance/short_bounce/universe.csv"
uni.to_csv(path, index=False)