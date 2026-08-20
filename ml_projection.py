"""
ml_projection.py — Ridge regression price projection from technical features.

Trains a per-stock model on 5 years of price history and predicts the
N-day forward annualised return based on the current technical state.
Used as a third blend component alongside log-linear trend and DCF.

Falls back silently to None when data is insufficient or sklearn is unavailable.
"""

import numpy as np

try:
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    _SKLEARN = True
except ImportError:
    _SKLEARN = False
    print("  [ml] scikit-learn not found — ML projections disabled")

_FEATURE_COLS = [
    "mom_1m", "mom_3m", "mom_6m",
    "ma_dev_20", "ma_dev_50", "ma_dev_200",
    "vol_20", "rsi_norm", "pos_52w", "vol_ratio",
]


def _engineer_features(hist):
    """Return a DataFrame with technical indicator features."""
    import pandas as pd

    df = hist[["Close"]].copy()
    if "Volume" in hist.columns:
        df["Volume"] = hist["Volume"]

    close = df["Close"]

    df["mom_1m"]  = close.pct_change(21)
    df["mom_3m"]  = close.pct_change(63)
    df["mom_6m"]  = close.pct_change(126)

    df["ma_dev_20"]  = close / close.rolling(20).mean() - 1
    df["ma_dev_50"]  = close / close.rolling(50).mean() - 1
    df["ma_dev_200"] = close / close.rolling(200).mean() - 1

    df["vol_20"] = close.pct_change().rolling(20).std() * np.sqrt(252)

    delta = close.diff()
    gain  = delta.clip(lower=0).rolling(14).mean()
    loss  = (-delta.clip(upper=0)).rolling(14).mean()
    rs    = gain / loss.replace(0, np.nan)
    df["rsi_norm"] = (100 - 100 / (1 + rs)).fillna(50) / 100

    lo = close.rolling(252, min_periods=63).min()
    hi = close.rolling(252, min_periods=63).max()
    df["pos_52w"] = (close - lo) / (hi - lo + 1e-9)

    if "Volume" in df.columns:
        v = df["Volume"].replace(0, np.nan)
        df["vol_ratio"] = v.rolling(20).mean() / v.rolling(60).mean()
    else:
        df["vol_ratio"] = 1.0

    return df


def ml_annualised_return(hist_full, days_ahead: int,
                         min_train: int = 150):
    """
    Returns the ML-predicted annualised return (e.g. 0.12 = +12%/yr) or None.

    Trains Ridge regression on the stock's own 5-year history using technical
    features. Prediction is from the most recent available feature state.
    Capped at ±40% annually — ML is a short-to-medium term signal.
    """
    if not _SKLEARN:
        return None
    if hist_full is None or len(hist_full) < 252:
        return None

    df = _engineer_features(hist_full)

    target = "fwd"
    df[target] = np.log(df["Close"].shift(-days_ahead) / df["Close"])

    # Training rows: need both features and N-day forward target
    train_df = df[_FEATURE_COLS + [target]].dropna()
    if len(train_df) < min_train:
        return None

    # Current state: most recent row with complete features (no target needed)
    feat_df = df[_FEATURE_COLS].dropna()
    if feat_df.empty:
        return None

    X_train   = train_df[_FEATURE_COLS].values
    y_train   = train_df[target].values
    X_current = feat_df.iloc[-1:].values

    scaler    = StandardScaler()
    Xt        = scaler.fit_transform(X_train)
    Xc        = scaler.transform(X_current)

    model = Ridge(alpha=10.0)
    model.fit(Xt, y_train)

    log_ret_pred = float(model.predict(Xc)[0])

    # Convert per-day log return → annualised simple return
    years = days_ahead / 365.0
    if years <= 0:
        return None
    annual = float(np.exp(log_ret_pred / years) - 1)

    # Cap — ML captures short-to-medium signals, not multi-year fundamentals
    cap = 0.40
    return max(min(annual, cap), -cap)


def ml_proj_price(hist_full, days_ahead: int, current_price: float):
    """Convenience wrapper: return projected price or None."""
    r = ml_annualised_return(hist_full, days_ahead)
    if r is None:
        return None
    years = days_ahead / 365.0
    return float(current_price * (1 + r) ** years)
