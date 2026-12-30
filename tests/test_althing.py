"""Checks for the parts that count votes and money. Run: python tests/test_althing.py (or pytest)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from althing import fake_ask, fake_brief
from council import candidates, count_votes, meeting
from rules import apply_rules


def votes(*pairs):
    return {"votes": [{"candidate": c, "vote": v} for c, v in pairs]}


def test_count_votes():
    cands = {"buy NVDA": 0.1, "sell KO": 0.05}
    debates = {"Value": votes(("buy NVDA", "yes"), ("sell KO", "yes")),
               "Numbers": votes(("BUY nvda", "yes"), ("sell KO", "no")),
               "Optimist": votes(("buy NVDA", "yes")),          # missing vote on KO counts as no
               "Skeptic": votes(("buy NVDA", "no"), ("sell KO", "yes"))}
    passed = count_votes(cands, debates)
    assert [c["key"] for c in passed] == ["buy NVDA"] and passed[0]["yes"] == 3


def test_candidates_median_size():
    o = lambda s: {"proposals": [{"action": "buy", "ticker": "nvda ", "size": s}]}
    assert candidates({"a": o(0.1), "b": o(0.3), "c": o(0.2)}) == {"buy NVDA": 0.2}


def test_finalize_matches_echoed_candidate():
    from council import finalize
    chair = {"decisions": [{"candidate": "buy KO — proposed size 4%, 3 yes votes", "size": 0.03, "block": False, "reason": ""},
                           {"candidate": "buy KOF", "size": 0.1, "block": True, "reason": ""}]}
    trades, blocked = finalize([{"key": "buy KO", "size": 0.04, "yes": 3}], chair)
    assert trades[0]["size"] == 0.03 and not blocked


def test_fundamentals_no_peeking():
    from market import fundamentals
    q = lambda vals: [{"period": p, "v": v} for p, v in vals]
    periods = ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"]
    series = {"eps": q(zip(periods, [1, 1, 1, 1, 9])), "salesPerShare": q(zip(periods, [10, 10, 10, 10, 12])),
              "netMargin": q([("2026-03-31", 0.2), ("2026-06-30", 0.9)])}
    # on 2026-07-15 the June quarter isn't filed yet: only the 4 quarters to March count
    f = fundamentals(series, "2026-07-15", 80)
    assert f == {"P/E": 20.0, "net margin %": 20.0}, f
    # by mid-August it is: EPS 1+1+1+9, sales 12 vs 10 a year earlier
    f = fundamentals(series, "2026-08-20", 120)
    assert f["P/E"] == 10.0 and f["revenue growth %"] == 20.0 and f["net margin %"] == 90.0, f
    # net margin 90% with no operating margin given: no comparison, no note
    assert "NOTE:" not in f
    # Google-style quarter: business earns 34%, profit shows 94% -> flagged; a normal quarter isn't
    series["operatingMargin"] = q([("2026-03-31", 0.30), ("2026-06-30", 0.34)])
    f = fundamentals(series, "2026-08-20", 120)
    assert f["operating margin %"] == 34.0 and "one-off gains" in f["NOTE:"] and "latest quarter" in f["NOTE:"], f
    assert "NOTE:" not in fundamentals(series, "2026-07-15", 80)  # 30% vs 20%: within 15 points, no note


def test_one_off_flag_uses_the_companys_usual_gap():
    from market import fundamentals
    periods = ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31"]
    q = lambda vals: [{"period": p, "v": v} for p, v in zip(periods, vals)]
    steady = {"operatingMargin": q([.47, .45, .45, .47, .50]), "netMargin": q([.32, .30, .30, .32, .35])}
    assert "NOTE:" not in fundamentals(steady, "2026-06-01", 100)   # always 15 below: normal interest and tax
    spike = {"operatingMargin": q([.32, .24, .33, .30, .32]), "netMargin": q([.31, .24, .33, .42, .59])}
    assert "one-off gains" in fundamentals(spike, "2026-06-01", 100)["NOTE:"]


def test_after_trades():
    from rules import after_trades
    pos = after_trades({"VT": 100.0, "KO": 50.0}, [
        {"action": "sell", "ticker": "VT", "notional": 30.0, "close": False},
        {"action": "buy", "ticker": "NVDA", "notional": 30.0, "close": False},
        {"action": "sell", "ticker": "KO", "notional": 50.0, "close": True}])
    assert pos == {"VT": 70.0, "NVDA": 30.0}


def test_viewer_scoring():
    import history
    assert history.real("co_c") == "NVDA" and history.real("INDEX") == "VT" and history.real("KO") == "KO"
    days = [{"prices": {"KO": 100 + i, "VT": 100}} for i in range(10)]
    assert round(history.excess(days, 0, "KO"), 6) == 9.0   # KO +9%, index flat, horizon capped at the last day
    assert history.excess(days, 6, "KO") is None             # under 5 days of history: not scored yet


def test_solos_trade_each_agents_own_ideas():
    from history import load_days, solos
    from store import db, save_day, save_message
    con = db(":memory:")
    buy = {"view": "", "proposals": [{"action": "buy", "ticker": "CO_C", "size": 0.5, "reason": "", "news_ids": []}]}
    # the index stands still and NVDA doubles after day 2. Day 1 has no prices, like the first live day.
    for day, prices in (("1", {}), ("2", {"NVDA": 100, "VT": 50}), ("3", {"NVDA": 200, "VT": 50})):
        if day == "2":
            save_message(con, day, "opening", "Optimist", buy, (0, 0))
            save_message(con, day, "opening", "Skeptic", {"view": "", "proposals": []}, (0, 0))
        save_day(con, day, "", [], [], [], 1000, 1000, 0, "", {"VT": 1000}, prices)
    lines = solos(con, load_days(con))
    assert lines["Skeptic"] == [-0.1, -0.1, -0.1]        # only the cost of buying the index, like the benchmark
    # 50% is cut to 20%: $200 of index sold and $200 of NVDA bought cost $0.40 more, then NVDA earns $200
    assert lines["Optimist"] == [-0.1, -0.14, 19.86]
    con.execute("UPDATE days SET prices = NULL")
    assert solos(con, load_days(con)) == {}


def t(action, ticker, size):
    return {"action": action, "ticker": ticker, "size": size, "reason": ""}


def test_portfolio_line_shows_last_buy():
    from market import portfolio_line
    line = portfolio_line(100, 0, {"XOM": 9, "VT": 91}, {"XOM": (64, 0.4, 1)})
    assert "XOM 9.0% (held 64 days, last bought 1 day ago, +0.4%)" in line
    assert "last bought" not in portfolio_line(100, 0, {"XOM": 9}, {"XOM": (64, 0.4, 64)})


def test_rules():
    eq, idx = 100_000, {"VT": 100_000}
    pairs = lambda ok: [(x["action"], x["ticker"], x["notional"]) for x in ok]
    # watchlist, conflicting pair; a buy is paid for by selling the index, capped at 20%
    ok, bad = apply_rules([t("buy", "GME", .1), t("buy", "KO", .1), t("sell", "KO", .1), t("buy", "NVDA", .5)],
                          eq, 0, idx)
    assert pairs(ok) == [("sell", "VT", 20_000), ("buy", "NVDA", 20_000)]
    assert {x["why"] for x in bad} == {"not on the watchlist", "conflicting buy and sell"}
    # cash is used before the index
    ok, _ = apply_rules([t("buy", "AAPL", .1)], eq, 4_000, {"VT": 96_000})
    assert pairs(ok) == [("sell", "VT", 6_000), ("buy", "AAPL", 10_000)]
    # a sell sized 0 (a tiny holding rounded down) sells all of it, the money goes back into the index
    ok, _ = apply_rules([t("sell", "META", 0)], eq, 0, {"VT": 99_600, "META": 400})
    assert pairs(ok) == [("sell", "META", 400), ("buy", "VT", 400)]
    # selling almost all of a holding sells all of it, no 0.4% crumb left behind
    ok, _ = apply_rules([t("sell", "NFLX", .06)], eq, 0, {"VT": 93_600, "NFLX": 6_400})
    assert pairs(ok) == [("sell", "NFLX", 6_400), ("buy", "VT", 6_400)]
    # existing position counts toward the cap
    ok, bad = apply_rules([t("buy", "AAPL", .1)], eq, 0, {"VT": 80_000, "AAPL": 20_000})
    assert not ok and "limit" in bad[0]["why"]
    # the council can't trade the index itself; leftover cash still goes nowhere unexpected
    ok, bad = apply_rules([t("sell", "VT", .1), t("buy", "KO", .05)], eq, 0, idx)
    assert pairs(ok) == [("sell", "VT", 5_000), ("buy", "KO", 5_000)] and bad[0]["why"] == "the index is only traded automatically"
    # selling a stock: near-full sell closes it, money goes back into the index; not held is rejected
    ok, bad = apply_rules([t("sell", "AAPL", .2), t("sell", "PG", .1)], eq, 0, {"VT": 80_200, "AAPL": 19_800})
    assert bad[0]["why"] == "not held (long only)"
    assert ok[0]["close"] and pairs(ok) == [("sell", "AAPL", 19_800), ("buy", "VT", 19_800)]
    # a sell funds a buy directly, nothing left to reinvest
    ok, _ = apply_rules([t("buy", "MSFT", .1), t("sell", "AAPL", .1)], eq, 0, {"VT": 80_000, "AAPL": 20_000})
    assert pairs(ok) == [("sell", "AAPL", 10_000), ("buy", "MSFT", 10_000)]
    # max 3 council trades (index legs don't count), negative size
    ok, bad = apply_rules([t("buy", x, .05) for x in ["AAPL", "MSFT", "NVDA", "AMZN"]] + [t("buy", "KO", -1)],
                          eq, 0, idx)
    assert len([x for x in ok if x["ticker"] != "VT"]) == 3
    assert {x["why"] for x in bad} == {"max 3 trades per meeting", "size must be positive"}


def test_meeting_plumbing():
    m = meeting(fake_brief(), fake_ask)
    assert [c["key"] for c in m["passed"]] == ["buy NVDA", "buy GME"]
    ok, bad = apply_rules(m["trades"], 100_000, 0, {"VT": 100_000})
    assert [(x["ticker"], x["notional"]) for x in ok] == [("VT", 20_000), ("NVDA", 20_000)]  # chairman's 30% → 20%
    assert bad[0]["ticker"] == "GME"


def test_schedule_next_run():
    from datetime import datetime
    from schedule import NY, next_run
    fri_9 = datetime(2026, 11, 27, 9, 0, tzinfo=NY)
    assert next_run(fri_9) == datetime(2026, 11, 30, 8, 0, tzinfo=NY)            # Friday after 08:00 → Monday
    assert next_run(datetime(2026, 11, 26, 7, 59, tzinfo=NY)).day == 26          # before 08:00 → today
    sat = datetime(2026, 3, 7, 12, 0, tzinfo=NY)                                 # DST starts Sun 8 Mar
    assert next_run(sat).hour == 8 and next_run(sat).utcoffset().total_seconds() == -4 * 3600


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("all tests pass")
