"""
Open Yahoo Finance pages for given tickers in Google Chrome.

Usage examples:
  python open_yahoo_in_chrome.py --tickers NVDA,MSFT,TSLA
  python open_yahoo_in_chrome.py --tickers nvda --view chart --period 1y
  python open_yahoo_in_chrome.py --tickers amd,mu --view news
  python open_yahoo_in_chrome.py --tickers GOOGL --chrome-path "C:\Program Files\Google\Chrome\Application\chrome.exe"

Notes:
- If Chrome isn't found automatically, pass --chrome-path explicitly.
- Works on Windows, macOS, and Linux.
"""

import argparse
import os
import re
import sys
import time
import shutil
import webbrowser
from urllib.parse import quote_plus

YANKEE_URL = "https://finance.yahoo.com"  # base

TICKER_RE = re.compile(r"^[A-Za-z0-9=.\-^/]+$")  # simple sanity check (allows BRK.B, ^GSPC, etc.)

def normalize_ticker(t: str) -> str:
    t = t.strip()
    # Yahoo uses "-" not "." for some suffixes (e.g., BRK-B vs BRK.B). We won't auto-convert to avoid mistakes.
    return t.upper()

def build_url(ticker: str, view: str = "quote", period: str = "6mo", interval: str = "1d") -> str:
    t = quote_plus(ticker)
    if view == "quote":
        return f"{YANKEE_URL}/quote/{t}"
    elif view == "chart":
        # Use query params for period/interval if possible
        return f"{YANKEE_URL}/quote/{t}/chart?p={t}&period1=&period2=&interval={interval}&range={period}"
    elif view == "news":
        return f"{YANKEE_URL}/quote/{t}/news"
    elif view == "profile":
        return f"{YANKEE_URL}/quote/{t}/profile"
    else:
        return f"{YANKEE_URL}/quote/{t}"

def find_chrome(custom_path: str | None = None) -> str | None:
    """
    Try to find Google Chrome executable path across OSes.
    Returns a filesystem path or None if not found.
    """
    if custom_path and os.path.exists(custom_path):
        return custom_path

    # 1) Respect environment variable if set
    env_path = os.environ.get("CHROME_PATH")
    if env_path and os.path.exists(env_path):
        return env_path

    # 2) Common locations by OS
    candidates = []
    if sys.platform.startswith("win"):
        candidates += [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
    elif sys.platform == "darwin":  # macOS
        candidates += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ]
    else:  # Linux/Unix
        for name in ["google-chrome", "chrome", "chromium", "chromium-browser"]:
            p = shutil.which(name)
            if p: 
                return p

    for p in candidates:
        if os.path.exists(p):
            return p

    return None

def get_browser_controller(chrome_path: str | None) -> webbrowser.BaseBrowser:
    """
    Prefer Chrome, fall back to default system browser if not found.
    """
    if chrome_path:
        # Register a 'chrome' browser using provided path
        webbrowser.register("chrome", None, webbrowser.BackgroundBrowser(chrome_path))
        try:
            return webbrowser.get("chrome")
        except webbrowser.Error:
            pass

    # Try platform-specific Chrome name
    for name in ["chrome", "google-chrome", "chromium", "chromium-browser"]:
        try:
            return webbrowser.get(name)
        except webbrowser.Error:
            continue

    # Fallback: default system browser
    return webbrowser.get()

def main():
    ap = argparse.ArgumentParser(description="Open Yahoo Finance pages for tickers in Google Chrome.")
    ap.add_argument("--tickers", type=str, required=True, help="Comma-separated tickers (e.g., NVDA,MSFT,TSLA)")
    ap.add_argument("--view", type=str, default="quote", choices=["quote","chart","news","profile"], help="Which subpage to open")
    ap.add_argument("--period", type=str, default="6mo", help="Chart range (e.g., 1mo,3mo,6mo,1y,2y,5y,max)")
    ap.add_argument("--interval", type=str, default="1d", help="Chart interval (e.g., 1m,5m,1h,1d,1wk,1mo)")
    ap.add_argument("--chrome-path", type=str, default=None, help="Path to Chrome executable")
    ap.add_argument("--sleep", type=float, default=0.3, help="Seconds to wait between opening tabs")
    args = ap.parse_args()

    raw_tickers = [x for x in (args.tickers.split(",") if args.tickers else []) if x.strip()]
    if not raw_tickers:
        print("No tickers provided. Use --tickers NVDA,MSFT")
        sys.exit(1)

    tickers: list[str] = []
    for t in raw_tickers:
        t_norm = normalize_ticker(t)
        if not TICKER_RE.match(t_norm):
            print(f"[WARN] Skipping invalid ticker token: {t}")
            continue
        tickers.append(t_norm)

    if not tickers:
        print("No valid tickers after validation.")
        sys.exit(1)

    chrome_path = find_chrome(args.chrome_path)
    if chrome_path:
        print(f"[INFO] Using Chrome at: {chrome_path}")
    else:
        print("[WARN] Chrome not found. Falling back to system default browser. Use --chrome-path to specify Chrome explicitly.")

    browser = get_browser_controller(chrome_path)

    for i, t in enumerate(tickers):
        url = build_url(t, view=args.view, period=args.period, interval=args.interval)
        print(f"[OPEN] {t}: {url}")
        try:
            browser.open_new_tab(url) if i else browser.open(url)
        except Exception as e:
            print(f"[WARN] Failed to open {t}: {e}")
        time.sleep(max(0.0, args.sleep))

if __name__ == "__main__":
    main()