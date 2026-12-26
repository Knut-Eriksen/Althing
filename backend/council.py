"""The council: prompts, the three rounds, vote counting and the calls to Claude."""
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from rules import COST_PER_TRADE, INDEX_ETF, MAX_POSITION, MAX_TRADES, VOTES_NEEDED, WATCHLIST

MODEL = "claude-haiku-5-5"


RULES_TEXT = (f"Rules enforced in code after the vote: watchlist only ({', '.join(WATCHLIST)}), long only "
              f"(you can only sell what is held), no single stock above {MAX_POSITION:.0%} of the portfolio (the "
              f"index ETF {INDEX_ETF} has no limit), at most {MAX_TRADES} trades per day. The portfolio stays fully "
              f"invested: a buy is paid for by selling {INDEX_ETF}, and money from selling a stock goes back into "
              f"{INDEX_ETF}. This happens automatically, so never propose or vote for trades in {INDEX_ETF} itself.")
COMMON = ("You are a member of Althing, a council that manages a long-only portfolio of US stocks and meets once "
          "a day before the market opens. Use ONLY the facts in the brief: never invent news, numbers or events, "
          f"and name the news id (like N3) or the figure behind every argument. The portfolio started fully in the "
          f"index ETF {INDEX_ETF}, and you are judged against simply holding it: doing nothing means matching the "
          "index. Trade when you believe a stock will do better than the index; each trade costs about "
          f"{COST_PER_TRADE:.1%} of its size. Sizes are fractions of the whole portfolio (0.05 = 5%). "
          "A price move alone is not a reason to trade: a stock that fell or rose for a few days while its news and "
          "numbers stayed the same is the same company. Sell a holding only when the facts behind it changed (new "
          "news or a new quarter), never just because it dropped, and don't undo a recent trade on the same facts "
          "you bought it on. " + RULES_TEXT)
AGENTS = {
    "Value": "Your style is patient value investing in the spirit of Buffett. Before every trade ask: is this a "
             "good business at a fair price?",
    "Numbers": "Your style is strict, numbers-first investing in the spirit of Graham. Before every trade ask: do "
               "the financials and the margin of safety hold up?",
    "Optimist": "Your style is growth and technology investing. Before every trade ask: where will this company "
                "be in five years?",
    "Skeptic": "Your style is macro and risk focused. Before every trade ask: what could go wrong — rates, "
               "politics, hype?",
}


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR, NUM = {"type": "string"}, {"type": "number"}
OPENING = obj(view=STR, proposals={"type": "array", "items": obj(
    action={"type": "string", "enum": ["buy", "sell"]}, ticker=STR, size=NUM, reason=STR,
    news_ids={"type": "array", "items": STR})})
DEBATE = obj(argument=STR, votes={"type": "array", "items": obj(candidate=STR, vote={"type": "string", "enum": ["yes", "no"]})})
CHAIR = obj(summary=STR, decisions={"type": "array", "items": obj(candidate=STR, size=NUM, block={"type": "boolean"}, reason=STR)})
FALLBACK = {"opening": {"view": "(no answer)", "proposals": []}, "debate": {"argument": "(no answer)", "votes": []},
            "chairman": {"summary": "(chairman gave no answer, everything blocked)", "decisions": []}}


def opening_prompt(agent, brief):
    return (f"{COMMON}\n\n{AGENTS[agent]}",
            f"Today's brief:\n\n{brief}\n\nGive your opening view in a few sentences and propose 0 to 3 trades.",
            OPENING)


def debate_prompt(agent, brief, openings, cands):
    others = "\n\n".join(f"{a}: {o['view']}\nProposals: " + (
        "; ".join(f"{p['action']} {p['ticker']} {p['size']:.0%} ({p['reason']})" for p in o["proposals"]) or "none")
        for a, o in openings.items())
    return (f"{COMMON}\n\n{AGENTS[agent]}",
            f"Today's brief:\n\n{brief}\n\nOpening views:\n\n{others}\n\nCandidate trades: {', '.join(cands)}\n\n"
            f"Reply to the others in a short argument (address at least one member by name), then vote yes or no on "
            f"every candidate, using the candidate text exactly. A trade needs {VOTES_NEEDED} of 4 yes votes.",
            DEBATE)


