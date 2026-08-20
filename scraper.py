import json
import os
import time
from datetime import datetime, timedelta

import requests

_DIR          = os.path.dirname(os.path.abspath(__file__))
_TICKER_CACHE = os.path.join(_DIR, "ticker_list.json")
_CACHE_TTL    = timedelta(days=7)

_ST_HEADERS = {"User-Agent": "StockAnalyzer/1.0"}

# ── Ticker whitelist (SEC + GitHub fallback) ───────────────────────────────

_TICKER_SOURCES = [
    ("https://raw.githubusercontent.com/rreichel3/US-Stock-Symbols/main/all/all_tickers.txt", "github"),
    ("https://www.sec.gov/files/company_tickers.json", "sec"),
]
_SEC_HEADERS = {"User-Agent": "StockAnalyzer rainierpasalli@gmail.com", "Accept-Encoding": "gzip, deflate"}


def _load_ticker_whitelist(status_callback=None) -> set[str]:
    if _is_cache_fresh():
        if status_callback:
            status_callback("Loading ticker whitelist from cache…")
        # Still warm the CIK map in the background (it has its own cache)
        _warm_cik_map(status_callback)
        return _read_cache()

    for url, source in _TICKER_SOURCES:
        if status_callback:
            status_callback(f"Fetching ticker list ({source})…")
        try:
            headers = _SEC_HEADERS if source == "sec" else _ST_HEADERS
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()

            if source == "sec":
                data    = resp.json()
                tickers = {e["ticker"].upper() for e in data.values()}
                # Save CIK map from the same response — no extra request needed
                _save_cik_map_from_sec(data)
            else:
                tickers = {t.strip().upper() for t in resp.text.splitlines() if t.strip()}
                # GitHub source doesn't have CIKs — warm separately
                _warm_cik_map(status_callback)

            _write_cache(tickers)
            return tickers
        except Exception as e:
            print(f"  [scraper] ticker source '{source}' failed: {e}")

    if os.path.exists(_TICKER_CACHE):
        if status_callback:
            status_callback("Using cached ticker list (network unavailable)…")
        return _read_cache()
    return set()


def _save_cik_map_from_sec(sec_data: dict):
    """Persist ticker→CIK mapping extracted from the SEC company_tickers response."""
    from edgar import _CIK_MAP_FILE, _cik_map_cache
    try:
        cik_map = {entry["ticker"].upper(): entry["cik_str"] for entry in sec_data.values()}
        with open(_CIK_MAP_FILE, "w") as f:
            json.dump(cik_map, f)
        _cik_map_cache.update(cik_map)
    except Exception as e:
        print(f"  [scraper] CIK map save failed: {e}")


def _warm_cik_map(status_callback=None):
    """Ensure edgar's CIK map cache is populated (fires one SEC request if stale)."""
    try:
        from edgar import load_cik_map
        load_cik_map(status_callback)
    except Exception as e:
        print(f"  [scraper] CIK map warm failed: {e}")


def _is_cache_fresh() -> bool:
    if not os.path.exists(_TICKER_CACHE):
        return False
    return datetime.now() - datetime.fromtimestamp(os.path.getmtime(_TICKER_CACHE)) < _CACHE_TTL


def _read_cache() -> set[str]:
    with open(_TICKER_CACHE) as f:
        return set(json.load(f))


def _write_cache(tickers: set[str]):
    with open(_TICKER_CACHE, "w") as f:
        json.dump(sorted(tickers), f)


# ── Stocktwits API ─────────────────────────────────────────────────────────

_ST_BASE = "https://api.stocktwits.com/api/2"


def _fetch_trending() -> list[str]:
    try:
        resp = requests.get(f"{_ST_BASE}/trending/symbols.json",
                            headers=_ST_HEADERS, timeout=10)
        resp.raise_for_status()
        return [s["symbol"] for s in resp.json().get("symbols", [])]
    except Exception as e:
        print(f"  [scraper] Stocktwits trending failed: {e}")
        return []


def _fetch_symbol_stream(symbol: str) -> list[dict]:
    try:
        resp = requests.get(f"{_ST_BASE}/streams/symbol/{symbol}.json",
                            headers=_ST_HEADERS, timeout=10)
        resp.raise_for_status()
        return resp.json().get("messages", [])
    except Exception as e:
        print(f"  [scraper] Stocktwits stream {symbol}: {e}")
        return []


