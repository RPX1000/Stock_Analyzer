"""
edgar.py — EDGAR XBRL financial data fetcher.
Pulls official 10-K figures directly from SEC filings.
Free, no API key required (email in User-Agent per SEC policy).
"""

import json
import os
import time
from datetime import datetime, timedelta

import requests

_DIR            = os.path.dirname(os.path.abspath(__file__))
_CIK_MAP_FILE   = os.path.join(_DIR, "ticker_cik_map.json")
_FACTS_CACHE_DIR= os.path.join(_DIR, "edgar_cache")
_CIK_TTL        = timedelta(days=7)
_FACTS_TTL      = timedelta(days=1)

SEC_HEADERS = {
    "User-Agent": "StockAnalyzer rainierpasalli@gmail.com",
    "Accept-Encoding": "gzip, deflate",
}

# ── XBRL concept names to try, in order of preference ─────────────────────
_CONCEPTS = {
    "revenue": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueGoodsNet",
    ],
    "net_income": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "ocf":        ["NetCashProvidedByUsedInOperatingActivities"],
    "capex":      ["PaymentsToAcquirePropertyPlantAndEquipment",
                   "PaymentsForCapitalImprovements"],
    "assets":     ["Assets"],
    "liabilities":["Liabilities"],
    "eps":        ["EarningsPerShareDiluted", "EarningsPerShareBasic"],
}

# ── CIK map ────────────────────────────────────────────────────────────────

_cik_map_cache: dict = {}


def load_cik_map(status_callback=None) -> dict:
    """Returns {TICKER: cik_int} loaded from local cache or SEC."""
    global _cik_map_cache

    if _cik_map_cache:
        return _cik_map_cache

    if os.path.exists(_CIK_MAP_FILE):
        age = datetime.now() - datetime.fromtimestamp(os.path.getmtime(_CIK_MAP_FILE))
        if age < _CIK_TTL:
            with open(_CIK_MAP_FILE) as f:
                _cik_map_cache = json.load(f)
            return _cik_map_cache

    if status_callback:
        status_callback("Fetching ticker→CIK map from SEC EDGAR…")

    try:
        resp = requests.get("https://www.sec.gov/files/company_tickers.json",
                            headers=SEC_HEADERS, timeout=15)
        resp.raise_for_status()
        _cik_map_cache = {
            entry["ticker"].upper(): entry["cik_str"]
            for entry in resp.json().values()
        }
        with open(_CIK_MAP_FILE, "w") as f:
            json.dump(_cik_map_cache, f)
    except Exception as e:
        print(f"  [edgar] CIK map failed: {e}")
        if os.path.exists(_CIK_MAP_FILE):
            with open(_CIK_MAP_FILE) as f:
                _cik_map_cache = json.load(f)

    return _cik_map_cache


def get_cik(ticker: str):
    return load_cik_map().get(ticker.upper())


# ── XBRL helpers ───────────────────────────────────────────────────────────

_ANNUAL_FORMS = {"10-K", "10-K/A", "40-F", "40-F/A", "20-F", "20-F/A"}


def _annual_series(facts: dict, concepts: list) -> list[tuple[str, float]]:
    """
    Returns [(year_str, value), ...] sorted ascending, from annual filings only
    (10-K for US domestic filers, 40-F/20-F for foreign private issuers such as
    Canadian-listed companies). Tries each concept name until one has data.
    """
    us_gaap = facts.get("facts", {}).get("us-gaap", {})

    for concept in concepts:
        node = us_gaap.get(concept)
        if not node:
            continue
        units = node.get("units", {})
        rows  = units.get("USD") or units.get("USD/shares") or []

        annual: dict[str, float] = {}
        for item in rows:
            if item.get("form") not in _ANNUAL_FORMS:
                continue
            end = item.get("end", "")
            val = item.get("val")
            if not end or val is None:
                continue
            year = end[:4]
            # Keep the most recently filed entry for each year
            if year not in annual or item.get("filed", "") > annual.get(f"{year}_filed", ""):
                annual[year] = val
                annual[f"{year}_filed"] = item.get("filed", "")

        cleaned = [(y, annual[y]) for y in sorted(annual) if not y.endswith("_filed")]
        if cleaned:
            return cleaned

    return []


def _yoy(series: list):
    if len(series) < 2:
        return None
    prev, curr = series[-2][1], series[-1][1]
    if prev == 0:
        return None
    return (curr - prev) / abs(prev)


