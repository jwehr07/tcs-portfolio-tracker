"""
Invest Diva Portfolio Tracker (TCS 3.0)

Members load their Phase 2 FINAL results file (from the Lesson 5 Updated Allocation
tool), then type each ticker and how many shares they own. The app pulls price and
research from Yahoo Finance (free yfinance library), compares what they own with
their Phase 2 allocation, flags overweight / underweight asset classes, plans next
month's Investment Power, and charts sector diversification.

Run locally:   streamlit run app.py
Test offline:  PORTFOLIO_MOCK=1 streamlit run app.py
"""
from __future__ import annotations

import io
import json
import zipfile
import math
import os
import re
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from importers import _merge as merge_holdings, parse_broker_csv

MOCK = os.environ.get("PORTFOLIO_MOCK") == "1"
if not MOCK:
    import yfinance as yf

HERE = Path(__file__).parent
LOGO_PATH = HERE / "assets" / "logo.png"
st.set_page_config(page_title="Portfolio Tracker | Invest Diva",
                   page_icon="📊", layout="wide")

# =========================================================================== brand (Invest Diva style)
T = dict(bg="#ffffff", sf="#F6F6F4", bd="#E4E4E1", y="#FAE24C", yd="#FFF8D6", accent="#111111",
         text="#1f1f1f", sub="#5c5c5c", hint="#9a9a9a", teal="#6DB3AA")
SECTOR_PALETTE = ["#6DB3AA", "#FAE24C", "#111111", "#3266ad", "#D85A30", "#993556", "#639922", "#BA7517",
                  "#534AB7", "#9a9a9a", "#E24B4A", "#A7D6CF", "#F2C94C", "#73726c", "#C9C9C4", "#2F6F67"]
ICONS = {  # simple line icons, drawn inside the yellow squares
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
    "file": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M8 13h8"/><path d="M8 17h5"/>',
    "briefcase": '<rect width="20" height="14" x="2" y="7" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/>',
    "pie": '<path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "trend": '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
    "sliders": '<line x1="4" x2="4" y1="21" y2="14"/><line x1="4" x2="4" y1="10" y2="3"/><line x1="12" x2="12" y1="21" y2="12"/><line x1="12" x2="12" y1="8" y2="3"/><line x1="20" x2="20" y1="21" y2="16"/><line x1="20" x2="20" y1="12" y2="3"/><line x1="2" x2="6" y1="14" y2="14"/><line x1="10" x2="14" y1="8" y2="8"/><line x1="18" x2="22" y1="16" y2="16"/>',
}
CHECK = (f'<span class="id-check"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#fff" '
         f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span>')


def icon(name: str, size: int = 44) -> str:
    return (f'<span class="id-icon" style="width:{size}px;height:{size}px"><svg viewBox="0 0 24 24" width="{size // 2}" '
            f'height="{size // 2}" fill="none" stroke="#111" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round">{ICONS[name]}</svg></span>')


def section(title: str, name: str, sub: str = "") -> None:
    st.markdown(f'<div class="id-section">{icon(name, 40)}<div><h3 class="id-h">{title}</h3>'
                + (f'<p class="id-sub">{sub}</p>' if sub else "") + "</div></div>", unsafe_allow_html=True)


def checklist(items) -> str:
    return "".join(f'<div class="id-li">{CHECK}<div><b>{a}</b> <span class="id-dash">—</span> {b}</div></div>'
                   for a, b in items)


st.markdown(f"""
<link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@600;700;800&family=Poppins:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
html, body, .stApp, [data-testid="stSidebar"], .stMarkdown, p, li, label, input, textarea, button,
[data-testid="stMetricValue"], [data-testid="stMetricLabel"], [data-baseweb="tab"] {{ font-family: 'Poppins', system-ui, sans-serif !important; }}
h1, h2, h3, h4, .id-h {{ font-family: 'Playfair Display', Georgia, serif !important; color:{T['accent']}; letter-spacing:-.01em; }}
.stApp {{ background:{T['bg']}; color:{T['text']}; }}
[data-testid="stSidebar"] {{ background:{T['sf']}; border-right:1px solid {T['bd']}; }}
[data-testid="stSidebar"] h3 {{ font-size:20px; }}
.block-container {{ padding-top:3.6rem; max-width:1240px; }}
[data-testid="stMetricValue"] > div {{ font-size:26px !important; overflow:visible; }}
[data-testid="stMetricLabel"] p {{ white-space:normal !important; font-size:13px; }}
/* cards */
.id-card {{ background:{T['sf']}; border:1.5px solid {T['bd']}; border-radius:20px; padding:20px 24px; margin-bottom:16px; }}
.id-hl {{ background:{T['yd']}; border:2px solid {T['y']}; border-radius:20px; padding:18px 22px; margin-bottom:16px; }}
.id-tealbox {{ background:#EEF7F5; border:1.5px solid {T['teal']}66; border-radius:20px; padding:16px 22px; margin-bottom:16px; }}
.id-icon {{ display:inline-flex; align-items:center; justify-content:center; background:{T['y']}; border-radius:12px; flex-shrink:0; }}
.id-check {{ display:inline-flex; align-items:center; justify-content:center; width:24px; height:24px; min-width:24px;
            border-radius:50%; background:{T['teal']}; margin-top:2px; }}
.id-li {{ display:flex; gap:14px; align-items:flex-start; margin:14px 0; font-size:16px; color:{T['sub']}; line-height:1.55; }}
.id-li b {{ color:{T['accent']}; font-weight:700; }}
.id-dash {{ color:{T['sub']}; }}
.id-section {{ display:flex; align-items:center; gap:14px; margin:30px 0 12px; }}
.id-section .id-h {{ margin:0 !important; padding:0 !important; font-size:28px; font-weight:700; }}
.id-sub {{ margin:2px 0 0; color:{T['sub']}; font-size:14px; }}
.id-kicker {{ font-size:13px; color:{T['teal']}; letter-spacing:.14em; text-transform:uppercase; font-weight:700; margin:0; }}
.id-score {{ font-size:30px; font-weight:700; color:{T['accent']}; margin:0; font-family:'Poppins',sans-serif; }}
.id-score span {{ font-size:14px; color:{T['hint']}; }}
.id-small {{ font-size:13px; color:{T['sub']}; margin:0; }}
.id-hero h1 {{ font-size:clamp(32px,4.5vw,46px); font-weight:800; margin:6px 0 4px; padding:0; }}
.id-hero p.lead {{ font-size:17px; color:{T['sub']}; margin:0; }}
.id-teal {{ color:{T['teal']}; font-weight:700; }}
.id-step {{ display:flex; gap:14px; align-items:flex-start; margin:14px 0; line-height:1.55; color:{T['sub']}; font-size:15px; }}
.id-step b {{ color:{T['accent']}; }}
.id-num {{ display:inline-flex; align-items:center; justify-content:center; min-width:28px; height:28px; border-radius:50%;
          background:{T['y']}; color:{T['accent']}; font-weight:700; font-size:14px; margin-top:1px; }}
.id-btn {{ display:inline-block; background:{T['accent']}; color:#fff; border-radius:10px; padding:1px 10px;
          font-size:13px; font-weight:600; white-space:nowrap; margin:1px 0; }}
.id-btn-light {{ background:#fff; color:{T['accent']}; border:1.5px solid {T['bd']}; }}
.id-privacy {{ display:flex; gap:14px; align-items:flex-start; background:#EEF7F5; border:1.5px solid {T['teal']}66;
              border-radius:20px; padding:14px 20px; margin:6px 0 14px; font-size:15px; color:{T['text']}; line-height:1.55; }}
/* metrics as cards */
[data-testid="stMetric"] {{ background:{T['sf']}; border:1.5px solid {T['bd']}; border-radius:20px; padding:16px 20px; }}
[data-testid="stMetricValue"] {{ font-weight:700; color:{T['accent']}; }}
/* buttons: black, like the Invest Diva CTAs */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{ background:{T['accent']}; color:#fff; border:1.5px solid {T['accent']};
    border-radius:14px; font-weight:600; padding:.5rem 1.1rem; }}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {{ background:#2b2b2b; color:{T['y']}; border-color:#2b2b2b; }}
.stButton > button:disabled {{ background:{T['bd']}; color:{T['hint']}; border-color:{T['bd']}; }}
.stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p {{ color:inherit; }}
/* tabs */
[data-baseweb="tab-list"] {{ gap:6px; border-bottom:1.5px solid {T['bd']}; }}
[data-baseweb="tab"] {{ font-weight:600; color:{T['sub']}; }}
[data-baseweb="tab"][aria-selected="true"] {{ color:{T['accent']}; }}
[data-baseweb="tab-highlight"] {{ background:{T['teal']} !important; height:3px; }}
/* tables, inputs, expanders */
[data-testid="stDataFrame"], [data-testid="stDataEditor"] {{ border-radius:16px; overflow:hidden; border:1.5px solid {T['bd']}; }}
[data-testid="stExpander"] details {{ border-radius:16px; border:1.5px solid {T['bd']}; background:{T['bg']}; }}
[data-testid="stFileUploaderDropzone"] {{ border-radius:16px; background:{T['bg']}; }}
.stTextArea textarea, .stNumberInput input, .stTextInput input {{ border-radius:12px; }}
[data-testid="stAlert"] {{ border-radius:16px; }}
</style>""", unsafe_allow_html=True)

# =========================================================================== TCS framework
# Copied from the Phase 2, Lesson 5 Updated Allocation tool so both tools always agree.
ALLOCS = {
    "Conservative": [["Bonds/Treasuries", 35], ["Dividend Stocks", 25], ["Stocks/ETFs", 20], ["HYSA", 15],
                     ["Gold/Precious Metals", 5]],
    "Moderate": [["Stocks/ETFs", 30], ["Dividend Stocks", 15], ["Bonds/Treasuries", 15], ["Crypto", 10],
                 ["Swing Trading", 5], ["HYSA", 5], ["Private Equity", 5], ["Gold/Precious Metals", 5]],
    "Moderately Aggressive": [["Stocks/ETFs", 30], ["Crypto", 15], ["Swing Trading", 10], ["Options", 10],
                              ["Dividend Stocks", 10], ["Private Equity", 10], ["Bonds/Treasuries", 5],
                              ["Gold/Precious Metals", 5]],
    "Aggressive": [["Stocks/ETFs", 25], ["Crypto", 20], ["Swing Trading", 15], ["Options", 15],
                   ["Private Equity", 10], ["Dividend Stocks", 5], ["Gold/Precious Metals", 5]],
}
PIE_COLORS = {"Stocks/ETFs": "#3266ad", "Dividend Stocks": "#57b9b0", "Bonds/Treasuries": "#73726c",
              "Crypto": "#BA7517", "Swing Trading": "#D85A30", "Options": "#993556", "HYSA": "#534AB7",
              "Private Equity": "#639922", "Gold/Precious Metals": "#E24B4A"}
ASSET_CLASSES = list(PIE_COLORS)
CATEGORIES = list(ALLOCS)


def risk_category(score: float) -> str:
    if score <= 30:
        return "Conservative"
    if score <= 45:
        return "Moderate"
    if score <= 60:
        return "Moderately Aggressive"
    return "Aggressive"


def get_allocation(cat: str, net_worth: float) -> list[list]:
    """Same rule as the Lesson 5 tool: under $100k net worth, Private Equity is split
    between the first two asset classes."""
    a = [list(x) for x in ALLOCS[cat]]
    if net_worth < 100_000:
        i = next((k for k, x in enumerate(a) if x[0] == "Private Equity"), -1)
        if i >= 0:
            p = a.pop(i)[1]
            if len(a) > 0:
                a[0][1] += math.ceil(p / 2)
            if len(a) > 1:
                a[1][1] += math.floor(p / 2)
    return a


# Concentration limits per category (the allocation tool has none, so these are tracker defaults)
LIMITS = {  # max single stock, max sector, beta min, beta max
    "Conservative": (0.05, 0.25, 0.40, 0.80),
    "Moderate": (0.05, 0.30, 0.70, 1.05),
    "Moderately Aggressive": (0.08, 0.35, 0.90, 1.25),
    "Aggressive": (0.10, 0.40, 1.00, 1.60),
}
SECTOR_NAMES = {
    "technology": "Technology", "financial_services": "Financial Services",
    "communication_services": "Communication Services", "consumer_cyclical": "Consumer Cyclical",
    "consumer_defensive": "Consumer Defensive", "healthcare": "Healthcare", "industrials": "Industrials",
    "energy": "Energy", "basic_materials": "Basic Materials", "utilities": "Utilities",
    "realestate": "Real Estate", "real_estate": "Real Estate",
}
# Non-equity "sectors" used in the sector pie
NON_EQUITY = {"Fixed Income", "Cash", "Crypto", "Precious Metals", "Private Equity", "Options", "Other", "Unmapped"}
CASH_TICKERS = {"CASH", "HYSA"}


# =========================================================================== results file parsing
def parse_results(text: str) -> dict:
    """Read a TCS results .txt file. Works with the Phase 2 FINAL file (Lesson 5) and,
    with fewer details, the Lesson 2 DISC file. Patterns follow the TCS tools' own parsers."""
    def g(rx, fb=""):
        m = re.search(rx, text, re.I)
        return m.group(1).strip() if m else fb

    def n(rx, fb=0.0):
        m = re.search(rx, text, re.I)
        if not m:
            return fb
        try:
            return float(m.group(1).replace(",", "").replace("$", ""))
        except ValueError:
            return fb

    d = dict(
        name=g(r"STUDENT:\s*(.+)", "Triple Compounder"),
        disc=g(r"(?:DISC|Primary Type):\s*([DISC])\b"),
        disc_name=g(r"(?:DISC|Primary Type):\s*\w\s*\((\w+)\)"),
        ability=n(r"Ability Score[^:]*:\s*(\d+)", 0),
        ability_cat=g(r"Ability Score[^:\n]*:\s*\d+\s*/\s*80\s*\(([^)]+)\)"),
        willingness=n(r"Willingness Score[^:]*:\s*(\d+)", 0),
        total=n(r"Total Risk Tolerance:\s*(\d+)", 0),
        total_cat=g(r"Total Risk Tolerance:\s*\d+\/80\s*\(([^)]+)\)"),
        net_worth=n(r"Net Worth:\s*\$?([\d,.-]+)"),
        monthly_exp=n(r"Monthly Expenses:\s*\$?([\d,]+)"),
        invest_power=n(r"(?:Monthly )?Investment Power:\s*\$?([\d,]+)"),
        freedom=n(r"Freedom Number:\s*\$?([\d,]+)"),
        annual_exp=n(r"Annual Expenses:\s*\$?([\d,]+)"),
    )
    if d["total_cat"] not in CATEGORIES:
        d["total_cat"] = risk_category(d["total"]) if d["total"] else ""
    if d["ability_cat"] not in CATEGORIES:
        d["ability_cat"] = ""
    if not d["annual_exp"] and d["monthly_exp"]:
        d["annual_exp"] = d["monthly_exp"] * 12
    if not d["freedom"] and d["annual_exp"]:
        d["freedom"] = round(d["annual_exp"] / 0.04)

    # Prefer the exact Phase 2 allocation lines written by the Lesson 5 tool
    alloc = {}
    sec = re.search(r"PHASE 2 ALLOCATION[^\n]*\n(.*?)(?:\n\s*\n|\Z)", text, re.I | re.S)
    if sec:
        for line in sec.group(1).splitlines():
            m = re.match(r"\s*([^:]+):\s*(\d+(?:\.\d+)?)%", line)
            if m and m.group(1).strip() in PIE_COLORS:
                alloc[m.group(1).strip()] = float(m.group(2))
    if not alloc and d["total_cat"]:
        alloc = {k: v for k, v in get_allocation(d["total_cat"], d["net_worth"])}
    d["alloc"] = alloc
    d["alloc_source"] = "your Phase 2 results file" if sec and alloc else (
        "your Total Risk Tolerance category" if alloc else "")
    return d


# =========================================================================== research (Yahoo Finance)
def pct(x, d=1):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:.{d}f}%"


