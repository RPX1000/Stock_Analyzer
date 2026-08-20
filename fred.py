"""
fred.py — Fetches the US 10-year Treasury yield from FRED.
No API key required. Cached daily to avoid unnecessary requests.
"""

import os
import time
from datetime import datetime, timedelta

import requests

_DIR        = os.path.dirname(os.path.abspath(__file__))
_CACHE_FILE = os.path.join(_DIR, "edgar_cache", "fred_10y.txt")
_CACHE_TTL  = timedelta(hours=12)

_FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"

_cached_rate = None
_cached_at = None


def get_risk_free_rate() -> float:
    """
    Returns the current US 10-year Treasury yield as a decimal (e.g. 0.045 for 4.5%).
    Falls back to 0.045 if the request fails.
    """
    global _cached_rate, _cached_at

    # In-memory cache
    if _cached_rate is not None and _cached_at is not None:
        if datetime.now() - _cached_at < _CACHE_TTL:
            return _cached_rate

    # File cache
    if os.path.exists(_CACHE_FILE):
        age = datetime.now() - datetime.fromtimestamp(os.path.getmtime(_CACHE_FILE))
        if age < _CACHE_TTL:
            try:
                with open(_CACHE_FILE) as f:
                    rate = float(f.read().strip())
                _cached_rate = rate
                _cached_at = datetime.now()
                return rate
            except Exception:
                pass

    try:
        resp = requests.get(_FRED_URL, timeout=10)
        resp.raise_for_status()
        lines = [l for l in resp.text.strip().splitlines() if not l.startswith("DATE")]
        # Take the most recent non-empty value
        rate_pct = None
        for line in reversed(lines):
            val = line.split(",")[1].strip()
            if val and val != ".":
                rate_pct = float(val)
                break

        if rate_pct is None:
            raise ValueError("No valid rate found in FRED response")

        rate = rate_pct / 100.0
        os.makedirs(os.path.dirname(_CACHE_FILE), exist_ok=True)
        with open(_CACHE_FILE, "w") as f:
            f.write(str(rate))

        _cached_rate = rate
        _cached_at = datetime.now()
        return rate

    except Exception as e:
        print(f"  [fred] Could not fetch 10y Treasury: {e} — using fallback 4.5%")
        return 0.045
