"""The website's pages as HTML. The CSS and JavaScript live in web/ and are put into each page.

Faces: put a picture per agent in web/faces/ named value, numbers, optimist, skeptic or chairman (.jpg/.png/.webp)
and set the names shown below. Display only: the agents' prompts don't change.
"""
import json
from html import escape as e
from pathlib import Path

from history import HORIZON, council_trades, excess, holdings_rows, live_day, load_days, real, returns, solos, status_text
from rules import INDEX_ETF, WATCHLIST
from store import cost_usd

NAMES = {"Value": "Charlie Munger", "Numbers": "Bill Gates", "Optimist": "Elon Musk", "Skeptic": "Michael Burry", "Chairman": "Warren Buffett"}
STYLES = {"Value": "patient value", "Numbers": "strict numbers", "Optimist": "growth & tech",
          "Skeptic": "macro & risk", "Chairman": "neutral, no vote"}
ABOUT = {"Value": "Looks for good businesses at fair prices and is happy to wait.",
         "Numbers": "Trusts the financials and wants a margin of safety.",
         "Optimist": "Asks where a company will be in five years.",
         "Skeptic": "Watches rates, politics and hype for what could go wrong.",
         "Chairman": "Runs the meeting, sums up and sizes trades. Can block anything that breaks a rule."}
SEATS = ["Value", "Numbers", "Chairman", "Optimist", "Skeptic"]  # left to right around the table
SOLO_COLORS = {"Value": "s3", "Numbers": "s4", "Optimist": "s5", "Skeptic": "s6"}
NAV = [("/", "Overview"), ("/meetings", "Meetings"), ("/portfolio", "Portfolio"), ("/trades", "Trades"), ("/council", "Council")]
WEB = Path(__file__).parent.parent / "web"
FACES = WEB / "faces"
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}
ICON_V = "2"  # bump when the icons change, so Cloudflare and browsers fetch the new ones

CSS = f"""<meta name=viewport content="width=device-width,initial-scale=1"><meta name=theme-color content="#0b1220">
<link rel=icon href="/icon.svg?v={ICON_V}" type="image/svg+xml"><link rel=apple-touch-icon href="/apple-touch-icon.png?v={ICON_V}">
<style>""" + """
""" + (WEB / "style.css").read_text(encoding="utf-8") + "</style>"


def pct(x, digits=2):
    return '<span class=m>–</span>' if x is None else f'<span class="{"g" if x >= 0 else "b"}">{x:+.{digits}f}%</span>'


def face_file(agent):
    return next((p for p in FACES.glob(agent.lower() + ".*") if p.suffix.lower() in TYPES), None)


def portrait(agent, style=""):
    if face_file(agent):
        return f"<img class=portrait src='/faces/{agent.lower()}' alt='' style='{style}'>"
    return f"<div class=portrait style='{style}'>{e(''.join(w[0] for w in NAMES[agent].split()[:2]).upper())}</div>"


# ---------- pages ----------

def layout(con, path, body):
    live = live_day(con)
    tokens = con.execute("SELECT COALESCE(SUM(in_tokens),0), COALESCE(SUM(out_tokens),0) FROM messages").fetchone()
    tabs = "".join(f"<a class='tab{' on' if (p == path or (p != '/' and path.startswith(p)) or (p == '/meetings' and path.startswith('/day/'))) else ''}' "
                   f"href='{p}'>{label}</a>" for p, label in NAV)
    pill = f"<a class=live href='/day/{live}'>Meeting live</a>" if live else ""
    return (f"<nav><div class=wrap><a class=logo href='/'><i></i>Althing</a>{tabs}{pill}</div></nav>"
            f"<main>{body}</main><footer><div class=wrap><span>Paper trading with fake money · not financial advice</span>"
            f"<span>Claude cost so far ${cost_usd(*tokens):.2f}</span></div></footer>")


