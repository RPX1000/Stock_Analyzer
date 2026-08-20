"""
tooltip.py — Hover tooltips for financial indicators.

Usage:
    from tooltip import attach_tip
    attach_tip(widget, "RSI")          # looks up TIPS dict
    attach_tip(widget, text="…")       # freeform
"""

import tkinter as tk

_BG   = "#182845"
_FG   = "#dde6f0"
_DIM  = "#6e87a0"
_BDR  = "#243d5c"
_HEAD = "#3d9fe8"

TIPS = {
    "RSI": (
        "RSI  —  Relative Strength Index",
        "Momentum oscillator (0–100) measuring speed of price change.\n"
        "• < 30   Oversold — potential reversal / buy signal\n"
        "• 30–70  Neutral momentum\n"
        "• > 70   Overbought — potential pullback / sell signal\n"
        "Calculated over the trailing 14 trading days."
    ),
    "MA50": (
        "MA50  —  50-Day Moving Average",
        "Average closing price over the past 50 trading days (~2.5 months).\n"
        "• Price above MA50 → short-term uptrend\n"
        "• Price below MA50 → short-term downtrend\n"
        "Common support/resistance level."
    ),
    "MA200": (
        "MA200  —  200-Day Moving Average",
        "Average closing price over the past 200 trading days (~10 months).\n"
        "• Price above MA200 → long-term bull trend\n"
        "• Price below MA200 → long-term bear trend\n"
        "Golden Cross (MA50 > MA200) = bullish signal.\n"
        "Death Cross (MA50 < MA200) = bearish signal."
    ),
    "P/E": (
        "P/E  —  Price-to-Earnings Ratio",
        "Share price ÷ earnings per share (trailing 12 months).\n"
        "• < 10   Deep value or declining business\n"
        "• 10–18  Value territory\n"
        "• 18–30  Fairly priced growth stock\n"
        "• > 30   Expensive; high growth expectations priced in\n"
        "Negative P/E = company is currently unprofitable."
    ),
    "P/E (TTM)": (
        "P/E (TTM)  —  Trailing 12-Month P/E",
        "Share price ÷ actual EPS from the past 12 months.\n"
        "Backward-looking — reflects proven earnings.\n"
        "• < 15   Value\n"
        "• 15–25  Fair\n"
        "• > 30   Premium / growth premium"
    ),
    "P/E (Forward)": (
        "P/E (Forward)  —  Forward Price-to-Earnings",
        "Share price ÷ consensus EPS estimate for the next 12 months.\n"
        "Forward P/E < Trailing P/E → earnings expected to grow.\n"
        "Forward P/E > Trailing P/E → earnings expected to shrink.\n"
        "More speculative; accuracy depends on analyst estimates."
    ),
    "P/B": (
        "P/B  —  Price-to-Book Ratio",
        "Share price ÷ book value per share (assets − liabilities).\n"
        "• < 1.0   Trading below net asset value\n"
        "• 1–2.5   Value territory\n"
        "• > 5     Premium; high expected returns on equity\n"
        "Most meaningful for asset-heavy industries (banks, manufacturers)."
    ),
    "P/S": (
        "P/S  —  Price-to-Sales Ratio",
        "Market cap ÷ trailing 12-month revenue.\n"
        "Useful for pre-profit companies where P/E doesn't apply.\n"
        "• < 1    Very cheap relative to revenue\n"
        "• 1–3    Reasonable\n"
        "• 5–10   Growth premium\n"
        "• > 10   Expensive; requires high growth to justify"
    ),
    "EV/EBITDA": (
        "EV/EBITDA",
        "Enterprise value ÷ EBITDA. Capital-structure-neutral valuation.\n"
        "Useful for comparing companies with different debt levels.\n"
        "• < 8    Value\n"
        "• 8–14   Fair\n"
        "• > 20   Expensive\n"
        "EBITDA = Earnings Before Interest, Taxes, Depreciation, Amortization."
    ),
    "Mkt Cap": (
        "Market Capitalisation",
        "Total market value = price × shares outstanding.\n"
        "• < $300M    Micro cap — high risk, low liquidity\n"
        "• $300M–$2B  Small cap — growth potential, higher volatility\n"
        "• $2B–$10B   Mid cap\n"
        "• $10B–$200B Large cap — stable, liquid\n"
        "• > $200B    Mega cap"
    ),
    "Market Cap": (
        "Market Capitalisation",
        "Total market value = price × shares outstanding.\n"
        "• < $300M    Micro cap\n"
        "• $300M–$2B  Small cap\n"
        "• $2B–$10B   Mid cap\n"
        "• $10B–$200B Large cap\n"
        "• > $200B    Mega cap"
    ),
    "Enterprise Value": (
        "Enterprise Value (EV)",
        "Market cap + total debt − cash and equivalents.\n"
        "Theoretical full acquisition cost of the business.\n"
        "More complete than market cap alone for M&A or relative valuation."
    ),
    "Upside": (
        "Analyst Upside to Price Target",
        "% difference between analyst consensus 12-month price target\n"
        "and the current market price.\n"
        "• Positive = analysts collectively expect the stock to rise\n"
        "• Negative = analysts expect it to fall\n"
        "Note: analyst targets are often optimistic — apply scepticism."
    ),
    "Upside to Target": (
        "Upside to Analyst Target",
        "% gap between current price and median analyst 12-month target.\n"
        "Positive = consensus expects price appreciation.\n"
        "Accuracy varies; targets reflect sentiment as much as fundamental value."
    ),
    "Rec": (
        "Analyst Consensus Recommendation",
        "Aggregated analyst rating across all covering analysts.\n"
        "• Strong Buy   High conviction to buy\n"
        "• Buy          Positive outlook\n"
        "• Hold         Neutral; don't buy or sell\n"
        "• Underperform / Sell   Negative outlook"
    ),
    "Consensus": (
        "Analyst Consensus",
        "Aggregated recommendation across covering analysts.\n"
        "More analysts = more reliable consensus.\n"
        "Strong Buy → Buy → Hold → Underperform → Sell"
    ),
    "Target Price": (
        "Analyst Target Price",
        "Median 12-month price target from covering analysts.\n"
        "Represents where analysts expect the stock to trade in ~1 year.\n"
        "Individual targets vary widely — median smooths outliers."
    ),
    "# Analysts": (
        "Number of Analyst Opinions",
        "Count of Wall Street analysts actively covering this stock.\n"
        "• > 20  Well covered — consensus more reliable\n"
        "• 5–20  Moderate coverage\n"
        "• < 5   Thinly covered — higher uncertainty"
    ),
    "Rev Gr": (
        "Revenue Growth (Year-over-Year)",
        "Year-over-year change in total revenue.\n"
        "• > 20%   High growth — commands premium valuation\n"
        "• 5–20%   Solid growth\n"
        "• 0–5%    Slow but stable\n"
        "• Negative  Revenue declining — investigate cause\n"
        "ⓔ = sourced from SEC EDGAR 10-K filings."
    ),
    "Revenue Growth": (
        "Revenue Growth (Year-over-Year)",
        "Year-over-year change in total revenue.\n"
        "• > 20%   High growth\n"
        "• 5–20%   Solid\n"
        "• Negative  Shrinking top line"
    ),
    "Rev CAGR (3Y)": (
        "Revenue CAGR — 3-Year Compound Annual Growth Rate",
        "Smoothed revenue growth over 3 years — removes single-year anomalies.\n"
        "• > 15%   Strong sustained growth\n"
        "• 5–15%   Steady\n"
        "• < 0%    Structural decline"
    ),
    "Rev CAGR 3Y": (
        "Revenue CAGR — 3-Year Compound Annual Growth Rate",
        "Smoothed revenue growth over 3 years.\n"
        "• > 15%  Strong\n"
        "• 5–15%  Steady\n"
        "• < 0%   Declining"
    ),
    "EPS Gr": (
        "EPS Growth (Year-over-Year)",
        "Year-over-year change in Earnings Per Share.\n"
        "• > 20%   Strong earnings expansion\n"
        "• 5–20%   Healthy\n"
        "• Negative  Declining profitability — check if one-time or structural\n"
        "ⓔ = sourced from SEC EDGAR."
    ),
    "EPS Growth": (
        "EPS Growth (Year-over-Year)",
        "Year-over-year change in Earnings Per Share.\n"
        "• > 20%   Strong expansion\n"
        "• Negative  Declining earnings — investigate cause"
    ),
    "Gross Margin": (
        "Gross Margin",
        "(Revenue − Cost of Goods Sold) ÷ Revenue.\n"
        "Measures pricing power and production efficiency.\n"
        "• > 60%   Strong (software, pharma)\n"
        "• 30–60%  Good (consumer brands)\n"
        "• < 15%   Thin margins (retail, commodities)"
    ),
    "Operating Margin": (
        "Operating Margin",
        "Operating income ÷ Revenue — after COGS, R&D, sales & admin.\n"
        "• > 20%   Highly efficient\n"
        "• 10–20%  Good\n"
        "• < 0%    Operating at a loss"
    ),
    "Net Margin": (
        "Net Profit Margin",
        "Net income ÷ Revenue. Bottom-line profitability after taxes & interest.\n"
        "• > 20%   Excellent\n"
        "• 5–20%   Good\n"
        "• < 0%    Unprofitable\n"
        "Varies heavily by sector — always compare within industry."
    ),
    "ROE": (
        "ROE  —  Return on Equity",
        "Net income ÷ Shareholders' equity.\n"
        "How efficiently management turns equity into profit.\n"
        "• > 20%   Strong capital efficiency\n"
        "• 10–20%  Good\n"
        "• < 10%   Low — may indicate poor capital allocation\n"
        "Can be inflated by high debt — cross-check with D/E ratio."
    ),
    "ROA": (
        "ROA  —  Return on Assets",
        "Net income ÷ Total assets.\n"
        "How efficiently the company uses its asset base.\n"
        "• > 10%   Excellent\n"
        "• 5–10%   Good\n"
        "• < 2%    Low (asset-heavy industries naturally score lower)"
    ),
    "FCF": (
        "FCF  —  Free Cash Flow",
        "Operating Cash Flow − Capital Expenditure.\n"
        "The actual cash generated after maintaining/growing assets.\n"
        "• Positive  Self-funding; can pay dividends or buy back stock\n"
        "• Negative  Burning cash — check if growth investment or structural\n"
        "Considered the most honest measure of real profitability.\n"
        "ⓔ = sourced from SEC EDGAR 10-K filings."
    ),
    "Free Cash Flow": (
        "Free Cash Flow",
        "Operating Cash Flow − Capital Expenditure.\n"
        "• Positive  Financially self-sufficient\n"
        "• Negative  Burning cash — verify if growth phase or loss"
    ),
    "Debt / Equity": (
        "Debt-to-Equity Ratio",
        "Total debt ÷ shareholders' equity. Measures financial leverage.\n"
        "• < 0.5   Conservative, low leverage\n"
        "• 0.5–1.5  Moderate leverage\n"
        "• > 2     High leverage — amplifies gains and losses\n"
        "Capital-intensive industries (utilities, airlines) carry more debt naturally."
    ),
    "Debt / Assets": (
        "Debt-to-Assets Ratio",
        "Total liabilities ÷ total assets.\n"
        "Proportion of assets financed by debt.\n"
        "• < 0.4   Low leverage — solid balance sheet\n"
        "• 0.4–0.6  Moderate\n"
        "• > 0.7   High leverage — elevated insolvency risk"
    ),
    "Current Ratio": (
        "Current Ratio",
        "Current assets ÷ current liabilities.\n"
        "Can the company pay bills due within 12 months?\n"
        "• > 2.0   Very liquid\n"
        "• 1.5–2.0  Healthy\n"
        "• 1.0–1.5  Adequate\n"
        "• < 1.0   Potential short-term cash crunch"
    ),
    "Quick Ratio": (
        "Quick Ratio  (Acid Test)",
        "(Current assets − inventory) ÷ current liabilities.\n"
        "Stricter than current ratio — excludes inventory which may be slow to sell.\n"
        "• > 1.0   Healthy immediate liquidity\n"
        "• < 0.7   May struggle to meet short-term obligations"
    ),
    "Short Int": (
        "Short Interest",
        "Percentage of the float currently sold short.\n"
        "• < 5%    Low — minimal bearish conviction\n"
        "• 5–10%   Moderate\n"
        "• 10–20%  Elevated bearish pressure\n"
        "• > 20%   High — potential short squeeze if price rises sharply\n"
        "High short interest ≠ guaranteed decline; can be a contrarian signal."
    ),
    "Short Interest": (
        "Short Interest",
        "% of float sold short by traders betting against the stock.\n"
        "• < 5%    Low bearish conviction\n"
        "• 10–20%  Elevated short pressure\n"
        "• > 20%   High squeeze risk on positive catalyst"
    ),
    "Beta": (
        "Beta  —  Volatility vs S&P 500",
        "How much the stock moves relative to the overall market.\n"
        "• < 0.5   Low volatility (utilities, consumer staples)\n"
        "• 0.5–1.0  Below-average volatility\n"
        "• 1.0     Moves exactly with the market\n"
        "• > 1.5   High volatility — amplified swings both ways\n"
        "• Negative  Inverse correlation to market"
    ),
    "Good-Buy": (
        "Good-Buy Score  (0–10)",
        "Composite conviction score combining:\n"
        "• Analyst consensus and price target coverage\n"
        "• Valuation relative to sector\n"
        "• Short-term price momentum\n"
        "• Social mention volume (Reddit / Stocktwits)\n"
        "• Fundamental quality (FCF, revenue growth)\n\n"
        "• 8–10   Strong buy signal\n"
        "• 6–8    Positive, some caveats\n"
        "• 4–6    Mixed signals\n"
        "• < 4    Avoid"
    ),
    "DD Score": (
        "DD Score  —  Due Diligence Quality  (0–10)",
        "How much reliable data backs this stock's analysis.\n"
        "• SEC EDGAR 10-K availability\n"
        "• Analyst coverage count\n"
        "• Revenue and EPS data completeness\n"
        "• Historical price data quality\n\n"
        "Higher = model output is more confident.\n"
        "Low DD score → treat projections with extra scepticism."
    ),
    "Risk": (
        "Risk Score  (0–10, lower is better)",
        "Composite downside risk measure:\n"
        "• Beta (market volatility)\n"
        "• Short interest (bearish positioning)\n"
        "• Debt-to-assets ratio\n"
        "• Recent drawdown depth\n\n"
        "• 1–3   Low risk\n"
        "• 4–6   Moderate\n"
        "• 7–10  High risk — size positions carefully"
    ),
    "1W": (
        "1-Week Price Projection",
        "Short-term forecast 7 calendar days out.\n"
        "Model blend: 40% log-linear trend + 60% ML (Ridge regression).\n"
        "High uncertainty — treat as directional signal only.\n"
        "No DCF component at this horizon."
    ),
    "1M": (
        "1-Month Price Projection",
        "Forecast 30 days out.\n"
        "Model blend: 30% trend + 70% ML (Ridge on technical features).\n"
        "ML trained on 5 years of the stock's own price history."
    ),
    "6M": (
        "6-Month Price Projection",
        "Forecast 180 days out.\n"
        "Model blend: 30% trend + 40% ML + 30% DCF intrinsic value.\n"
        "DCF uses EDGAR free cash flow + FRED 10Y Treasury as risk-free rate.\n"
        "Fundamental inputs begin to matter at this horizon."
    ),
    "1Y": (
        "1-Year Price Projection",
        "Forecast 365 days out.\n"
        "Model blend: 20% trend + 30% ML + 50% DCF.\n"
        "Fundamentals dominate. Accuracy improves with quality EDGAR data."
    ),
    "2Y": (
        "2-Year Price Projection",
        "Forecast 730 days out.\n"
        "Model blend: 15% trend + 20% ML + 65% DCF.\n"
        "Heavy fundamental weighting. Treat as a directional range, not a point target."
    ),
    "3Y": (
        "3-Year Price Projection",
        "Forecast 1,095 days out.\n"
        "Model blend: 10% trend + 10% ML + 80% DCF.\n"
        "Almost entirely intrinsic value driven.\n"
        "Highest uncertainty — use for thesis direction only, not precise target."
    ),
}


