# Stock Subreddit Analyzer

A desktop app that finds the stocks people are talking about most on Stocktwits,
then scores each one using live market data, SEC filings, and a blended
price-projection model — so you can see which ones are worth a closer look.

> **Not financial advice.** This is a research/screening tool built on public
> data and statistical models. Always do your own due diligence.

## What it does

1. Pulls the most-mentioned tickers from Stocktwits.
2. For each candidate, fetches:
   - Live price, valuation, and analyst data from Yahoo Finance (`yfinance`)
   - Official annual-filing financials (revenue, FCF, debt, EPS) from **SEC
     EDGAR** — 10-K for US domestic filers, 40-F/20-F for foreign private
     issuers (e.g. Canadian-listed companies)
   - The current risk-free rate (US 10-Year Treasury yield) from **FRED**
3. Computes a Good-Buy score, Due-Diligence score, and Risk score.
4. Projects the price at 1W / 1M / 6M / 1Y / 2Y / 3Y horizons by blending
   three independent models (see below).
5. Buckets each stock into a category and displays everything in a sortable
   table with a detail panel per stock.

## Categories

| Category | Meaning |
|---|---|
| **Strong Buy** | Strong ratings + analyst approval, not overpriced |
| **Value** | Undervalued relative to fundamentals |
| **Growth** | Strong revenue/earnings growth trajectory |
| **Momentum** | Gaining short-term traction; higher risk/reward |
| **Speculative** | High risk, high mentions — trade carefully |
| **Watch** | Doesn't clearly qualify elsewhere yet |

Categories can be reclassified after projections run — e.g. a "Strong Buy"
whose 1-year model projects a steep decline gets flagged and moved to
"Momentum" with an explanation.

## Price projection model

Each horizon blends up to three components, with weight shifting toward
longer-term signals as the horizon extends:

- **Trend** — weighted log-linear regression on historical closing prices,
  annualised and capped by horizon (e.g. ±30%/yr for 2–3 year projections).
- **ML (Ridge regression)** — trained per-stock on 10 technical features
  (momentum, moving-average deviation, volatility, RSI, 52-week position,
  volume ratio) from 5 years of price history. Requires `scikit-learn`;
  silently disabled if it's not installed.
- **DCF** — a 3-year discounted cash flow using EDGAR-sourced free cash flow,
  revenue CAGR, beta, and the current risk-free rate.

The final blended figure is then bounded to a plausible cumulative range per
horizon (e.g. no more than -55%/+200% at 3 years), so that per-component caps
compounding across multiple years can't produce implausible outliers.

Whichever components are unavailable for a given stock (e.g. no EDGAR data,
no `scikit-learn`) are dropped and the remaining weights are renormalised.

## Project structure

```
Main.py            Entry point — launches the GUI
gui.py              Main window, table, tabs, styling (ttkbootstrap)
detail_window.py    Per-stock detail panel
tooltip.py          Hover tooltips for the UI
scraper.py          Stocktwits scraping + ticker whitelist
analyzer.py         Scoring, categorization, and price projection blending
ml_projection.py    Ridge regression ML price projection
edgar.py            SEC EDGAR XBRL financial data fetcher
fred.py             US 10-Year Treasury yield fetcher
config.py           App-level settings (demo mode, result count, etc.)
ticker_cik_map.json Cached ticker → SEC CIK lookup
edgar_cache/         Cached per-company EDGAR filings (1-day TTL)
```

## Setup

Requires Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` covers the core app. The ML projection component is
optional — install it separately if you want it enabled:

```bash
pip install scikit-learn
```

No API keys are required. Stocktwits, SEC EDGAR, and FRED are all public
endpoints; SEC requests include a descriptive User-Agent per their usage
policy.

## Running

```bash
python3 Main.py
```

Click **Refresh Data** to scrape, fetch, and score the top mentioned stocks
(typically 1–3 minutes). Click any row for a full breakdown. Set
`DEMO_MODE = True` in `config.py` to skip live scraping and use preloaded
demo stocks.

See `HOW_IT_WORKS.txt` for a plain-English walkthrough of the UI aimed at
non-technical users.

## Disclaimer

Ratings, projections, and signals are generated from publicly available data
and statistical models. No model can predict markets with certainty. Consult
a licensed financial advisor before making investment decisions.
