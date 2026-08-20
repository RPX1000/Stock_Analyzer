import math
from datetime import datetime, timedelta

import numpy as np
import yfinance as yf

from config import TOP_N
from edgar import fetch_edgar_financials
from fred import get_risk_free_rate
from ml_projection import ml_proj_price


def _n(v):
    """Return v as float, or None if it's NaN / inf / None / non-numeric."""
    if v is None:
        return None
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return None

# ── Technical indicators ───────────────────────────────────────────────────

def _rsi(hist, period: int = 14) -> float:
    if hist is None or len(hist) < period + 1:
        return 50.0
    delta = hist["Close"].diff()
    gain  = delta.clip(lower=0).rolling(period).mean()
    loss  = (-delta.clip(upper=0)).rolling(period).mean()
    rs    = gain / loss.replace(0, float("nan"))
    rsi   = 100 - (100 / (1 + rs))
    val   = rsi.iloc[-1]
    return float(val) if not np.isnan(val) else 50.0


def _annualised_vol(hist) -> float:
    if hist is None or len(hist) < 2:
        return 0.3
    return float(hist["Close"].pct_change().dropna().std() * np.sqrt(252))


def _project_price(hist, days_ahead: int, current_price: float = None):
    if hist is None or len(hist) < 5:
        return None
    prices     = hist["Close"].values
    log_prices = np.log(np.maximum(prices, 1e-6))
    weights    = np.linspace(0.5, 1.0, len(prices))
    x          = np.arange(len(prices), dtype=float)
    coeffs     = np.polyfit(x, log_prices, 1, w=weights)

    # Daily log-return implied by the slope, annualised (252 trading days)
    annual_log_return = coeffs[0] * 252

    # Cap the annualised rate by horizon — recent momentum can be extreme
    # but extrapolating it 3 years leads to absurd numbers.
    years = days_ahead / 365.0
    if years <= 0.10:   cap = 2.00   # ±200% /yr for 1-week
    elif years <= 0.25: cap = 1.00   # ±100% /yr for 1-month
    elif years <= 0.75: cap = 0.60   # ±60%  /yr for 6-month
    elif years <= 1.25: cap = 0.45   # ±45%  /yr for 1-year
    else:               cap = 0.30   # ±30%  /yr for 2- and 3-year

    capped = max(min(annual_log_return, cap), -cap)

    # Always anchor to the CURRENT market price so all horizons
    # compound forward from the same starting point.
    anchor = float(current_price if current_price is not None else prices[-1])
    return float(anchor * np.exp(capped * years))


def _dcf_price(fcf: float, growth_rate: float, beta: float,
               shares: float, risk_free_rate: float):
    """
    Simple 3-year DCF returning an intrinsic price per share.
    WACC = risk_free + beta * equity_risk_premium (5% standard).
    Terminal value uses 2.5% perpetual growth (long-run nominal GDP).
    Returns None if inputs are insufficient or nonsensical.
    """
    if not fcf or not shares or shares <= 0:
        return None
    # Cap growth assumption to prevent absurd terminal values
    g      = min(max(growth_rate, -0.20), 0.25)
    wacc   = risk_free_rate + abs(beta) * 0.05
    wacc   = max(wacc, 0.06)   # floor at 6% — never discount at less than risk-free
    t_grow = 0.025             # terminal growth rate

    if wacc <= t_grow:         # Gordon Growth Model breaks down if WACC ≤ g_terminal
        wacc = t_grow + 0.03

    fcf1 = fcf * (1 + g)
    fcf2 = fcf1 * (1 + g)
    fcf3 = fcf2 * (1 + g)
    terminal = fcf3 * (1 + t_grow) / (wacc - t_grow)

    equity_value = (
        fcf1 / (1 + wacc) +
        fcf2 / (1 + wacc) ** 2 +
        fcf3 / (1 + wacc) ** 3 +
        terminal / (1 + wacc) ** 3
    )
    price = equity_value / shares
    return float(price) if price > 0 else None


def _blend_with_dcf(trend, dcf, trend_weight: float):
    if trend is None and dcf is None:
        return None
    if trend is None:
        return dcf
    if dcf is None:
        return trend
    return trend * trend_weight + dcf * (1.0 - trend_weight)