def money(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def num(x):
    try:
        v = float(x)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def research_links(ticker: str, kind: str) -> dict:
    """The coaching checklist, as one-click links."""
    t = ticker.upper()
    links = {"Yahoo Finance": f"https://finance.yahoo.com/quote/{t}/"}
    if kind in ("ETF", "Bond ETF", "Fund"):
        links["Fact sheet"] = f"https://www.google.com/search?q={t}+fact+sheet"
    if kind == "REIT":
        links["Payout ratio (Statistics)"] = f"https://finance.yahoo.com/quote/{t}/key-statistics/"
    return links


def _performance(close: pd.Series) -> dict:
    """Total-return performance from adjusted closes (dividends reinvested, fund fees already netted)."""
    out = {"1Y": None, "3Y": None, "5Y": None, "YTD": None}
    if close is None or close.empty:
        return out
    close = close.dropna()
    last_date, last = close.index[-1], close.iloc[-1]
    for label, years in (("1Y", 1), ("3Y", 3), ("5Y", 5)):
        past = close[close.index <= last_date - pd.DateOffset(years=years)]
        if len(past):
            r = last / past.iloc[-1]
            out[label] = r - 1 if years == 1 else r ** (1 / years) - 1
    ytd = close[close.index < pd.Timestamp(year=last_date.year, month=1, day=1, tz=last_date.tz)]
    if len(ytd):
        out["YTD"] = last / ytd.iloc[-1] - 1
    return out


EMPTY_PERF = {"1Y": None, "3Y": None, "5Y": None, "YTD": None}


def _base(ticker, **kw):
    d = dict(ok=True, ticker=ticker, name=ticker, kind="Stock", price=None, prev_close=None, currency="USD",
             sector_weights={"Unmapped": 1.0}, beta=None, expense_ratio=None, payout_ratio=None,
             dividend_yield=None, market_cap=None, high52=None, category="", top_holdings="", pe=None, fwd_pe=None,
             perf=dict(EMPTY_PERF), history=None, error=None)
    d.update(kw)
    return d


def _mock_research(ticker: str) -> dict:
    rng = np.random.default_rng(sum(ord(c) * (i + 7) for i, c in enumerate(ticker)))
    idx = pd.bdate_range(end=datetime.today(), periods=1300)
    drift = {"BND": 0.0001, "O": 0.0002, "GLD": 0.0004, "IBIT": 0.001}.get(ticker, 0.0005)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(drift, 0.012, len(idx)))), index=idx)
    last = {"VOO": 620, "QQQ": 560, "SCHD": 28, "NVDA": 180, "KO": 70, "O": 58, "BND": 74, "GLD": 380,
            "IBIT": 55, "SPY": 670, "RTX": 170, "BTC-USD": 90000}.get(ticker, 150)
    close = close / close.iloc[-1] * last
    price = float(close.iloc[-1])
    broad = {"Technology": .34, "Financial Services": .13, "Communication Services": .11,
             "Consumer Cyclical": .11, "Healthcare": .09, "Industrials": .08, "Consumer Defensive": .05,
             "Energy": .03, "Utilities": .02, "Real Estate": .02, "Basic Materials": .02}
    table = {
        "VOO": ("ETF", broad, "Large Blend", "Vanguard S&P 500 ETF"),
        "QQQ": ("ETF", {"Technology": .55, "Communication Services": .16, "Consumer Cyclical": .13,
                        "Consumer Defensive": .06, "Healthcare": .05, "Industrials": .05}, "Large Growth", "Invesco QQQ"),
        "SCHD": ("ETF", {"Consumer Defensive": .19, "Healthcare": .19, "Energy": .17, "Industrials": .12,
                         "Technology": .11, "Financial Services": .09, "Communication Services": .07,
                         "Consumer Cyclical": .06}, "Large Value", "Schwab US Dividend Equity ETF"),
        "BND": ("Bond ETF", {"Fixed Income": 1.0}, "Intermediate Core Bond", "Vanguard Total Bond Market ETF"),
        "GLD": ("ETF", {"Precious Metals": 1.0}, "Commodities Focused", "SPDR Gold Shares"),
        "IBIT": ("ETF", {"Crypto": 1.0}, "Digital Assets", "iShares Bitcoin Trust ETF"),
        "BTC-USD": ("Crypto", {"Crypto": 1.0}, "Cryptocurrency", "Bitcoin USD"),
        "O": ("REIT", {"Real Estate": 1.0}, "REIT - Retail", "Realty Income Corp"),
        "KO": ("Stock", {"Consumer Defensive": 1.0}, "Beverages - Non-Alcoholic", "Coca-Cola Co"),
        "RTX": ("Stock", {"Industrials": 1.0}, "Aerospace & Defense", "RTX Corp"),
    }
    kind, sectors, cat, name = table.get(ticker, ("Stock", {"Technology": 1.0}, "Semiconductors", f"{ticker} Inc"))
    etf = kind in ("ETF", "Bond ETF")
    dy = {"SCHD": .037, "O": .055, "KO": .031, "BND": .038, "VOO": .012}.get(ticker, 0.0)
    return _base(ticker, name=f"{name} (mock)", kind=kind, price=price, prev_close=price / 1.004,
                 sector_weights=sectors, beta=None if kind in ("Bond ETF",) else round(float(rng.uniform(0.6, 1.8)), 2),
                 expense_ratio=0.0005 if etf else None, payout_ratio=0.75 if kind == "REIT" else None,
                 dividend_yield=dy, market_cap=float(rng.uniform(1e9, 3e12)), high52=price * 1.08,
                 pe=None if etf else round(float(rng.uniform(12, 60)), 1), fwd_pe=None if etf else round(float(rng.uniform(10, 45)), 1),
                 category=cat, top_holdings="AAA 7.0%, BBB 6.0%" if etf else "", perf=_performance(close),
                 history=close)