def chairman_prompt(brief, openings, debates, passed):
    talk = "\n\n".join(f"{a} (opening): {openings[a]['view']}\n{a} (debate): {debates[a]['argument']}" for a in AGENTS)
    trades = "\n".join(f"{c['key']} — proposed size {c['size']:.0%}, {c['yes']} yes votes" for c in passed)
    return ("You chair Althing, a council of four investing agents. You are neutral and have no vote. Sum up what "
            "the council agreed on in a short paragraph, then for each trade that passed the vote set a size (a "
            f"fraction of the portfolio, at most {MAX_POSITION}) or block it if it breaks a rule or rests on facts "
            "that are not in the brief. " + RULES_TEXT,
            f"Today's brief:\n\n{brief}\n\nThe meeting:\n\n{talk}\n\nTrades that passed the vote:\n{trades}\n\n"
            "Give your summary and one decision per passed trade, using the trade text exactly as the candidate.",
            CHAIR)


def candidates(openings):
    """{'buy NVDA': median proposed size} over all proposals."""
    sizes = {}
    for o in openings.values():
        for p in o["proposals"]:
            sizes.setdefault(f"{p['action']} {p['ticker'].upper().strip()}", []).append(p["size"])
    return {k: statistics.median(v) for k, v in sizes.items()}


def count_votes(cands, debates):
    """Candidates with at least VOTES_NEEDED yes votes, most votes first. A missing vote counts as no."""
    passed = []
    for key, size in cands.items():
        yes = sum(any(v["candidate"].strip().lower() == key.lower() and v["vote"] == "yes" for v in d["votes"])
                  for d in debates.values())
        if yes >= VOTES_NEEDED:
            passed.append({"key": key, "size": size, "yes": yes})
    return sorted(passed, key=lambda c: -c["yes"])


def finalize(passed, chair):
    """Apply the chairman's sizes and blocks. Returns (trades, blocked)."""
    trades, blocked = [], []
    for c in passed:
        action, ticker = c["key"].split(" ", 1)
        # the chairman sometimes echoes the whole line ("buy KO — proposed size 4%"), so match on the start
        d = next((d for d in chair["decisions"] if (d["candidate"].strip().lower() + " ").startswith(c["key"].lower() + " ")), None)
        t = {"action": action, "ticker": ticker, "size": d["size"] if d else c["size"],
             "reason": d["reason"] if d else "no chairman decision, proposed size kept"}
        if d and d["block"]:
            blocked.append({**t, "why": "blocked by chairman"})
        else:
            trades.append(t)
    return trades, blocked


def meeting(brief, ask, on_message=lambda *args: None):
    """ask(system, user, schema) -> (dict or None, (in_tokens, out_tokens)).
    The four agents write each round at the same time; on_message(round, agent, content, usage) is called
    on this thread as each answer arrives, so it can safely write to SQLite."""
    def round_(rnd, prompts):
        with ThreadPoolExecutor(len(prompts)) as pool:
            futures = {pool.submit(ask, *p): a for a, p in prompts.items()}
            done = {}
            for f in as_completed(futures):
                content, usage = f.result()
                done[futures[f]] = (content or FALLBACK[rnd], usage)
                on_message(rnd, futures[f], *done[futures[f]])
        return {a: done[a] for a in prompts}  # seat order, not arrival order
    openings = round_("opening", {a: opening_prompt(a, brief) for a in AGENTS})
    views = {a: o[0] for a, o in openings.items()}
    cands = candidates(views)
    debates = round_("debate", {a: debate_prompt(a, brief, views, list(cands)) for a in AGENTS}) if cands else {}
    passed = count_votes(cands, {a: d[0] for a, d in debates.items()})
    chair = round_("chairman", {"Chairman": chairman_prompt(brief, views, {a: d[0] for a, d in debates.items()},
                                                            passed)})["Chairman"] if passed else None
    trades, blocked = finalize(passed, chair[0]) if chair else ([], [])
    return {"openings": openings, "debates": debates, "passed": passed, "chair": chair,
            "trades": trades, "blocked": blocked}


def summary(chair):
    return chair[0]["summary"] if chair else "No trade got 3 of 4 votes."


# ---------- Claude ----------

def request_params(system, user, schema):
    return {"model": MODEL, "max_tokens": 8000, "system": system,
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}}}


def parse(msg):
    usage = (msg.usage.input_tokens, msg.usage.output_tokens)
    if msg.stop_reason != "end_turn":  # refusal or max_tokens: treat as no answer
        return None, usage
    return json.loads(next(b.text for b in msg.content if b.type == "text")), usage


def claude_ask(system, user, schema):
    import anthropic
    try:
        return parse(anthropic.Anthropic().messages.create(**request_params(system, user, schema)))
    except anthropic.APIError as e:  # SDK already retried; count it as no answer instead of losing the meeting
        print(f"Claude call failed: {e}", file=sys.stderr)
        return None, (0, 0)
