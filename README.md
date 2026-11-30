# Invest Diva Portfolio Tracker (TCS 3.0)

The next step after the Phase 2, Lesson 5 Updated Allocation tool.

1. The member uploads (or pastes) their **InvestDiva_Phase2_FINAL.txt** results file.
   The tracker reads their name, DISC type, Ability / Willingness / Total Risk Tolerance
   scores, Phase 2 allocation, Monthly Investment Power, Freedom Number and expenses.
   (A Lesson 2 file works too: the tracker rebuilds the allocation from the category
   using the same rules as the Lesson 5 tool.)
2. They type each **ticker and how many shares** they own. Price and research fill in
   from Yahoo Finance. Things without a ticker (HYSA, private equity, an options account)
   get a dollar value instead.
3. The dashboard shows:
   - **Plan vs actual** for the nine TCS asset classes, with Overweight / Underweight /
     On target, the dollars to rebalance, and how to split **next month's Investment
     Power** so the most underweight classes get filled first (no selling needed).
   - **Plan pie vs actual pie**, in the same colors as the allocation tool.
   - **Sector diversification pie** for the whole portfolio, with ETFs split into the
     sectors they hold, plus the sector mix of any single holding.
   - **Risk checks**: largest single stock, largest sector, portfolio beta.
   - **Research** following the coaching checklist (ETF performance and expense ratio,
     stock performance, REIT payout ratio, Moody's rating) with links to the fact
     sheet and Yahoo pages.
   - **Performance vs S&P 500** for their current mix.
   - A downloadable **InvestDiva_Portfolio_Tracker.txt** results file in the same style
     as the other TCS tools.

## How holdings are sorted into asset classes (Auto)
| Detected | Asset class |
|---|---|
| Crypto (BTC-USD etc.) or a bitcoin / ether ETF | Crypto |
| Gold / silver ETF | Gold/Precious Metals |
| Bond or Treasury ETF | Bonds/Treasuries |
| REIT, a fund with "Dividend" in its name, or a stock yielding 3%+ | Dividend Stocks |
| `HYSA` or `CASH` | HYSA |
| Everything else | Stocks/ETFs |

Swing Trading, Options and Private Equity can't be detected from a ticker, so members
pick them in the **Asset class** column. Any row can be overridden the same way.

## Put it online (free, about 10 minutes)
1. Make a free account at https://github.com, then create a new repository
   (for example `tcs-portfolio-tracker`).
2. Click **"uploading an existing file"** and drag in everything from this folder:
   `app.py`, `requirements.txt`, `README.md`, the `.streamlit` folder and the
   `assets` folder. Click **Commit changes**.
   (The `.streamlit` folder holds the teal color theme. On a Mac, press
   Cmd+Shift+. in Finder to see folders that start with a dot.)
3. Go to https://share.streamlit.io, sign in with GitHub, click **Create app**, pick the
   repository and `app.py`, and click **Deploy**. You get a link to share with members.

**Logo:** put your logo as `assets/logo.png` and it shows in the header.

## Where to change things
All at the top of `app.py`:
- `ALLOCS`: the allocation table, copied from the Lesson 5 tool. If you change it there,
  change it here too.
- `get_allocation`: the under-$100k Private Equity rule, copied from the Lesson 5 tool.
- `LIMITS`: max single stock, max sector and beta range per category. These are tracker
  defaults; members can adjust the first two in the sidebar.

## Notes
- Data comes from Yahoo Finance via the free `yfinance` library. It can be delayed or
  occasionally missing; the Research tab links to the fact sheet and Yahoo pages.
- Nothing is stored on the server. Members click **Save my tracker** to download one .zip
  (results + holdings + settings) and upload it under **Load your results** next time.
- Not financial advice.

Run locally: `pip install -r requirements.txt` then `streamlit run app.py`.
Offline test with made-up prices: `PORTFOLIO_MOCK=1 streamlit run app.py`.