def scrape_stocktwits(status_callback=None) -> dict:
    """
    Fetches Stocktwits trending symbols + per-symbol message streams.
    Returns the same ticker_data dict structure used by analyzer.py.
    """
    if status_callback:
        status_callback("Fetching trending symbols from Stocktwits…")

    trending = _fetch_trending()

    if not trending:
        if status_callback:
            status_callback("No trending symbols returned — check network.")
        return {}

    if status_callback:
        status_callback(f"Got {len(trending)} trending symbols. Fetching streams…")

    ticker_data: dict = {}

    for i, symbol in enumerate(trending):
        if status_callback:
            status_callback(f"Fetching Stocktwits stream: {symbol}  ({i + 1}/{len(trending)})…")

        messages = _fetch_symbol_stream(symbol)
        if not messages:
            continue

        bullish = sum(
            1 for m in messages
            if m.get("entities", {}).get("sentiment") and
               m["entities"]["sentiment"].get("basic") == "Bullish"
        )
        bearish = sum(
            1 for m in messages
            if m.get("entities", {}).get("sentiment") and
               m["entities"]["sentiment"].get("basic") == "Bearish"
        )
        sentiment_total = bullish + bearish
        bullish_ratio   = bullish / sentiment_total if sentiment_total > 0 else 0.5

        total_likes  = sum(m.get("likes", {}).get("total", 0) for m in messages)
        total_length = sum(len(m.get("body", "")) for m in messages)

        ticker_data[symbol] = {
            "mentions":         len(messages),
            "total_score":      total_likes,
            "subreddits":       ["Stocktwits"],   # kept for schema compatibility
            "total_length":     total_length,
            "upvote_ratio_sum": bullish_ratio * len(messages),
            "posts": [
                {"title": m.get("body", "")[:100], "score": m.get("likes", {}).get("total", 0), "sub": "stocktwits"}
                for m in messages[:5]
            ],
        }

        time.sleep(0.2)

    return ticker_data


# ── Demo data ──────────────────────────────────────────────────────────────

def generate_demo_data() -> dict:
    return {
        "NVDA": {"mentions": 45, "total_score": 12500, "subreddits": ["Stocktwits"],  "total_length": 45000, "upvote_ratio_sum": 38.0, "posts": []},
        "AAPL": {"mentions": 38, "total_score": 9800,  "subreddits": ["Stocktwits"],  "total_length": 38000, "upvote_ratio_sum": 33.0, "posts": []},
        "TSLA": {"mentions": 52, "total_score": 15200, "subreddits": ["Stocktwits"],  "total_length": 62000, "upvote_ratio_sum": 43.0, "posts": []},
        "MSFT": {"mentions": 31, "total_score": 8200,  "subreddits": ["Stocktwits"],  "total_length": 34000, "upvote_ratio_sum": 27.0, "posts": []},
        "AMZN": {"mentions": 28, "total_score": 7100,  "subreddits": ["Stocktwits"],  "total_length": 29000, "upvote_ratio_sum": 24.0, "posts": []},
        "META": {"mentions": 35, "total_score": 9200,  "subreddits": ["Stocktwits"],  "total_length": 37000, "upvote_ratio_sum": 30.0, "posts": []},
        "AMD":  {"mentions": 40, "total_score": 10800, "subreddits": ["Stocktwits"],  "total_length": 42000, "upvote_ratio_sum": 34.0, "posts": []},
        "PLTR": {"mentions": 48, "total_score": 11500, "subreddits": ["Stocktwits"],  "total_length": 51000, "upvote_ratio_sum": 40.0, "posts": []},
        "GOOGL":{"mentions": 22, "total_score": 6500,  "subreddits": ["Stocktwits"],  "total_length": 24000, "upvote_ratio_sum": 19.0, "posts": []},
        "SOFI": {"mentions": 33, "total_score": 7800,  "subreddits": ["Stocktwits"],  "total_length": 35000, "upvote_ratio_sum": 28.0, "posts": []},
        "COIN": {"mentions": 29, "total_score": 8100,  "subreddits": ["Stocktwits"],  "total_length": 31000, "upvote_ratio_sum": 25.0, "posts": []},
        "RIVN": {"mentions": 24, "total_score": 5900,  "subreddits": ["Stocktwits"],  "total_length": 26000, "upvote_ratio_sum": 21.0, "posts": []},
        "MARA": {"mentions": 26, "total_score": 6200,  "subreddits": ["Stocktwits"],  "total_length": 28000, "upvote_ratio_sum": 22.0, "posts": []},
        "INTC": {"mentions": 20, "total_score": 5400,  "subreddits": ["Stocktwits"],  "total_length": 22000, "upvote_ratio_sum": 17.0, "posts": []},
        "DIS":  {"mentions": 18, "total_score": 4800,  "subreddits": ["Stocktwits"],  "total_length": 20000, "upvote_ratio_sum": 16.0, "posts": []},
        "UBER": {"mentions": 21, "total_score": 5600,  "subreddits": ["Stocktwits"],  "total_length": 23000, "upvote_ratio_sum": 18.0, "posts": []},
        "BABA": {"mentions": 19, "total_score": 5100,  "subreddits": ["Stocktwits"],  "total_length": 21000, "upvote_ratio_sum": 16.5, "posts": []},
        "NIO":  {"mentions": 27, "total_score": 6800,  "subreddits": ["Stocktwits"],  "total_length": 29000, "upvote_ratio_sum": 23.0, "posts": []},
        "SHOP": {"mentions": 16, "total_score": 4300,  "subreddits": ["Stocktwits"],  "total_length": 18000, "upvote_ratio_sum": 14.0, "posts": []},
        "SNOW": {"mentions": 17, "total_score": 4600,  "subreddits": ["Stocktwits"],  "total_length": 19000, "upvote_ratio_sum": 15.0, "posts": []},
    }
