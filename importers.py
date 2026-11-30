"""Turn a brokerage positions file or account screenshots into tracker holdings rows.

Both return a DataFrame with the tracker's holdings columns, for the member to review before adding.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re

import pandas as pd

COLS = ["Ticker", "Shares", "Value ($) if no ticker price", "Avg cost / share", "Asset class",
        "Moody's rating (REITs)", "Notes"]
SCREENSHOT_MODEL = os.environ.get("SCREENSHOT_MODEL", "claude-sonnet-5-5")


# --------------------------------------------------------------------------- helpers
def _norm(h: str) -> str:
    return re.sub(r"[^a-z]", "", (h or "").lower())


def _num(x) -> float | None:
    """'$1,234.50' -> 1234.5, '(12.00)' -> -12, '--' / '' / 'n/a' -> None."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace("$", "").replace(",", "").replace("%", "")
    if s in ("", "--", "-", "n/a", "N/A", "NA"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()+")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


OPTION_RX = re.compile(r"(\d{6}[CP]\d)|(\s\d{1,2}/\d{1,2}/\d{2,4}\s.*\s[CP]$)|(\b(CALL|PUT)\b)", re.I)
CUSIP_RX = re.compile(r"^[0-9]{3}[0-9A-Z]{5}[0-9]$")
CASH_WORDS = ("MONEY MARKET", "CASH", "SWEEP", "CORE POSITION", "SETTLEMENT FUND", "HELD IN MONEY")


def _row(ticker, shares=None, value=None, cost=None, asset_class="Auto", note=""):
    return {"Ticker": ticker, "Shares": shares, "Value ($) if no ticker price": value,
            "Avg cost / share": cost, "Asset class": asset_class, "Moody's rating (REITs)": "", "Notes": note}


def _classify(symbol: str, desc: str, qty, value, cost, source_note: str) -> dict | None:
    """One broker line -> one tracker row (or None to skip)."""
    raw = (symbol or "").strip()
    sym = raw.replace("*", "").strip().upper()
    d = (desc or "").upper()
    if not sym and not d:
        return None
    if any(w in sym for w in ("TOTAL", "PENDING", "ACCOUNT")) or d.startswith("TOTAL"):
        return None
    # cash & money market funds
    if "**" in raw or sym in ("CASH", "CASH & CASH INVESTMENTS", "--", "") or any(w in d for w in CASH_WORDS):
        v = value if value is not None else qty
        return _row("CASH (brokerage)", value=v, asset_class="HYSA", note=source_note) if v else None
    # options contracts
    if OPTION_RX.search(raw) or OPTION_RX.search(d):
        return _row(raw[:40], value=value, asset_class="Options", note=source_note) if value else None
    # individual bonds / CDs (CUSIP numbers)
    if CUSIP_RX.match(sym) and any(c.isdigit() for c in sym[:3]):
        return _row(f"BOND {sym}", value=value, asset_class="Bonds/Treasuries", note=(desc or "")[:60])
    if qty is None or qty == 0:
        return _row(sym, value=value, note=source_note) if value else None
    return _row(sym, shares=qty, cost=cost, note=source_note)


def _merge(rows: list[dict]) -> pd.DataFrame:
    """Combine the same ticker across accounts: shares add up, cost becomes share-weighted."""
    if not rows:
        return pd.DataFrame(columns=COLS)
    df = pd.DataFrame(rows)
    out = []
    for tk, g in df.groupby("Ticker", sort=False):
        first = g.iloc[0].to_dict()
        shares = pd.to_numeric(g["Shares"], errors="coerce")
        if shares.notna().any():
            first["Shares"] = float(shares.sum())
            cost = pd.to_numeric(g["Avg cost / share"], errors="coerce")
            ok = cost.notna() & shares.notna()
            first["Avg cost / share"] = (float((cost[ok] * shares[ok]).sum() / shares[ok].sum())
                                         if ok.any() and shares[ok].sum() else None)
        vals = pd.to_numeric(g["Value ($) if no ticker price"], errors="coerce")
        if vals.notna().any():
            first["Value ($) if no ticker price"] = float(vals.sum())
        out.append(first)
    return pd.DataFrame(out)[COLS]


# --------------------------------------------------------------------------- brokerage CSV
def parse_broker_csv(raw: bytes) -> tuple[pd.DataFrame, str]:
    """Read a positions export from Schwab, Fidelity, Vanguard, E*Trade, Merrill, etc.
    Finds the header row by looking for a symbol column and a quantity column."""
    text = raw.decode("utf-8-sig", "ignore")
    rows = list(csv.reader(io.StringIO(text)))

    def find(norms, *tests):
        for i, n in enumerate(norms):
            if any(t(n) for t in tests):
                return i
        return None

    # Robinhood (and similar) only export transaction history: rebuild positions from buys and sells
    for i, r in enumerate(rows[:15]):
        n = [_norm(c) for c in r]
        if "instrument" in n and "transcode" in n:
            return _positions_from_activity(rows, i, n)

    hdr = None
    for i, r in enumerate(rows):
        n = [_norm(c) for c in r]
        s = find(n, lambda c: c in ("symbol", "ticker", "symbolcusip") or c.startswith("symbol"))
        q = find(n, lambda c: c in ("quantity", "qty", "shares", "qtyquantity", "sharesheld", "quantityheld")
                 or c.startswith("quantity"))
        if s is not None and q is not None:
            hdr, norms = i, n
            break
    if hdr is None:
        raise ValueError("Couldn't find a Symbol and a Quantity/Shares column in that file. "
                         "Make sure it's the positions (holdings) download, not transactions.")
    c_sym = find(norms, lambda c: c in ("symbol", "ticker", "symbolcusip") or c.startswith("symbol"))
    c_qty = find(norms, lambda c: c in ("quantity", "qty", "shares", "qtyquantity", "sharesheld", "quantityheld")
                 or c.startswith("quantity"))
    c_val = find(norms, lambda c: any(k in c for k in ("currentvalue", "marketvalue", "totalvalue"))
                 or c.startswith("mktval") or c in ("value", "valueusd"))
    c_avg = find(norms, lambda c: any(k in c for k in ("averagecost", "avgcost", "costshare", "costpershare",
                                                        "unitcost", "pricepaid")))
    c_tot = find(norms, lambda c: c in ("costbasis", "costbasistotal", "totalcost", "costbasiscb")
                 or c.startswith("costbasis"))
    c_desc = find(norms, lambda c: c in ("description", "name", "investmentname", "securitydescription",
                                         "securityname"))
    acct = find(norms, lambda c: c in ("accountname", "accountnumber", "account"))

    out, skipped, started = [], 0, False
    for r in rows[hdr + 1:]:
        if not any(x.strip() for x in r):
            if started:
                break  # end of the positions table (e.g. Vanguard's transactions section follows)
            continue
        if len(r) <= max(c_sym, c_qty):
            if started:
                break
            continue
        started = True
        g = lambda c: r[c] if c is not None and c < len(r) else None
        qty, val = _num(g(c_qty)), _num(g(c_val))
        cost = _num(g(c_avg))
        if cost is None and c_tot is not None and qty:
            tot = _num(g(c_tot))
            cost = tot / qty if tot is not None else None
        note = f"Imported ({g(acct)})" if acct is not None and g(acct) else "Imported"
        row = _classify(g(c_sym), g(c_desc), qty, val, cost, note)
        if row:
            out.append(row)
        else:
            skipped += 1
    df = _merge(out)
    msg = f"Found {len(df)} holding{'s' if len(df) != 1 else ''}"
    if skipped:
        msg += f" (skipped {skipped} total or empty line{'s' if skipped != 1 else ''})"
    return df, msg + "."


def _positions_from_activity(rows: list[list[str]], hdr: int, norms: list[str]) -> tuple[pd.DataFrame, str]:
    """Robinhood 'Account activity report': Activity Date, Process Date, Settle Date, Instrument,
    Description, Trans Code, Quantity, Price, Amount. Replays trades oldest-first using average cost."""
    from datetime import datetime
    ci = {k: norms.index(k) for k in ("activitydate", "instrument", "transcode", "quantity", "amount") if k in norms}
    if len(ci) < 5:
        raise ValueError("This looks like a transaction report, but some columns are missing.")
    trades = []
    for r in rows[hdr + 1:]:
        if len(r) <= max(ci.values()):
            continue
        try:
            d = datetime.strptime(r[ci["activitydate"]].strip(), "%m/%d/%Y")
        except ValueError:
            continue
        trades.append((d, r[ci["instrument"]].strip().upper(), r[ci["transcode"]].strip().upper(),
                       _num(r[ci["quantity"]]), _num(r[ci["amount"]])))
    trades.sort(key=lambda t: t[0])  # the report lists newest first
    pos, options = {}, 0
    for _, sym, code, qty, amt in trades:
        if not sym:
            continue
        if code in ("BTO", "STO", "BTC", "STC", "OEXP", "OASGN", "OEXCS"):
            options += 1
            continue
        p = pos.setdefault(sym, {"qty": 0.0, "cost": 0.0})
        if code == "BUY" and qty:
            p["qty"] += qty
            p["cost"] += abs(amt or 0)
        elif code == "SELL" and qty and p["qty"] > 0:
            sold = min(qty, p["qty"])
            p["cost"] -= p["cost"] / p["qty"] * sold
            p["qty"] -= sold
        elif code in ("SPL", "SPR") and qty:  # stock split: extra shares, same total cost
            p["qty"] += qty
    out = [_row(sym, shares=round(p["qty"], 6), cost=round(p["cost"] / p["qty"], 4) if p["qty"] else None,
                note="From Robinhood activity")
           for sym, p in pos.items() if p["qty"] > 1e-9]
    df = _merge(out)
    msg = (f"Worked out {len(df)} current holding{'s' if len(df) != 1 else ''} from your Robinhood activity "
           "(buys minus sells). Your cash balance isn't included"
           + (f", and {options} options trade{'s were' if options != 1 else ' was'} skipped" if options else "")
           + ", so add those by hand. Make sure the report covers every date since you opened the account, "
             "or older purchases will be missing.")
    return df, msg


# --------------------------------------------------------------------------- screenshots
PROMPT = """These are screenshots of an investment or brokerage account. Extract every holding you can see.

Return ONLY a JSON object, no other text:
{"holdings": [{"ticker": "VOO", "name": "Vanguard S&P 500 ETF", "shares": 40, "market_value": 24800.5, "avg_cost": 410.25, "type": "etf"}]}

Rules:
- "type" is one of: stock, etf, fund, crypto, cash, option, bond, other.
- Use the ticker exactly as shown. For crypto use the Yahoo style, e.g. BTC-USD, ETH-USD.
- Cash, sweep or money market balances: type "cash", ticker "CASH", put the dollar amount in market_value.
- Options contracts: type "option", put the contract as shown in ticker and its value in market_value.
- shares, market_value and avg_cost are plain numbers (no $ or commas). Use null if not visible. Never guess.
- avg_cost is the cost per share. If only total cost is shown, divide by shares.
- Skip total, subtotal, account-summary and pending rows. If the same holding appears twice (two screenshots overlap), list it once.
- If you can't see any holdings, return {"holdings": []}."""


def screenshot_key() -> str | None:
    try:
        import streamlit as st
        k = st.secrets.get("ANTHROPIC_API_KEY")
        if k:
            return k
    except Exception:
        pass
    return os.environ.get("ANTHROPIC_API_KEY")


def _prep_image(data: bytes) -> tuple[str, str]:
    """Shrink large screenshots (keeps cost and upload size down) and return (media_type, base64)."""
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im = im.convert("RGB")
    im.thumbnail((1568, 1568))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode()


def _rows_from_ai(items: list[dict]) -> pd.DataFrame:
    rows = []
    for h in items:
        t = (h.get("type") or "other").lower()
        tk = str(h.get("ticker") or "").strip().upper()
        sh, val, cost = _num(h.get("shares")), _num(h.get("market_value")), _num(h.get("avg_cost"))
        if t == "cash" or tk == "CASH":
            if val:
                rows.append(_row("CASH (brokerage)", value=val, asset_class="HYSA", note="From screenshot"))
            continue
        if t == "option":
            if val:
                rows.append(_row(tk[:40] or "OPTION", value=val, asset_class="Options", note="From screenshot"))
            continue
        if t == "crypto" and tk and "-" not in tk:
            tk = f"{tk}-USD"
        if t == "bond" and not sh:
            if val:
                rows.append(_row(tk or "BOND", value=val, asset_class="Bonds/Treasuries", note="From screenshot"))
            continue
        if not tk:
            continue
        if sh:
            rows.append(_row(tk, shares=sh, cost=cost, note="From screenshot"))
        elif val:
            rows.append(_row(tk, value=val, note="From screenshot"))
    return _merge(rows)


def read_screenshots(images: list[bytes], mock: bool = False) -> tuple[pd.DataFrame, str]:
    if mock:
        items = [{"ticker": "VOO", "shares": 40, "market_value": 24800, "avg_cost": 410, "type": "etf"},
                 {"ticker": "AAPL", "shares": 20, "market_value": 4500, "avg_cost": 170, "type": "stock"},
                 {"ticker": "BTC", "shares": 0.05, "market_value": 4500, "type": "crypto"},
                 {"ticker": "CASH", "market_value": 3200, "type": "cash"}]
        return _rows_from_ai(items), "Mock read: 4 holdings."
    key = screenshot_key()
    if not key:
        raise RuntimeError("Screenshot reading isn't switched on yet (no API key set).")
    import anthropic
    content = []
    for data in images[:6]:
        mt, b64 = _prep_image(data)
        content.append({"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}})
    content.append({"type": "text", "text": PROMPT})
    client = anthropic.Anthropic(api_key=key)
    msg = client.messages.create(model=SCREENSHOT_MODEL, max_tokens=4000,
                                 messages=[{"role": "user", "content": content}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise RuntimeError("Couldn't read holdings from that screenshot. Try a clearer or closer screenshot.")
    items = json.loads(m.group(0)).get("holdings", [])
    df = _rows_from_ai(items)
    return df, f"Read {len(df)} holding{'s' if len(df) != 1 else ''} from {len(images[:6])} screenshot{'s' if len(images) > 1 else ''}."
