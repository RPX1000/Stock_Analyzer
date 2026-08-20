import threading
import time
import tkinter as tk

import ttkbootstrap as ttk
from ttkbootstrap.constants import *

from detail_window import open_detail
from tooltip import attach_tip

# ── Colour palette ────────────────────────────────────────────────────────────
C = {
    "bg":          "#070d1a",
    "surface":     "#0d1626",
    "card":        "#0f1c30",
    "card_hi":     "#162540",
    "border":      "#1a2e48",
    "border_hi":   "#243d5c",
    "text":        "#dde6f0",
    "text_dim":    "#6e87a0",
    "text_muted":  "#2e3f54",
    "green":       "#00c896",
    "green_bg":    "#00271e",
    "red":         "#f04050",
    "red_bg":      "#280810",
    "blue":        "#3d9fe8",
    "blue_bg":     "#071830",
    "purple":      "#9b7ef5",
    "purple_bg":   "#12093a",
    "amber":       "#f5b014",
    "amber_bg":    "#281a00",
    "cyan":        "#18cfe0",
    "orange":      "#f07030",
    "accent":      "#1a5fa8",
}

CATEGORY_STYLE = {
    "Strong Buy":  (C["green"],  C["green_bg"]),
    "Value":       (C["blue"],   C["blue_bg"]),
    "Growth":      (C["purple"], C["purple_bg"]),
    "Momentum":    (C["amber"],  C["amber_bg"]),
    "Speculative": (C["red"],    C["red_bg"]),
    "Watch":       (C["text_dim"], C["card"]),
}

TABS = [
    ("All Stocks",  None),
    ("Strong Buy",  "Strong Buy"),
    ("Value",       "Value"),
    ("Growth",      "Growth"),
    ("Momentum",    "Momentum"),
    ("Speculative", "Speculative"),
    ("Watch",       "Watch"),
]

TAB_GUIDANCE = {
    "All Stocks":  ("Overview",
                    "All tracked stocks ranked by Good-Buy score. Compare across categories — "
                    "drill into individual tabs for tailored guidance before acting."),
    "Strong Buy":  ("High-conviction opportunity",
                    "Strong analyst consensus + favorable valuation + positive momentum. "
                    "Medium-term holds (weeks–months). Confirm 1Y projection is positive before entering. "
                    "If it shows decline, the model flags it as a short-term trade only."),
    "Value":       ("Undervalued relative to fundamentals",
                    "P/E <18, P/B <2.5, positive FCF. Trading below intrinsic worth. "
                    "Patient 1–3 year thesis. Watch for value traps — confirm revenue isn't in structural decline."),
    "Growth":      ("High-growth, premium-priced",
                    "Revenue CAGR >12% or EPS growth >20%. Fast expansion, elevated multiples. "
                    "Volatile in risk-off environments. Size conservatively; long-horizon projections carry more model uncertainty."),
    "Momentum":    ("Short-term trade setup",
                    "Up 5%+ past month, RSI not overbought, risk in range. Trending now. "
                    "Momentum reverses quickly — use tighter stops and shorter horizons (days–weeks). Not a long-term hold."),
    "Speculative": ("High risk — advanced traders only",
                    "Short interest >15% or risk score >7/10 with elevated social volume. Outsized moves both ways. "
                    "Position sizing is critical. Treat as a lottery ticket — never allocate more than you can afford to lose entirely."),
    "Watch":       ("On the radar — not yet actionable",
                    "Social buzz without conviction-level signals. Missing: analyst coverage, clean valuation, or clear trend. "
                    "Monitor for catalysts (earnings, product launches, FDA) that could upgrade to a stronger category."),
}

COL_CFG = [
    ("rank",     "#",          36,  CENTER),
    ("symbol",   "Ticker",     80,  CENTER),
    ("name",     "Company",   185,  W),
    ("industry", "Industry",  150,  W),
    ("price",    "Price",      90,  E),
    ("category", "Category",  112,  CENTER),
    ("good_buy", "Good-Buy",   80,  CENTER),
    ("dd_rating","DD Rating",  80,  CENTER),
    ("risk",     "Risk",       70,  CENTER),
]


