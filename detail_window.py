"""
detail_window.py — Full stock detail popup.
Opens on double-click from the main table. Shows:
  • 1-year price chart with 50/200-day MA and volume
  • Comprehensive financial ratios grouped by category
"""

import tkinter as tk
import numpy as np

# ── Reuse the main palette ─────────────────────────────────────────────────
C = {
    "bg":         "#070d1a",
    "surface":    "#0d1626",
    "card":       "#121f35",
    "card_hi":    "#182845",
    "border":     "#1c2e48",
    "text":       "#e2e8f0",
    "text_dim":   "#7a90a8",
    "text_muted": "#374860",
    "green":      "#00d4aa",
    "green_bg":   "#002e25",
    "red":        "#ff4757",
    "red_bg":     "#2e0a0e",
    "blue":       "#4dabf7",
    "purple":     "#a78bfa",
    "amber":      "#fbbf24",
    "cyan":       "#22d3ee",
    "orange":     "#fb923c",
}

CATEGORY_STYLE = {
    "Strong Buy":  (C["green"],  C["green_bg"]),
    "Value":       (C["blue"],   "#091e38"),
    "Growth":      (C["purple"], "#160d33"),
    "Momentum":    (C["amber"],  "#2a1c00"),
    "Speculative": (C["red"],    C["red_bg"]),
    "Watch":       (C["text_dim"], C["card"]),
}


def _fmt_large(v):
    if v is None: return "N/A"
    if abs(v) >= 1e12: return f"${v/1e12:.2f}T"
    if abs(v) >= 1e9:  return f"${v/1e9:.2f}B"
    if abs(v) >= 1e6:  return f"${v/1e6:.1f}M"
    return f"${v:,.0f}"


def _fmt_pct(v, decimals=1):
    if v is None: return "N/A"
    return f"{v*100:+.{decimals}f}%"


def _fmt_ratio(v, decimals=1):
    if v is None: return "N/A"
    return f"{v:.{decimals}f}x"


def _color_val(v, good_high=True):
    """Return green/red/amber based on whether the value is good."""
    if v is None: return C["text_dim"]
    if good_high:
        if v > 0:  return C["green"]
        return C["red"]
    else:
        if v < 0:  return C["green"]
        return C["red"]