def overview(con):
    days, status, live = load_days(con), status_text(con), live_day(con)
    out = ["<div class=wrap><h1>A council of four AI investors</h1><p class=lead>Every trading day before the market opens, "
           "four AI agents with different investing styles read the news, debate and vote. A trade needs 3 of 4 votes. "
           "They are judged on one number: do they beat simply holding the index?</p>"]
    if status:
        out.append(f"<div class=status>⏳ {e(status)}</div>")
    if live:
        out.append(f"<div class=status>🗣 The council is meeting now: <a href='/day/{live}'>watch {live} →</a></div>")
    if len(days) < 2:
        out.append("<div class=card><h2>How it works</h2>" + HOW + "</div>" if not (status or live) else "")
        return "".join(out) + "</div>", bool(status or live)
    r = returns(con, days)
    a, b = r["a"][-1], r["b"][-1]
    n_trades = sum(1 for r in council_trades(con, days) if r["n"])
    out.append(f"<div class=card><div class=vs><div><div class=m>Althing</div><div class=big>{pct(a)}</div></div>"
               f"<div><div class=m>Index</div><div class=big>{pct(b)}</div></div>"
               f"<div><div class=m>{'Ahead' if a >= b else 'Behind'} by</div><div class=big>{abs(a - b):.2f} pts</div></div></div>"
               f"<p class=m>After costs, {days[0]['day']} to {days[-1]['day']} ({len(days)} trading days). "
               f"{n_trades} trade{'s' if n_trades != 1 else ''}, ${r['cost']:,.2f} counted costs.</p>"
               f"<a class=btn href='/day/{days[-1]['day']}'>▶ Watch the latest meeting</a></div>")
    out.append(chart(r["days"], [("Althing", "s1", r["a"]), ("Index (buy and hold)", "s2", r["b"])]))
    last = days[-1]
    holdings = holdings_rows(days)[:6]
    trades = council_trades(con, days)[:6]
    out.append("<div class=grid>"
               f"<div class=card><h2>Latest meeting · {last['day']}</h2><p>{e((last['summary'] or '')[:420])}</p>"
               f"<a href='/day/{last['day']}'>Replay it →</a></div>"
               "<div class=card><h2>Holdings</h2>" + (
                   "".join(f"<div style='display:flex;gap:10px;align-items:center;margin:8px 0'><b style='width:56px'>{e(h['t'])}</b>"
                           f"<div class=bar style='flex:1'><div class='{'ix' if h['t'] == INDEX_ETF else ''}' style='width:{h['w']:.1f}%'></div></div>"
                           f"<span style='width:52px;text-align:right'>{h['w']:.1f}%</span></div>" for h in holdings)
                   if holdings else "<p class=m>Not recorded for this run.</p>") +
               "<a href='/portfolio'>Portfolio →</a></div></div>")
    out.append("<div class=card><h2>Recent council trades</h2>" + trades_table(trades, short=True) +
               "<a href='/trades'>All trades →</a></div>")
    out.append("<div class=card><h2>How it works</h2>" + HOW + "</div></div>")
    return "".join(out), bool(status or live)


HOW = ("<div class=steps><div>Each morning a brief: prices, financials as filed, and the latest news for 23 large US "
       "stocks.</div><div>Four agents write an opening view and propose trades.</div><div>They debate and vote. "
       "3 of 4 yes votes passes a trade.</div><div>The chairman sizes it, code enforces the limits, and the order "
       "goes in before the open.</div></div><p class=m>The portfolio starts fully in the global index (VT). Buying a "
       "stock sells some index; selling a stock buys it back. Doing nothing ties with the index.</p>")