def _blend_three(trend, ml, dcf, trend_w: float, ml_w: float):
    """
    Blend trend + ML + DCF, redistributing weight among available components.
    Short-term: ML dominates. Long-term: DCF dominates. Trend always contributes.
    """
    dcf_w    = 1.0 - trend_w - ml_w
    pairs    = [(trend, trend_w), (ml, ml_w), (dcf, dcf_w)]
    live     = [(v, w) for v, w in pairs if v is not None]
    if not live:
        return None
    total_w  = sum(w for _, w in live)
    return sum(v * w for v, w in live) / total_w


def _cap_cumulative(price, cp: float, days_ahead: int):
    """
    Floor/ceiling the FINAL blended projection.

    Trend, ML, and DCF each cap their own annualised rate, but those caps
    still compound across 2-3 years and can stack into implausible cumulative
    swings (e.g. a -30%/yr trend cap compounding to -66% over 3 years). This
    bounds the blended result to a plausible cumulative range per horizon,
    independent of what the individual components imply.
    """
    if price is None or cp is None:
        return price
    years = days_ahead / 365.0
    if years <= 0.75:
        min_mult, max_mult = 0.60, 1.80    # 6M:  -40% / +80%
    elif years <= 1.25:
        min_mult, max_mult = 0.55, 2.00    # 1Y:  -45% / +100%
    elif years <= 2.25:
        min_mult, max_mult = 0.50, 2.50    # 2Y:  -50% / +150%
    else:
        min_mult, max_mult = 0.45, 3.00    # 3Y:  -55% / +200%
    return max(min(price, cp * max_mult), cp * min_mult)


def _slice_hist(hist_full, days: int):
    if hist_full is None or hist_full.empty:
        return None
    cutoff = datetime.now() - timedelta(days=days)
    idx    = hist_full.index.tz_localize(None) if hist_full.index.tz else hist_full.index
    sliced = hist_full[idx >= cutoff]
    return sliced if not sliced.empty else None


def _score(val, zero_at, one_at) -> float:
    """Linearly map val → [0,1] where zero_at→0 and one_at→1, clamped."""
    if one_at == zero_at:
        return 0.5
    return min(max((val - zero_at) / (one_at - zero_at), 0.0), 1.0)


# ── Rating helpers ─────────────────────────────────────────────────────────

_REC_SCORE = {
    "strong_buy":  1.0,
    "buy":         0.8,
    "hold":        0.5,
    "underperform":0.2,
    "sell":        0.0,
}


