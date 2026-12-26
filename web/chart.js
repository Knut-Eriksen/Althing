const D = __DATA__, NS = "http://www.w3.org/2000/svg", MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const fmt = v => (v >= 0 ? "+" : "") + v.toFixed(2) + "%";
function el(tag, attrs, parent) { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); parent.appendChild(n); return n; }
function draw() {
  const box = document.getElementById("chart"), tip = document.getElementById("tip");
  box.querySelector("svg")?.remove();
  const W = box.clientWidth, H = Math.round(Math.max(200, Math.min(300, W * 0.42))), L = 46, R = W < 500 ? 62 : 80, T = 10, B = 26, n = D.days.length;
  const all = [...D.a, ...D.b, 0], lo = Math.min(...all), hi = Math.max(...all);
  const step = [0.25, 0.5, 1, 2, 5, 10, 20, 50].find(s => (hi - lo) / s <= 5) || 100;
  const y0 = Math.floor(lo / step) * step, y1 = Math.ceil(hi / step) * step || step;
  const X = i => L + (i * (W - L - R)) / (n - 1), Y = v => T + ((y1 - v) * (H - T - B)) / (y1 - y0 || 1);
  const svg = el("svg", {width: W, height: H, role: "img", "aria-label": `Althing ${fmt(D.a[n-1])} vs index ${fmt(D.b[n-1])}`}, box);
  for (let v = y0; v <= y1 + 1e-9; v += step) {
    el("line", {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: "var(--line)", "stroke-width": Math.abs(v) < 1e-9 ? 1.5 : 1}, svg);
    el("text", {x: L - 8, y: Y(v) + 4, "text-anchor": "end", class: "ax"}, svg).textContent = (v > 0 ? "+" : "") + +v.toFixed(2) + "%";
  }
  let lastM = -1;
  D.days.forEach((d, i) => { const m = +d.slice(5, 7) - 1; if (m !== lastM) { lastM = m;
    el("text", {x: X(i), y: H - 6, "text-anchor": i ? "middle" : "start", class: "ax"}, svg).textContent = MON[m]; } });
  const line = (vals, color) => el("polyline", {points: vals.map((v, i) => X(i) + "," + Y(v)).join(" "), fill: "none",
    stroke: color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}, svg);
  line(D.b, "var(--s2)"); line(D.a, "var(--s1)");
  let ya = Y(D.a[n - 1]), yb = Y(D.b[n - 1]);
  if (Math.abs(ya - yb) < 16) { const mid = (ya + yb) / 2, up = ya < yb ? -8 : 8; ya = mid + up; yb = mid - up; }
  el("text", {x: W - R + 8, y: ya + 4, class: "lbl"}, svg).textContent = fmt(D.a[n - 1]);
  el("text", {x: W - R + 8, y: yb + 4, class: "lbl"}, svg).textContent = fmt(D.b[n - 1]);
  const cross = el("line", {y1: T, y2: H - B, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"}, svg);
  const da = el("circle", {r: 5, fill: "var(--s1)", stroke: "var(--panel)", "stroke-width": 2, visibility: "hidden"}, svg);
  const db = el("circle", {r: 5, fill: "var(--s2)", stroke: "var(--panel)", "stroke-width": 2, visibility: "hidden"}, svg);
  const hit = el("rect", {x: L, y: 0, width: W - L - R, height: H, fill: "transparent"}, svg);
  let cur = 0;
  const show = ev => {
    const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((ev.clientX - r.left - L) / (W - L - R)) * (n - 1))));
    cur = i;
    for (const [node, attrs] of [[cross, {x1: X(i), x2: X(i)}], [da, {cx: X(i), cy: Y(D.a[i])}], [db, {cx: X(i), cy: Y(D.b[i])}]]) {
      for (const k in attrs) node.setAttribute(k, attrs[k]); node.setAttribute("visibility", "visible"); }
    tip.hidden = false;
    tip.innerHTML = `<div class=m>${D.days[i]}</div><div><i style="background:var(--s1)"></i>Althing <b>${fmt(D.a[i])}</b></div>` +
      `<div><i style="background:var(--s2)"></i>Index <b>${fmt(D.b[i])}</b></div>`;
    const left = X(i) + 14 + tip.offsetWidth > W ? X(i) - 14 - tip.offsetWidth : X(i) + 14;
    tip.style.left = left + "px"; tip.style.top = Math.min(Y(Math.max(D.a[i], D.b[i])), H - tip.offsetHeight - B) + "px";
  };
  hit.addEventListener("pointermove", show); hit.addEventListener("pointerdown", show);
  hit.addEventListener("pointerleave", () => { tip.hidden = true; [cross, da, db].forEach(x => x.setAttribute("visibility", "hidden")); });
  hit.addEventListener("click", () => { location.href = "/day/" + D.days[cur]; });
}
draw(); addEventListener("resize", draw);