def _cagr(series: list, years: int = 3):
    if len(series) < 2:
        return None
    n     = min(years, len(series) - 1)
    start = series[-(n + 1)][1]
    end   = series[-1][1]
    if start <= 0 or n == 0:
        return None
    return (end / start) ** (1.0 / n) - 1.0


# ── Main public function ───────────────────────────────────────────────────

def fetch_edgar_financials(ticker: str) -> dict:
    """
    Returns a dict of EDGAR-sourced financial metrics for use in ratings.
    All values are None if data is unavailable.

    Keys:
        has_edgar_data   bool
        revenue_yoy      float   YoY revenue growth
        revenue_cagr_3y  float   3-year revenue CAGR
        net_income_yoy   float
        fcf_latest       float   Free cash flow (USD, latest 10-K year)
        fcf_yoy          float
        debt_to_assets   float   Total liabilities / total assets
        eps_yoy          float
        eps_cagr_3y      float
    """
    result: dict = {k: None for k in (
        "has_edgar_data", "revenue_yoy", "revenue_cagr_3y",
        "net_income_yoy", "fcf_latest", "fcf_normalized",
        "fcf_yoy", "debt_to_assets", "eps_yoy", "eps_cagr_3y",
    )}
    result["has_edgar_data"] = False

    cik = get_cik(ticker)
    if not cik:
        return result

    # ── Load or fetch company facts ────────────────────────────────────────
    os.makedirs(_FACTS_CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(_FACTS_CACHE_DIR, f"{cik}.json")

    facts = None
    if os.path.exists(cache_path):
        age = datetime.now() - datetime.fromtimestamp(os.path.getmtime(cache_path))
        if age < _FACTS_TTL:
            try:
                with open(cache_path) as f:
                    facts = json.load(f)
            except Exception:
                facts = None

    if facts is None:
        try:
            cik_padded = str(cik).zfill(10)
            url  = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json"
            resp = requests.get(url, headers=SEC_HEADERS, timeout=15)
            resp.raise_for_status()
            facts = resp.json()
            with open(cache_path, "w") as f:
                json.dump(facts, f)
            time.sleep(0.12)   # respect SEC 10 req/sec limit
        except Exception as e:
            print(f"  [edgar] {ticker} (CIK {cik}): {e}")
            return result

    # ── Extract metrics ────────────────────────────────────────────────────
    try:
        revenue     = _annual_series(facts, _CONCEPTS["revenue"])
        net_income  = _annual_series(facts, _CONCEPTS["net_income"])
        ocf         = _annual_series(facts, _CONCEPTS["ocf"])
        capex       = _annual_series(facts, _CONCEPTS["capex"])
        assets      = _annual_series(facts, _CONCEPTS["assets"])
        liabilities = _annual_series(facts, _CONCEPTS["liabilities"])
        eps         = _annual_series(facts, _CONCEPTS["eps"])

        result["has_edgar_data"] = bool(revenue)

        if revenue:
            result["revenue_yoy"]      = _yoy(revenue)
            result["revenue_cagr_3y"]  = _cagr(revenue, 3)

        if net_income:
            result["net_income_yoy"] = _yoy(net_income)

        # Free Cash Flow = Operating CF − CapEx
        if ocf:
            capex_by_year = {y: v for y, v in capex}
            fcf_series = [
                (y, ocf_val - capex_by_year.get(y, 0))
                for y, ocf_val in ocf
            ]
            if fcf_series:
                result["fcf_latest"] = fcf_series[-1][1]
                result["fcf_yoy"]    = _yoy(fcf_series)
                # Normalized FCF = average over up to 3 recent years.
                # Smooths boom/bust cycles (e.g. Micron, energy companies)
                # so the DCF isn't dominated by a single bad year.
                recent_fcf = [v for _, v in fcf_series[-3:]]
                result["fcf_normalized"] = sum(recent_fcf) / len(recent_fcf)

        if assets and liabilities:
            assets_map = {y: v for y, v in assets}
            liab_map   = {y: v for y, v in liabilities}
            common     = sorted(set(assets_map) & set(liab_map))
            if common:
                yr = common[-1]
                a  = assets_map[yr]
                result["debt_to_assets"] = liab_map[yr] / a if a else None

        if eps:
            result["eps_yoy"]     = _yoy(eps)
            result["eps_cagr_3y"] = _cagr(eps, 3)

    except Exception as e:
        print(f"  [edgar] {ticker} parse error: {e}")

    return result