def _calculate_ratings(reddit: dict, info: dict, hist_full, current_price: float, edgar: dict):
    mentions   = reddit["mentions"]
    avg_upvote = reddit["upvote_ratio_sum"] / max(mentions, 1)

    hist_1m = _slice_hist(hist_full, 30)
    hist_3m = _slice_hist(hist_full, 90)
    hist_1y = _slice_hist(hist_full, 365)

    # ── Technical ─────────────────────────────────────────────────────────
    rsi_val       = _rsi(hist_1m)
    rsi_score     = 1.0 - abs(rsi_val - 52) / 52   # peaks at RSI=52

    momentum_score = 0.5
    if hist_3m is not None and len(hist_3m) >= 20:
        ma20 = hist_3m["Close"].rolling(20).mean().iloc[-1]
        if ma20 > 0:
            momentum_score = _score((hist_3m["Close"].iloc[-1] - ma20) / ma20, -0.05, 0.10)

    avg_vol    = info.get("averageVolume") or info.get("averageVolume10days") or 0
    cur_vol    = info.get("volume") or 0
    vol_surge  = min((cur_vol / avg_vol) / 2.0, 1.0) if avg_vol else 0.5

    # ── Analyst ───────────────────────────────────────────────────────────
    rec_key      = (info.get("recommendationKey") or "none").lower()
    rec_score    = _REC_SCORE.get(rec_key, 0.5)

    target_price = info.get("targetMeanPrice")
    target_score = (_score((target_price - current_price) / current_price, -0.05, 0.25)
                    if target_price else 0.5)

    # ── Growth — prefer EDGAR, fall back to yfinance ───────────────────────
    if edgar.get("revenue_yoy") is not None:
        rev_growth  = edgar["revenue_yoy"]
        rev_cagr_3y = edgar.get("revenue_cagr_3y") or rev_growth
    else:
        rev_growth  = info.get("revenueGrowth") or 0.0
        rev_cagr_3y = rev_growth

    if edgar.get("eps_yoy") is not None:
        eps_growth = edgar["eps_yoy"]
    else:
        eps_growth = info.get("earningsGrowth") or 0.0

    rev_score  = _score(rev_growth,  -0.05, 0.25)
    eps_score  = _score(eps_growth,  -0.05, 0.30)
    cagr_score = _score(rev_cagr_3y, -0.02, 0.20)

    # FCF score — positive and growing FCF is a quality signal
    fcf_score = 0.5
    if edgar.get("fcf_latest") is not None:
        fcf_positive = 1.0 if edgar["fcf_latest"] > 0 else 0.0
        fcf_growth_s = _score(edgar.get("fcf_yoy") or 0, -0.10, 0.20) if edgar.get("fcf_yoy") is not None else 0.5
        fcf_score    = fcf_positive * 0.6 + fcf_growth_s * 0.4

    # ── Good-Buy (0–10) ───────────────────────────────────────────────────
    mention_score = min(mentions / 30.0, 1.0)
    good_buy = (
        mention_score  * 0.08 +
        avg_upvote     * 0.08 +
        momentum_score * 0.12 +
        rsi_score      * 0.08 +
        vol_surge      * 0.08 +
        rec_score      * 0.18 +
        target_score   * 0.13 +
        rev_score      * 0.10 +
        eps_score      * 0.08 +
        fcf_score      * 0.07
    ) * 10.0

    # ── DD / Fundamentals Rating (0–10) ──────────────────────────────────
    margins    = info.get("grossMargins") or 0.0
    roe        = info.get("returnOnEquity") or 0.0
    n_analysts = min((info.get("numberOfAnalystOpinions") or 0) / 20.0, 1.0)

    dd_rating = (
        cagr_score                       * 0.25 +
        eps_score                        * 0.20 +
        fcf_score                        * 0.20 +
        min(max(margins, 0.0), 1.0)      * 0.15 +
        min(max(roe,     0.0), 1.0)      * 0.10 +
        n_analysts                       * 0.10
    ) * 10.0

    # ── Risk (0–10, higher = riskier) ────────────────────────────────────
    vol        = _annualised_vol(hist_1y)
    beta       = abs(float(info.get("beta") or 1.0))
    market_cap = float(info.get("marketCap") or 0)
    short_pct  = float(info.get("shortPercentOfFloat") or 0)

    # Prefer EDGAR debt-to-assets; fall back to yfinance D/E ratio
    if edgar.get("debt_to_assets") is not None:
        debt_score = min(edgar["debt_to_assets"] / 0.80, 1.0)   # >80% liabilities = max risk
    else:
        de_ratio   = float(info.get("debtToEquity") or 0) / 100.0
        debt_score = min(de_ratio / 2.0, 1.0)

    risk_rating = (
        min(vol / 0.6, 1.0)            * 0.28 +
        min(beta / 3.0, 1.0)           * 0.18 +
        (1.0 - min(market_cap/1e11, 1.0)) * 0.14 +
        min(short_pct / 0.30, 1.0)     * 0.20 +
        debt_score                     * 0.20
    ) * 10.0

    return (
        round(good_buy, 1),
        round(dd_rating, 1),
        round(risk_rating, 1),
        round(rsi_val, 1),
        target_price,
        rec_key,
        round(rev_growth * 100, 1),
        round(short_pct * 100, 1),
        round(rev_cagr_3y * 100, 1) if rev_cagr_3y is not None else None,
        edgar.get("fcf_latest"),
        round(eps_growth * 100, 1) if eps_growth else None,
        edgar.get("debt_to_assets"),
    )


# ── Categorization ────────────────────────────────────────────────────────

