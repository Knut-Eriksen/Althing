# Althing – simple plan

Nov 24, 2026 · @Knut

## What Althing is

Althing is a council of four AI agents that meets once every trading day, reads the news, debates, and votes on trades in a small portfolio of US stocks. It runs on Claude Haiku, so it costs well under a dollar a month, and it is judged on one number: does it beat simply holding an index fund, after fees?

It starts with fake money in a paper trading account. Real money comes only if it passes the rule under Testing. Trading at most once a day keeps fees from eating the returns, which is what sank the earlier crypto bot.

## The council

Four agents with different investing styles, so they actually disagree, plus a chairman who runs the meeting. The styles are inspired by famous investors, but the agents don't pretend to be them.

| Agent | Style | Asks before every trade |
| --- | --- | --- |
| Value | Patient, Buffett-style | Is this a good business at a fair price? |
| Numbers | Strict, Graham-style | Do the financials and the margin of safety hold up? |
| Optimist | Growth and tech | Where will this company be in five years? |
| Skeptic | Macro and risk | What could go wrong: rates, politics, hype? |
| Chairman | Neutral, no vote | What did the council agree on, and does it break a rule? |

A trade happens only if at least 3 of the 4 agents vote for it. Otherwise the portfolio stays as it is. The chairman sums up and sizes the trade, and can block anything that breaks the rules at the end of this plan.

## Stack

One Python script on the Raspberry Pi that already runs Draupnir, started by a timed job once every US trading day before the market opens (about 14:00 Oslo time).

| Part | Choice | Cost |
| --- | --- | --- |
| AI models | Claude Haiku 5.5 (`claude-haiku-5-5`) through the Anthropic Python SDK | See Cost |
| Prices and news | Finnhub, already used in Draupnir | Free tier (check its limits) |
| Broker | Alpaca paper trading: fake money, real-time prices, same code works for real money later | Free |
| Storage | SQLite: every view, debate, vote, trade and daily portfolio value | Free |
| Viewer | A small web page to read each day's debate and the scoreboard | Free |

Alpaca's paper accounts are open to anyone globally, with no US residency or brokerage account needed. Keys live in a gitignored `.env`, as in Draupnir.

## Cost

Running Althing on Haiku 5.5 costs about 11 cents a month. Haiku 5.5 charges $0.10 per million input tokens and $0.50 per million output tokens for prompts up to 100,000 tokens, and the Batch API halves that.

| Item | Estimate |
| --- | --- |
| Calls per day | 9 (4 opening views, 4 debate replies, 1 chairman) |
| Tokens per day | about 38,000 in, 3,200 out |
| Cost per day | about $0.005 |
| Cost per month (21 trading days) | about $0.11 |
| Backtest, July to November 2026 (about 105 days) | about $0.60, or $0.30 with the Batch API |

The token counts are estimates, assuming the agents get a short news summary rather than full articles. Even at ten times the estimate it stays near a dollar a month. Keep every prompt under 100,000 tokens, because above that Haiku 5.5's prices are five times higher.

## Testing

**The real-money rule:** Althing gets no real money until it has beaten the index for six months of paper trading, after costs. If it trails, it stays a project, not an investment.

1. **Plumbing test:** made-up news and prices, to check that views, debate, vote, rules and orders all work. Costs nothing.
2. **Backtest, July to November 2026 only:** Haiku 5.5 was trained on data up to June 2026, so it can't know what happened after that. Also hide company names and dates ("Company A, revenue up 20%") to make peeking harder.
3. **Paper trading forward:** at least six months of real trading days with fake money on Alpaca. This is the only fully honest test.

**The scoreboard:** Althing's portfolio against a second paper account that buys one global index ETF on day one and never trades, both with the same starting amount. Track total return, number of trades, and costs. Count 0.1% per trade as a cost even though Alpaca charges no commission, to cover spreads and the NOK conversion you'd pay for real.

Alpaca's paper accounts don't simulate dividends and partly fill about 10% of orders at random, so the two accounts are judged under the same conditions.

## Build order

Nine small steps, each working and tested before the next. Same habits as Draupnir: plan first, small commits, tests for anything that counts money or votes.

1. **Setup:** new repo, `.env` with the keys, SQLite tables for days, views, messages, votes, trades and daily portfolio value.
2. **Data:** fetch prices and news for a fixed watchlist (10 to 20 large US stocks plus one index ETF) and boil the news down to a short summary.
3. **One agent:** a prompt that returns JSON (action, ticker, size, reason). Test it on made-up data.
4. **The council:** four agents, one debate round, the chairman, and vote counting as a pure function with tests.
5. **Rules check:** the limits below, enforced in code with tests, so no model can break them.
6. **Orders:** send the decision to Alpaca paper trading and save the portfolio value every day.
7. **Backtest:** replay July to November 2026 through the Batch API.
8. **Viewer:** a page with each day's debate and the scoreboard against the index.
9. **Go live on paper:** let it run every trading day and review it once a month.

## Rules and risks

The rules are checked in code after the vote, so the agents can argue for anything but can't break them. The numbers are starting values to adjust later.

- **Watchlist only:** agents can only trade tickers on the fixed list.
- **Long only:** no short selling, margin, options or crypto, even though Alpaca allows them.
- **Position limit:** no single stock above 20% of the portfolio, and at least 10% kept in cash.
- **Trade limit:** one meeting a day, at most 3 trades per meeting.
- **Paper key only:** the live trading key never goes into Althing until the real-money rule is passed.
- **Everything logged:** every view, argument, vote and trade is saved and readable.

The main risks:

- **No proven edge.** Language models have no track record of beating the market, so trailing the index is the most likely result. That still counts as an answer.
- **Made-up facts.** An agent may invent news. Only give agents the data you fetched, and ask them to name the news item behind each argument.
- **Peeking in backtests.** A model that has read about a period will trade it too well. Only data after its training cutoff counts.
- **Paper isn't real.** Fills are idealised and real money feels different when it drops 4% in a day.

This plan is a hobby project, not financial advice.