@st.cache_data(ttl=900, show_spinner=False)
def research(ticker: str) -> dict:
    """Everything the app knows about one ticker. Cached for 15 minutes."""
    ticker = ticker.strip().upper()
    if MOCK:
        return _mock_research(ticker)

    t = yf.Ticker(ticker)
    try:
        info = t.info or {}
    except Exception:  # Yahoo sometimes refuses; fall back to price history only
        info = {}
    try:
        hist = t.history(period="6y", auto_adjust=True)
        close = hist["Close"] if not hist.empty else pd.Series(dtype=float)
    except Exception:
        close = pd.Series(dtype=float)
    if close.empty and not info:
        return dict(ok=False, ticker=ticker, error="No data found. Check the ticker symbol.")

    price = next((num(info.get(k)) for k in ("currentPrice", "regularMarketPrice", "navPrice")
                  if num(info.get(k))), None)
    if price is None and not close.empty:
        price = float(close.iloc[-1])
    prev = num(info.get("regularMarketPreviousClose")) or num(info.get("previousClose"))
    qtype = (info.get("quoteType") or "").upper()
    sector, industry = info.get("sector") or "", info.get("industry") or ""
    category = info.get("category") or industry
    name = info.get("longName") or info.get("shortName") or ticker

    div_yield = None  # trailing 12 months, computed directly so units are always a fraction
    try:
        divs = t.dividends
        if divs is not None and len(divs) and price:
            div_yield = float(divs[divs.index > divs.index[-1] - pd.Timedelta(days=365)].sum()) / price
    except Exception:
        pass

    sector_weights, expense, top, kind = {}, None, "", "Stock"
    cat_l, name_l = (category or "").lower(), name.lower()
    if qtype == "CRYPTOCURRENCY":
        kind, sector_weights = "Crypto", {"Crypto": 1.0}
    elif qtype in ("ETF", "MUTUALFUND"):
        kind = "ETF" if qtype == "ETF" else "Fund"
        try:
            fd = t.funds_data
            ac = fd.asset_classes or {}
            bond = num(ac.get("bondPosition")) or 0.0
            cash = num(ac.get("cashPosition")) or 0.0
            equity = max(0.0, 1.0 - bond - cash)
            for k, v in (fd.sector_weightings or {}).items():
                v = num(v)
                if v:
                    nm = SECTOR_NAMES.get(k, k.replace("_", " ").title())
                    sector_weights[nm] = sector_weights.get(nm, 0) + v * equity
            if bond:
                sector_weights["Fixed Income"] = bond
            if cash:
                sector_weights["Cash"] = cash
            if bond > 0.5:
                kind = "Bond ETF"
            ops = fd.fund_operations
            if isinstance(ops, pd.DataFrame) and not ops.empty:
                if "Attributes" in ops.columns:
                    ops = ops.set_index("Attributes")
                if "Annual Report Expense Ratio" in ops.index:
                    expense = num(ops.loc["Annual Report Expense Ratio"].iloc[0])
            th = fd.top_holdings
            if isinstance(th, pd.DataFrame) and not th.empty:
                pcol = [c for c in th.columns if "percent" in c.lower()]
                parts = []
                for sym, row in th.head(5).iterrows():
                    w = num(row[pcol[0]]) if pcol else None
                    parts.append(f"{sym} {w * 100:.1f}%" if w else str(sym))
                top = ", ".join(parts)
        except Exception:
            pass
        if expense is None:
            er = num(info.get("netExpenseRatio"))  # Yahoo reports this one in percent units
            expense = er / 100 if er is not None else None
        if "digital asset" in cat_l or any(w in name_l for w in ("bitcoin", "ethereum", "crypto")):
            sector_weights = {"Crypto": 1.0}
        elif any(w in name_l for w in ("gold", "silver", "precious", "platinum")):
            sector_weights = {"Precious Metals": 1.0}
        elif "bond" in cat_l or "treasury" in name_l or "treasury" in cat_l:
            if not sector_weights or sum(v for k, v in sector_weights.items() if k != "Fixed Income") < 0.5:
                kind, sector_weights = "Bond ETF", {"Fixed Income": 1.0}
        total = sum(sector_weights.values())
        if total and total < 0.995:
            sector_weights["Other"] = 1 - total
        if not sector_weights:
            sector_weights = {"Unmapped": 1.0}
    else:
        if sector == "Real Estate" and "REIT" in industry.upper():
            kind = "REIT"
        sector_weights = {sector or "Unmapped": 1.0}

    return _base(ticker, name=name, kind=kind, price=price, prev_close=prev,
                 currency=(info.get("currency") or "USD").upper(), sector_weights=sector_weights,
                 beta=num(info.get("beta")) or num(info.get("beta3Year")), expense_ratio=expense,
                 payout_ratio=num(info.get("payoutRatio")), dividend_yield=div_yield,
                 market_cap=num(info.get("marketCap")) or num(info.get("totalAssets")),
                 high52=num(info.get("fiftyTwoWeekHigh")), category=category, top_holdings=top,
                 pe=num(info.get("trailingPE")), fwd_pe=num(info.get("forwardPE")),
                 perf=_performance(close), history=close if not close.empty else None)


@st.cache_data(ttl=900, show_spinner=False)
def fx_to_usd(currency: str) -> float:
    if currency in ("USD", "") or MOCK:
        return 1.0
    try:
        return float(yf.Ticker(f"{currency}USD=X").history(period="5d")["Close"].iloc[-1])
    except Exception:
        return float("nan")


def size_label(mcap, kind: str) -> str:
    """'Mega cap ($3.2T)' for companies; 'Fund ($1.1T net assets)' for ETFs and funds."""
    if not mcap:
        return "–"
    amt = f"${mcap / 1e12:.1f}T" if mcap >= 1e12 else f"${mcap / 1e9:.1f}B" if mcap >= 1e9 else f"${mcap / 1e6:.0f}M"
    if kind in ("ETF", "Bond ETF", "Fund"):
        return f"Fund ({amt} net assets)"
    band = ("Mega cap" if mcap >= 2e11 else "Large cap" if mcap >= 1e10 else "Mid cap" if mcap >= 2e9
            else "Small cap" if mcap >= 3e8 else "Micro cap")
    return f"{band} ({amt})"