def meetings(con):
    days = {d["day"]: d for d in load_days(con)}
    info = {}
    for day, rnd, content in con.execute("SELECT day, round, content FROM messages ORDER BY rowid"):
        x = info.setdefault(day, {"props": 0, "debate": False})
        if rnd == "opening":
            x["props"] += len(json.loads(content)["proposals"])
        x["debate"] |= rnd == "debate"
    executed = dict(con.execute("SELECT day, COUNT(*) FROM trades WHERE notional > 0 AND reason NOT LIKE 'pays for buy%' "
                                "AND reason NOT LIKE 'money from sales%' AND reason NOT LIKE 'start:%' GROUP BY day"))
    rows = []
    for day in sorted(set(days) | set(info), reverse=True):
        x, d = info.get(day, {"props": 0, "debate": False}), days.get(day)
        chips = ([f"<span class='chip a'>live</span>"] if not d else []) + \
                [f"<span class=chip>{x['props']} proposal{'s' if x['props'] != 1 else ''}</span>"] + \
                (["<span class=chip>debated</span>"] if x["debate"] else []) + \
                ([f"<span class='chip g'>{executed[day]} trade{'s' if executed[day] != 1 else ''}</span>"] if executed.get(day) else [])
        summary = (d["summary"] if d else "In progress…") or ""
        rows.append(f"<tr><td style='white-space:nowrap'><a href='/day/{day}'>{day}</a></td>"
                    f"<td class=l><div class=chips style='margin:0 0 4px'>{''.join(chips)}</div>"
                    f"<span class='m small'>{e(summary[:220])}{'…' if len(summary) > 220 else ''}</span></td></tr>")
    return ("<div class=wrap><h1>Meetings</h1><p class=lead>Every meeting, newest first. Open one to replay the debate.</p>"
            "<div class=card><table><tr><th>Day</th><th class=l>What happened</th></tr>" + "".join(rows) +
            "</table></div></div>"), bool(live_day(con))


def portfolio(con):
    days = load_days(con)
    rows = holdings_rows(days)
    if not rows:
        return "<div class=wrap><h1>Portfolio</h1><p class=m>No holdings recorded yet.</p></div>", False
    stocks = sum(r["w"] for r in rows if r["t"] != INDEX_ETF)
    body = "".join(
        f"<tr><td><b>{e(r['t'])}</b>{' <span class=m>index</span>' if r['t'] == INDEX_ETF else ''}</td>"
        f"<td style='width:30%'><div class=bar><div class='{'ix' if r['t'] == INDEX_ETF else ''}' style='width:{r['w']:.1f}%'></div></div></td>"
        f"<td>{r['w']:.1f}%</td><td class=hide-sm>${r['v']:,.0f}</td><td>{r['held']} d</td><td>{pct(r['vs'], 1)}</td></tr>" for r in rows)
    return (f"<div class=wrap><h1>Portfolio</h1><p class=lead>Holdings after the meeting on {days[-1]['day']}. "
            f"{stocks:.1f}% in stocks the council picked, {100 - stocks:.1f}% in the index.</p>"
            "<div class='card scroll'><table><tr><th>Ticker</th><th></th><th>Weight</th><th class=hide-sm>Value</th>"
            "<th>Held</th><th>vs index since bought</th></tr>" + body + "</table></div></div>"), False


def trades_table(rows, short=False):
    if not rows:
        return "<p class=m>No trades yet.</p>"
    body = "".join(
        f"<tr><td style='white-space:nowrap'><a href='/day/{r['day']}'>{r['day']}</a></td><td class=l style='white-space:nowrap'><b>{e(r['action'])} {e(r['ticker'])}</b></td>"
        f"<td>{'$' + format(r['n'], ',.0f') if r['n'] else ''}</td>"
        f"<td class=l>{'<span class=b>' + e(r['status']) + '</span>' if r['status'].startswith('rejected') else e(r['status'])}</td>"
        f"<td>{pct(r['since'], 1)}</td>" + ("" if short else f"<td class='l m small hide-sm'>{e((r['reason'] or '')[:160])}</td>") + "</tr>"
        for r in rows)
    return ("<div class=scroll><table><tr><th>Day</th><th class=l>Trade</th><th>Amount</th><th class=l>Status</th>"
            "<th title='Buys: the stock minus the index since. Sells: the index minus the stock since.'>Since then vs index</th>"
            + ("" if short else "<th class='l hide-sm'>Why</th>") + "</tr>" + body + "</table></div>")


def trades(con):
    rows = council_trades(con, load_days(con))
    done = [r for r in rows if r["n"]]
    scored = [r["since"] for r in done if r["since"] is not None]
    summary = (f"{len(done)} executed, {len(rows) - len(done)} rejected or blocked. " +
               (f"{sum(x > 0 for x in scored)} of {len(scored)} scored trades beat the index since, by {sum(scored) / len(scored):+.1f} points on average."
                if scored else ""))
    return (f"<div class=wrap><h1>Trades</h1><p class=lead>Every trade the council voted through, and how it has done "
            f"since compared with the index. Automatic index top-ups are left out. {summary}</p>"
            f"<div class=card>{trades_table(rows)}</div></div>"), False


