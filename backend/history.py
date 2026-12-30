"""What the website reads from the database: days, returns, holdings and how trades did. Never writes."""
import json

from rules import COST_PER_TRADE, INDEX_ETF, WATCHLIST, after_trades, apply_rules

HORIZON = 20  # trading days used to judge whether a pick beat the index


def real(t):
    """Backtests hide tickers as CO_A.. / INDEX, in WATCHLIST order (see backtest.ALIAS)."""
    t = t.upper().strip()
    if t == "INDEX":
        return INDEX_ETF
    if len(t) == 4 and t.startswith("CO_") and 0 <= ord(t[3]) - 65 < len(WATCHLIST):
        return WATCHLIST[ord(t[3]) - 65]
    return t


def load_days(con):
    """Days oldest first. positions/prices only exist in databases written by the newer engine."""
    extra = "positions" in {r[1] for r in con.execute("PRAGMA table_info(days)")}
    cols = "day, althing_equity, bench_equity, summary" + (", positions, prices" if extra else "")
    out = []
    for r in con.execute(f"SELECT {cols} FROM days ORDER BY day"):
        out.append({"day": r[0], "a": r[1], "b": r[2], "summary": r[3],
                    "pos": json.loads(r[4] or "{}") if extra else None, "prices": json.loads(r[5] or "{}") if extra else {}})
    return out


def returns(con, days):
    """Total return after costs per day for Althing (a) and the index (b)."""
    costs = dict(con.execute("SELECT day, SUM(cost) FROM trades GROUP BY day"))
    a0, b0 = days[0]["a"], days[0]["b"]
    bench_cost, cum, out = b0 * COST_PER_TRADE, 0, {"days": [], "a": [], "b": [], "cost": 0}
    for d in days:
        cum += costs.get(d["day"]) or 0
        out["days"].append(d["day"])
        out["a"].append(round((d["a"] - cum) / a0 * 100 - 100, 3))
        out["b"].append(round((d["b"] - bench_cost) / b0 * 100 - 100, 3))
    out["cost"] = cum
    return out


def solos(con, days):
    """{agent: total return after costs per day} if each agent's own proposals had been traded without a debate, a vote
    or a chairman. Same start, limits and costs as the council. {} for databases without prices.
    An estimate: trades fill at the closes the meeting used, and the agents saw the council's holdings, not their own."""
    if not any(d["prices"] for d in days):
        return {}
    proposals = {}
    for day, agent, content in con.execute("SELECT day, agent, content FROM messages WHERE round='opening' ORDER BY rowid"):
        proposals.setdefault(agent, {})[day] = json.loads(content)["proposals"]
    start = days[0]["b"]
    out = {}
    for agent, by_day in proposals.items():
        pos, cash, cost, last, line = {INDEX_ETF: start}, 0, start * COST_PER_TRADE, {}, []
        for i, d in enumerate(days):
            # ponytail: a stock split between two live meetings would look like a crash; adjust saved prices if one happens
            for t in pos:
                if t == INDEX_ETF:  # the benchmark holds only the index, and the first live day has no prices
                    pos[t] *= d["b"] / days[i - 1]["b"] if i else 1
                elif d["prices"].get(t):
                    pos[t] *= d["prices"][t] / last[t]
            last.update(d["prices"])
            equity = cash + sum(pos.values())
            trades = [{**p, "ticker": real(p["ticker"])} for p in by_day.get(d["day"], [])]
            ok, _ = apply_rules([t for t in trades if last.get(t["ticker"])], equity, cash, pos)
            cost += sum(t["notional"] for t in ok) * COST_PER_TRADE
            cash += sum(t["notional"] if t["action"] == "sell" else -t["notional"] for t in ok)
            pos = after_trades(pos, ok)
            line.append(round((equity - cost) / start * 100 - 100, 3))
        out[agent] = line
    return out


def excess(days, i, ticker, horizon=HORIZON):
    """Stock return minus index return from day i to i+horizon (or the latest day), None if unknown or too soon."""
    k = min(i + horizon, len(days) - 1)
    p0, p1 = days[i]["prices"], days[k]["prices"]
    if k - i < 5 or not all(x.get(t) for x in (p0, p1) for t in (ticker, INDEX_ETF)):
        return None
    return (p1[ticker] / p0[ticker] - p1[INDEX_ETF] / p0[INDEX_ETF]) * 100


def is_auto(reason):
    return reason.startswith(("pays for buy", "money from sales", "start:"))


def live_day(con):
    row = con.execute("SELECT DISTINCT day FROM messages WHERE day NOT IN (SELECT day FROM days) ORDER BY day DESC").fetchone()
    return row[0] if row else None


def status_text(con):
    row = con.execute("SELECT text FROM status").fetchone()
    return row[0] if row else None


def holdings_rows(days):
    if not days or days[-1]["pos"] is None:
        return []
    pos, total = days[-1]["pos"], sum(days[-1]["pos"].values()) or 1
    rows = []
    for t, v in sorted(pos.items(), key=lambda kv: -kv[1]):
        i = len(days) - 1
        while i > 0 and (days[i - 1]["pos"] or {}).get(t):
            i -= 1  # first day of the current holding
        rows.append({"t": t, "v": v, "w": v / total * 100, "held": len(days) - i,
                     "vs": None if t == INDEX_ETF else excess(days, i, t, horizon=len(days))})
    return rows


def council_trades(con, days):
    index = {d["day"]: i for i, d in enumerate(days)}
    out = []
    for day, action, ticker, notional, status, reason in con.execute(
            "SELECT day, action, ticker, notional, status, reason FROM trades ORDER BY day DESC, rowid"):
        if is_auto(reason or ""):
            continue
        since = None
        if notional and day in index and ticker != INDEX_ETF:
            x = excess(days, index[day], ticker, horizon=len(days))
            since = None if x is None else (x if action == "buy" else -x)
        out.append({"day": day, "action": action, "ticker": ticker, "n": notional, "status": status, "reason": reason, "since": since})
    return out
