const D = __DATA__, NS = "http://www.w3.org/2000/svg", MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const S = D.series, esc = s => s.replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`);
const fmt = v => (v >= 0 ? "+" : "") + v.toFixed(2) + "%";
function el(tag, attrs, parent) { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); parent.appendChild(n); return n; }
function draw() {
  const box = document.getElementById("chart"), tip = document.getElementById("tip");
  box.querySelector("svg")?.remove();
  const W = box.clientWidth, H = Math.round(Math.max(200, Math.min(300, W * 0.42))), L = 46, R = W < 500 ? 70 : 84, T = 10, B = 26, n = D.days.length;
  const all = [...S.flatMap(s => s.v), 0], lo = Math.min(...all), hi = Math.max(...all);
  const step = [0.25, 0.5, 1, 2, 5, 10, 20, 50].find(s => (hi - lo) / s <= 5) || 100;
  const y0 = Math.floor(lo / step) * step, y1 = Math.ceil(hi / step) * step || step;
  const X = i => L + (i * (W - L - R)) / (n - 1), Y = v => T + ((y1 - v) * (H - T - B)) / (y1 - y0 || 1);
  const svg = el("svg", {width: W, height: H, role: "img", "aria-label": S.map(s => `${s.n} ${fmt(s.v[n-1])}`).join(", ")}, box);
  for (let v = y0; v <= y1 + 1e-9; v += step) {
    el("line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: "var(--line)", "stroke-width": Math.abs(v) < 1e-9 ? 1.5 : 1}, svg);
    el("text", {x: L - 8, y: Y(v) + 4, "text-anchor": "end", class: "ax"}, svg).textContent = (v > 0 ? "+" : "") + +v.toFixed(2) + "%";
  }
  let lastM = -1;
  D.days.forEach((d, i) => { const m = +d.slice(5, 7) - 1; if (m !== lastM) { lastM = m;
    el("text", {x: X(i), y: H - 6, "text-anchor": i ? "middle" : "start", class: "ax"}, svg).textContent = MON[m]; } });
  const line = (vals, color) => el("polyline", {points: vals.map((v, i) => X(i) + "," + Y(v)).join(" "), fill: "none",
    stroke: color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}, svg);
  [...S].reverse().forEach(s => line(s.v, s.c));  // the first series ends up on top
  const ends = S.map(s => ({s, y: Y(s.v[n - 1])})).sort((p, q) => p.y - q.y);
  ends.forEach((p, i) => { if (i) p.y = Math.max(p.y, ends[i - 1].y + 16); });  // no overlapping labels
  for (let i = ends.length - 1, max = H - B; i >= 0; i--, max -= 16) ends[i].y = Math.min(ends[i].y, max);
  for (const {s, y} of ends) {
    el("circle", {cx: W - R + 9, cy: y, r: 3.5, fill: s.c}, svg);
    el("text", {x: W - R + 16, y: y + 4, class: "lbl"}, svg).textContent = fmt(s.v[n - 1]);
  }
  const cross = el("line", {y1: T, y2: H - B, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"}, svg);
  const dots = S.map(s => el("circle", {r: 5, fill: s.c, stroke: "var(--panel)", "stroke-width": 2, visibility: "hidden"}, svg));
  const hit = el("rect", {x: L, y: 0, width: W - L - R, height: H, fill: "transparent"}, svg);
  let cur = 0;
  const show = ev => {
    const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((ev.clientX - r.left - L) / (W - L - R)) * (n - 1))));
    cur = i;
    for (const [node, attrs] of [[cross, {x1: X(i), x2: X(i)}], ...dots.map((d, k) => [d, {cx: X(i), cy: Y(S[k].v[i])}])]) {
      for (const k in attrs) node.setAttribute(k, attrs[k]); node.setAttribute("visibility", "visible"); }
    tip.hidden = false;
    tip.innerHTML = `<div class=m>${D.days[i]}</div>` + [...S].sort((p, q) => q.v[i] - p.v[i])
      .map(s => `<div><i style="background:${s.c}"></i>${esc(s.n)} <b>${fmt(s.v[i])}</b></div>`).join("");
    const left = X(i) + 14 + tip.offsetWidth > W ? X(i) - 14 - tip.offsetWidth : X(i) + 14;
    tip.style.left = left + "px"; tip.style.top = Math.max(0, Math.min(Y(Math.max(...S.map(s => s.v[i]))), H - tip.offsetHeight - B)) + "px";
  };
  hit.addEventListener("pointermove", show); hit.addEventListener("pointerdown", show);
  hit.addEventListener("pointerleave", () => { tip.hidden = true; [cross, ...dots].forEach(x => x.setAttribute("visibility", "hidden")); });
  hit.addEventListener("click", () => { location.href = "/day/" + D.days[cur]; });
}
draw(); addEventListener("resize", draw);