def alone(con, days):
    """The council against each agent on its own: did the debating and voting help?"""
    lines = solos(con, days) if len(days) > 1 else {}
    if not lines:
        return "", {}
    r = returns(con, days)
    beaten = sum(r["a"][-1] > v[-1] for v in lines.values())
    series = [("Althing", "s1", r["a"]), ("Index", "s2", r["b"])] + [(NAMES[a], SOLO_COLORS[a], lines[a]) for a in SOLO_COLORS if a in lines]
    return (f"<div class=card><h2>Was the council worth it?</h2><p style='margin:0'>The council is at {pct(r['a'][-1])} and has done better than "
            f"{beaten} of the {len(lines)} agents would have alone.</p><p class='m small'>Each agent's line trades its own proposals, "
            "with no debate, vote or chairman, but the same limits and costs. It's an estimate: trades fill at the closing prices "
            "the meeting used, and the agents saw the council's holdings, not their own.</p></div>" + chart(r["days"], series)), lines


def council(con):
    days = load_days(con)
    compare, lines = alone(con, days)
    index = {d["day"]: i for i, d in enumerate(days)}
    picks = {a: [] for a in NAMES}
    props = {a: 0 for a in NAMES}
    for day, agent, content in con.execute("SELECT day, agent, content FROM messages WHERE round='opening'"):
        for p in json.loads(content)["proposals"]:
            props[agent] += 1
            if day in index:
                x = excess(days, index[day], real(p["ticker"]))
                if x is not None:
                    picks[agent].append(x if p["action"] == "buy" else -x)
    votes = con.execute("SELECT day, agent, LOWER(TRIM(candidate)), vote FROM votes").fetchall()
    yes = {}
    for day, _, cand, v in votes:
        yes[(day, cand)] = yes.get((day, cand), 0) + (v == "yes")
    chair = [json.loads(c) for (c,) in con.execute("SELECT content FROM messages WHERE round='chairman'")]
    cards = []
    for a in ["Value", "Numbers", "Optimist", "Skeptic", "Chairman"]:
        if a == "Chairman":
            decisions = [d for c in chair for d in c["decisions"]]
            stats = [("Rulings", len(chair)), ("Trades sized", sum(not d["block"] for d in decisions)),
                     ("Blocked", sum(d["block"] for d in decisions))]
        else:
            mine = [(d, c, v) for d, ag, c, v in votes if ag == a]
            agree = sum((v == "yes") == (yes[(d, c)] >= 3) for d, c, v in mine)
            p = picks[a]
            stats = [("Proposals", props[a]),
                     (f"Picks beat index ({HORIZON}d)", f"{sum(x > 0 for x in p)}/{len(p)}" if p else "–"),
                     ("Avg pick vs index", f"{sum(p) / len(p):+.1f}%" if p else "–"),
                     ("Votes yes", f"{sum(v == 'yes' for _, _, v in mine) / len(mine) * 100:.0f}%" if mine else "–"),
                     ("With the majority", f"{agree / len(mine) * 100:.0f}%" if mine else "–")]
            if a in lines:
                stats.insert(0, ("Alone, after costs", f"{lines[a][-1]:+.2f}%"))
        cards.append(f"<div class=card><div class=agent>{portrait(a, '--w:72px')}<div><h2 style='margin:0'>{e(NAMES[a])}</h2>"
                     f"<div class='m small'>{STYLES[a]}</div><p style='margin:6px 0 0'>{ABOUT[a]}</p></div></div>"
                     "<div class=stats>" + "".join(f"<div><span class='m small'>{k}</span><b>{v}</b></div>" for k, v in stats) + "</div></div>")
    return ("<div class=wrap><h1>The council</h1><p class=lead>Each agent's track record. A pick is any trade an agent "
            f"proposed, executed or not, judged by how the stock did against the index over the next {HORIZON} trading days "
            "(sells count the other way round).</p>" + compare + "<div class=grid>" + "".join(cards) + "</div></div>"), False


# ---------- one meeting, replayed or live ----------