def _all_descendants(widget):
    """Return widget and every descendant widget."""
    result = [widget]
    for child in widget.winfo_children():
        result.extend(_all_descendants(child))
    return result


class _Tooltip:
    """
    Delayed dark-themed tooltip.
    Waits 500 ms after Enter before showing; cancels on Leave.
    Binds to both the target widget and all its current children so that
    moving the mouse from frame → child label doesn't dismiss the tooltip.
    """

    DELAY = 500  # ms before tooltip appears

    def __init__(self, widget, title, body):
        self._root   = widget
        self._title  = title
        self._body   = body
        self._tw     = None
        self._job    = None

        for w in _all_descendants(widget):
            w.bind("<Enter>",   self._on_enter,  add="+")
            w.bind("<Leave>",   self._on_leave,  add="+")
            w.bind("<Destroy>", self._cancel,    add="+")

    # ── event handlers ────────────────────────────────────────────────────

    def _on_enter(self, event=None):
        self._cancel()
        self._job = self._root.after(self.DELAY, self._show)

    def _on_leave(self, event=None):
        # Only dismiss if the pointer has left the entire widget subtree
        try:
            x = self._root.winfo_pointerx()
            y = self._root.winfo_pointery()
            rx = self._root.winfo_rootx()
            ry = self._root.winfo_rooty()
            rw = self._root.winfo_width()
            rh = self._root.winfo_height()
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return  # still inside — keep the tooltip alive
        except Exception:
            pass
        self._cancel()
        self._hide()

    def _cancel(self, event=None):
        if self._job:
            try:
                self._root.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _hide(self, event=None):
        if self._tw:
            try:
                self._tw.destroy()
            except Exception:
                pass
            self._tw = None

    # ── render ────────────────────────────────────────────────────────────

    def _show(self):
        if self._tw:
            return
        try:
            # Position just below the widget
            x = self._root.winfo_rootx() + 10
            y = self._root.winfo_rooty() + self._root.winfo_height() + 6

            self._tw = tw = tk.Toplevel(self._root)
            tw.wm_overrideredirect(True)
            tw.wm_attributes("-topmost", True)
            tw.wm_geometry(f"+{x}+{y}")

            outer = tk.Frame(tw, bg=_BDR, padx=1, pady=1)
            outer.pack()
            inner = tk.Frame(outer, bg=_BG, padx=14, pady=10)
            inner.pack()

            if self._title:
                tk.Label(inner, text=self._title, bg=_BG, fg=_HEAD,
                         font=("Helvetica Neue", 10, "bold"),
                         anchor="w", justify="left").pack(anchor="w")
                tk.Frame(inner, bg=_BDR, height=1).pack(fill="x", pady=(5, 7))

            tk.Label(inner, text=self._body, bg=_BG, fg=_FG,
                     font=("Helvetica Neue", 9),
                     wraplength=320, anchor="w", justify="left").pack(anchor="w")
        except Exception:
            self._tw = None


def attach_tip(widget, key=None, text=None):
    """
    Attach a tooltip to widget (and all its current children).
    Pass key= to look up TIPS dict, or text= for freeform content.
    Silently does nothing if key is not found.
    """
    if key is not None:
        entry = TIPS.get(key)
        if not entry:
            return
        title, body = entry
    elif text is not None:
        title, body = "", text
    else:
        return

    _Tooltip(widget, title, body)
