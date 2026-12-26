"""The SQLite database: days, messages, votes, trades and the status line."""
import json
import sqlite3

from rules import COST_PER_TRADE

PRICE_IN, PRICE_OUT = 0.10, 0.50  # $ per million tokens, Haiku 5.5 with prompts under 100k tokens


def db(path):
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS days (day TEXT PRIMARY KEY, althing_equity REAL, bench_equity REAL,
        cash REAL, brief TEXT, summary TEXT);
    CREATE TABLE IF NOT EXISTS messages (day TEXT, round TEXT, agent TEXT, content TEXT,
        in_tokens INT, out_tokens INT);
    CREATE TABLE IF NOT EXISTS votes (day TEXT, agent TEXT, candidate TEXT, vote TEXT);
    CREATE TABLE IF NOT EXISTS trades (day TEXT, action TEXT, ticker TEXT, notional REAL, cost REAL,
        status TEXT, reason TEXT, order_id TEXT);
    CREATE TABLE IF NOT EXISTS status (id INT PRIMARY KEY, text TEXT);
    """)
    for col in ("positions", "prices"):  # added later: holdings and prices per day, as JSON
        try:
            con.execute(f"ALTER TABLE days ADD COLUMN {col} TEXT")
        except sqlite3.OperationalError:
            pass  # already there
    return con


def cost_usd(in_tokens, out_tokens):
    return (in_tokens * PRICE_IN + out_tokens * PRICE_OUT) / 1e6


def days_held(con, ticker):
    """Trading days the current position in ticker has been held, from the daily holdings snapshots."""
    n = 0
    for (pos,) in con.execute("SELECT positions FROM days ORDER BY day DESC"):
        if not pos or not json.loads(pos).get(ticker):
            break
        n += 1
    return n


def days_since_buy(con, ticker):
    """Trading days since the council last bought ticker (0 if never)."""
    last = con.execute("SELECT max(day) FROM trades WHERE ticker = ? AND action = 'buy' AND status NOT LIKE "
                       "'rejected%'", (ticker,)).fetchone()[0]
    return con.execute("SELECT count(*) FROM days WHERE day >= ?", (last,)).fetchone()[0] if last else 0


def set_status(con, text):
    """One line the viewer shows while something runs (e.g. backtest progress). None clears it."""
    con.execute("DELETE FROM status")
    if text:
        con.execute("INSERT INTO status VALUES (1, ?)", (text,))
    con.commit()


def save_message(con, day, rnd, agent, content, usage):
    """Saved as soon as it arrives, so the viewer can follow a meeting live."""
    con.execute("INSERT INTO messages VALUES (?,?,?,?,?,?)", (day, rnd, agent, json.dumps(content), *usage))
    for v in content["votes"] if rnd == "debate" else []:
        con.execute("INSERT INTO votes VALUES (?,?,?,?)", (day, agent, v["candidate"], v["vote"]))
    con.commit()


def save_day(con, day, summary_text, approved, rejected, statuses, equity, bench, cash, brief,
             positions=None, prices=None):
    """positions = holdings after today's trades {ticker: $}, prices = the closes the meeting used."""
    for t, (status, order_id) in zip(approved, statuses):
        con.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?)", (day, t["action"], t["ticker"], t["notional"],
                    round(t["notional"] * COST_PER_TRADE, 2), status, t["reason"], order_id))
    for t in rejected:
        con.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?)",
                    (day, t["action"], t["ticker"], 0, 0, "rejected: " + t["why"], t.get("reason", ""), None))
    con.execute("INSERT OR REPLACE INTO days (day, althing_equity, bench_equity, cash, brief, summary, positions, prices) "
                "VALUES (?,?,?,?,?,?,?,?)", (day, equity, bench, cash, brief, summary_text,
                                             json.dumps(positions or {}), json.dumps(prices or {})))
    con.commit()