def auto_asset_class(d: dict) -> str:
    """Best guess at the TCS asset class. Members can override it in the table."""
    kind, sw, name = d["kind"], d["sector_weights"], (d["name"] or "").lower()
    if d["ticker"] in CASH_TICKERS:
        return "HYSA"
    if kind == "Crypto" or sw.get("Crypto", 0) > 0.5:
        return "Crypto"
    if sw.get("Precious Metals", 0) > 0.5:
        return "Gold/Precious Metals"
    if kind == "Bond ETF" or sw.get("Fixed Income", 0) > 0.5:
        return "Bonds/Treasuries"
    if kind == "REIT" or "dividend" in name or (kind == "Stock" and (d["dividend_yield"] or 0) >= 0.03):
        return "Dividend Stocks"
    return "Stocks/ETFs"


# =========================================================================== state
COLS = ["Ticker", "Shares", "Value ($) if no ticker price", "Avg cost / share", "Asset class",
        "Notes"]
EMPTY = pd.DataFrame({c: pd.Series(dtype=float if c in ("Shares", "Value ($) if no ticker price", "Avg cost / share")
                                   else str) for c in COLS})
EXAMPLE = pd.DataFrame({
    "Ticker": ["VOO", "QQQ", "SCHD", "NVDA", "KO", "O", "BND", "GLD", "IBIT", "HYSA", "PRIVATE EQUITY"],
    "Shares": [40, 15, 500, 30, 60, 80, 120, 10, 60, np.nan, np.nan],
    "Value ($) if no ticker price": [np.nan] * 9 + [6000, 4000],
    "Avg cost / share": [np.nan] * 11,
    "Asset class": ["Auto"] * 10 + ["Private Equity"],
    "Notes": [""] * 11})
SAMPLE_RESULTS = """INVEST DIVA - TCS 3.0
Phase 2 COMPLETE: Final Results
Date: 11/30/2026

STUDENT: Sample Student

INVESTOR PROFILE
DISC: S (Steadiness) / C
Age: 42
Employment: Full-time

RISK TOLERANCE
Ability Score (Phase 1): 52/80 (Moderately Aggressive)
Willingness Score (Phase 2): 38/80
Total Risk Tolerance: 46/80 (Moderately Aggressive)

FINANCIAL POSITION
Net Worth: $185,000
Monthly Income: $9,000
Monthly Expenses: $5,500
Monthly Surplus: $3,500
Savings Rate: 39%
Peace of Mind Pot: $33,000
Health Score: 72/100

FINANCIAL GOALS
Freedom Number: $1,650,000
Progress: 11% ($1,465,000 to go)
Peace of Mind Pot Target: $33,000 in HYSA

PHASE 1 ALLOCATION (Ability Only: Moderately Aggressive)
Stocks/ETFs: 30%
Crypto: 15%
Swing Trading: 10%
Options: 10%
Dividend Stocks: 10%
Private Equity: 10%
Bonds/Treasuries: 5%
Gold/Precious Metals: 5%

PHASE 2 ALLOCATION (Ability + Willingness: Moderately Aggressive)
Stocks/ETFs: 30% = $750/mo
Crypto: 15% = $375/mo
Swing Trading: 10% = $250/mo
Options: 10% = $250/mo
Dividend Stocks: 10% = $250/mo
Private Equity: 10% = $250/mo
Bonds/Treasuries: 5% = $125/mo
Gold/Precious Metals: 5% = $125/mo

Monthly Investment Power: $2,500
Annual Expenses: $66,000
Insurance: Yes
Estate Plan: In progress
"""

ss = st.session_state
ss.setdefault("holdings", EMPTY.copy())
ss.setdefault("profile", None)
ss.setdefault("results_text", "")


def set_profile(prof: dict, text: str, settings: dict | None = None) -> None:
    """Load a profile and reset the sidebar settings (to saved values when restoring a tracker)."""
    ss.profile, ss.results_text = prof, text
    lim = LIMITS.get(prof["total_cat"], LIMITS["Moderate"])
    settings = settings or {}
    ss.s_band = int(settings.get("band", 5))
    ss.s_max_stock = int(settings.get("max_stock", round(lim[0] * 100)))
    ss.s_max_sector = int(settings.get("max_sector", round(lim[1] * 100)))


def load_holdings(df: pd.DataFrame) -> None:
    """Replace the table's starting rows. Only called when loading a file or the sample, never on edits:
    feeding the editor its own output makes Streamlit reset it and drop what was just typed."""
    for c in COLS:
        if c not in df:
            df[c] = "Auto" if c == "Asset class" else None
    ss.holdings = df[COLS].reset_index(drop=True)
    ss.editor_ver = ss.get("editor_ver", 0) + 1
    ss.holdings_now = ss.holdings


