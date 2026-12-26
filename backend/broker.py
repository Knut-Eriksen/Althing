"""Accounts and orders on Alpaca paper trading."""
import urllib.error

from market import alpaca_headers, http
from rules import INDEX_ETF

ALPACA = "https://paper-api.alpaca.markets/v2"  # paper only: no live URL anywhere in this code


def alpaca(path, method="GET", body=None, prefix="ALPACA"):
    return http(f"{ALPACA}/{path}", method, alpaca_headers(prefix), body)


def account(prefix="ALPACA"):
    """(equity, cash, {ticker: market value}, {ticker: gain % since bought})"""
    acct, pos = alpaca("account", prefix=prefix), alpaca("positions", prefix=prefix)
    return (float(acct["equity"]), float(acct["cash"]), {p["symbol"]: float(p["market_value"]) for p in pos},
            {p["symbol"]: float(p["unrealized_plpc"]) * 100 for p in pos})


def place(t):
    try:
        if t["close"]:
            o = alpaca(f"positions/{t['ticker']}", "DELETE")
        else:
            o = alpaca("orders", "POST", {"symbol": t["ticker"], "side": t["action"], "type": "market",
                                          "time_in_force": "day", "notional": f"{t['notional']:.2f}"})
        return o["status"], o["id"]
    except urllib.error.HTTPError as e:  # log the failure instead of losing the rest of the meeting
        return f"failed: {e.code} {e.read().decode()[:200]}", None


def benchmark_equity():
    """Second paper account: buys the index ETF once with all its cash, then never trades."""
    equity, cash, positions, _ = account("ALPACA_BENCH")
    if not positions and cash > 1:
        alpaca("orders", "POST", {"symbol": INDEX_ETF, "side": "buy", "type": "market", "time_in_force": "day",
                                  "notional": f"{cash - 1:.2f}"}, prefix="ALPACA_BENCH")
    return equity