def _categorize(info: dict, edgar: dict, good_buy: float, risk: float,
                hist_1m, rsi: float, rec_key: str, rev_growth_pct: float,
                mentions: int = 0):
    """Returns (category: str, reason: str)."""
    pe        = info.get("trailingPE")
    pb        = info.get("priceToBook")
    short_pct = float(info.get("shortPercentOfFloat") or 0)

    cagr       = edgar.get("revenue_cagr_3y")
    eps_growth = edgar.get("eps_yoy") or info.get("earningsGrowth") or 0.0

    is_growth      = (cagr * 100 > 12) if cagr is not None else (rev_growth_pct > 15)
    is_high_eps    = eps_growth > 0.20
    is_value       = pe and pe < 18 and pb and pb < 2.5
    is_analyst_buy = rec_key in ("buy", "strong_buy")
    not_overbought = rsi < 70
    has_fcf        = edgar.get("fcf_latest") is not None and edgar["fcf_latest"] > 0
    is_speculative = (risk > 7.0 or short_pct > 0.15) and mentions >= 5

    is_momentum  = False
    in_downtrend = False
    one_m_chg    = 0.0
    if hist_1m is not None and len(hist_1m) > 5:
        first        = hist_1m["Close"].iloc[0]
        last         = hist_1m["Close"].iloc[-1]
        one_m_chg    = (last - first) / first * 100 if first > 0 else 0.0
        is_momentum  = last > first * 1.05
        in_downtrend = last < first * 0.90

    if good_buy >= 6.5 and risk <= 6.5 and is_analyst_buy and not_overbought and not in_downtrend:
        parts = [f"Good-Buy {good_buy:.1f}/10"]
        parts.append(f"Analyst {rec_key.replace('_', ' ').title()}")
        parts.append(f"RSI {rsi:.0f}")
        if one_m_chg >= 0:
            parts.append(f"1M trend +{one_m_chg:.1f}%")
        return "Strong Buy", "  ·  ".join(parts)

    if is_value and has_fcf and risk <= 7.0:
        parts = []
        if pe:  parts.append(f"P/E {pe:.1f}")
        if pb:  parts.append(f"P/B {pb:.1f}")
        parts.append("Positive FCF")
        parts.append(f"Risk {risk:.1f}/10")
        return "Value", "  ·  ".join(parts)

    if is_growth or is_high_eps:
        parts = []
        if cagr is not None:
            parts.append(f"Rev CAGR {cagr*100:+.1f}% (3Y)")
        elif rev_growth_pct:
            parts.append(f"Rev growth {rev_growth_pct:+.1f}%")
        if is_high_eps:
            parts.append(f"EPS growth {eps_growth*100:+.0f}%")
        reason = "  ·  ".join(parts) if parts else "Strong revenue/earnings growth"
        return "Growth", reason

    if is_momentum and not_overbought and risk <= 6.5:
        parts = [f"Price {one_m_chg:+.1f}% (1M)", f"RSI {rsi:.0f}", f"Risk {risk:.1f}/10"]
        return "Momentum", "  ·  ".join(parts)

    if is_speculative:
        parts = [f"Risk {risk:.1f}/10"]
        if short_pct > 0.15:
            parts.append(f"Short int. {short_pct*100:.0f}%")
        parts.append(f"{mentions} mentions")
        return "Speculative", "  ·  ".join(parts)

    # Build an informative Watch reason explaining what's missing
    missing = []
    if good_buy < 6.5:
        missing.append(f"Good-Buy {good_buy:.1f}/10 (need ≥6.5)")
    if in_downtrend:
        missing.append(f"1M downtrend {one_m_chg:.1f}%")
    if not is_analyst_buy:
        missing.append(f"Analyst: {rec_key.replace('_', ' ')}")
    if not is_value:
        pe_str = f"P/E {pe:.0f}" if pe else "P/E N/A"
        missing.append(pe_str)
    reason = "  ·  ".join(missing) if missing else "No primary signal triggered"
    return "Watch", reason


# ── Main entry point ──────────────────────────────────────────────────────

