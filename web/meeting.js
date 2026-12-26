const DAY = __DAY__, ROUNDS = {opening: ["1", "Opening views"], debate: ["2", "Debate and vote"], chairman: ["3", "Chairman's ruling"]};
const WAIT = {opening: "The council is writing their opening positions.", debate: "The council is debating and voting.",
              chairman: "The chairman is weighing the vote."};
const $ = id => document.getElementById(id);
let data = null, i = -1, playing = true, waiting = false, typing = null, hold = null, t0 = Date.now();

function esc(s) { const d = document.createElement("div"); d.textContent = s; return d.innerHTML; }
const TICKERS = new Set(__TICKERS__);
// ponytail: plain sentence split, good enough for the agents' prose; an abbreviation like "U.S. Fed" can split early
function sentences(t) { return t.split(/(?<=[.!?])\s+(?=[A-Z(])/).filter(Boolean); }
function dress(s) {  // dim the number asides and news refs so the argument itself reads first
  return esc(s).replace(/\(([^()]*)\)/g, "<span class=aside>($1)</span>")
    .replace(/\bN\d+(?:[-–]N\d+)?\b/g, "<span class=ref>$&</span>")
    .replace(/\b(CO_[A-Z]+|[A-Z]{2,5})\b/g, (w) => w.startsWith("CO_") || TICKERS.has(w) ? `<span class=tk>${w}</span>` : w);
}
function points(t) { return "<ul class=points>" + sentences(t).map(x => `<li>${dress(x)}</li>`).join("") + "</ul>"; }
function shortDay(d) { return new Date(d + "T12:00").toLocaleDateString("en-GB", {day: "numeric", month: "short"}); }
function chipHtml(cs) { return cs.map(c => `<span class="chip ${c.c}">${esc(c.t)}</span>`).join(""); }
function seats(active, writing) {
  for (const a of ["Value", "Numbers", "Chairman", "Optimist", "Skeptic"]) {
    $("s-" + a).classList.toggle("on", a === active);
    $("d-" + a).classList.toggle("on", writing.includes(a));
  }
}
function setRound(r) { const [n, label] = ROUNDS[r]; $("round").textContent = `Round ${n} of 3 · ${label}`; }
function progress() {
  const n = data.messages.length;
  $("fill").style.width = (n ? (Math.min(i + 1, n) / n) * 100 : 0) + "%";
}
function clearTimers() { clearTimeout(typing); clearTimeout(hold); }

function show(k) {
  clearTimers(); waiting = false; i = k;
  const m = data.messages[k];
  setRound(m.round);
  seats(m.agent, []);
  $("head").textContent = m.round === "chairman" ? `${m.name} rules` : m.round === "opening" ? `${m.name} opens` : `${m.name} replies`;
  $("vlabel").textContent = m.round === "debate" ? "Vote" : m.round === "chairman" ? "Ruling" : "Proposes";
  $("chips").innerHTML = chipHtml(m.chips);
  progress();
  // reveal one point at a time, paced like reading (~180 chars/s)
  $("text").innerHTML = points(m.text);
  const lis = [...$("text").querySelectorAll("li")]; lis.forEach(li => li.style.display = "none");
  let n = 0;
  const step = () => {
    const li = lis[n++]; li.style.display = ""; li.classList.add("in");
    if (n < lis.length) typing = setTimeout(step, 400 + li.textContent.length * 5.5);
    else if (playing) hold = setTimeout(next, 1800 + Math.min(m.text.length * 12, 5000));
  };
  step();
}
function next() {
  if (i + 1 < data.messages.length) return show(i + 1);
  clearTimers(); i = data.messages.length;
  data.live ? showWaiting() : showResult();
}
function counts() { const c = {opening: [], debate: [], chairman: []}; data.messages.forEach(m => c[m.round].push(m.agent)); return c; }
function showWaiting() {
  waiting = true; progress();
  const c = counts(), four = ["Value", "Numbers", "Optimist", "Skeptic"];
  const r = c.opening.length < 4 ? "opening" : c.debate.length < 4 && c.debate.length + c.opening.length > 0 &&
            data.messages.some(m => m.round === "opening" && m.chips[0].c !== "m") ? "debate" : "chairman";
  setRound(r);
  seats(null, r === "chairman" ? ["Chairman"] : four.filter(a => !c[r].includes(a)));
  $("head").textContent = WAIT[r];
  $("text").innerHTML = `<p class=m>${esc(data.status || "Each line appears here as soon as it is written.")}</p>`;
  $("vlabel").textContent = ""; $("chips").innerHTML = "";
}
function showResult() {
  waiting = false; seats(null, []); progress();
  $("round").textContent = "Result";
  $("head").textContent = data.messages.length ? "The meeting is over." : "No meeting this day.";
  $("text").innerHTML = data.summary ? points(data.summary) : "";
  $("vlabel").textContent = "Trades";
  $("chips").innerHTML = data.trades.length ? chipHtml(data.trades.map(t =>
      ({t: `${t.t}${t.n ? " $" + Math.round(t.n).toLocaleString() : ""} · ${t.s}`, c: t.s.startsWith("rejected") ? "b" : "g"})))
    : chipHtml([{t: "no trades", c: "m"}]);
}
function renderExtras() {
  $("logbox").hidden = !data.messages.length;
  $("log").innerHTML = data.messages.map((m, k) =>
    (k && data.messages[k - 1].round === m.round ? "" : `<h3>Round ${ROUNDS[m.round][0]} · ${ROUNDS[m.round][1]}</h3>`) +
    `<div class=entry><div class=verdict><span class=who>${esc(m.name)}</span><div class=chips>${chipHtml(m.chips)}</div></div>${points(m.text)}</div>`).join("");
  $("briefbox").hidden = !data.brief; $("brief").textContent = data.brief || "";
  $("status").innerHTML = data.live && data.status ? `<div class=status>⏳ ${esc(data.status)}</div>` : "";
  $("nav").innerHTML = (data.prev ? `<a class=pill href="/day/${data.prev}" aria-label="Previous meeting, ${data.prev}"><span class=m>‹</span>${shortDay(data.prev)}</a>` : "") +
    (data.next ? `<a class=pill href="/day/${data.next}" aria-label="Next meeting, ${data.next}">${shortDay(data.next)}<span class=m>›</span></a>` : "");
}
async function load() {
  const r = await fetch("/api/day/" + DAY);
  if (!r.ok) return;
  const old = data ? data.messages.length : 0;
  data = await r.json(); renderExtras();
  if (waiting && (data.messages.length > old || !data.live)) next();
  if (data.live) setTimeout(load, 4000);
}
$("next").onclick = () => { if (i + 1 <= data.messages.length) next(); };
$("prev").onclick = () => { if (i > 0) show(Math.min(i, data.messages.length) - 1); };
$("play").onclick = () => { playing = !playing; $("play").textContent = playing ? "Pause" : "Play"; if (playing && !waiting) next(); else clearTimers(); };
$("restart").onclick = () => { playing = true; $("play").textContent = "Pause"; t0 = Date.now(); data.messages.length ? show(0) : next(); };
$("skip").onclick = () => { clearTimers(); i = data.messages.length; data.live ? showWaiting() : showResult(); $("logbox").open = true; $("logbox").scrollIntoView({behavior: "smooth"}); };
setInterval(() => { const s = Math.floor((Date.now() - t0) / 1000); $("clock").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; }, 500);
load().then(() => data && (data.messages.length ? show(0) : next()));
