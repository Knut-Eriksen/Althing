# Althing

Four AI agents read the news before each US trading day, debate, and vote on stock trades. They trade fake money, and are judged on whether they beat simply holding a global index fund.

![The website, shown with made-up demo returns](docs/overview.png)
<p align="center"><sub><b>Demo data.</b> The returns in this screenshot are made up to show the layout. They are not real or backtested results.</sub></p>

<table>
  <tr>
    <td width="50%"><img src="docs/meeting.png" alt="A meeting replayed around the council table"></td>
    <td width="50%"><img src="docs/council.png" alt="Each agent's track record"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Meetings</b>: every debate replayed around the table</sub></td>
    <td align="center"><sub><b>Council</b>: each agent's track record</sub></td>
  </tr>
</table>

<p align="center"><sub>The agents are AI. The people shown are not involved.</sub></p>

## Try it

You need Python 3.12 or newer. Run everything from this folder.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python backend/althing.py --dry        # a made-up meeting: no keys, no orders
.venv/bin/python backend/viewer.py dry.db        # then open http://localhost:8080
```

## Run it for real

This uses an Anthropic key (costs a little per meeting), a Finnhub key and two Alpaca paper trading accounts.

```sh
cp env.example .env                              # fill in your keys
.venv/bin/python backend/althing.py              # today's meeting, sends paper orders
.venv/bin/python backend/viewer.py althing.db
```

`docker compose up -d --build` runs the website and a meeting every weekday. The website has no login, so don't open port 8080 to the internet.

Tests: `.venv/bin/python tests/test_althing.py`

More in [the guide](docs/GUIDE.md) and [the original plan](docs/plan.md).

A hobby project, not financial advice.