def tracker_zip() -> bytes:
    """One file with everything: Phase 2 results, holdings and settings."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("phase2_results.txt", ss.results_text)
        zf.writestr("holdings.csv", ss.get("holdings_now", ss.holdings).to_csv(index=False))
        zf.writestr("settings.json", json.dumps({"band": ss.get("s_band", 5), "max_stock": ss.get("s_max_stock"),
                                                 "max_sector": ss.get("s_max_sector"),
                                                 "saved": datetime.now().strftime("%Y-%m-%d %H:%M")}))
    return buf.getvalue()

# =========================================================================== header
st.markdown(f"""<div class="id-hero" style="display:flex;align-items:center;gap:18px">{icon("shield", 64)}
<div><p class="id-kicker">Triple Compounding System</p><h1>Portfolio Tracker</h1>
<p class="lead">Your Phase 2 allocation, checked against what you actually own.</p></div></div>""", unsafe_allow_html=True)
if MOCK:
    st.warning("Mock data mode: prices and research are made up for testing.")

# ---------- privacy + saving notice, always visible
st.markdown(f"""<div class="id-privacy"><span style="font-size:22px">🔒</span><div>
<b>Your data stays with you.</b> This tracker doesn't save or store anything you enter on our servers or anywhere else.
Everything is cleared when you close or refresh this page, so <b>click 💾 Save my tracker before you leave</b>.
It downloads one file to your own computer. Next time, upload that file under <b>Load your results</b> and everything comes back.
</div></div>""", unsafe_allow_html=True)


def _step(n, title, body):
    return f'<div class="id-step"><span class="id-num">{n}</span><div><b>{title}</b><br>{body}</div></div>'


def _btn(label, light=False):
    """A button drawn the way it looks in the app, so members know exactly what to click."""
    return f'<span class="id-btn{" id-btn-light" if light else ""}">{label}</span>'


with st.expander("📖 How to use this tracker: 3 clicks to see your dashboard", expanded=not ss.get("profile")):
    st.markdown(
        _step(1, "Load your Phase 2 results (left sidebar)",
              f"Click {_btn('⬆ Upload', True)} and choose your <b>InvestDiva_Phase2_FINAL.txt</b> file (download it at the "
              f"end of Phase 2, Lesson 5 in the Updated Allocation tool), or paste its text in the box. "
              f"Then click {_btn('Load my results →')} ← <b>click 1</b>.<br>"
              f"<b>Coming back?</b> Upload your saved tracker file (.zip) instead and click {_btn('Load my results →')}. "
              f"Your results <i>and</i> holdings come back, so you can skip step 2.")
        + _step(2, "Add what you own",
                f"<b>Import from your broker (fastest):</b> open {_btn('📥 Import from your brokerage', True)}, click "
                f"{_btn('⬆ Upload', True)} and choose the positions file you downloaded from your broker (.csv), then "
                f"click {_btn('Read my file')} ← <b>click 2</b>. Check the list, choose <b>Replace</b> or <b>Add to</b> "
                f"your current holdings, and click {_btn('✅ Add to my tracker')} ← <b>click 3</b>.<br>"
                f"<b>Or type them in:</b> in the table, one row per holding: the <b>ticker</b> and <b>how many shares</b>. "
                f"For things without a ticker (HYSA, private equity, an options account) type a name and the dollar value. "
                f"Mark swing trades and options in the <b>Asset class</b> column. Crypto uses -USD, e.g. BTC-USD. Leave "
                f"out your Peace of Mind Pot. Then click {_btn('✅ Update my tracker')}. Click it again after every change.")
        + _step(3, "Scroll down to your dashboard",
                "Under the holdings table you'll see <b>Your holdings at a glance</b>, <b>Your plan vs what you own</b> "
                "(overweight / underweight, what it takes to rebalance, and where to put <b>next month's Investment "
                "Power</b>), your <b>sector pie charts</b> and <b>risk checks</b>.<br>"
                "<b>Click the tabs</b> at the top of the dashboard to see more: "
                f"{_btn('Allocation &amp; diversification', True)} (the main view), "
                f"{_btn('Research', True)} (performance, fees, P/E, dividends, payout ratio and links to each fact sheet), "
                f"{_btn('Performance vs S&amp;P 500', True)} (how your mix would have done against the market) and "
                f"{_btn('How to read this', True)} (what each number means).<br>"
                "<b>Nothing showing?</b> Check that you clicked "
                f"{_btn('✅ Add to my tracker')} or {_btn('✅ Update my tracker')}.")
        + _step(4, "Save before you leave",
                f"Click {_btn('💾 Save my tracker', True)} (under your holdings) to download your tracker file. Keep it "
                "somewhere you'll find it, like your Invest Diva folder, and save again whenever you make changes.")
        + f'<div class="id-hl" style="margin:16px 0 4px;padding:14px 18px"><b>🧂 Take it with a grain of salt.</b> '
          f'Investing is personal, and this tracker is a guide, not the be-all and end-all. It flags what to look at; '
          f'it can\'t know your full situation, goals or timing. Use it alongside your Investment Policy Statement, '
          f'your own research and your coaches before you buy or sell anything. Prices and research come from Yahoo '
          f'Finance and can be delayed or occasionally wrong. This is not financial advice.</div>',
        unsafe_allow_html=True)

# =========================================================================== step 1: load results
with st.sidebar:
    st.markdown(f'<div style="display:flex;align-items:center;gap:10px">{icon("file", 34)}<h3 style="margin:0">Load your results</h3></div>', unsafe_allow_html=True)
    st.caption("Upload your **InvestDiva_Phase2_FINAL.txt** from the Updated Allocation tool, or paste it. "
               "**Coming back?** Upload your saved tracker (.zip) to pick up where you left off.")
    up = st.file_uploader("Upload .txt or .zip", type=["txt", "zip"], key="res_up", label_visibility="collapsed",
                          help="Your saved tracker (.zip) restores your results, holdings and settings in one go.")
    pasted = st.text_area("Or paste your results", height=110, placeholder="Paste your Phase 2 results here…")
    if st.button("Load my results →", type="primary", disabled=not (up or pasted.strip()), width="stretch"):
        zipped_holdings, zipped_settings = None, None
        if up and up.name.lower().endswith(".zip"):
            text = ""
            try:
                with zipfile.ZipFile(io.BytesIO(up.getvalue())) as zf:
                    for nm in zf.namelist():
                        base = nm.rsplit("/", 1)[-1]
                        if base.startswith(".") or nm.startswith("__MACOSX"):
                            continue
                        if base.lower().endswith(".txt") and not text:
                            text = zf.read(nm).decode("utf-8", "ignore")
                        elif base.lower().endswith(".csv") and zipped_holdings is None:
                            zipped_holdings = pd.read_csv(io.BytesIO(zf.read(nm)))
                        elif base.lower() == "settings.json":
                            try:
                                zipped_settings = json.loads(zf.read(nm))
                            except ValueError:
                                pass
            except zipfile.BadZipFile:
                st.error("That zip file couldn't be opened.")
        else:
            text = up.getvalue().decode("utf-8", "ignore") if up else pasted
        prof = parse_results(text)
        if not prof["alloc"]:
            st.error("Couldn't find a risk tolerance or allocation in that text. Paste the complete Phase 2 results.")
        else:
            set_profile(prof, text, zipped_settings)
            if zipped_holdings is not None:
                load_holdings(zipped_holdings)
            st.rerun()
    if st.button("Try a sample", width="stretch"):
        set_profile(parse_results(SAMPLE_RESULTS), SAMPLE_RESULTS)
        load_holdings(EXAMPLE.copy())
        st.rerun()

    with st.expander("No results file? Set it up by hand"):
        cat = st.selectbox("Total Risk Tolerance category", CATEGORIES, index=1)
        nw = st.number_input("Net worth ($)", 0, value=150_000, step=10_000)
        ip = st.number_input("Monthly Investment Power ($)", 0, value=1_000, step=100)
        me = st.number_input("Monthly expenses ($)", 0, value=5_000, step=100)
        if st.button("Use these"):
            text = (f"STUDENT: Triple Compounder\nTotal Risk Tolerance: 0/80 ({cat})\nNet Worth: ${nw:,}\n"
                    f"Monthly Expenses: ${me:,}\nMonthly Investment Power: ${ip:,}\n")
            prof = parse_results(text)
            prof["alloc_source"] = "the category you picked"
            set_profile(prof, text)
            st.rerun()

    if ss.profile:
        st.divider()
        st.markdown(f'<div style="display:flex;align-items:center;gap:10px">{icon("sliders", 34)}<h3 style="margin:0">Settings</h3></div>', unsafe_allow_html=True)
        if "s_band" not in ss:
            set_profile(ss.profile, ss.results_text)
        band = st.slider("Rebalance band (± percentage points)", 1, 15, key="s_band",
                         help="An asset class counts as on target while it's within this many points of your allocation.") / 100
        max_stock = st.number_input("Max in one stock (%)", 1, 100, key="s_max_stock") / 100
        max_sector = st.number_input("Max in one sector (%)", 1, 100, key="s_max_sector") / 100
        st.caption(f"Defaults for {ss.profile['total_cat'] or 'your category'}. Not financial advice.")

prof = ss.profile
if not prof:
    st.markdown(f"""<div class="id-card" style="padding:34px 40px;max-width:820px">
<h2 style="font-size:26px;margin:0 0 2px">What you'll get</h2>
<p style="margin:0 0 10px"><span class="id-teal">Start:</span> <span style="color:{T['sub']}">load your Phase 2 results in the sidebar, or click <b>Try a sample</b> to look around first.</span></p>
{checklist([
    ("Plan vs actual", "see which of your 9 asset classes are overweight or underweight"),
    ("Next month's Investment Power", "exactly where to put your monthly dollars to rebalance without selling"),
    ("Sector diversification", "one pie for your whole portfolio, with every ETF split into its sectors"),
    ("Auto research", "type a ticker and shares, or import from your broker; performance, fees, payout ratio and more fill in"),
])}</div>""", unsafe_allow_html=True)
    st.stop()

target = {k: v / 100 for k, v in prof["alloc"].items()}
unassigned = max(0.0, 1 - sum(target.values()))
cat_label = prof["total_cat"] or "Custom"
beta_lo, beta_hi = (LIMITS.get(cat_label) or LIMITS["Moderate"])[2:]

# profile banner
cols = st.columns([1.3, 1, 1, 1.2])
with cols[0]:
    disc_txt = f" · DISC {prof['disc']} ({prof['disc_name']})" if prof.get("disc") else ""
    st.markdown(f"""<div class="id-card"><p class="id-small">Welcome back</p><p style="font-size:20px;font-weight:700;margin:0">{prof['name']}</p>
<p class="id-small">{cat_label}{disc_txt}</p></div>""", unsafe_allow_html=True)
for col, label, val in [(cols[1], "Ability", prof["ability"]), (cols[2], "Willingness", prof["willingness"])]:
    col.markdown(f"""<div class="id-card" style="text-align:center"><p class="id-small">{label}</p>