def _rating_color(val: float, invert: bool = False) -> str:
    if not invert:
        if val >= 7.5: return C["green"]
        if val >= 6.0: return C["cyan"]
        if val >= 4.5: return C["amber"]
        if val >= 3.0: return C["orange"]
        return C["red"]
    else:
        if val >= 8.0: return C["red"]
        if val >= 6.5: return C["orange"]
        if val >= 5.0: return C["amber"]
        if val >= 3.5: return C["cyan"]
        return C["green"]


def _fmt_large(v):
    if v is None: return "N/A"
    if abs(v) >= 1e12: return f"${v/1e12:.1f}T"
    if abs(v) >= 1e9:  return f"${v/1e9:.1f}B"
    if abs(v) >= 1e6:  return f"${v/1e6:.0f}M"
    return f"${v:,.0f}"


class StockAnalyzerGUI:
    def __init__(self):
        self.root = ttk.Window(themename="darkly")
        self.root.title("Market Intelligence Terminal")
        self.root.geometry("1380x960")
        self.root.minsize(1100, 700)
        self.root.resizable(True, True)
        self.root.configure(bg=C["bg"])

        self.stocks = []
        self._trees = {}

        self._patch_styles()
        self._build_ui()
        self._tick_clock()

    # ── Styles ────────────────────────────────────────────────────────────────

    def _patch_styles(self):
        s = ttk.Style()
        s.configure("Custom.Treeview",
            background=C["surface"],
            fieldbackground=C["surface"],
            foreground=C["text"],
            rowheight=34,
            font=("Helvetica Neue", 11),
            borderwidth=0,
        )
        s.configure("Custom.Treeview.Heading",
            background=C["card"],
            foreground=C["text_dim"],
            font=("Helvetica Neue", 9, "bold"),
            relief="flat",
            borderwidth=0,
            padding=(0, 6),
        )
        s.map("Custom.Treeview",
            background=[("selected", C["accent"])],
            foreground=[("selected", C["text"])],
        )

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_header()
        tk.Frame(self.root, bg=C["border"], height=1).pack(fill=X)
        self._build_statusbar()
        tk.Frame(self.root, bg=C["border"], height=1).pack(fill=X)
        self._build_notebook()
        tk.Frame(self.root, bg=C["border"], height=1).pack(fill=X)
        self._build_detail_panel()

    def _build_header(self):
        hdr = tk.Frame(self.root, bg=C["surface"])
        hdr.pack(fill=X)

        # Left accent bar
        tk.Frame(hdr, bg=C["accent"], width=3).pack(side=LEFT, fill=Y)

        inner = tk.Frame(hdr, bg=C["surface"], pady=12, padx=20)
        inner.pack(fill=X, expand=True)

        # Brand
        brand = tk.Frame(inner, bg=C["surface"])
        brand.pack(side=LEFT)
        tk.Label(brand, text="MARKET INTELLIGENCE", bg=C["surface"], fg=C["text"],
                 font=("Helvetica Neue", 14, "bold")).pack(side=LEFT, anchor=W)
        tk.Label(brand, text="  TERMINAL", bg=C["surface"], fg=C["accent"],
                 font=("Helvetica Neue", 14, "bold")).pack(side=LEFT, anchor=W)
        tk.Label(brand, text="   Reddit & Stocktwits  ·  ML + DCF Projections",
                 bg=C["surface"], fg=C["text_dim"],
                 font=("Helvetica Neue", 9)).pack(side=LEFT, anchor=W, pady=3)

        # Right side controls
        right = tk.Frame(inner, bg=C["surface"])
        right.pack(side=RIGHT)

        self._clock_var = tk.StringVar()
        tk.Label(right, textvariable=self._clock_var, bg=C["surface"],
                 fg=C["text_dim"], font=("Courier", 10)).pack(side=LEFT, padx=(0, 18))

        self.refresh_btn = ttk.Button(
            right, text="⟳  Refresh Data",
            bootstyle="info-outline",
            command=self._start_refresh,
            padding=(14, 7),
        )
        self.refresh_btn.pack(side=LEFT)

    def _build_statusbar(self):
        sbar = tk.Frame(self.root, bg=C["bg"], pady=6, padx=20)
        sbar.pack(fill=X)

        self.status_var = tk.StringVar(value="Ready — click Refresh to fetch live data.")
        tk.Label(sbar, textvariable=self.status_var,
                 bg=C["bg"], fg=C["text_dim"],
                 font=("Helvetica Neue", 9)).pack(side=LEFT)

        self.progress = ttk.Progressbar(sbar, mode="indeterminate", length=140,
                                         bootstyle="info-striped")
        self.progress.pack(side=RIGHT, padx=(12, 0))

        self.chip_frame = tk.Frame(sbar, bg=C["bg"])
        self.chip_frame.pack(side=RIGHT, padx=(0, 16))

    def _build_notebook(self):
        nb_wrap = tk.Frame(self.root, bg=C["bg"], padx=14, pady=8)
        nb_wrap.pack(fill=BOTH, expand=YES)
        self.notebook = ttk.Notebook(nb_wrap, bootstyle="dark")
        self.notebook.pack(fill=BOTH, expand=YES)
        for label, _ in TABS:
            self._trees[label] = self._make_tab(label)

    def _build_detail_panel(self):
        detail_outer = tk.Frame(self.root, bg=C["surface"], height=256)
        detail_outer.pack(fill=X, side=tk.BOTTOM)
        detail_outer.pack_propagate(False)

        self._detail_vsb = tk.Scrollbar(detail_outer, orient=tk.VERTICAL,
                                         bg=C["card"], troughcolor=C["bg"])
        self._detail_vsb.pack(side=tk.RIGHT, fill=tk.Y)

        self._detail_canvas = tk.Canvas(detail_outer, bg=C["surface"],
                                         highlightthickness=0,
                                         yscrollcommand=self._detail_vsb.set)
        self._detail_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._detail_vsb.config(command=self._detail_canvas.yview)

        self.detail_wrap = tk.Frame(self._detail_canvas, bg=C["surface"])
        self._detail_win_id = self._detail_canvas.create_window(
            (0, 0), window=self.detail_wrap, anchor=tk.NW)

        def _on_cfg(e):
            self._detail_canvas.configure(
                scrollregion=self._detail_canvas.bbox("all"))

        def _on_resize(e):
            self._detail_canvas.itemconfig(self._detail_win_id, width=e.width)

        self.detail_wrap.bind("<Configure>", _on_cfg)
        self._detail_canvas.bind("<Configure>", _on_resize)
        self._clear_detail()

    def _make_tab(self, label: str):
        frame = tk.Frame(self.notebook, bg=C["bg"])
        self.notebook.add(frame, text=f"  {label}  ")

        if label in TAB_GUIDANCE:
            title, body = TAB_GUIDANCE[label]
            cat_fg = CATEGORY_STYLE.get(label, (C["blue"], C["card"]))[0]
            banner = tk.Frame(frame, bg=C["card"], pady=7, padx=16)
            banner.pack(fill=X, side=TOP)
            line = tk.Frame(banner, bg=C["card"])
            line.pack(fill=X)
            tk.Label(line, text="▸", bg=C["card"], fg=cat_fg,
                     font=("Helvetica Neue", 9, "bold")).pack(side=LEFT)
            tk.Label(line, text=f"  {title}  ", bg=C["card"], fg=cat_fg,
                     font=("Helvetica Neue", 9, "bold")).pack(side=LEFT)
            tk.Frame(line, bg=C["border"], width=1).pack(side=LEFT, fill=Y, padx=8)
            tk.Label(line, text=body, bg=C["card"], fg=C["text_dim"],
                     font=("Helvetica Neue", 9)).pack(side=LEFT, fill=X, pady=1)
            tk.Frame(frame, bg=C["border"], height=1).pack(fill=X)

        cols = tuple(c[0] for c in COL_CFG)
        tree = ttk.Treeview(frame, columns=cols, show="headings",
                             height=12, selectmode="browse",
                             style="Custom.Treeview")

        for col, heading, width, anchor in COL_CFG:
            tree.heading(col, text=heading,
                         command=lambda c=col, t=label: self._sort_by(c, t))
            tree.column(col, width=width, anchor=anchor, stretch=(col == "name"))

        tree.tag_configure("odd",  background=C["surface"])
        tree.tag_configure("even", background=C["bg"])
        for cat, (fg, _bg) in CATEGORY_STYLE.items():
            tree.tag_configure(cat, foreground=fg)

        vsb = ttk.Scrollbar(frame, orient=VERTICAL, command=tree.yview,
                             bootstyle="round-dark")
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=LEFT, fill=BOTH, expand=YES)
        vsb.pack(side=RIGHT, fill=Y)
        tree.bind("<<TreeviewSelect>>", self._on_select)
        tree.bind("<Double-1>", self._on_double_click)
        return tree

    # ── Reusable widgets ──────────────────────────────────────────────────────

    def _divider(self, parent, vertical=False):
        if vertical:
            tk.Frame(parent, bg=C["border"], width=1).pack(side=LEFT, fill=Y, padx=8)
        else:
            tk.Frame(parent, bg=C["border"], height=1).pack(fill=X, pady=6)

    def _mini_bar(self, parent, value: float, invert: bool = False, width=70):
        color = _rating_color(value, invert)
        pct   = min(max(value / 10.0, 0.0), 1.0)
        H     = 3
        outer = tk.Frame(parent, bg=C["border"], width=width, height=H)
        outer.pack_propagate(False)
        fill  = max(int(width * pct), 1 if pct > 0 else 0)
        tk.Frame(outer, bg=color, width=fill, height=H).place(x=0, y=0)
        return outer

    # ── Detail panel ──────────────────────────────────────────────────────────

    def _clear_detail(self):
        for w in self.detail_wrap.winfo_children():
            w.destroy()
        tk.Label(self.detail_wrap,
                 text="Select a stock to view projections and signals.  "
                      "Double-click for full chart + financial ratios.",
                 bg=C["surface"], fg=C["text_muted"],
                 font=("Helvetica Neue", 10, "italic")).pack(
                     anchor=W, padx=20, pady=22)

    def _show_detail(self, stock: dict):
        for w in self.detail_wrap.winfo_children():
            w.destroy()

        cp     = stock["current_price"]
        cat    = stock["category"]
        cat_fg, cat_bg = CATEGORY_STYLE.get(cat, (C["text_dim"], C["card"]))

        strip = tk.Frame(self.detail_wrap, bg=C["surface"])
        strip.pack(fill=tk.BOTH, expand=True)

        # ── Col 1: Identity (fixed 224px, hard-clipped rows) ─────────────────
        col1 = tk.Frame(strip, bg=C["surface"], width=224)
        col1.pack(side=LEFT, fill=tk.Y)
        col1.pack_propagate(False)

        # Coloured left-edge accent bar
        tk.Frame(col1, bg=cat_fg, width=3).pack(side=LEFT, fill=tk.Y)

        inner1 = tk.Frame(col1, bg=C["surface"], padx=12, pady=12)
        inner1.pack(side=LEFT, fill=tk.BOTH, expand=True)

        def _lbl(parent, text, font, fg, pady=(0, 0)):
            """Single-line label, height=1 prevents vertical overflow."""
            tk.Label(parent, text=text, bg=C["surface"], fg=fg,
                     font=font, anchor=W, height=1,
                     wraplength=0).pack(fill=X, pady=pady)

        # Row 0: symbol + category badge (inline Frame)
        sr = tk.Frame(inner1, bg=C["surface"], height=28)
        sr.pack(fill=X, pady=(0, 2))
        sr.pack_propagate(False)
        tk.Label(sr, text=stock["symbol"], bg=C["surface"], fg=C["text"],
                 font=("Helvetica Neue", 17, "bold"), anchor=W,
                 height=1).pack(side=LEFT)
        tk.Label(sr, text=f" {cat} ", bg=cat_bg, fg=cat_fg,
                 font=("Helvetica Neue", 8, "bold"),
                 padx=5, pady=1).pack(side=LEFT, padx=(6, 0))

        # Row 1: company name (truncated to fit)
        name = stock["name"]
        if len(name) > 26:
            name = name[:24] + "…"
        _lbl(inner1, name, ("Helvetica Neue", 10), C["text_dim"], pady=(0, 4))

        # Row 2: price
        _lbl(inner1, f"${cp:,.2f}", ("Helvetica Neue", 15, "bold"), C["text"], pady=(0, 6))

        # Row 3: sector · mentions
        sector = stock.get("sector") or ""
        mn     = stock.get("mentions", 0)
        _lbl(inner1, f"{sector}  ·  {mn} mentions",
             ("Helvetica Neue", 8), C["text_muted"], pady=(0, 4))

        # Row 4: reason (55-char cap, single line)
        reason = stock.get("category_reason", "")
        if reason:
            r_short = reason if len(reason) <= 52 else reason[:50] + "…"
            _lbl(inner1, r_short, ("Helvetica Neue", 8), C["text_dim"])

        tk.Frame(strip, bg=C["border"], width=1).pack(side=LEFT, fill=tk.Y, padx=0)

        # ── Col 2: Projections (flexible) ────────────────────────────────────
        col2 = tk.Frame(strip, bg=C["surface"], padx=12, pady=12)
        col2.pack(side=LEFT, fill=tk.BOTH, expand=True)

        long_bearish = stock.get("proj_long_bearish", False)

        hdr_row = tk.Frame(col2, bg=C["surface"])
        hdr_row.pack(anchor=W, fill=X, pady=(0, 7))
        tk.Label(hdr_row, text="PRICE PROJECTIONS", bg=C["surface"], fg=C["text_muted"],
                 font=("Helvetica Neue", 8, "bold")).pack(side=LEFT)
        if long_bearish:
            warn = tk.Label(hdr_row,
                            text="  ⚠  model sees long-term headwinds — short-term signals only",
                            bg=C["surface"], fg=C["amber"],
                            font=("Helvetica Neue", 8))
            warn.pack(side=LEFT, padx=(6, 0))
            attach_tip(warn, text=(
                "Long-term headwind warning",
                "3 or more of the 6M / 1Y / 2Y / 3Y projections are below the current price.\n\n"
                "This does NOT mean you shouldn't trade it — short-term momentum, RSI, and\n"
                "analyst signals can still be valid for a trade. It means the model's own\n"
                "fundamental analysis (DCF + historical trend) does not support holding\n"
                "for multiple years at the current price level.\n\n"
                "Categories affected: Momentum stocks often carry this warning by design.\n"
                "Value/Strong Buy with this flag have been reclassified automatically."
            ))

        pgrid = tk.Frame(col2, bg=C["surface"])
        pgrid.pack(fill=tk.X)

        projs = [
            ("1W",  stock.get("proj_1w")),
            ("1M",  stock.get("proj_1m")),
            ("6M",  stock.get("proj_6m")),
            ("1Y",  stock.get("proj_1y")),
            ("2Y",  stock.get("proj_2y")),
            ("3Y",  stock.get("proj_3y")),
        ]

        G_BG = "#00332a"
        R_BG = "#330d12"
        # Long-horizon tiles (index >= 2) get a slightly stronger red when bearish
        R_BG_STRONG = "#3d0f16"

        for i, (lbl, proj) in enumerate(projs):
            is_long = i >= 2  # 6M and beyond
            if proj is not None:
                pct     = (proj - cp) / cp * 100
                is_up   = pct >= 0
                color   = C["green"] if is_up else C["red"]
                cell_bg = G_BG if is_up else (R_BG_STRONG if is_long else R_BG)
                arrow   = "▲" if is_up else "▼"
            else:
                pct, color, cell_bg, arrow = 0, C["text_muted"], C["card_hi"], ""

            cell = tk.Frame(pgrid, bg=cell_bg, padx=10, pady=8)
            cell.grid(row=0, column=i, padx=(0, 4), sticky=NSEW)
            pgrid.columnconfigure(i, weight=1)

            lbl_row = tk.Frame(cell, bg=cell_bg)
            lbl_row.pack(anchor=W, fill=X)
            tk.Label(lbl_row, text=lbl, bg=cell_bg, fg=C["text_dim"],
                     font=("Helvetica Neue", 8, "bold")).pack(side=LEFT)
            # High-uncertainty marker on 2Y / 3Y
            if is_long and proj is not None and pct < -25:
                tk.Label(lbl_row, text=" ⚠", bg=cell_bg, fg=C["amber"],
                         font=("Helvetica Neue", 8)).pack(side=LEFT)

            if proj is not None:
                tk.Label(cell, text=f"${proj:,.2f}", bg=cell_bg, fg=color,
                         font=("Helvetica Neue", 12, "bold")).pack(anchor=W, pady=(3, 1))
                tk.Label(cell, text=f"{arrow} {abs(pct):.1f}%", bg=cell_bg, fg=color,
                         font=("Helvetica Neue", 9)).pack(anchor=W)
            else:
                tk.Label(cell, text="—", bg=cell_bg, fg=C["text_muted"],
                         font=("Helvetica Neue", 12)).pack(anchor=W, pady=(3, 0))
            attach_tip(cell, key=lbl)

        tk.Frame(strip, bg=C["border"], width=1).pack(side=LEFT, fill=tk.Y)

        # ── Col 3: Ratings + Signals (fixed 370px) ───────────────────────────
        col3 = tk.Frame(strip, bg=C["surface"], width=370, padx=12, pady=12)
        col3.pack(side=LEFT, fill=tk.Y)
        col3.pack_propagate(False)

        # -- Ratings (3 cells side by side)
        tk.Label(col3, text="RATINGS", bg=C["surface"], fg=C["text_muted"],
                 font=("Helvetica Neue", 8, "bold")).pack(anchor=W, pady=(0, 5))

        rgrid = tk.Frame(col3, bg=C["surface"])
        rgrid.pack(fill=tk.X, pady=(0, 10))

        gb   = stock.get("good_buy",    0)
        dd   = stock.get("dd_rating",   0)
        risk = stock.get("risk_rating", 0)

        for i, (rl, rv, ri) in enumerate([
            ("Good-Buy", gb,   False),
            ("DD Score", dd,   False),
            ("Risk",     risk, True),
        ]):
            rc = tk.Frame(rgrid, bg=C["card_hi"], padx=10, pady=7)
            rc.grid(row=0, column=i, padx=(0, 3), sticky=NSEW)
            rgrid.columnconfigure(i, weight=1)
            rcol = _rating_color(rv, invert=ri)
            tk.Label(rc, text=rl, bg=C["card_hi"], fg=C["text_dim"],
                     font=("Helvetica Neue", 7)).pack(anchor=W)
            nr = tk.Frame(rc, bg=C["card_hi"])
            nr.pack(anchor=W, pady=(2, 2))
            tk.Label(nr, text=f"{rv:.1f}", bg=C["card_hi"], fg=rcol,
                     font=("Helvetica Neue", 17, "bold")).pack(side=LEFT)
            tk.Label(nr, text="/10", bg=C["card_hi"], fg=C["text_muted"],
                     font=("Helvetica Neue", 8)).pack(side=LEFT, pady=4)
            self._mini_bar(rc, rv, invert=ri, width=62).pack(anchor=W)
            attach_tip(rc, key=rl)

        # -- Signals (2 rows × 4 cols)
        tk.Label(col3, text="KEY SIGNALS", bg=C["surface"], fg=C["text_muted"],
                 font=("Helvetica Neue", 8, "bold")).pack(anchor=W, pady=(0, 5))

        pe    = stock.get("pe_ratio")
        mc    = stock.get("market_cap")
        rsi   = stock.get("rsi")
        tgt   = stock.get("analyst_target")
        rec   = (stock.get("rec_key") or "n/a").replace("_", " ").title()
        rg    = stock.get("rev_growth_pct")
        sh    = stock.get("short_pct")
        fcf   = stock.get("fcf_latest")
        eps_g = stock.get("eps_growth_pct")
        e     = "ⓔ" if stock.get("edgar_data") else ""
        upside = (tgt / cp - 1) * 100 if tgt and cp else None

        signals = [
            ("RSI",        f"{rsi:.0f}"        if rsi   else "N/A",
             C["amber"] if rsi and (rsi > 70 or rsi < 30) else C["text"]),
            ("P/E",        f"{pe:.1f}×"        if pe    else "N/A", C["text"]),
            ("Mkt Cap",    _fmt_large(mc),                           C["text"]),
            ("Upside",     f"{upside:+.1f}%"   if upside is not None else "N/A",
             C["green"] if upside and upside > 0 else C["red"] if upside is not None else C["text_dim"]),
            (f"Rev Gr{e}", f"{rg:+.1f}%"       if rg    is not None else "N/A",
             C["green"] if rg and rg > 0 else C["red"] if rg is not None else C["text_muted"]),
            (f"EPS Gr{e}", f"{eps_g:+.1f}%"    if eps_g is not None else "N/A",
             C["green"] if eps_g and eps_g > 0 else C["red"] if eps_g is not None else C["text_muted"]),
            (f"FCF{e}",    _fmt_large(fcf),
             C["green"] if fcf and fcf > 0 else C["red"] if fcf else C["text_muted"]),
            ("Short Int",  f"{sh:.1f}%"        if sh    else "N/A",
             C["red"] if sh and sh > 15 else C["amber"] if sh and sh > 8 else C["text"]),
        ]

        # Tooltip key map — strips the edgar symbol prefix for lookup
        _tip_key = {
            "RSI": "RSI", "P/E": "P/E", "Mkt Cap": "Mkt Cap",
            "Upside": "Upside", "Short Int": "Short Int",
            "Rev Gr": "Rev Gr", "Rev Grⓔ": "Rev Gr",
            "EPS Gr": "EPS Gr", "EPS Grⓔ": "EPS Gr",
            "FCF": "FCF", "FCFⓔ": "FCF",
        }

        sgrid = tk.Frame(col3, bg=C["surface"])
        sgrid.pack(fill=tk.X)
        for idx, (sl, sv, sc) in enumerate(signals):
            r, c = divmod(idx, 4)
            scell = tk.Frame(sgrid, bg=C["card_hi"], padx=8, pady=5)
            scell.grid(row=r, column=c, padx=(0, 3), pady=(0, 3), sticky=NSEW)
            sgrid.columnconfigure(c, weight=1)
            tk.Label(scell, text=sl, bg=C["card_hi"], fg=C["text_dim"],
                     font=("Helvetica Neue", 7)).pack(anchor=W)
            tk.Label(scell, text=sv, bg=C["card_hi"], fg=sc,
                     font=("Helvetica Neue", 10, "bold")).pack(anchor=W, pady=(1, 0))
            tip_k = _tip_key.get(sl) or sl
            attach_tip(scell, key=tip_k)

    # ── Tables ────────────────────────────────────────────────────────────────

    def _update_chips(self):
        for w in self.chip_frame.winfo_children():
            w.destroy()
        counts = {}
        for s in self.stocks:
            counts[s["category"]] = counts.get(s["category"], 0) + 1
        for cat, (fg, bg) in CATEGORY_STYLE.items():
            n = counts.get(cat, 0)
            if not n:
                continue
            chip = tk.Frame(self.chip_frame, bg=bg, padx=7, pady=2)
            chip.pack(side=LEFT, padx=(0, 4))
            tk.Label(chip, text=f"{cat}  {n}", bg=bg, fg=fg,
                     font=("Helvetica Neue", 8, "bold")).pack()

    def _populate_tables(self):
        for label, cat_filter in TABS:
            tree = self._trees[label]
            for row in tree.get_children():
                tree.delete(row)
            subset = [s for s in self.stocks
                      if cat_filter is None or s["category"] == cat_filter]
            for i, stock in enumerate(subset, 1):
                stripe = "odd" if i % 2 else "even"
                cat    = stock["category"]
                tree.insert("", END, tags=(stripe, cat), values=(
                    i,
                    stock["symbol"],
                    stock["name"],
                    stock.get("industry") or "—",
                    f"${stock['current_price']:.2f}",
                    stock["category"],
                    f"{stock['good_buy']:.1f} / 10",
                    f"{stock['dd_rating']:.1f} / 10",
                    f"{stock['risk_rating']:.1f} / 10",
                ))
        self._update_chips()
        self.status_var.set(
            f"✓  {len(self.stocks)} stocks loaded  ·  click row for details  ·  double-click for chart & ratios"
        )

    def _sort_by(self, col: str, _tab: str):
        key_map = {
            "rank":      lambda s: s["good_buy"],
            "symbol":    lambda s: s["symbol"],
            "name":      lambda s: s["name"],
            "industry":  lambda s: s.get("industry") or "",
            "price":     lambda s: s["current_price"],
            "category":  lambda s: s["category"],
            "good_buy":  lambda s: s["good_buy"],
            "dd_rating": lambda s: s["dd_rating"],
            "risk":      lambda s: s["risk_rating"],
        }
        if col not in key_map:
            return
        self.stocks.sort(key=key_map[col],
                         reverse=col in ("good_buy", "dd_rating", "price"))
        self._populate_tables()

    # ── Events ────────────────────────────────────────────────────────────────

    def _on_select(self, event):
        tree = event.widget
        sel  = tree.selection()
        if not sel:
            return
        symbol = str(tree.item(sel[0])["values"][1])
        stock  = next((s for s in self.stocks if s["symbol"] == symbol), None)
        if stock:
            self._show_detail(stock)

    def _on_double_click(self, event):
        tree = event.widget
        sel  = tree.selection()
        if not sel:
            return
        symbol = str(tree.item(sel[0])["values"][1])
        stock  = next((s for s in self.stocks if s["symbol"] == symbol), None)
        if stock:
            open_detail(self.root, stock)

    # ── Clock ─────────────────────────────────────────────────────────────────

    def _tick_clock(self):
        self._clock_var.set(time.strftime("%a  %d %b %Y   %H:%M:%S"))
        self.root.after(1000, self._tick_clock)

    # ── Refresh ───────────────────────────────────────────────────────────────

    def _start_refresh(self):
        self.refresh_btn.configure(state=DISABLED)
        self.progress.start(10)
        self._clear_detail()
        threading.Thread(target=self._run_analysis, daemon=True).start()

    def _run_analysis(self):
        try:
            from config import DEMO_MODE
            from analyzer import analyze_top_stocks

            if DEMO_MODE:
                from scraper import generate_demo_data
                self._set_status("Demo mode — loading pre-seeded stocks…")
                data = generate_demo_data()
            else:
                from scraper import scrape_stocktwits
                data = scrape_stocktwits(status_callback=self._set_status)

            self._set_status("Validating tickers with yfinance…")

            def prog_cb(checked, total, symbol):
                self._set_status(f"Analysing {symbol}  ({checked}/{total})…")

            self.stocks = analyze_top_stocks(data, progress_callback=prog_cb)
            self.root.after(0, self._populate_tables)

        except Exception as e:
            self.root.after(0,
                lambda: ttk.dialogs.Messagebox.show_error(str(e), "Error"))
            self._set_status(f"Error: {e}")
        finally:
            self.root.after(0, self._refresh_done)

    def _set_status(self, msg: str):
        self.root.after(0, lambda: self.status_var.set(msg))

    def _refresh_done(self):
        self.progress.stop()
        self.refresh_btn.configure(state=NORMAL)

    def run(self):
        self.root.mainloop()
