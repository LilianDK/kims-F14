// Paketgraph in Schichten: oben die KI-Anwendungen, darunter Modelle, Bibliotheken, Systempakete und Basis-Images
import { $, esc } from "./dom.js";
import { state } from "./state.js";
import { versionList } from "./packages.js";

// Schichten von oben nach unten. Eine Paketart ohne Schicht landet bei den Bibliotheken.
const LAYERS = [
  { label: "KI-Anwendungen", kinds: [] },
  { label: "KI-Modelle", kinds: ["model"] },
  { label: "Bibliotheken", kinds: ["pypi", "npm", "golang", "cargo", "other"] },
  { label: "Systempakete", kinds: ["deb", "apk", "rpm"] },
  { label: "Images und Betriebssystem", kinds: ["container", "os"] },
];
const LIBRARIES = 2, WIDTH = 1500, LABEL = 28, GAP_X = 14, GAP_Y = 10, BAND = 56;   // Breite einer Reihe, Platz für den Namen der Schicht, Abstände
const GROUP_FROM = 3;                 // so viele Pakete mit gleicher Art und gleichen Anwendungen werden ein Knoten
const SINGLE_UP_TO = 40;              // bei so wenigen Treffern steht jedes Paket für sich
const MAX_LIST = 300;
const keyOf = (p) => `p:${p.kind}/${p.name}`;
const short = (text) => (text.length > 26 ? `${text.slice(0, 25)}…` : text);
const kindOf = (p) => state.schema.package_kinds[p.kind];
const layerOf = (p) => { const i = LAYERS.findIndex((l) => l.kinds.includes(p.kind)); return i < 0 ? LIBRARIES : i; };
const appsOf = (p) => [...new Set(Object.values(p.versions).flat())];

let all = [], found = [], byKey = new Map(), nodes = [], edges = [], selected = "", picked = "", active = "", zoom = 1, box = [0, 0, 1, 1], orderKey = "", order = [], bands = [];

/** Reihenfolge in der obersten Schicht: Anwendungen mit vielen gemeinsamen Paketen nebeneinander. */
function placeApps() {
  const ids = state.systems.filter((s) => s.packages).map((s) => s.id), key = ids.join() + all.length;
  if (key === orderKey) return;
  orderKey = key;
  const shared = new Map(), pair = (a, b) => (a < b ? a + b : b + a);
  for (const p of all) { const a = appsOf(p); for (const x of a) for (const y of a) if (x < y) shared.set(pair(x, y), (shared.get(pair(x, y)) ?? 0) + 1); }
  const rest = [...ids];
  order = rest.splice(0, 1);
  while (rest.length) {
    const near = (x) => shared.get(pair(order.at(-1), x)) ?? 0;
    order.push(...rest.splice(rest.indexOf(rest.reduce((a, b) => (near(b) > near(a) ? b : a))), 1));
  }
}

/** Pakete mit gleicher Art und gleichen Anwendungen zusammenfassen. Modelle und das ausgewählte Paket bleiben einzeln. */
function buildNodes() {
  const groups = new Map();
  for (const p of found) {
    const alone = found.length <= SINGLE_UP_TO || p.kind === "model" || keyOf(p) === picked;
    const key = alone ? keyOf(p) : `g:${p.kind}/${appsOf(p).sort().join()}`;
    (groups.get(key) ?? groups.set(key, []).get(key)).push(p);
  }
  const used = new Set(found.flatMap(appsOf));
  nodes = order.map((id) => ({ key: `a:${id}`, type: "app", id, layer: 0, label: state.systems.find((s) => s.id === id).values.name, used: used.has(id) }));
  for (const [key, list] of groups) {
    const single = list.length < GROUP_FROM ? list.map((p) => [keyOf(p), [p]]) : [[key, list]];
    for (const [k, members] of single) {
      const p = members[0], many = members.length > 1;
      nodes.push({ key: k, type: many ? "group" : p.kind === "model" ? "model" : "package", members, apps: appsOf(p), layer: layerOf(p), label: many ? kindOf(p) : short(p.name),
        r: many ? Math.min(34, 15 + Math.sqrt(members.length)) : p.kind === "model" ? 10 : 7 });
    }
  }
  for (const n of nodes) n.w = n.type === "app" ? n.label.length * 8 + 28 : Math.max(n.label.length * 7.4, n.r * 2) + 10, n.h = n.type === "app" ? 40 : (n.r + 20) * 2;
  const at = new Map(nodes.map((n) => [n.key, n]));
  edges = nodes.filter((n) => n.apps).flatMap((n) => n.apps.map((id) => [n, at.get(`a:${id}`)]).filter(([, app]) => app));
}

