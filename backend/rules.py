"""The limits, enforced in code after the vote so no agent can break them."""
# ponytail: ~25 tickers max: Finnhub free tier is 60 calls/minute (2 per ticker live) and the backtest has 26 letters
WATCHLIST = ["AAPL", "MSFT", "NVDA", "AVGO", "AMZN", "GOOGL", "META", "NFLX", "TSLA",  # tech and growth
             "JPM", "V",                       # financials
             "LLY", "JNJ", "UNH",              # health care
             "PG", "KO", "WMT", "COST",        # consumer staples
             "HD", "MCD",                      # consumer spending
             "XOM", "CAT", "NEE",              # energy, industry, utilities
             "VT"]                             # global index ETF
INDEX_ETF = "VT"  # global index ETF: on the watchlist and the benchmark's only holding
MAX_POSITION, MAX_TRADES, VOTES_NEEDED = 0.20, 3, 3  # MAX_POSITION doesn't apply to the index ETF
COST_PER_TRADE = 0.001  # counted on every trade for spreads + NOK conversion


def apply_rules(trades, equity, cash, positions):
    """Enforce the plan's limits. positions = {ticker: market value}.
    Stays fully invested: buys are paid from cash, then by selling the index ETF, and money from selling a stock
    goes back into the index ETF. The council can't trade the index itself: that would be a cash bet, and in
    practice it voted for redundant "funding" sells that left money idle. These automatic index legs don't count toward MAX_TRADES but do cost money.
    Returns (approved with 'notional' and 'close', rejected with 'why')."""
    positions, approved, rejected = dict(positions), [], []

    def sell(tk, notional, t):
        held = positions.get(tk, 0)
        close = notional >= held * 0.98 or held - notional < 0.01 * equity  # no leftover crumbs under 1%
        notional = held if close else notional
        positions[tk] = 0 if close else held - notional
        approved.append({**t, "notional": round(notional, 2), "close": close})
        return notional

    keys = {(t["action"], t["ticker"]) for t in trades}
    ok = []
    for t in trades:
        why = ("not on the watchlist" if t["ticker"] not in WATCHLIST else
               "the index is only traded automatically" if t["ticker"] == INDEX_ETF else
               "long only" if t["action"] not in ("buy", "sell") else
               "conflicting buy and sell" if (("sell" if t["action"] == "buy" else "buy"), t["ticker"]) in keys else
               "size must be positive" if t["action"] == "buy" and not t["size"] > 0 else
               f"max {MAX_TRADES} trades per meeting" if len(ok) >= MAX_TRADES else None)
        (rejected.append({**t, "why": why}) if why else ok.append(t))
    proceeds = 0  # money from selling stocks, goes back into the index
    for t in sorted(ok, key=lambda t: t["action"] != "sell"):  # sells first, they free cash for buys
        want, tk = (t["size"] if t["size"] > 0 else 1) * equity, t["ticker"]  # a sell sized 0 sells it all
        if t["action"] == "sell":
            if positions.get(tk, 0) <= 0:
                rejected.append({**t, "why": "not held (long only)"})
                continue
            n = sell(tk, min(want, positions[tk]), t)
            cash += n
            proceeds += n if tk != INDEX_ETF else 0
        else:
            cap = equity if tk == INDEX_ETF else MAX_POSITION * equity
            want = min(want, cap - positions.get(tk, 0))
            from_index = 0 if tk == INDEX_ETF else min(max(want - cash, 0), positions.get(INDEX_ETF, 0))
            from_index = from_index if from_index >= 1 else 0
            notional = min(want, cash + from_index)
            if notional < 1:
                rejected.append({**t, "why": f"would break the {MAX_POSITION:.0%} position limit or no money left"})
                continue
            if from_index:
                cash += sell(INDEX_ETF, from_index, {"action": "sell", "ticker": INDEX_ETF, "size": 0,
                                                     "reason": f"pays for buy {tk}"})
            positions[tk] = positions.get(tk, 0) + notional
            cash -= notional
            approved.append({**t, "notional": round(notional, 2), "close": False})
    reinvest = min(proceeds, cash)
    if reinvest >= 1:
        positions[INDEX_ETF] = positions.get(INDEX_ETF, 0) + reinvest
        approved.append({"action": "buy", "ticker": INDEX_ETF, "size": 0, "reason": "money from sales back into the index",
                         "notional": round(reinvest, 2), "close": False})
    return approved, rejected


def after_trades(positions, approved):
    """Holdings {ticker: $} once the approved trades are done, valued at the prices they were sized with."""
    pos = dict(positions)
    for t in approved:
        pos[t["ticker"]] = 0 if t["close"] else pos.get(t["ticker"], 0) + (t["notional"] if t["action"] == "buy" else -t["notional"])
    return {k: round(v, 2) for k, v in pos.items() if v >= 1}