def chips(rnd, c):
    if rnd == "opening":
        return [{"t": f"{p['action']} {p['ticker']} {p['size']:.0%}", "c": ""} for p in c["proposals"]] \
            or [{"t": "no trades", "c": "m"}]
    if rnd == "debate":
        return [{"t": f"{v['candidate']}: {v['vote']}", "c": "g" if v["vote"] == "yes" else "b"} for v in c["votes"]]
    return [{"t": f"{d['candidate']}: " + ("blocked" if d["block"] else format(d["size"], ".0%")),
             "c": "b" if d["block"] else "g"} for d in c["decisions"]]


def day_json(con, day):
    msgs = []
    for rnd, agent, content in con.execute("SELECT round, agent, content FROM messages WHERE day=? ORDER BY rowid", (day,)):
        c = json.loads(content)
        msgs.append({"round": rnd, "agent": agent, "name": NAMES[agent], "style": STYLES[agent],
                     "text": c.get("view") or c.get("argument") or c.get("summary", ""), "chips": chips(rnd, c)})
    row = con.execute("SELECT summary, brief FROM days WHERE day=?", (day,)).fetchone()
    if not msgs and not row:
        return None
    trades_ = con.execute("SELECT action, ticker, notional, status FROM trades WHERE day=?", (day,)).fetchall()
    near = lambda op, order: (con.execute(f"SELECT day FROM days WHERE day {op} ? ORDER BY day {order} LIMIT 1", (day,))
                              .fetchone() or [None])[0]
    return {"day": day, "live": row is None, "status": status_text(con), "messages": msgs,
            "summary": row[0] if row else None, "brief": row[1] if row else None,
            "trades": [{"t": f"{a} {t}", "n": n, "s": s} for a, t, n, s in trades_],
            "prev": near("<", "DESC"), "next": near(">", "ASC")}


def stage(day):
    ys = [0, 24, 40, 24, 0]  # raises the middle seats into an arc
    seats = "".join(
        f"<div class=seat id='s-{a}' style='--y:{y}px'><div class=dots id='d-{a}'><i></i><i></i><i></i></div>"
        + portrait(a) + f"<div class=tag>{e(NAMES[a])}</div></div>" for a, y in zip(SEATS, ys))
    return ("<div class=wrap><div style='display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:center'>"
            f"<h1>Meeting · {e(day)}</h1><span id=nav class=m></span></div><div id=status></div>"
            f"<div class=stage><button class='arrow l' id=prev aria-label=Previous>←</button>"
            f"<button class='arrow r' id=next aria-label=Next>→</button><div class=seats>{seats}</div>"
            "<div class=table><div class=round><span><b>●</b><span id=round></span></span><span id=clock>0:00</span></div>"
            "<h2 id=head></h2><div class=verdict><span id=vlabel>Verdict</span><div class=chips id=chips></div></div><div id=text></div>"
            "<div class=progress><div id=fill></div></div></div></div>"
            "<div class=controls><button id=play>Pause</button><button id=restart>Replay</button><button id=skip>Show all</button></div>"
            "<details class='card log' id=logbox hidden><summary>Full transcript</summary><div id=log></div></details>"
            "<details class=card id=briefbox hidden><summary>Brief the agents saw</summary><pre id=brief></pre></details></div>"
            + SCRIPT.replace("__DAY__", json.dumps(day).replace("<", "\\u003c")).replace("__TICKERS__", json.dumps(WATCHLIST + ["INDEX"])))


def chart(days, series):
    """series = [(name, CSS colour variable, % per day)], most important first."""
    legend = "".join(f'<span><i style="background:var(--{c})"></i>{e(n)}</span>' for n, c, _ in series)
    data = json.dumps({"days": days, "series": [{"n": n, "c": f"var(--{c})", "v": v} for n, c, v in series]}).replace("<", "\\u003c")
    return CHART.replace("__LEGEND__", legend).replace("__DATA__", data)


CHART = """<div class=card><div class=legend>__LEGEND__<span class=m>total return after costs</span></div>
<div id=chart style="position:relative"><div id=tip hidden></div></div></div>
<script>
""" + (WEB / "chart.js").read_text(encoding="utf-8") + "</script>"

SCRIPT = "<script>\n" + (WEB / "meeting.js").read_text(encoding="utf-8") + "</script>"