/** Knoten einer Reihe nebeneinander, möglichst nah an ihrem Ziel n.tx und ohne Überdeckung. */
function placeRow(row, y) {
  row.sort((a, b) => a.tx - b.tx);
  let right = -Infinity;
  for (const n of row) { n.x = Math.max(n.tx, right + n.w / 2); right = n.x + n.w / 2 + GAP_X; n.y = y; }
  right = WIDTH;
  for (const n of row.toReversed()) { n.x = Math.min(n.x, right - n.w / 2); right = n.x - n.w / 2 - GAP_X; }
  const over = Math.max(0, row[0].w / 2 - row[0].x);   // links übergelaufen: die Reihe ist breiter als der Platz
  if (over) { let left = 0; for (const n of row) { n.x = Math.max(n.x, left + n.w / 2); left = n.x + n.w / 2 + GAP_X; } }
}

/** Schicht für Schicht. In ihrer Schicht stehen Pakete unter der Mitte ihrer Anwendungen, was nicht in eine Reihe passt, kommt in die nächste. */
function layout() {
  const at = new Map(), total = (list) => list.reduce((sum, n) => sum + n.w + GAP_X, 0);
  let y = 0;
  bands = [];
  LAYERS.forEach((layer, index) => {
    const own = nodes.filter((n) => n.layer === index);
    if (!own.length) return;
    if (index) for (const n of own) n.tx = n.apps.reduce((sum, id) => sum + (at.get(id) ?? WIDTH / 2), 0) / n.apps.length;
    else own.forEach((n, i) => { n.tx = ((i + 0.5) / own.length) * WIDTH; });
    own.sort((a, b) => a.tx - b.tx);
    const count = Math.ceil(total(own) / (WIDTH * 0.92)), rows = Array.from({ length: count }, () => []), top = y;
    // Reihum verteilt bleibt jedes Paket nah an seinem Ziel. Die Anwendungen behalten ihre Reihenfolge.
    own.forEach((n, i) => rows[index ? i % count : Math.floor((i * count) / own.length)].push(n));
    y += LABEL;
    for (const row of rows) {
      const high = Math.max(...row.map((n) => n.h));
      placeRow(row, y + high / 2);
      y += high + GAP_Y;
    }
    if (!index) for (const n of own) at.set(n.id, n.x);
    bands.push({ label: layer.label, y: top, h: y - top });
    y += BAND;
  });
  const right = Math.max(WIDTH, ...nodes.map((n) => n.x + n.w / 2));
  box = [-20, -4, right + 40, y - BAND + 8];
}

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;
const nameOf = (n) => n.type === "app" ? `${n.label}, KI-Anwendung${n.used ? "" : ", nicht betroffen"}`
  : n.type === "group" ? `${n.members.length} ${n.label}, Pakete mit gleichen Verbindungen in ${plural(n.apps.length, "KI-Anwendung", "KI-Anwendungen")}`
    : `${n.members[0].name}, ${kindOf(n.members[0])}, in ${plural(n.apps.length, "KI-Anwendung", "KI-Anwendungen")}`;