<p class="id-score">{int(val) if val else '–'}<span>/80</span></p></div>""", unsafe_allow_html=True)
cols[3].markdown(f"""<div class="id-hl" style="text-align:center"><p class="id-small">Total Risk Tolerance</p>
<p class="id-score">{int(prof['total']) if prof['total'] else '–'}<span>/80</span></p>
<p style="color:{T['teal']};font-weight:600;margin:0;font-size:13px">{cat_label}</p></div>""", unsafe_allow_html=True)

# =========================================================================== step 2: holdings
section("What you own", "briefcase", "Step 2: import your holdings from your brokerage, or type a ticker and how many shares.")

# ---------- import: brokerage positions file, reviewed before it's added
# (importers.read_screenshots can read account screenshots with Claude if that's ever switched on:
#  it needs ANTHROPIC_API_KEY in the app's secrets and a tab here that calls it.)
_has_rows = bool(ss.get("holdings_now", ss.holdings).dropna(subset=["Ticker"]).shape[0])
with st.expander("📥 Import from your brokerage", expanded=not _has_rows or "import_preview" in ss):
    if True:
        st.markdown("In your brokerage account, open **Positions** (or Holdings / Portfolio) and look for "
                    "**Download** or **Export**, usually a small ⬇ icon. Save it as a .csv file and upload it here. "
                    "Works with Schwab, Fidelity, Vanguard, E*Trade, Merrill and most others.\n\n"
                    "**Robinhood:** go to **Account → Reports and statements → Account activity report → Generate new "
                    "report**, pick a start date on or before the day you opened the account, and upload the CSV. "
                    "The tracker works out what you still own from your buys and sells.")
        bf = st.file_uploader("Positions file", type=["csv"], key=f"broker_up_{ss.get('imp_ver', 0)}",
                              label_visibility="collapsed")
        if bf is not None and st.button("Read my file", key="read_broker"):
            try:
                df, msg = parse_broker_csv(bf.getvalue())
                ss.import_preview, ss.import_msg = df, msg
                ss.prev_ver = ss.get("prev_ver", 0) + 1
            except Exception as e:
                st.error(str(e))
    if "import_preview" in ss:
        st.markdown(f"**{ss.import_msg} Check them below** (fix anything that looks wrong, delete rows you don't "
                    "want), then add them to your tracker.")
        prev = st.data_editor(ss.import_preview, num_rows="dynamic", width="stretch",
                              key=f"preview_{ss.get('prev_ver', 0)}",
                              column_config={"Asset class": st.column_config.SelectboxColumn(
                                  options=["Auto"] + ASSET_CLASSES)})
        how = st.radio("How should these be added?", ["Replace my current holdings", "Add to my current holdings"],
                       horizontal=True, index=0 if not _has_rows else 1)
        ia, ib = st.columns(2)
        if ia.button("✅ Add to my tracker", type="primary", width="stretch"):
            base = ss.get("holdings_now", ss.holdings)
            new = prev if how.startswith("Replace") else pd.concat([base, prev], ignore_index=True)
            new = new[new["Ticker"].notna() & new["Ticker"].astype(str).str.strip().ne("")].copy()
            new["Ticker"] = new["Ticker"].astype(str).str.strip().str.upper().str.replace("CASH (BROKERAGE)", "CASH (brokerage)", regex=False)
            load_holdings(merge_holdings(new.to_dict("records")))  # same ticker twice -> one row
            for k in ("import_preview", "import_msg"):
                ss.pop(k, None)
            ss.imp_ver = ss.get("imp_ver", 0) + 1
            st.rerun()
        if ib.button("Cancel", width="stretch"):
            for k in ("import_preview", "import_msg"):
                ss.pop(k, None)
            ss.imp_ver = ss.get("imp_ver", 0) + 1
            st.rerun()
st.markdown("**Or type them in.** For things without a ticker "
            "(HYSA balance, private equity, an options account) type a name and the dollar value instead, "
            "and pick the asset class. Leave out your Peace of Mind Pot: it sits outside your investments.")
_ver = ss.get("editor_ver", 0)
form = st.form(f"holdings_form_{_ver}", border=False)
edited = form.data_editor(
    ss.holdings, num_rows="dynamic", width="stretch", key=f"editor_{_ver}",
    column_config={
        "Ticker": st.column_config.TextColumn("Ticker / name", required=True, width="small"),
        "Shares": st.column_config.NumberColumn(min_value=0, format="%.4f"),
        "Value ($) if no ticker price": st.column_config.NumberColumn(min_value=0, format="$%.0f",
                                                                     help="For HYSA, private equity, options accounts, etc."),
        "Avg cost / share": st.column_config.NumberColumn(min_value=0, format="$%.2f", help="Optional, for gain/loss"),
        "Asset class": st.column_config.SelectboxColumn(options=["Auto"] + ASSET_CLASSES, default="Auto",
                                                        help="Auto guesses from the data. Pick Swing Trading or Options yourself."),
        "Notes": st.column_config.TextColumn(width="medium"),
    })
fb1, fb2 = form.columns([1, 2.2], vertical_alignment="center")
fb1.form_submit_button("✅ Update my tracker", type="primary", width="stretch")
fb2.caption("Add or change as many rows as you like, then click **Update my tracker** to refresh the prices, "
            "research and charts below.")
ss.holdings_now = edited  # what's on screen now; the editor keeps its own edits between reruns
sv1, sv2 = st.columns([1, 2.2], vertical_alignment="center")
sv1.download_button("💾 Save my tracker", tracker_zip(), width="stretch",
                    file_name=f"My_Portfolio_Tracker_{re.sub(r'[^A-Za-z0-9]+', '_', prof['name']).strip('_')}.zip",
                    mime="application/zip")
sv2.caption("Downloads one file with your results, holdings and settings. Next time, upload it under "
            "**Load your results** and everything comes back. Nothing is stored on our side.")
with st.expander("Load holdings from a .csv"):
    hup = st.file_uploader("Holdings .csv", type="csv", key="hold_up")
    if hup is not None and ss.get("_hold_loaded") != hup.name + str(hup.size):
        load_holdings(pd.read_csv(hup))
        ss._hold_loaded = hup.name + str(hup.size)
        st.rerun()

rows = edited.dropna(subset=["Ticker"])
rows = rows[rows["Ticker"].astype(str).str.strip() != ""]
if rows.empty:
    st.info("Add a holding above to see your dashboard.")
    st.stop()

# =========================================================================== build portfolio
records, failed = [], []
with st.spinner("Pulling prices and research…"):
    for _, r in rows.iterrows():
        tk = str(r["Ticker"]).strip().upper()
        manual = num(r.get("Value ($) if no ticker price"))
        chosen = r.get("Asset class") if r.get("Asset class") in ASSET_CLASSES else None
        if manual is not None or tk in CASH_TICKERS and manual is None and num(r.get("Shares")):
            # Manual-value row (HYSA, private equity, options account…)
            value = manual if manual is not None else num(r.get("Shares"))
            ac = chosen or ("HYSA" if tk in CASH_TICKERS else "Stocks/ETFs")
            sector = {"HYSA": "Cash", "Bonds/Treasuries": "Fixed Income", "Crypto": "Crypto",
                      "Gold/Precious Metals": "Precious Metals", "Private Equity": "Private Equity",
                      "Options": "Options"}.get(ac, "Other")
            d = _base(tk, name=tk.title() if tk not in CASH_TICKERS else "High-yield savings",
                      kind="Cash" if ac == "HYSA" else "Manual", price=None, sector_weights={sector: 1.0},
                      beta=0.0 if ac in ("HYSA",) else None)
            shares, price = None, None
        else:
            d = research(tk)
            if not d.get("ok") or not d.get("price"):
                failed.append(tk)
                continue
            shares = num(r["Shares"]) or 0.0
            price = d["price"]
            value = shares * price * fx_to_usd(d["currency"])
            ac = chosen or auto_asset_class(d)
        cost = num(r.get("Avg cost / share"))
        day = (d["price"] / d["prev_close"] - 1) if d.get("prev_close") and d.get("price") else None
        records.append(dict(
            ticker=tk, name=d["name"], kind=d["kind"], ac=ac, auto=chosen is None, shares=shares, price=price,
            value=value, cost=shares * cost if (cost and shares) else None, day=day, beta=d["beta"],
            er=d["expense_ratio"], payout=d["payout_ratio"], dy=d["dividend_yield"], mcap=d["market_cap"],
            high52=d["high52"], perf=d["perf"], sectors=d["sector_weights"], top=d["top_holdings"],
            category=d["category"], pe=d.get("pe"), fpe=d.get("fwd_pe"), links=research_links(tk, d["kind"]),
            notes=r.get("Notes") if isinstance(r.get("Notes"), str) else ""))
if failed:
    st.error("Couldn't find data for: " + ", ".join(failed) + ". Check the symbol (crypto uses -USD, e.g. BTC-USD; "
             "European listings use a suffix, e.g. ASML.AS). For something without a ticker, enter a dollar value.")
if not records:
    st.stop()

pf = pd.DataFrame(records)
total = pf["value"].sum()
pf["weight"] = pf["value"] / total if total else 0
for rec in records:
    rec["weight"] = rec["value"] / total if total else 0

# allocation vs plan
alloc = pd.DataFrame({"Asset class": [c for c in ASSET_CLASSES if c in target or c in set(pf["ac"])]})
alloc["Target %"] = alloc["Asset class"].map(target).fillna(0)
alloc["Current $"] = alloc["Asset class"].map(pf.groupby("ac")["value"].sum()).fillna(0)
alloc["Current %"] = alloc["Current $"] / total
alloc["Diff"] = alloc["Current %"] - alloc["Target %"]
alloc["Status"] = np.where(alloc["Diff"].abs() <= band, "✅ On target",
                           np.where(alloc["Diff"] > 0, "🔺 Overweight", "🔻 Underweight"))
alloc.loc[(alloc["Target %"] == 0) & (alloc["Current $"] > 0), "Status"] = "⚠️ Not in your plan"
alloc["Buy / (sell) to rebalance"] = alloc["Target %"] * total - alloc["Current $"]
alloc = alloc.sort_values("Target %", ascending=False).reset_index(drop=True)

# next month's Investment Power: fill the biggest gaps first, never sell
ip = prof.get("invest_power") or 0
after = total + ip
gaps = (alloc["Target %"] * after - alloc["Current $"]).clip(lower=0)
alloc["Next month"] = gaps / gaps.sum() * ip if gaps.sum() > 0 else alloc["Target %"] * ip

# sector exposure (ETFs looked through)
sec_rows = [dict(ticker=r["ticker"], sector=s, value=r["value"] * w) for _, r in pf.iterrows()
            for s, w in r["sectors"].items()]
sec = pd.DataFrame(sec_rows).groupby("sector", as_index=False)["value"].sum().sort_values("value", ascending=False)
sec["pct"] = sec["value"] / total

# risk checks
singles = pf[pf["kind"].isin(["Stock", "REIT"])]
largest_single = singles["weight"].max() if len(singles) else 0.0
over_single = singles[singles["weight"] > max_stock]["ticker"].tolist()
eq_sec = sec[~sec["sector"].isin(NON_EQUITY)]
largest_sector = eq_sec["pct"].max() if len(eq_sec) else 0.0
over_sector = eq_sec[eq_sec["pct"] > max_sector]["sector"].tolist()
kb = pf[pf["beta"].notna()]
port_beta = (kb["beta"] * kb["value"]).sum() / kb["value"].sum() if len(kb) and kb["value"].sum() else None
off = alloc[~alloc["Status"].str.contains("On target")]
checks = [
    ("Asset classes on target", f"{len(alloc) - len(off)} of {len(alloc)}", f"within ±{band * 100:.0f} pts",
     off.empty, ", ".join(f"{a} ({s.split(' ', 1)[1].lower()})" for a, s in zip(off["Asset class"], off["Status"]))),
    ("Largest single stock / REIT", pct(largest_single), f"≤ {pct(max_stock, 0)}", not over_single,
     "Over: " + ", ".join(over_single) if over_single else ""),
    ("Largest sector (ETFs looked through)", pct(largest_sector), f"≤ {pct(max_sector, 0)}", not over_sector,
     "Over: " + ", ".join(over_sector) if over_sector else ""),
    ("Portfolio beta (volatility vs market)", f"{port_beta:.2f}" if port_beta is not None else "–",
     f"{beta_lo:.2f} to {beta_hi:.2f}", port_beta is None or beta_lo <= port_beta <= beta_hi,
     "" if port_beta is None or beta_lo <= port_beta <= beta_hi else
     ("Swings more than a " + cat_label + " portfolio usually does" if port_beta > beta_hi
      else "Steadier than a " + cat_label + " portfolio usually is")),
]
issues = sum(1 for c in checks if not c[3])


def pie(df, names, values, title, colors=None, hole=0.45):
    fig = px.pie(df, names=names, values=values, hole=hole, title=title, color=names,
                 color_discrete_map=colors or {}, color_discrete_sequence=SECTOR_PALETTE)
    fig.update_traces(textposition="inside", textinfo="percent+label", sort=False)
    fig.update_layout(showlegend=False, margin=dict(t=50, b=10, l=10, r=10),
                      font=dict(family="Poppins, sans-serif", color="#1f1f1f"),
                      title_font=dict(size=16, family="Playfair Display, serif"))
    return fig


# =========================================================================== dashboard
section("Your dashboard", "target", f"Checked against your {cat_label} plan.")
tab_dash, tab_research, tab_perf, tab_guide = st.tabs(
    ["Allocation & diversification", "Research", "Performance vs S&P 500", "How to read this"])

with tab_dash:
    if issues == 0:
        st.markdown(f'<div class="id-tealbox"><p style="font-size:18px;font-weight:700;color:{T["teal"]};margin:0">✅ Your portfolio matches your {cat_label} plan</p>'
                    f'<p style="margin:4px 0 0">Every asset class is within ±{band * 100:.0f} points of your allocation, and nothing is over your limits.</p></div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="id-hl"><p style="font-size:18px;font-weight:700;margin:0">⚠️ {issues} thing{"s" if issues > 1 else ""} to look at</p>'
                    f'<p style="margin:4px 0 0">Your portfolio has drifted from your {cat_label} plan. Details below.</p></div>',
                    unsafe_allow_html=True)

    st.caption("🧂 Take it with a grain of salt: investing is personal, and this tracker is a guide, not the final word. "
               "Check anything it flags against your Investment Policy Statement and your own research before acting.")

    cost_known = pf[pf["cost"].notna()]
    gain = (cost_known["value"] - cost_known["cost"]).sum() if len(cost_known) else None
    day_change = sum(r["value"] * r["day"] / (1 + r["day"]) for r in records if r["day"] is not None)
    m = st.columns(5)
    m[0].metric("Portfolio value", money(total), money(day_change) + " today")
    fn = prof.get("freedom") or 0
    m[1].metric("Toward Freedom Number", pct(total / fn) if fn else "–", money(fn) + " goal" if fn else None,
                delta_color="off")
    m[2].metric("Monthly Investment Power", money(ip) if ip else "–")
    m[3].metric("Est. annual dividends", money((pf["value"] * pf["dy"].fillna(0)).sum()))
    m[4].metric("Unrealized gain / loss", money(gain) if gain is not None else "add cost",
                pct(gain / cost_known["cost"].sum()) if gain is not None and cost_known["cost"].sum() else None)

    section("Your holdings at a glance", "briefcase", "Key facts for everything you own, biggest first.")
    P = lambda v: v * 100 if v is not None else None
    glance = pd.DataFrame([{
        "Ticker": r["ticker"], "Name": r["name"], "Asset class": r["ac"], "Value": r["value"],
        "% of portfolio": r["weight"] * 100, "Size / market cap": size_label(r["mcap"], r["kind"]),
        "Main sector": max(r["sectors"], key=r["sectors"].get) if r["sectors"] else "–",
        "P/E": r["pe"], "Dividend yield": P(r["dy"]), "1-year return": P(r["perf"]["1Y"]),
        "5-year return (per yr)": P(r["perf"]["5Y"]), "Fees (expense ratio)": P(r["er"]),
        "Risk": "Low" if r["ac"] in ("HYSA", "Bonds/Treasuries") else "–" if r["beta"] is None
        else "Low" if r["beta"] < 0.8 else "Medium" if r["beta"] <= 1.2 else "High",
        "From 52-wk high": (r["price"] / r["high52"] - 1) * 100 if r["high52"] and r["price"] else None,
    } for r in sorted(records, key=lambda x: -x["value"])])
    gp = lambda: st.column_config.NumberColumn(format="%.2f%%")
    st.dataframe(glance, hide_index=True, width="stretch", column_config={
        "Value": st.column_config.NumberColumn(format="dollar"), "% of portfolio": st.column_config.NumberColumn(format="%.1f%%"),
        "P/E": st.column_config.NumberColumn(format="%.1f", help="Price ÷ earnings (last 12 months). Stocks only."),
        "Dividend yield": gp(), "1-year return": gp(), "5-year return (per yr)": gp(), "Fees (expense ratio)": gp(),
        "From 52-wk high": gp(), "Risk": st.column_config.TextColumn(help="From beta: how much it swings compared with the market."),
    })
    st.caption("Size: mega cap is over $200B, large $10B–$200B, mid $2B–$10B, small $300M–$2B. Funds show net assets. "
               "More detail, plus links to each fact sheet and Yahoo page, is on the **Research** tab.")

    section("Your plan vs what you own", "pie")
    st.caption(f"Plan taken from {prof['alloc_source']} ({cat_label}).")
    if unassigned > 0.001:
        st.info(f"Your {cat_label} allocation adds up to {(1 - unassigned) * 100:.0f}%, so {unassigned * 100:.0f}% isn't "
                "assigned to any asset class. The tracker leaves that slice out of the targets (shown in grey).")
    g1, g2 = st.columns(2)
    tdf = pd.DataFrame({"Asset class": list(target) + (["Not assigned in plan"] if unassigned > 0.001 else []),
                        "pct": list(target.values()) + ([unassigned] if unassigned > 0.001 else [])})
    g1.plotly_chart(pie(tdf, "Asset class", "pct", f"Your plan ({cat_label})",
                       {**PIE_COLORS, "Not assigned in plan": "#d9d9d9"}), width="stretch")
    cdf = alloc[alloc["Current $"] > 0]
    g2.plotly_chart(pie(cdf, "Asset class", "Current $", "What you own today", PIE_COLORS), width="stretch")

    show = pd.DataFrame({
        "Asset class": alloc["Asset class"], "Plan": alloc["Target %"].map(lambda v: f"{v * 100:.0f}%"),
        "You own": alloc["Current %"].map(pct), "Difference": (alloc["Diff"] * 100).map(lambda v: f"{v:+.1f} pts"),
        "Status": alloc["Status"], "Current $": alloc["Current $"].map(money),
        "Buy / (sell) to rebalance": alloc["Buy / (sell) to rebalance"].map(money),
        f"Next month's {money(ip)}": alloc["Next month"].map(money)})
    st.dataframe(show, hide_index=True, width="stretch")
    st.caption("**Buy / (sell) to rebalance** would match your plan today. **Next month** puts your Investment Power "
               "into the most underweight classes first, so you can rebalance without selling.")

    section("Diversification by sector", "pie", "ETFs are split into the sectors they hold.")
    s1, s2 = st.columns(2)
    s1.plotly_chart(pie(sec, "sector", "value", "Whole portfolio by sector (ETFs looked through)"), width="stretch")
    with s2:
        pick = st.selectbox("Sector mix of one holding", pf["ticker"].tolist())
        one = pf[pf["ticker"] == pick].iloc[0]
        sdf = pd.DataFrame({"sector": list(one["sectors"]), "weight": list(one["sectors"].values())})
        st.plotly_chart(pie(sdf, "sector", "weight", f"{pick}: {one['name']}"), width="stretch")
    with st.expander("Sector mix of every holding (table)"):
        mat = (pd.DataFrame([{**{"Ticker": r["ticker"]}, **r["sectors"]} for _, r in pf.iterrows()])
               .fillna(0).groupby("Ticker", sort=False).mean())
        st.dataframe(mat.style.format("{:.1%}").background_gradient(cmap="Blues", axis=None), width="stretch")

    section("Risk checks", "shield")
    st.dataframe(pd.DataFrame([{"Check": c[0], "Now": c[1], "Your limit": c[2],
                                "Status": "✅ OK" if c[3] else "⚠️ Review", "Detail": c[4]} for c in checks]),
                 hide_index=True, width="stretch")
    guessed = pf[pf["auto"] & pf["kind"].isin(["Stock", "ETF", "Fund"])]["ticker"].tolist()
    if guessed:
        st.caption("Asset class was picked automatically for: " + ", ".join(guessed) +
                   ". If any of these are swing trades or options, set the Asset class column above.")

    if prof.get("monthly_exp"):
        pot = prof["monthly_exp"] * 6
        st.markdown(f'<div class="id-card"><b>Peace of Mind Pot target: {money(pot)}</b> '
                    f'<span style="color:{T["sub"]}">(6 months of expenses in a HYSA, kept separate from investments)</span></div>',
                    unsafe_allow_html=True)

    # results file, in the same style as the other TCS tools
    lines = ["INVEST DIVA - TCS 3.0", "Portfolio Tracker: Allocation Check", f"Date: {date.today():%m/%d/%Y}", "",
             f"STUDENT: {prof['name']}", "",
             f"Total Risk Tolerance: {int(prof['total']) if prof['total'] else '-'}/80 ({cat_label})",
             f"Portfolio Value: ${total:,.0f}", f"Freedom Number: ${fn:,.0f}" if fn else "",
             f"Monthly Investment Power: ${ip:,.0f}", "", "ALLOCATION CHECK (plan vs actual)"]
    for _, a in alloc.iterrows():
        lines.append(f"{a['Asset class']}: plan {a['Target %'] * 100:.0f}% / actual {a['Current %'] * 100:.1f}% "
                     f"({a['Status'].split(' ', 1)[1]}) | rebalance {money(a['Buy / (sell) to rebalance'])} | "
                     f"next month {money(a['Next month'])}")
    lines += ["", "SECTOR DIVERSIFICATION"] + [f"{s}: {p * 100:.1f}%" for s, p in zip(sec["sector"], sec["pct"])]
    lines += ["", "HOLDINGS"] + [f"{r['ticker']} ({r['ac']}): {money(r['value'])} = {r['weight'] * 100:.1f}%"
                                 for _, r in pf.iterrows()]
    lines += ["", "RISK CHECKS"] + [f"{c[0]}: {c[1]} (limit {c[2]}) {'OK' if c[3] else 'REVIEW ' + c[4]}" for c in checks]
    st.download_button("📥 Download my tracker results (.txt)", "\n".join(lines).encode(),
                       file_name="InvestDiva_Portfolio_Tracker.txt", mime="text/plain", type="primary")

with tab_research:
    st.markdown("Pulled automatically from Yahoo Finance, following the coaching checklist. Performance is total return "
                "(dividends reinvested; ETF fees already taken out), annualized for 3Y and 5Y. "
                "**Check figures against the official fact sheet before acting on them.**")
    P = lambda v: v * 100 if v is not None else None
    table = pd.DataFrame([{
        "Ticker": r["ticker"], "Description": r["name"], "Type": r["kind"], "Asset class": r["ac"],
        "Risk (beta)": "Low" if r["ac"] in ("HYSA", "Bonds/Treasuries") else "–" if r["beta"] is None
        else "Low" if r["beta"] < 0.8 else "Medium" if r["beta"] <= 1.2 else "High",
        "Price": r["price"], "Shares": r["shares"], "Value ($)": r["value"], "% of account": r["weight"] * 100,
        "Today %": P(r["day"]), "YTD %": P(r["perf"]["YTD"]), "1Y %": P(r["perf"]["1Y"]),
        "3Y ann. %": P(r["perf"]["3Y"]), "5Y ann. %": P(r["perf"]["5Y"]), "Expense ratio %": P(r["er"]),
        "Dividend yield %": P(r["dy"]),
        "Payout ratio % (REITs)": P(r["payout"]) if r["kind"] == "REIT" else None,
        "Size": size_label(r["mcap"], r["kind"]), "P/E (trailing)": r["pe"], "P/E (forward)": r["fpe"],
        "Beta": r["beta"], "% below 52-wk high": (r["price"] / r["high52"] - 1) * 100 if r["high52"] and r["price"] else None,
        "Market cap / net assets ($B)": r["mcap"] / 1e9 if r["mcap"] else None,
        "Category / industry": r["category"], "Top holdings (ETFs)": r["top"],
        "Yahoo Finance": r["links"]["Yahoo Finance"] if r["price"] else None, "Fact sheet": r["links"].get("Fact sheet"),
        "Payout ratio page": r["links"].get("Payout ratio (Statistics)"), "Notes": r["notes"],
    } for r in records])
    pc = lambda: st.column_config.NumberColumn(format="%.2f%%")
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Price": st.column_config.NumberColumn(format="$%.2f"), "Value ($)": st.column_config.NumberColumn(format="dollar"),
        "% of account": pc(), "Today %": pc(), "YTD %": pc(), "1Y %": pc(), "3Y ann. %": pc(), "5Y ann. %": pc(),
        "Expense ratio %": pc(), "Dividend yield %": pc(), "Payout ratio % (REITs)": pc(), "% below 52-wk high": pc(),
        "Beta": st.column_config.NumberColumn(format="%.2f"),
        "P/E (trailing)": st.column_config.NumberColumn(format="%.1f"), "P/E (forward)": st.column_config.NumberColumn(format="%.1f"),
        "Market cap / net assets ($B)": st.column_config.NumberColumn(format="%.1f"),
        "Yahoo Finance": st.column_config.LinkColumn(display_text="Open"),
        "Fact sheet": st.column_config.LinkColumn(display_text="Find PDF"),
        "Payout ratio page": st.column_config.LinkColumn(display_text="Statistics")})
    st.download_button("Download research table (.csv)", table.to_csv(index=False).encode(), "research.csv", "text/csv")

with tab_perf:
    st.markdown("How your **current mix** would have done against the S&P 500 (SPY), with today's weights held "
                "constant. A rough what-if, not a prediction.")
    yrs = st.radio("Period", [1, 3, 5], index=2, horizontal=True, format_func=lambda y: f"{y} year{'s' * (y > 1)}")
    spy = research("SPY")
    series, missing = {}, []
    for r in records:
        if r["price"] is None:
            continue
        h = research(r["ticker"]).get("history")
        if h is None or h.empty:
            missing.append(r["ticker"])
        else:
            series[r["ticker"]] = h
    if spy.get("history") is None or not series:
        st.info("Not enough price history to compare.")
    else:
        def norm(s):
            s = s.copy()
            s.index = pd.to_datetime(s.index).tz_localize(None).normalize()
            return s
        spy_h = norm(spy["history"])
        start = spy_h.index[-1] - pd.DateOffset(years=yrs)
        px_df = pd.DataFrame({k: norm(v) for k, v in series.items()})
        rets = px_df[px_df.index >= start].pct_change().fillna(0)
        w = pf.set_index("ticker")["weight"]
        port_r = (rets * w.reindex(rets.columns).fillna(0)).sum(axis=1)  # manual-value rows earn 0
        spy_r = spy_h[spy_h.index >= start].pct_change().fillna(0)
        growth = pd.DataFrame({"Your mix": (1 + port_r).cumprod() * 10_000,
                               "S&P 500 (SPY)": (1 + spy_r).cumprod() * 10_000}).dropna()

        def stats(s):
            y = (s.index[-1] - s.index[0]).days / 365.25
            return ((s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1 if y > 0 else None,
                    (s / s.cummax() - 1).min(), s.pct_change().std() * np.sqrt(252))
        a, b = stats(growth["Your mix"]), stats(growth["S&P 500 (SPY)"])
        k = st.columns(3)
        k[0].metric("Growth rate per year", pct(a[0]), f"{(a[0] - b[0]) * 100:+.1f} pts vs SPY")
        k[1].metric("Worst drop (max drawdown)", pct(a[1]), f"{(a[1] - b[1]) * 100:+.1f} pts vs SPY")
        k[2].metric("Volatility", pct(a[2]), f"{(a[2] - b[2]) * 100:+.1f} pts vs SPY", delta_color="inverse")
        fig = px.line(growth, labels={"value": "Value of $10,000", "index": ""}, title="Growth of $10,000",
                      color_discrete_sequence=[T["teal"], T["accent"]])
        fig.update_layout(legend_title_text="", margin=dict(t=50, b=10), font=dict(family="Poppins, sans-serif"))
        st.plotly_chart(fig, width="stretch")
        st.caption("Holdings with shorter histories count as flat before they started trading. HYSA and other "
                   "manual-value rows count as flat." + (" No price history for: " + ", ".join(missing) if missing else ""))

with tab_guide:
    st.markdown("""