def analyze_top_stocks(reddit_data: dict, progress_callback=None) -> list[dict]:
    candidates = sorted(reddit_data.items(), key=lambda x: x[1]["mentions"], reverse=True)
    candidates = candidates[: min(60, len(candidates))]

    # Fetch once — all stocks in this run share the same macro environment
    risk_free_rate = get_risk_free_rate()

    results = []

    for i, (symbol, r_data) in enumerate(candidates):
        if len(results) >= TOP_N:
            break

        if progress_callback:
            progress_callback(i + 1, len(candidates), symbol)

        try:
            ticker        = yf.Ticker(symbol)
            info          = ticker.info
            current_price = _n(info.get("currentPrice")) or _n(info.get("regularMarketPrice"))
            if not current_price or current_price <= 0:
                continue
            cp = current_price

            hist_full = ticker.history(period="5y")
            if hist_full is None or hist_full.empty:
                continue

            hist_1m = _slice_hist(hist_full, 30)
            if hist_1m is None:
                continue

            hist_3m = _slice_hist(hist_full, 90)
            hist_2y = _slice_hist(hist_full, 730)
            hist_3y = _slice_hist(hist_full, 1095)

            # EDGAR 10-K data
            if progress_callback:
                progress_callback(i + 1, len(candidates), f"{symbol} (EDGAR)…")
            edgar = fetch_edgar_financials(symbol)

            (good_buy, dd_rating, risk_rating,
             rsi, target_price, rec_key,
             rev_growth_pct, short_pct,
             rev_cagr_3y_pct, fcf_latest,
             eps_growth_pct, debt_to_assets) = _calculate_ratings(
                r_data, info, hist_full, float(current_price), edgar
            )

            category, category_reason = _categorize(
                info, edgar, good_buy, risk_rating,
                hist_1m, rsi, rec_key, rev_growth_pct,
                r_data["mentions"])

            # DCF inputs — prefer normalized FCF (3-year average) over single-year
            # latest to smooth cyclical companies like semiconductors, energy, etc.
            beta   = _n(info.get("beta"))   or 1.0
            shares = _n(info.get("sharesOutstanding")) or 0
            fcf    = _n(edgar.get("fcf_normalized")) or _n(edgar.get("fcf_latest"))
            cagr   = _n(edgar.get("revenue_cagr_3y")) or _n(edgar.get("revenue_yoy")) or 0.0
            dcf    = _n(_dcf_price(fcf, cagr, beta, shares, risk_free_rate))

            # Sanity check: discard DCF if it diverges >80% below current price —
            # almost certainly a bad-cycle FCF outlier.
            if dcf is not None and dcf < cp * 0.20:
                dcf = None

            if progress_callback:
                progress_callback(i + 1, len(candidates), f"{symbol} (ML)…")

            # ── Trend projections (momentum-sensitive, anchored to current price)
            t_1w  = _n(_project_price(hist_1m,                      7,    cp))
            t_1m  = _n(_project_price(hist_3m,                      30,   cp))
            t_6m  = _n(_project_price(_slice_hist(hist_full, 365),  180,  cp))
            t_1y  = _n(_project_price(hist_2y,                      365,  cp))
            t_2y  = _n(_project_price(hist_3y,                      730,  cp))
            t_3y  = _n(_project_price(hist_full,                    1095, cp))

            # ── ML projections (Ridge on 10 technical features, full 5Y history)
            ml_1w  = _n(ml_proj_price(hist_full,  7,    cp))
            ml_1m  = _n(ml_proj_price(hist_full,  30,   cp))
            ml_6m  = _n(ml_proj_price(hist_full,  180,  cp))
            ml_1y  = _n(ml_proj_price(hist_full,  365,  cp))
            ml_2y  = _n(ml_proj_price(hist_full,  730,  cp))
            ml_3y  = _n(ml_proj_price(hist_full,  1095, cp))

            # ── Blend: short-term ML-heavy, long-term DCF-heavy
            # Weights: (trend, ml, dcf)
            proj_1w  = _n(_blend_three(t_1w,  ml_1w,  None, 0.40, 0.60))
            proj_1m  = _n(_blend_three(t_1m,  ml_1m,  None, 0.30, 0.70))
            proj_6m  = _n(_cap_cumulative(_blend_three(t_6m, ml_6m, dcf, 0.30, 0.40), cp, 180))
            proj_1y  = _n(_cap_cumulative(_blend_three(t_1y, ml_1y, dcf, 0.20, 0.30), cp, 365))
            proj_2y  = _n(_cap_cumulative(_blend_three(t_2y, ml_2y, dcf, 0.15, 0.20), cp, 730))
            proj_3y  = _n(_cap_cumulative(_blend_three(t_3y, ml_3y, dcf, 0.10, 0.10), cp, 1095))

            # ── Post-projection category coherence ────────────────────────
            # Count how many of the four long-horizon projections are bearish
            long_projs = [p for p in [proj_6m, proj_1y, proj_2y, proj_3y]
                          if p is not None]
            n_bearish   = sum(1 for p in long_projs if p < cp)
            all_bearish  = long_projs and n_bearish == len(long_projs)
            mostly_bearish = long_projs and n_bearish >= 3

            # Strong Buy: even one bad 1Y reading breaks the conviction case
            if category == "Strong Buy" and proj_1y is not None and proj_1y < cp * 0.85:
                pct = (proj_1y / cp - 1) * 100
                category = "Momentum"
                category_reason = (
                    f"Short-term signals strong but 1Y model projects "
                    f"{pct:+.1f}% — treat as a short-term trade, not a hold"
                )

            # Value: if 1Y shows >25% decline it is a value trap, not a bargain
            elif category == "Value" and proj_1y is not None and proj_1y < cp * 0.75:
                pct = (proj_1y / cp - 1) * 100
                category = "Watch"
                category_reason = (
                    f"Valuation metrics attractive but 1Y model projects "
                    f"{pct:+.1f}% — potential value trap; wait for a catalyst"
                )

            # Growth: if the model sees decline across all long horizons,
            # the growth thesis isn't supported by the data
            elif category == "Growth" and all_bearish:
                pct1y = (proj_1y / cp - 1) * 100 if proj_1y else 0
                category = "Watch"
                category_reason = (
                    f"Growth metrics present but all long-horizon projections "
                    f"negative (1Y {pct1y:+.1f}%) — re-evaluate at next earnings"
                )

            # Momentum: acceptable to be bearish long-term (it's a trade),
            # but flag it explicitly if 3Y decline is severe (>50%)
            elif (category == "Momentum" and
                  proj_3y is not None and proj_3y < cp * 0.50):
                pct = (proj_3y / cp - 1) * 100
                category_reason = (
                    (category_reason or "") +
                    f"  ·  3Y model: {pct:+.1f}% — short-term only"
                ).strip(" ·")

            # Store projection health flags for the GUI to use
            proj_long_bearish = mostly_bearish

            results.append({
                "symbol":          symbol,
                "name":            info.get("shortName", symbol),
                "category":        category,
                "category_reason": category_reason,
                "current_price":   cp,
                "good_buy":        good_buy,
                "dd_rating":       dd_rating,
                "risk_rating":     risk_rating,
                # Price projections
                "proj_1w":          proj_1w,
                "proj_1m":          proj_1m,
                "proj_6m":          proj_6m,
                "proj_1y":          proj_1y,
                "proj_2y":          proj_2y,
                "proj_3y":          proj_3y,
                "proj_long_bearish": proj_long_bearish,
                # Signals
                "rsi":             rsi,
                "analyst_target":  target_price,
                "rec_key":         rec_key,
                "rev_growth_pct":  rev_growth_pct,
                "rev_cagr_3y_pct": rev_cagr_3y_pct,
                "short_pct":       short_pct,
                "fcf_latest":      fcf_latest,
                "eps_growth_pct":  eps_growth_pct,
                "debt_to_assets":  debt_to_assets,
                "edgar_data":      edgar.get("has_edgar_data", False),
                # Metadata
                "mentions":        r_data["mentions"],
                "subreddits":      r_data["subreddits"],
                "sector":          info.get("sector", "N/A"),
                "industry":        info.get("industry", ""),
                "pe_ratio":        info.get("trailingPE"),
                "market_cap":      info.get("marketCap"),
                # Raw data for detail window
                "hist_1y":         _slice_hist(hist_full, 365),
                "yf_info":         info,
            })

        except Exception as e:
            print(f"  [analyzer] {symbol}: {e}")
            continue

    results.sort(key=lambda x: x["good_buy"], reverse=True)
    return results
