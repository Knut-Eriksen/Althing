# Althing guide

Run all commands from the project folder: `.env` and the databases are read from there.

## How it works

- Each agent gets the same brief: prices, filed financials and news for 23 large US stocks.
- They write an opening view, debate once, and vote. A trade needs 3 of 4 votes. A chairman sizes or blocks it.
- The limits are checked in code after the vote (`backend/rules.py`).
- The portfolio starts fully in a global index fund (VT). Buying a stock sells some of it, and selling a stock buys it back. The score is the return against just holding VT, after costs.

## Was the council worth it?

The Council page also shows how each agent would have done alone, trading only its own proposals under the same limits and costs. It's worked out from what the meetings already saved, so it costs no Claude money. It's an estimate: trades fill at the closing prices the meeting used, and the agents saw the council's holdings, not their own.

## Code

- `backend/althing.py`: today's meeting, from start to finish
- `backend/council.py`: prompts, rounds, votes and the calls to Claude
- `backend/rules.py`: the watchlist and the limits
- `backend/market.py`: prices, news and financials
- `backend/broker.py`: Alpaca paper accounts and orders
- `backend/store.py`: the database
- `backend/viewer.py`, `pages.py`, `history.py`: the website
- `backend/backtest.py`: replays a past period
- `backend/schedule.py`: starts the meeting on weekdays
- `web/`: CSS, JavaScript, icons and faces
- `tests/`: the tests

## First day

Both Alpaca paper accounts start as cash. The first run holds no meeting: both buy VT with all their cash, and the council meets from the next trading day.

Alpaca is the record for equity, cash and positions. It charges no costs, so the after-costs score only exists in `althing.db`. Don't reset the paper accounts mid-test. If you start over, delete `althing.db` too.

## Backtest

```sh
.venv/bin/python backend/backtest.py 2026-07-01 2026-09-30 dev.db
```

This needs the same keys and costs a little Claude money. It replaces the database you name.

Haiku 5.5's training data ends in June 2026, so only later days count. Company names, tickers and dates are hidden ("CO_C", "Day 12"), and financials only include quarters that ended 45 or more days before the meeting. Keep one period aside and judge changes on it once.

## Docker

`compose.yaml` runs two containers: the website on port 8080, and the meeting Monday to Friday at 08:00 New York time. US holidays are skipped, it won't meet twice a day, and a missed run isn't caught up. The project folder is mounted into both, so `althing.db` and `.env` stay next to the code.

```sh
docker compose up -d --build
docker compose logs -f meeting     # next meeting time, and watch a meeting
```

The website has no login. Keep it on your own network or VPN, or put a login in front of it, such as Cloudflare Access. Never forward port 8080 on the router.

## Deploy

A push to `production` rebuilds and restarts it on a Raspberry Pi, set up with [pi-deploy](https://github.com/Knut-Eriksen/pi-deploy). Don't edit tracked files on the Pi. A push during a meeting waits for the meeting to finish.

## Database

`althing.db` holds all the history, so copy it somewhere else regularly, and before changing the layout. Adding a column is fine. Renaming or removing one breaks the old days on the website.

Changing prompts or rules mid-test mixes two councils in one score. Test on a backtest first, and put the date in the commit message.

## Faces

Put a picture per agent in `web/faces/` named `value`, `numbers`, `optimist`, `skeptic` or `chairman` (`.jpg`, `.png` or `.webp`), and set the names in `backend/pages.py` (`NAMES`). Without a picture the site shows initials.
