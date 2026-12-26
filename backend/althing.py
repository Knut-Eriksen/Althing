"""Althing: a council of four AI agents that votes on trades once a US trading day.

Run:  python backend/althing.py          (real meeting, Alpaca paper account)
      python backend/althing.py --dry    (plumbing test: made-up data, fake agents, no orders, writes dry.db)
"""
import os
import sys
from datetime import date, datetime

from broker import account, alpaca, benchmark_equity, place
from council import DEBATE, OPENING, claude_ask, meeting, summary
from market import NY, live_brief, portfolio_line, stock_lines
from rules import INDEX_ETF, after_trades, apply_rules
from store import days_held, days_since_buy, db, save_day, save_message


def load_env(path=".env"):
    if os.path.exists(path):
        for line in open(path):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


# ---------- fake data for the plumbing test ----------

def fake_ask(system, user, schema):
    """Deterministic stand-in for Claude: everyone wants NVDA, the chairman oversizes it."""
    if schema is OPENING:
        return {"view": "NVDA news N1 looks strong.", "proposals": [
            {"action": "buy", "ticker": "NVDA", "size": 0.1, "reason": "N1", "news_ids": ["N1"]},
            {"action": "buy", "ticker": "GME", "size": 0.05, "reason": "off-list test", "news_ids": []}]}, (0, 0)
    if schema is DEBATE:
        return {"argument": "Agree with Value on NVDA.", "votes": [
            {"candidate": "buy NVDA", "vote": "yes"}, {"candidate": "buy GME", "vote": "yes"}]}, (0, 0)
    return {"summary": "Council backs NVDA.", "decisions": [
        {"candidate": "buy NVDA", "size": 0.3, "block": False, "reason": "strong agreement"},
        {"candidate": "buy GME", "size": 0.05, "block": False, "reason": "test"}]}, (0, 0)


def fake_brief():
    closes = [100 + i for i in range(30)]
    text, _ = stock_lines("NVDA", closes, [("Chipmaker beats estimates", "Revenue up 20%.")], {"P/E": 40}, 1)
    return portfolio_line(100_000, 0, {INDEX_ETF: 100_000}) + "\n\n" + text


# ---------- main ----------

def main():
    load_env()
    if "--dry" in sys.argv:
        m = meeting(fake_brief(), fake_ask)
        approved, rejected = apply_rules(m["trades"], 100_000, 0, {INDEX_ETF: 100_000})
        for t in approved:
            print(f"ORDER (not sent): {t['action']} {t['ticker']} ${t['notional']:,.2f}")
        for t in rejected + m["blocked"]:
            print(f"REJECTED: {t['action']} {t['ticker']} — {t['why']}")
        con, day = db("dry.db"), date.today().isoformat()
        for rnd in ("opening", "debate"):
            for agent, (content, usage) in m[rnd + "s"].items():
                save_message(con, day, rnd, agent, content, usage)
        if m["chair"]:
            save_message(con, day, "chairman", "Chairman", *m["chair"])
        save_day(con, day, summary(m["chair"]), approved, rejected + m["blocked"],
                 [("dry run", None)] * len(approved), 100_000, 100_000, 0, fake_brief(),
                 after_trades({INDEX_ETF: 100_000}, approved), {"NVDA": 129.0, INDEX_ETF: 100.0})
        return

    today = datetime.now(NY).date()
    if not alpaca(f"calendar?start={today}&end={today}"):
        return print(f"{today}: market closed, no meeting")
    con = db(os.environ.get("ALTHING_DB", "althing.db"))
    if con.execute("SELECT 1 FROM days WHERE day=?", (today.isoformat(),)).fetchone():
        return print(f"{today}: already met today")
    con.execute("DELETE FROM messages WHERE day=?", (today.isoformat(),))  # leftovers from a crashed run
    con.execute("DELETE FROM votes WHERE day=?", (today.isoformat(),))

    equity, cash, positions, gains = account()
    day = today.isoformat()
    if not positions:  # first day: go fully into the index like the benchmark, the council starts tomorrow
        t = {"action": "buy", "ticker": INDEX_ETF, "notional": round(cash - 1, 2), "close": False,
             "reason": "start: fully invested in the index, same as the benchmark"}
        save_day(con, day, "Start: everything into the index, like the benchmark. The council meets from tomorrow.",
                 [t], [], [place(t)], equity, benchmark_equity(), cash, "", {INDEX_ETF: t["notional"]})
        return print(f"{today}: bought the index with all cash, first meeting tomorrow")
    held = {t: (days_held(con, t), gains[t], days_since_buy(con, t)) for t in positions if t != INDEX_ETF}
    brief, prices = live_brief(today, equity, cash, positions, held)
    m = meeting(brief, claude_ask, lambda *msg: save_message(con, day, *msg))
    approved, rejected = apply_rules(m["trades"], equity, cash, positions)
    statuses = [place(t) for t in approved]
    save_day(con, day, summary(m["chair"]), approved, rejected + m["blocked"], statuses,
             equity, benchmark_equity(), cash, brief, after_trades(positions, approved), prices)
    print(f"{today}: {len(approved)} orders, {len(rejected) + len(m['blocked'])} rejected. {summary(m['chair'])}")


if __name__ == "__main__":
    main()
