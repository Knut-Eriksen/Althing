"""Prices, news and filed financials from Alpaca and Finnhub, and the brief the agents read."""
import json
import os
import statistics
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from rules import INDEX_ETF, WATCHLIST

FILING_LAG_DAYS = 45  # a quarter's figures count as known this long after the quarter ends (10-Q deadline)
ONE_OFF_GAP = 15  # points between net and operating margin that flag a quarter as distorted by one-off items
ALPACA_DATA = "https://data.alpaca.markets/v2"
FINNHUB = "https://finnhub.io/api/v1"
NY = ZoneInfo("America/New_York")


def http(url, method="GET", headers=None, body=None):
    req = urllib.request.Request(url, method=method, headers=headers or {},
                                 data=None if body is None else json.dumps(body).encode())
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def finnhub(path):
    return http(f"{FINNHUB}/{path}", headers={"X-Finnhub-Token": os.environ["FINNHUB_API_KEY"]})


def alpaca_headers(prefix="ALPACA"):
    return {"APCA-API-KEY-ID": os.environ[f"{prefix}_KEY"], "APCA-API-SECRET-KEY": os.environ[f"{prefix}_SECRET"]}


def daily_bars(start, end):
    """{ticker: [(date, open, close), ...]} from Alpaca market data."""
    # ponytail: IEX feed is free and fine for daily bars; switch to feed=sip with a paid data plan
    out, token = {}, ""
    while True:
        r = http(f"{ALPACA_DATA}/stocks/bars?symbols={','.join(WATCHLIST)}&timeframe=1Day&start={start}"
                 f"&end={end}&feed=iex&adjustment=all&limit=10000{token}", headers=alpaca_headers())
        for sym, bars in (r.get("bars") or {}).items():
            out.setdefault(sym, []).extend((b["t"][:10], b["o"], b["c"]) for b in bars)
        if not r.get("next_page_token"):
            return out
        token = "&page_token=" + r["next_page_token"]


def news(ticker, start, end):
    """[(date, headline, summary)] newest first."""
    items = finnhub(f"company-news?symbol={ticker}&from={start}&to={end}") or []
    return [(datetime.fromtimestamp(n["datetime"], NY).date().isoformat(), n["headline"], n.get("summary", ""))
            for n in sorted(items, key=lambda n: -n["datetime"])]


def quarterly_series(ticker):
    """Finnhub's quarterly figures per metric: {name: [{'period': 'YYYY-MM-DD', 'v': x}, ...]}."""
    return ((finnhub(f"stock/metric?symbol={ticker}&metric=all") or {}).get("series") or {}).get("quarterly") or {}


def fundamentals(series, day, price):
    """Point-in-time figures: only quarters that ended FILING_LAG_DAYS before `day`, so a backtest can't peek,
    and P/E from the day's own price. Same code live and in backtests."""
    cutoff = (date.fromisoformat(str(day)) - timedelta(days=FILING_LAG_DAYS)).isoformat()

    def known(name, n=1):
        vals = sorted((x for x in series.get(name) or [] if x["period"] <= cutoff and x.get("v") is not None),
                      key=lambda x: x["period"], reverse=True)
        return [x["v"] for x in vals[:n]]
    out = {}
    eps = known("eps", 4)
    if len(eps) == 4:
        out["P/E"] = round(price / sum(eps), 1) if sum(eps) > 0 else "loss"
    sales = known("salesPerShare", 5)
    if len(sales) == 5 and sales[4] > 0:
        out["revenue growth %"] = round((sales[0] / sales[4] - 1) * 100, 1)
    for name, label, scale in (("operatingMargin", "operating margin %", 100), ("netMargin", "net margin %", 100),
                               ("fcfMargin", "FCF margin %", 100), ("roeTTM", "ROE %", 100),
                               ("totalDebtToEquity", "debt/equity", 1)):
        v = known(name)
        if v:
            out[label] = round(v[0] * scale, 1 if scale > 1 else 2)
    # A real standout quarter shows in the business (operating margin). Profit far from it means one-off items,
    # e.g. Google's June 2026 quarter: 34% operating margin, 94% net margin from gains on its stakes.
    # Compared with the company's own usual gap (interest and tax make it about -15 points every quarter at
    # McDonald's), over the last 4 quarters, since P/E adds up 4 quarters and carries an odd one for a year.
    op, net = known("operatingMargin", 8), known("netMargin", 8)
    gaps = [(n - o) * 100 for o, n in zip(op, net)]
    usual = statistics.median(gaps) if gaps else 0
    gaps = [g - usual for g in gaps[:4]]
    odd = next((g for g in gaps if abs(g) > ONE_OFF_GAP), None)
    if odd is not None:
        which = "the latest quarter" if abs(gaps[0]) > ONE_OFF_GAP else "one of the last 4 quarters"
        out["NOTE:"] = (f"in {which} profit included large one-off {'gains' if odd > 0 else 'losses'} outside the "
                        f"business, so P/E looks {'cheaper' if odd > 0 else 'more expensive'} than the business is")
    return out


def stock_lines(name, closes, news_items, extra, n0):
    """Text block for one stock. Returns (text, next news id)."""
    p = closes[-1]
    chg = lambda d: f"{(p / closes[-1 - d] - 1) * 100:+.1f}%" if len(closes) > d else "n/a"
    facts = "  ".join(f"{k} {v}" for k, v in extra.items())
    lines = [f"{name}: price {p:.2f}  5-day {chg(5)}  30-day {chg(21)}  {facts}".rstrip()]
    for headline, summary in news_items[:3]:  # ponytail: 3 headlines per stock keeps prompts tiny
        lines.append(f"  N{n0}: {headline} — {summary[:200]}")
        n0 += 1
    return "\n".join(lines), n0


def portfolio_line(equity, cash, positions, held=None):
    """held = {ticker: (trading days held, gain % since bought, trading days since the last buy)}."""
    def one(t, v):
        extra = ""
        if held and t in held:
            days, gain, last = held[t]
            again = f", last bought {last} day{'s' if last != 1 else ''} ago" if 0 < last < days else ""
            extra = f" (held {days} days{again}, {gain:+.1f}%)"
        return f"{t} {v / equity * 100:.1f}%{extra}"
    holdings = ", ".join(one(t, v) for t, v in sorted(positions.items())) or "none"
    return f"Portfolio: equity ${equity:,.0f}, cash {cash / equity * 100:.1f}%. Holdings: {holdings}."


def live_brief(today, equity, cash, positions, held):
    bars = daily_bars(today - timedelta(days=45), today - timedelta(days=1))
    blocks, n = [portfolio_line(equity, cash, positions, held)], 1
    for t in WATCHLIST:
        closes = [c for _, _, c in bars.get(t, [])]
        if not closes:
            continue
        facts = fundamentals(quarterly_series(t), today, closes[-1]) if t != INDEX_ETF else {}
        text, n = stock_lines(t, closes, [(h, s) for _, h, s in news(t, today - timedelta(days=3), today)], facts, n)
        blocks.append(text)
    return "\n\n".join(blocks), {t: bars[t][-1][2] for t in bars}