function shape(n) {
  if (n.type === "app") return `<rect class="ring" x="${-n.w / 2 - 5}" y="-22" width="${n.w + 10}" height="44" rx="9"/><rect class="shape" x="${-n.w / 2}" y="-17" width="${n.w}" height="34" rx="6"/><text y="5">${esc(n.label)}</text>`;
  const mark = n.type === "model" ? `<rect class="shape" x="-9" y="-9" width="18" height="18" transform="rotate(45)"/>` : `<circle class="shape" r="${n.r}"/>`;
  return `<circle class="ring" r="${n.r + 6}"/><circle r="${Math.max(n.r, 14)}" fill="transparent"/>${mark}${n.type === "group" ? `<text class="amount" y="5">${n.members.length}</text> ` : ""}<text y="${n.r + 16}">${esc(n.label)}</text>`;
}

function mark() {
  const svg = $("g-svg"), on = new Set([selected]);
  for (const [n, app] of edges) if (n.key === selected || app.key === selected) on.add(n.key).add(app.key);
  svg.classList.toggle("focused", !!selected);
  svg.querySelectorAll(".node").forEach((el) => {
    el.classList.toggle("on", on.has(el.dataset.key));
    el.classList.toggle("selected", el.dataset.key === selected);
    el.setAttribute("aria-pressed", el.dataset.key === selected);
    el.setAttribute("tabindex", el.dataset.key === active ? 0 : -1);
  });
  svg.querySelectorAll(".edge").forEach((el, i) => el.classList.toggle("on", !!selected && edges[i].some((n) => n.key === selected)));
}

const list = (packages) => `<ul>${packages.slice(0, MAX_LIST).map((p) => `<li><button type="button" class="expand" data-pick="${esc(keyOf(p))}">${esc(p.name)}</button><span class="sub">${appsOf(p).length}</span></li>`).join("")}</ul>${packages.length > MAX_LIST ? `<p class="hint">Gezeigt werden die ersten ${MAX_LIST}. Bitte die Suche eingrenzen.</p>` : ""}`;

function info() {
  const n = nodes.find((x) => x.key === selected);
  if (!n) { $("g-info").innerHTML = '<h2>Nichts ausgewählt</h2><p class="hint">Paket auswählen: betroffene KI-Anwendungen und Versionen. KI-Anwendung auswählen: ihre Pakete.</p>'; return; }
  if (n.type === "app") {
    const own = found.filter((p) => appsOf(p).includes(n.id)), kinds = Map.groupBy(own, (p) => p.kind);
    $("g-info").innerHTML = `<h2>${esc(n.label)}</h2><p><a href="#${esc(n.id)}">Factsheet öffnen</a></p><p class="sub">${plural(own.length, "Paket", "Pakete")} nach Suche und Filter. Die Zahl nennt die KI-Anwendungen mit diesem Paket.</p>
      ${[...kinds].sort((a, b) => (b[0] === "model") - (a[0] === "model") || b[1].length - a[1].length).map(([kind, ps]) => `<details ${ps.length <= 20 ? "open" : ""}><summary>${esc(state.schema.package_kinds[kind])}: ${ps.length}</summary>${list(ps)}</details>`).join("")}`;
  } else if (n.type === "group") {
    $("g-info").innerHTML = `<h2>${esc(n.label)}: ${n.members.length} Pakete</h2><p>Alle stecken in: ${n.apps.map((id) => `<a href="#${esc(id)}">${esc(state.systems.find((s) => s.id === id)?.values.name)}</a>`).join(", ")}.</p>${list(n.members)}`;
  } else {
    const p = n.members[0], count = Object.keys(p.versions).length;
    $("g-info").innerHTML = `<h2>${esc(p.name)}</h2><p class="sub">${esc(kindOf(p))}, in ${plural(p.systems, "KI-Anwendung", "KI-Anwendungen")}, ${plural(count, "Version", "Versionen")}</p>${versionList(p)}`;
  }
  $("g-info").scrollTop = 0;
}

function size() {
  const wrap = $("g-wrap"), fit = Math.min(wrap.clientWidth / box[2], wrap.clientHeight / box[3]);
  const scale = Math.max(fit * zoom, 0.1);
  $("g-svg").setAttribute("viewBox", box.join(" "));
  $("g-svg").setAttribute("width", Math.floor(box[2] * scale));
  $("g-svg").setAttribute("height", Math.floor(box[3] * scale));
}

