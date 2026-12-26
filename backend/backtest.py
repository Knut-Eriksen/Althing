"""Replay July–November 2026 (after Haiku 5.5's training cutoff) one day at a time, writes backtest.db.
Each meeting is saved message by message, so the viewer shows it live, and the agents see their holdings.

Run: python backend/backtest.py [start] [end] [db]    default 2026-07-01 to yesterday, backtest.db
Company names, tickers and dates are hidden from the agents ("CO_A", "Day 12") to make peeking harder.
"""
import os
import re
import string
import sys
import time
from datetime import date, timedelta

from althing import load_env
from broker import alpaca
from council import claude_ask, meeting, summary
from market import daily_bars, finnhub, fundamentals, news, portfolio_line, quarterly_series, stock_lines
from rules import INDEX_ETF, WATCHLIST, apply_rules
from store import cost_usd, db, save_day, save_message, set_status

ALIAS = {t: ("INDEX" if t == INDEX_ETF else f"CO_{string.ascii_uppercase[i]}") for i, t in enumerate(WATCHLIST)}
REAL = {v: k for k, v in ALIAS.items()}
MONTHS = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"


def anonymizer(names):
    """names = {ticker: company name}. Returns a function that hides names, tickers and dates in text."""
    # ponytail: product names (iPhone, Azure) still leak; add an alias list per ticker if results look too good
    subs = []
    for t in WATCHLIST:
        name = names.get(t) or ""
        words = re.sub(r"[,.]|\b(The|Inc|Corp|Corporation|Co|Ltd|Class [A-C]|Company|Holdings|Platforms)\b", "", name).split()
        for w in {x for x in (name, " ".join(words), words[0] if words else "") if len(x) >= 3}:
            subs.append((re.compile(rf"\b{re.escape(w)}\b", re.I), ALIAS[t]))
        subs.append((re.compile(rf"\b{t}\b"), ALIAS[t]))
    subs += [(re.compile(rf"\b{MONTHS}\s+\d{{1,2}}(st|nd|rd|th)?(,?\s+20\d\d)?", re.I), "[date]"),
             (re.compile(r"\b20\d\d\b"), "[year]"), (re.compile(r"\bGoogle\b", re.I), ALIAS.get("GOOGL", ""))]

    def anon(text):
        for pattern, repl in subs:
            text = pattern.sub(repl, text)
        return text
    return anon


def news_by_ticker(start, end):
    out = {}
    for t in WATCHLIST:
        items, d = [], start
        while d <= end:  # monthly chunks, Finnhub caps how many items one call returns
            items += news(t, d, min(d + timedelta(days=30), end))
            d += timedelta(days=31)
            time.sleep(1.1)  # free tier: 60 calls/minute
        out[t] = items
    return out


def main():
    load_env()
    start = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date(2026, 7, 1)
    end = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today() - timedelta(days=1)
    path = sys.argv[3] if len(sys.argv) > 3 else "backtest.db"
    if os.path.exists(path):
        os.remove(path)  # each run starts fresh
    con = db(path)
    set_status(con, "Backtest: fetching prices and news")
    days = [d["date"] for d in alpaca(f"calendar?start={start}&end={end}")]
    bars = daily_bars(start - timedelta(days=45), end)
    bars = {t: {d: (o, c) for d, o, c in b} for t, b in bars.items()}
    names = {t: (finnhub(f"stock/profile2?symbol={t}") or {}).get("name", "") for t in WATCHLIST}
    anon = anonymizer(names)
    allnews = news_by_ticker(start - timedelta(days=5), end)
    series = {}
    for t in WATCHLIST:
        if t != INDEX_ETF:
            series[t] = quarterly_series(t)  # holds later quarters too; fundamentals() only uses filed ones
            time.sleep(1.1)
    ask = lambda system, user, schema: claude_ask(anon(system), anon(user), schema)  # hides tickers in rules too

    # Both portfolios start fully in the index at the first day's open, like the live setup.
    open0 = bars[INDEX_ETF][days[0]][0]
    shares, cash, bench_shares = {INDEX_ETF: 100_000 / open0}, 0.0, 100_000 / open0
    cost, bought, last = {}, {}, {}  # $ paid into each stock still held, day index first bought, last bought
    start_trade = [{"action": "buy", "ticker": INDEX_ETF, "notional": 100_000.0, "close": False,
                    "reason": "start: fully invested in the index, same as the benchmark"}]

    for i, d in enumerate(days):
        set_status(con, f"Backtest: day {i + 1} of {len(days)}")
        prev = days[i - 1] if i else (date.fromisoformat(d) - timedelta(days=3)).isoformat()
        closes = {t: [c for day, (_, c) in sorted(b.items()) if day < d] for t, b in bars.items()}
        opens = {t: b[d][0] for t, b in bars.items() if d in b}
        # valued at yesterday's close, like the live account before the open; trades fill at today's open
        positions = {t: s * closes[t][-1] for t, s in shares.items() if s > 0}
        equity = cash + sum(positions.values())

        held = {t: (i - bought[t], (v / cost[t] - 1) * 100, i - last[t]) for t, v in positions.items() if t in cost}
        blocks, n = [f"Day {i + 1} of the test.", anon(portfolio_line(equity, cash, positions, held))], 1
        for t in WATCHLIST:
            if closes.get(t):
                items = [(anon(h), anon(s)) for nd, h, s in allnews[t] if prev <= nd < d]
                facts = fundamentals(series[t], d, closes[t][-1]) if t in series else {}
                text, n = stock_lines(ALIAS[t], closes[t], items, facts, n)
                blocks.append(text)
        brief = "\n\n".join(blocks)

        m = meeting(brief, ask, lambda *msg: save_message(con, d, *msg))
        for t in m["trades"] + m["blocked"]:
            t["ticker"] = REAL.get(t["ticker"], t["ticker"])
        approved, rejected = apply_rules([t for t in m["trades"] if t["ticker"] in opens or t["ticker"] not in WATCHLIST],
                                           equity, cash, positions)
        cash_before = cash
        for t in approved:  # fills at the day's open price
            tk, delta = t["ticker"], t["notional"] / opens[t["ticker"]]
            if tk != INDEX_ETF:
                if t["action"] == "buy":
                    cost[tk], bought[tk], last[tk] = cost.get(tk, 0) + t["notional"], bought.get(tk, i), i
                elif t["close"]:
                    cost.pop(tk, None), bought.pop(tk, None)
                else:
                    cost[tk] *= 1 - delta / shares[tk]
            shares[tk] = 0 if t["close"] else shares.get(tk, 0) + (delta if t["action"] == "buy" else -delta)
            cash += t["notional"] if t["action"] == "sell" else -t["notional"]
        approved = (start_trade if i == 0 else []) + approved
        save_day(con, d, summary(m["chair"]), approved, rejected + m["blocked"], [("simulated", None)] * len(approved),
                   equity, bench_shares * closes[INDEX_ETF][-1], cash_before, brief,
                   {t: round(s * closes[t][-1], 2) for t, s in shares.items() if s * closes[t][-1] >= 1},
                   {t: c[-1] for t, c in closes.items() if c})
    set_status(con, None)
    spent = cost_usd(*con.execute("SELECT SUM(in_tokens), SUM(out_tokens) FROM messages").fetchone())
    print(f"done: {len(days)} days in {path}, Claude cost ${spent:.2f}. View with: python backend/viewer.py {path}")


if __name__ == "__main__":
    main()