#### How the tracker connects to your Phase 2 results
Your **Total Risk Tolerance** (60% Ability + 40% Willingness) sets your category, and your **Phase 2 allocation**
splits your money across nine asset classes. The tracker reads both from your results file, sorts each holding into
an asset class, and compares the two. Swing Trading and Options can't be detected from a ticker, so pick them in the
Asset class column.

#### Where the research comes from (coaching checklist)
**ETFs: performance & fees.** Pulled from Yahoo Finance. To confirm: Google **"[ticker] fact sheet"**, open the
official PDF, find *Performance (Cumulative/Annualized, NAV)* and the *Expense Ratio* (top or fees section).
The **Find PDF** link on the Research tab runs that search.

**Stocks: performance.** Yahoo Finance → search the ticker → *Performance Overview*. The **Open** link goes there.

**REITs: payout ratio.** Yahoo Finance → *Statistics* tab → *Dividends & Splits* → Payout Ratio. Pulled
automatically; the **Statistics** link opens the page to check it.

**Market cap and size.** Market cap is a company's total stock market value. Mega cap is over $200B, large
cap $10B–$200B, mid cap $2B–$10B, small cap $300M–$2B, and micro cap under $300M. For funds the tracker shows net
assets instead.

**P/E ratio.** Price divided by earnings per share. Trailing uses the last 12 months of earnings; forward uses
analysts' estimates for the next 12. Compare it with similar companies rather than across industries.

*Data comes from Yahoo Finance through the free `yfinance` library and can be delayed or occasionally missing.
Not financial advice.*
""")