function draw() {
  buildNodes();
  layout();
  if (!nodes.some((n) => n.key === selected)) selected = "";
  if (!nodes.some((n) => n.key === active)) active = selected || nodes[0]?.key || "";
  const f = (v) => v.toFixed(1);
  $("g-svg").innerHTML = `<g aria-hidden="true">${bands.map((l) => `<rect class="band" x="-14" y="${f(l.y)}" width="${f(box[2] - 12)}" height="${f(l.h)}" rx="8"/>`).join("")}${edges.map(([n, app]) => { const middle = (n.y + app.y) / 2;
      return `<path class="edge" d="M${f(app.x)} ${f(app.y)}C${f(app.x)} ${f(middle)} ${f(n.x)} ${f(middle)} ${f(n.x)} ${f(n.y)}"/>`; }).join("")}${bands.map((l) => `<text class="band-label" x="-4" y="${f(l.y + 19)}">${esc(l.label)}</text>`).join("")}</g>`
    + nodes.map((n) => `<g class="node ${n.type}${n.type === "app" && !n.used ? " off" : ""}" data-key="${esc(n.key)}" role="button" aria-label="${esc(nameOf(n))}" transform="translate(${f(n.x)} ${f(n.y)})"><title>${esc(nameOf(n))}</title>${shape(n)}</g>`).join("");
  size();
  mark();
  info();
}

/** Paket, Gruppe oder Anwendung auswählen. Ein Paket aus einer Gruppe bekommt dafür einen eigenen Knoten. */
function select(key, focus) {
  const before = picked;
  picked = key.startsWith("p:") ? key : "";
  selected = key;
  if (key) active = key;
  if (picked !== before) draw(); else { mark(); info(); }
  if (focus) focusNode(active);
}

const nodeEl = (key) => $("g-svg").querySelector(`[data-key="${CSS.escape(key)}"]`);
function focusNode(key) {
  active = key;
  mark();
  nodeEl(key)?.focus({ preventScroll: true });
  nodeEl(key)?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

/** Nächster Knoten in Pfeilrichtung */
function neighbour(from, dx, dy) {
  let best = null, cost = Infinity;
  for (const n of nodes) {
    const x = n.x - from.x, y = n.y - from.y, along = x * dx + y * dy, across = Math.abs(x * dy) + Math.abs(y * dx);
    if (n !== from && along > 1 && along + across * 2 < cost) { best = n; cost = along + across * 2; }
  }
  return best;
}

export function drawGraph(matching, packages, app) {
  found = matching;
  if (packages !== all) { all = packages; byKey = new Map(all.map((p) => [keyOf(p), p])); }
  placeApps();
  if (app) { selected = `a:${app}`; picked = ""; }
  draw();
}

export function initGraph() {
  const svg = $("g-svg"), scale = (value) => { zoom = Math.min(5, Math.max(1, value)); size(); if (selected) nodeEl(selected)?.scrollIntoView({ block: "center", inline: "center" }); };
  svg.addEventListener("click", (e) => { const key = e.target.closest(".node")?.dataset.key ?? ""; select(key === selected ? "" : key, !!key); });
  svg.addEventListener("keydown", (e) => {
    const from = nodes.find((n) => n.key === active), arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (arrow && from) { const next = neighbour(from, ...arrow); if (next) focusNode(next.key); }
    else if (e.key === "Enter" || e.key === " ") select(active === selected ? "" : active, true);
    else if (e.key === "Escape") select("", true);
    else return;
    e.preventDefault();
  });
  $("g-info").addEventListener("click", (e) => { const key = e.target.closest("[data-pick]")?.dataset.pick; if (key && byKey.has(key)) { select(key); $("g-info").focus(); } });
  $("g-in").addEventListener("click", () => scale(zoom * 1.35));
  $("g-out").addEventListener("click", () => scale(zoom / 1.35));
  $("g-fit").addEventListener("click", () => scale(1));
  addEventListener("resize", () => { if (nodes.length && !$("p-graph").hidden && !$("packages").hidden) size(); });
}