class StockDetailWindow:
    def __init__(self, parent, stock: dict):
        self.win = tk.Toplevel(parent)
        self.win.title(f"{stock['symbol']} — Detail View")
        self.win.geometry("1100x820")
        self.win.configure(bg=C["bg"])
        self.win.resizable(True, True)

        try:
            self._build(stock)
        except Exception as e:
            import traceback
            tk.Label(self.win, text=f"Error building detail view:\n{e}\n\n{traceback.format_exc()}",
                     bg=C["bg"], fg=C["red"], font=("Courier", 9),
                     justify=tk.LEFT, wraplength=1060).pack(padx=20, pady=20)

    def _build(self, stock: dict):
        info   = stock.get("yf_info") or {}
        hist   = stock.get("hist_1y")
        cp     = stock["current_price"]
        cat    = stock["category"]
        cat_fg, cat_bg = CATEGORY_STYLE.get(cat, (C["text_dim"], C["card"]))

        # ── Header ────────────────────────────────────────────────────────
        hdr = tk.Frame(self.win, bg=C["surface"], pady=14, padx=22)
        hdr.pack(fill=tk.X)

        left = tk.Frame(hdr, bg=C["surface"])
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)

        sym_row = tk.Frame(left, bg=C["surface"])
        sym_row.pack(anchor=tk.W)
        tk.Label(sym_row, text=stock["symbol"], bg=C["surface"], fg=C["text"],
                 font=("Helvetica Neue", 18, "bold")).pack(side=tk.LEFT)
        tk.Label(sym_row, text=f"  {stock['name']}", bg=C["surface"], fg=C["text_dim"],
                 font=("Helvetica Neue", 13)).pack(side=tk.LEFT, pady=3)

        meta_row = tk.Frame(left, bg=C["surface"])
        meta_row.pack(anchor=tk.W, pady=(4, 0))
        tk.Label(meta_row, text=stock.get("sector", "N/A"), bg=C["surface"],
                 fg=C["blue"], font=("Helvetica Neue", 10)).pack(side=tk.LEFT)
        exch = info.get("exchange", "")
        tk.Label(meta_row, text=f"   {exch}", bg=C["surface"],
                 fg=C["text_muted"], font=("Helvetica Neue", 9)).pack(side=tk.LEFT)

        right = tk.Frame(hdr, bg=C["surface"])
        right.pack(side=tk.RIGHT, anchor=tk.NE)
        tk.Label(right, text=f"${cp:.2f}", bg=C["surface"], fg=C["text"],
                 font=("Helvetica Neue", 22, "bold")).pack(anchor=tk.E)
        tk.Label(right, text=f"  {cat}  ", bg=cat_bg, fg=cat_fg,
                 font=("Helvetica Neue", 9, "bold"), padx=6, pady=4).pack(anchor=tk.E, pady=(6, 0))

        tk.Frame(self.win, bg=C["border"], height=1).pack(fill=tk.X)

        # ── Body: chart left, ratios right ────────────────────────────────
        body = tk.Frame(self.win, bg=C["bg"])
        body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        # Chart column (left, 60%)
        chart_frame = tk.Frame(body, bg=C["bg"])
        chart_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Ratios column (right, 40%)
        ratio_frame = tk.Frame(body, bg=C["bg"], padx=10)
        ratio_frame.pack(side=tk.RIGHT, fill=tk.Y, anchor=tk.N)

        self._build_chart(chart_frame, hist, cp, stock["symbol"])
        self._build_ratios(ratio_frame, info, stock)

    # ── Chart (pure tkinter Canvas — no matplotlib dependency) ───────────

    def _build_chart(self, parent, hist, cp, symbol):
        tk.Label(parent, text=f"PRICE HISTORY  (1Y)  —  {symbol}",
                 bg=C["bg"], fg=C["text_muted"],
                 font=("Helvetica Neue", 8, "bold")).pack(anchor=tk.W, pady=(0, 4))

        if hist is None or hist.empty:
            tk.Label(parent, text="No historical data available.",
                     bg=C["bg"], fg=C["text_dim"],
                     font=("Helvetica Neue", 11, "italic")).pack(anchor=tk.W)
            return

        # Flatten MultiIndex columns (newer yfinance versions)
        if hasattr(hist.columns, "levels"):
            hist = hist.copy()
            hist.columns = [
                c[0] if isinstance(c, tuple) else c for c in hist.columns
            ]

        if "Close" not in hist.columns:
            tk.Label(parent, text="Price column not found in history data.",
                     bg=C["bg"], fg=C["text_dim"],
                     font=("Helvetica Neue", 11, "italic")).pack(anchor=tk.W)
            return

        import math

        raw_idx    = hist.index.tolist()
        raw_closes = hist["Close"].values.tolist()
        pairs      = [(d, float(v)) for d, v in zip(raw_idx, raw_closes)
                      if v is not None and not math.isnan(float(v))]
        if len(pairs) < 2:
            tk.Label(parent, text="Insufficient clean price data to render chart.",
                     bg=C["bg"], fg=C["text_dim"],
                     font=("Helvetica Neue", 11, "italic")).pack(anchor=tk.W)
            return

        idx_list = [p[0] for p in pairs]
        closes   = [p[1] for p in pairs]
        n        = len(closes)

        has_vol = "Volume" in hist.columns
        if has_vol:
            raw_vols = hist["Volume"].reindex(idx_list).values.tolist()
            vols = [float(v) if v is not None and not math.isnan(float(v)) else 0.0
                    for v in raw_vols]
        else:
            vols = []

        # Pre-compute MAs and daily returns for hover use
        ma50  = [None] * n
        ma200 = [None] * n
        for i in range(n):
            if i >= 49:
                ma50[i]  = sum(closes[i - 49: i + 1]) / 50
            if i >= 199:
                ma200[i] = sum(closes[i - 199: i + 1]) / 200

        daily_ret = [None] + [closes[i] / closes[i - 1] - 1 for i in range(1, n)]

        # Running cumulative return from first data point (for "vs open")
        base = closes[0]

        def _fmt_vol(v):
            if v is None or v == 0: return "—"
            if v >= 1e9:  return f"{v/1e9:.2f}B"
            if v >= 1e6:  return f"{v/1e6:.1f}M"
            if v >= 1e3:  return f"{v/1e3:.0f}K"
            return str(int(v))

        # Layout constants
        PAD_L   = 62
        PAD_R   = 14
        PAD_TOP = 28
        VOL_H   = 55
        PAD_BOT = 46

        cv = tk.Canvas(parent, bg=C["surface"], highlightthickness=0)
        cv.pack(fill=tk.BOTH, expand=True, pady=(0, 6))

        err_var = tk.StringVar()
        err_lbl = tk.Label(cv, textvariable=err_var, bg=C["surface"],
                           fg=C["red"], font=("Courier", 8), justify=tk.LEFT)

        # Mutable layout state so hover handler always knows the current geometry
        _layout = {}

        def _draw(event=None):
            cw = cv.winfo_width()
            ch = cv.winfo_height()
            if cw <= 1 or ch <= 1:
                cv.after(80, _draw)
                return

            err_var.set("")
            err_lbl.place_forget()

            try:
                cv.delete("base_chart")   # wipe only the static layer

                pl    = PAD_L
                pr    = PAD_R
                pt    = PAD_TOP
                vol_h = VOL_H if has_vol and vols else 0
                pb    = PAD_BOT
                ph    = ch - pt - vol_h - pb - 8
                pw    = cw - pl - pr

                if pw < 10 or ph < 10:
                    return

                p_min = min(closes)
                p_max = max(closes)
                p_rng = p_max - p_min or 1

                _layout.update(dict(pl=pl, pr=pr, pt=pt, pw=pw, ph=ph,
                                    vol_h=vol_h, pb=pb,
                                    p_min=p_min, p_rng=p_rng))

                tag = "base_chart"

                def px(i):
                    return pl + int(i / (n - 1) * pw)
                def py(v):
                    return pt + int((1 - (v - p_min) / p_rng) * ph)

                # background
                cv.create_rectangle(pl, pt, pl + pw, pt + ph,
                                    fill=C["surface"], outline=C["border"], tags=tag)

                # grid + y labels
                for k in range(6):
                    val = p_min + k / 5 * p_rng
                    y   = py(val)
                    cv.create_line(pl, y, pl + pw, y,
                                   fill=C["border"], dash=(2, 4), tags=tag)
                    cv.create_text(pl - 4, y, text=f"${val:,.0f}",
                                   anchor=tk.E, fill=C["text_dim"],
                                   font=("Helvetica Neue", 7), tags=tag)

                # MA lines
                def _ma_line(vals, color):
                    pts = []
                    for i, v in enumerate(vals):
                        if v is not None:
                            pts += [px(i), py(v)]
                    if len(pts) >= 4:
                        cv.create_line(*pts, fill=color, width=1,
                                       smooth=True, dash=(4, 3), tags=tag)

                _ma_line(ma50,  C["amber"])
                _ma_line(ma200, C["purple"])

                # current price reference line
                if p_min <= cp <= p_max * 1.5:
                    y_cp = py(cp)
                    cv.create_line(pl, y_cp, pl + pw, y_cp,
                                   fill=C["green"], dash=(3, 5), width=1, tags=tag)

                # price line
                pts = []
                for i, v in enumerate(closes):
                    pts += [px(i), py(v)]
                cv.create_line(*pts, fill=C["cyan"], width=2, smooth=True, tags=tag)

                # x-axis date labels
                for k in range(6):
                    i   = int(k / 5 * (n - 1))
                    xp  = px(i)
                    lbl = str(idx_list[i])[:10]
                    cv.create_line(xp, pt + ph, xp, pt + ph + 4,
                                   fill=C["border"], tags=tag)
                    cv.create_text(xp, pt + ph + 14, text=lbl, angle=35,
                                   anchor=tk.NE, fill=C["text_dim"],
                                   font=("Helvetica Neue", 7), tags=tag)

                # legend
                legend = [("Price", C["cyan"]), ("MA50", C["amber"]),
                          ("MA200", C["purple"]), ("Current", C["green"])]
                lx = pl + 6
                for lbl, col in legend:
                    cv.create_line(lx, pt + 10, lx + 16, pt + 10,
                                   fill=col, width=2, tags=tag)
                    cv.create_text(lx + 20, pt + 10, text=lbl, anchor=tk.W,
                                   fill=C["text_dim"],
                                   font=("Helvetica Neue", 7), tags=tag)
                    lx += 60

                # volume pane
                if vol_h and vols:
                    vy_top = pt + ph + 8
                    vy_bot = vy_top + vol_h
                    cv.create_rectangle(pl, vy_top, pl + pw, vy_bot,
                                        fill=C["bg"], outline=C["border"], tags=tag)
                    v_max  = max(vols) or 1
                    bar_w  = max(1, pw // n - 1)
                    for i, v in enumerate(vols):
                        bar_h = int(v / v_max * vol_h)
                        if bar_h == 0:
                            continue
                        xp  = px(i)
                        col = (C["green"]
                               if i == 0 or closes[i] >= closes[i - 1]
                               else C["red"])
                        cv.create_rectangle(xp - bar_w // 2, vy_bot - bar_h,
                                            xp + bar_w // 2, vy_bot,
                                            fill=col, outline="", tags=tag)
                    cv.create_text(pl - 4, vy_top + vol_h // 2,
                                   text="Vol", anchor=tk.E,
                                   fill=C["text_dim"],
                                   font=("Helvetica Neue", 7), tags=tag)

            except Exception as exc:
                import traceback
                err_var.set(f"Chart error: {exc}\n{traceback.format_exc()}")
                err_lbl.place(x=PAD_L + 8, y=PAD_TOP + 8)

        # ── Hover crosshair + info box ────────────────────────────────────

        def _on_hover(event):
            cv.delete("hover_overlay")
            if not _layout:
                return
            try:
                pl    = _layout["pl"]
                pw    = _layout["pw"]
                pt    = _layout["pt"]
                ph    = _layout["ph"]
                vol_h = _layout["vol_h"]
                p_min = _layout["p_min"]
                p_rng = _layout["p_rng"]

                mx, my = event.x, event.y
                chart_bottom = pt + ph + (vol_h + 8 if vol_h else 0)
                if not (pl <= mx <= pl + pw and pt <= my <= chart_bottom):
                    return

                frac  = max(0.0, min(1.0, (mx - pl) / pw))
                i     = min(max(int(frac * (n - 1) + 0.5), 0), n - 1)
                tag   = "hover_overlay"

                def px_i(idx): return pl + int(idx / (n - 1) * pw)
                def py_v(v):   return pt + int((1 - (v - p_min) / p_rng) * ph)

                xp    = px_i(i)
                price = closes[i]
                yp    = py_v(price)
                m50   = ma50[i]
                m200  = ma200[i]

                # Vertical crosshair
                cv.create_line(xp, pt, xp, chart_bottom,
                               fill="#3a4a5e", width=1, dash=(2, 3), tags=tag)

                # Dot on price line
                cv.create_oval(xp - 5, yp - 5, xp + 5, yp + 5,
                               fill=C["cyan"], outline=C["surface"], width=2, tags=tag)

                # Dots on MA lines
                if m50 is not None:
                    ym50 = py_v(m50)
                    cv.create_oval(xp - 4, ym50 - 4, xp + 4, ym50 + 4,
                                   fill=C["amber"], outline=C["surface"],
                                   width=1, tags=tag)
                if m200 is not None:
                    ym200 = py_v(m200)
                    cv.create_oval(xp - 4, ym200 - 4, xp + 4, ym200 + 4,
                                   fill=C["purple"], outline=C["surface"],
                                   width=1, tags=tag)

                # Build info rows
                date_str = str(idx_list[i])[:10]
                day_ret  = daily_ret[i]
                cum_ret  = price / base - 1
                vol_val  = vols[i] if vols else 0.0

                rows = []
                rows.append(("DATE",
                              date_str,
                              C["text"]))
                rows.append(("CLOSE",
                              f"${price:,.2f}",
                              C["green"] if price >= closes[0] else C["red"]))
                if day_ret is not None:
                    rows.append(("DAY CHG",
                                 f"{day_ret*100:+.2f}%  "
                                 f"(${closes[i]-closes[i-1]:+.2f})",
                                 C["green"] if day_ret >= 0 else C["red"]))
                rows.append(("PERIOD RET",
                             f"{cum_ret*100:+.1f}%  vs chart open",
                             C["green"] if cum_ret >= 0 else C["red"]))
                if cp:
                    vs_now = price / cp - 1
                    rows.append(("VS NOW",
                                 f"{vs_now*100:+.1f}%  (now ${cp:,.2f})",
                                 C["amber"] if abs(vs_now) < 0.05
                                 else C["green"] if vs_now >= 0 else C["red"]))
                if m50 is not None:
                    dev = price / m50 - 1
                    rows.append(("MA50",
                                 f"${m50:,.2f}   {dev*100:+.1f}% away",
                                 C["green"] if dev > 0 else C["red"]))
                if m200 is not None:
                    dev = price / m200 - 1
                    rows.append(("MA200",
                                 f"${m200:,.2f}   {dev*100:+.1f}% away",
                                 C["green"] if dev > 0 else C["red"]))
                if vol_val and vols:
                    avg_vol = sum(vols) / len(vols)
                    ratio   = vol_val / avg_vol if avg_vol else 1
                    rows.append(("VOLUME",
                                 f"{_fmt_vol(vol_val)}   ({ratio:.1f}x avg)",
                                 C["amber"] if ratio > 1.5 else C["text_dim"]))

                # Draw info box
                LINE_H  = 17
                PAD_BOX = 10
                BOX_W   = 252
                BOX_H   = PAD_BOX + len(rows) * LINE_H + PAD_BOX - 4

                bx = xp + 14 if xp + 14 + BOX_W < pl + pw else xp - 14 - BOX_W
                by = pt + 6

                cv.create_rectangle(bx + 2, by + 2,
                                    bx + BOX_W + 2, by + BOX_H + 2,
                                    fill="#000000", outline="", tags=tag)
                cv.create_rectangle(bx, by, bx + BOX_W, by + BOX_H,
                                    fill=C["card_hi"], outline=C["border"],
                                    width=1, tags=tag)

                ty = by + PAD_BOX
                for label, value, val_col in rows:
                    cv.create_text(bx + 8, ty, text=label,
                                   anchor=tk.W, fill=C["text_muted"],
                                   font=("Helvetica Neue", 7, "bold"), tags=tag)
                    cv.create_text(bx + BOX_W - 8, ty, text=value,
                                   anchor=tk.E, fill=val_col,
                                   font=("Helvetica Neue", 8), tags=tag)
                    ty += LINE_H

            except Exception:
                pass

        def _on_leave(event=None):
            cv.delete("hover_overlay")

        cv.bind("<Motion>", _on_hover)
        cv.bind("<Leave>",  _on_leave)
        cv.bind("<Configure>", lambda e: (_on_leave(), _draw(e)))
        cv.after(120, _draw)

    # ── Ratios ────────────────────────────────────────────────────────────

    def _build_ratios(self, parent, info: dict, stock: dict):
        tk.Label(parent, text="FINANCIAL RATIOS", bg=C["bg"], fg=C["text_muted"],
                 font=("Helvetica Neue", 8, "bold")).pack(anchor=tk.W, pady=(0, 8))

        # Scrollable container
        outer = tk.Frame(parent, bg=C["bg"])
        outer.pack(fill=tk.BOTH, expand=True)

        vsb = tk.Scrollbar(outer, orient=tk.VERTICAL, bg=C["card"], troughcolor=C["bg"])
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        canvas = tk.Canvas(outer, bg=C["bg"], highlightthickness=0,
                           yscrollcommand=vsb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.config(command=canvas.yview)

        scroll_frame = tk.Frame(canvas, bg=C["bg"])
        win_id = canvas.create_window((0, 0), window=scroll_frame, anchor=tk.NW)

        def _on_frame_configure(e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(e):
            canvas.itemconfig(win_id, width=e.width)

        scroll_frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        # Mousewheel scroll
        def _on_mousewheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def section(title):
            tk.Label(scroll_frame, text=title, bg=C["bg"], fg=C["blue"],
                     font=("Helvetica Neue", 9, "bold")).pack(anchor=tk.W, pady=(10, 4))

        from tooltip import attach_tip

        def row(label, value, color=None):
            f = tk.Frame(scroll_frame, bg=C["card_hi"])
            f.pack(fill=tk.X, pady=1)
            tk.Label(f, text=label, bg=C["card_hi"], fg=C["text_dim"],
                     font=("Helvetica Neue", 9), width=20, anchor=tk.W).pack(side=tk.LEFT, padx=(8, 4), pady=5)
            fg = color or C["text"]
            tk.Label(f, text=value, bg=C["card_hi"], fg=fg,
                     font=("Helvetica Neue", 9, "bold"), anchor=tk.E).pack(side=tk.RIGHT, padx=(4, 8))
            attach_tip(f, key=label)

        # ── Valuation ─────────────────────────────────────────────────────
        section("VALUATION")
        pe   = info.get("trailingPE")
        fpe  = info.get("forwardPE")
        pb   = info.get("priceToBook")
        ps   = info.get("priceToSalesTrailing12Months")
        ev   = info.get("enterpriseValue")
        ebit = info.get("ebitda")
        mc   = info.get("marketCap")

        row("Market Cap",      _fmt_large(mc))
        row("Enterprise Value",_fmt_large(ev))
        row("P/E (TTM)",       f"{pe:.1f}x" if pe else "N/A",
            C["amber"] if pe and pe > 30 else C["green"] if pe and pe < 15 else C["text"])
        row("P/E (Forward)",   f"{fpe:.1f}x" if fpe else "N/A")
        row("P/B",             f"{pb:.2f}x" if pb else "N/A",
            C["green"] if pb and pb < 2.5 else C["amber"] if pb and pb < 5 else C["text"])
        row("P/S",             f"{ps:.2f}x" if ps else "N/A")
        row("EV/EBITDA",       f"{ev/ebit:.1f}x" if ev and ebit and ebit > 0 else "N/A")

        # ── Profitability ─────────────────────────────────────────────────
        section("PROFITABILITY")
        gm  = info.get("grossMargins")
        om  = info.get("operatingMargins")
        nm  = info.get("profitMargins")
        roe = info.get("returnOnEquity")
        roa = info.get("returnOnAssets")

        row("Gross Margin",    _fmt_pct(gm), _color_val(gm))
        row("Operating Margin",_fmt_pct(om), _color_val(om))
        row("Net Margin",      _fmt_pct(nm), _color_val(nm))
        row("ROE",             _fmt_pct(roe), _color_val(roe))
        row("ROA",             _fmt_pct(roa), _color_val(roa))

        # ── Growth ────────────────────────────────────────────────────────
        section("GROWTH")
        rg   = stock.get("rev_growth_pct")
        cagr = stock.get("rev_cagr_3y_pct")
        eg   = stock.get("eps_growth_pct")
        fcf  = stock.get("fcf_latest")

        row("Revenue Growth",  f"{rg:+.1f}%" if rg is not None else "N/A",
            C["green"] if rg and rg > 0 else C["red"])
        row("Rev CAGR (3Y)",   f"{cagr:+.1f}%" if cagr is not None else "N/A",
            C["green"] if cagr and cagr > 0 else C["red"])
        row("EPS Growth",      f"{eg:+.1f}%" if eg is not None else "N/A",
            C["green"] if eg and eg > 0 else C["red"])
        row("Free Cash Flow",  _fmt_large(fcf),
            C["green"] if fcf and fcf > 0 else C["red"] if fcf else C["text_dim"])

        # ── Financial Health ──────────────────────────────────────────────
        section("FINANCIAL HEALTH")
        de    = info.get("debtToEquity")
        cr    = info.get("currentRatio")
        qr    = info.get("quickRatio")
        dta   = stock.get("debt_to_assets")
        si    = stock.get("short_pct")
        beta  = info.get("beta")

        row("Debt / Equity",   f"{de/100:.2f}x" if de else "N/A",
            C["green"] if de and de < 50 else C["amber"] if de and de < 150 else C["red"])
        row("Debt / Assets",   f"{dta:.0%}" if dta is not None else "N/A",
            C["red"] if dta and dta > 0.7 else C["amber"] if dta and dta > 0.5 else C["green"])
        row("Current Ratio",   f"{cr:.2f}x" if cr else "N/A",
            C["green"] if cr and cr > 1.5 else C["amber"] if cr and cr > 1 else C["red"])
        row("Quick Ratio",     f"{qr:.2f}x" if qr else "N/A",
            C["green"] if qr and qr > 1.0 else C["amber"] if qr and qr > 0.7 else C["red"])
        row("Short Interest",  f"{si:.1f}%" if si else "N/A",
            C["red"] if si and si > 15 else C["amber"] if si and si > 8 else C["text"])
        row("Beta",            f"{beta:.2f}" if beta else "N/A",
            C["amber"] if beta and beta > 1.5 else C["text"])

        # ── Analyst ───────────────────────────────────────────────────────
        section("ANALYST COVERAGE")
        tgt  = stock.get("analyst_target")
        rec  = (stock.get("rec_key") or "n/a").replace("_", " ").title()
        na   = info.get("numberOfAnalystOpinions")
        rsi  = stock.get("rsi")
        _cp  = stock.get("current_price") or 0
        upside = (tgt / _cp - 1) * 100 if tgt and _cp else None

        row("Consensus",       rec,
            C["green"] if "buy" in rec.lower() else C["red"] if "sell" in rec.lower() else C["text_dim"])
        row("Target Price",    f"${tgt:.2f}" if tgt else "N/A", C["blue"])
        row("Upside to Target",f"{upside:+.1f}%" if upside is not None else "N/A",
            C["green"] if upside and upside > 0 else C["red"])
        row("# Analysts",      str(na) if na else "N/A")
        row("RSI (14)",        f"{rsi:.0f}" if rsi else "N/A",
            C["amber"] if rsi and (rsi > 70 or rsi < 30) else C["text"])


def open_detail(parent, stock: dict):
    """Public entry point — call from the GUI on double-click."""
    StockDetailWindow(parent, stock)
