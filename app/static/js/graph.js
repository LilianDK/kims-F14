// Paketgraph in Schichten: oben Abteilungen und Anwendungsgruppen, darunter KI-Anwendungen, Modelle, Bibliotheken, Systempakete und Basis-Images.
// So führt der Weg von einem Paket nach oben bis zu den Abteilungen, die davon betroffen sind.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { edits, fieldOf, some, state, systemOf } from "./state.js";
import { versionList } from "./packages.js";
import { exploitedHtml, idHtml, severity, systemsOf, vulnsOf, vulnsOfSystem, worst } from "./vulns.js";
import { tr, word } from "./lang.js";

// Schichten von oben nach unten. Abteilungen und Gruppen lassen sich hier in der Reihenfolge tauschen. Eine Paketart ohne Schicht landet bei den Bibliotheken.
const LAYERS = [
  { label: tr("Abteilungen", "Departments"), type: "dept", kinds: [] },
  { label: tr("Anwendungsgruppen", "Application groups"), type: "family", kinds: [] },
  { label: tr("KI-Anwendungen", "AI applications"), type: "app", kinds: [] },
  { label: tr("KI-Modelle", "AI models"), kinds: ["model"] },
  { label: tr("Bibliotheken", "Libraries"), kinds: ["pypi", "npm", "golang", "cargo", "other"] },
  { label: tr("Systempakete", "System packages"), kinds: ["deb", "apk", "rpm"] },
  { label: tr("Images und Betriebssystem", "Images and operating system"), kinds: ["container", "os"] },
];
const APPS = 2, LIBRARIES = 4, WIDTH = 1500, LABEL = 28, GAP_X = 14, GAP_Y = 10, BAND = 56, MAX_GAP = 70;   // Breite einer Reihe, Platz für den Namen der Schicht, Abstände
const GROUP_FROM = 3;                 // so viele Pakete mit gleicher Art und gleichen Anwendungen werden ein Knoten
const SINGLE_UP_TO = 40;              // bei so wenigen Treffern steht jedes Paket für sich
const MAX_LIST = 300, MAX_APPS = 40, MAX_PACKAGES = 150;       // mehr Anwendungen lassen sich im Bild weder zeichnen noch lesen
const keyOf = (p) => `p:${p.kind}/${p.name}`;
const short = (text) => (text.length > 26 ? `${text.slice(0, 25)}…` : text);
const kindOf = (p) => word(state.schema.package_kinds[p.kind]);
const layerOf = (p) => { const i = LAYERS.findIndex((l) => l.kinds.includes(p.kind)); return i < 0 ? LIBRARIES : i; };
const everyApp = new WeakMap();      // Anwendungen je Paket, das Paket ändert sich nie
const allApps = (p) => everyApp.get(p) ?? everyApp.set(p, [...new Set(Object.values(p.versions).flat())]).get(p);
/** Anwendungen eines Pakets, die im Bild stehen */
const appsOf = (p) => (drawn ? allApps(p).filter((id) => drawn.has(id)) : allApps(p));

let drawn = null, withSbom = 0, all = [], found = [], finding = null, byKey = new Map(), nodes = [], edges = [], collapsed = new Set(), selected = "", picked = "", active = "", zoom = 1, box = [0, 0, 1, 1], orderKey = "", order = [], bands = [];

/** Reihenfolge in der obersten Schicht: Anwendungen mit vielen gemeinsamen Paketen nebeneinander. */
function placeApps(app) {
  let ids = state.systems.filter((s) => s.packages).map((s) => s.id);
  const total = ids.length;
  drawn = null;
  if (total > MAX_APPS) {      // die mit den meisten Treffern, und immer die ausgewählte
    const hits = new Map(ids.map((id) => [id, id === app ? Infinity : 0]));
    for (const p of found) for (const id of allApps(p)) if (hits.has(id)) hits.set(id, hits.get(id) + 1);
    const most = ids.toSorted((a, b) => hits.get(b) - hits.get(a)).slice(0, MAX_APPS);
    drawn = new Set(most);
    ids = ids.filter((id) => drawn.has(id));
  }
  withSbom = total;
  const key = ids.join() + all.length;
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

// ---------- Schichten über den Anwendungen ----------
const NONE = "";       // ohne Abteilung oder Gruppe
/** Abteilungen oder Gruppe einer Anwendung, mindestens "ohne" */
const partsOf = (id, field) => (systemOf(id)?.values[field] || NONE).split(",");
const familyOf = (id) => `f:${partsOf(id, "family")[0]}`;
/** Woran die Pakete einer Anwendung hängen: an ihr selbst oder an der zugeklappten Gruppe */
const anchorOf = (id) => (collapsed.has(familyOf(id)) ? familyOf(id) : `a:${id}`);

function upperNodes(type, field, prefix, none) {
  if (!fieldOf(field)) return [];
  const members = new Map();
  for (const id of order) for (const part of partsOf(id, field)) members.set(part, [...(members.get(part) ?? []), id]);
  const options = fieldOf(field).options;
  return [...options.map((o) => o.id).filter((id) => members.has(id)), ...(members.has(NONE) ? [NONE] : [])].map((id) => {
    const o = options.find((x) => x.id === id);
    return { key: prefix + id, type, layer: LAYERS.findIndex((l) => l.type === type), label: o?.label ?? none, name: o?.name ?? "", own: members.get(id), blank: id === NONE };
  });
}

/** Sagen, was im Bild fehlt, sonst wirkt es vollständig */
function limits(packages) {
  const shown = packages.slice(0, MAX_PACKAGES).reduce((sum, n) => sum + n.members.length, 0), parts = [
    drawn && tr(`${MAX_APPS} von ${withSbom} KI-Anwendungen`, `${MAX_APPS} of ${withSbom} AI applications`), packages.length > MAX_PACKAGES && tr(`${shown} von ${found.length} Paketen`, `${shown} of ${found.length} packages`)].filter(Boolean);
  $("g-limit").hidden = !parts.length;
  $("g-limit").textContent = parts.length ? tr(`Das Bild zeigt ${parts.join(" und ")}: die Anwendungen mit den meisten Treffern und die Pakete, die am weitesten verbreitet sind. Suche und Filter grenzen ein, Tabelle und Excel-Datei enthalten alles.`,
    `The picture shows ${parts.join(" and ")}: the applications with the most matches and the most widely used packages. Search and filters narrow it down, the table and the Excel file contain everything.`) : "";
}

/** Pakete mit gleicher Art und gleichen Anwendungen zusammenfassen. Modelle und das ausgewählte Paket bleiben einzeln. */
function buildNodes() {
  const groups = new Map();
  for (const p of found) {
    const alone = found.length <= SINGLE_UP_TO || p.kind === "model" || keyOf(p) === picked;
    const key = alone ? keyOf(p) : `g:${p.kind}/${[...new Set(appsOf(p).map(anchorOf))].sort().join()}`;
    (groups.get(key) ?? groups.set(key, []).get(key)).push(p);
  }
  const used = new Set(found.flatMap(appsOf));
  const families = upperNodes("family", "family", "f:", tr("ohne Gruppe", "no group")), departments = upperNodes("dept", "department", "d:", tr("ohne Abteilung", "no department"));
  nodes = [...departments, ...families, ...order.filter((id) => anchorOf(id) === `a:${id}`).map((id) => ({ key: `a:${id}`, type: "app", id, own: [id], layer: APPS, label: systemOf(id).values.name }))];
  for (const n of nodes) n.every = drawn && n.type !== "app" ? state.systems.filter((s) => s.packages && partsOf(s.id, n.type === "family" ? "family" : "department").includes(n.key.slice(2))).map((s) => s.id) : n.own;
  for (const n of nodes) n.used = n.own.some((id) => used.has(id));
  for (const [key, list] of groups) {
    const single = list.length < GROUP_FROM ? list.map((p) => [keyOf(p), [p]]) : [[key, list]];
    for (const [k, members] of single) {
      const p = members[0], many = members.length > 1;
      nodes.push({ key: k, type: many ? "group" : p.kind === "model" ? "model" : "package", members, apps: [...new Set(members.flatMap(appsOf))], every: [...new Set(members.flatMap(allApps))], layer: layerOf(p), label: many ? kindOf(p) : short(p.name),
        r: many ? Math.min(34, 15 + Math.sqrt(members.length)) : p.kind === "model" ? 10 : 7 });
    }
  }
  const packages = nodes.filter((n) => n.members).sort((a, b) => (b.key === picked) - (a.key === picked) || b.every.length - a.every.length || b.members.length - a.members.length);
  if (packages.length > MAX_PACKAGES) nodes = [...nodes.filter((n) => !n.members), ...packages.slice(0, MAX_PACKAGES)];
  limits(packages);
  for (const n of nodes) {
    if (n.type === "family") n.label += collapsed.has(n.key) ? ` (${n.own.length})` : "";
    n.w = n.own ? n.label.length * 8 + 28 : Math.max(n.label.length * 7.4, n.r * 2) + 10;
    n.h = n.own ? 40 : (n.r + 20) * 2;
  }
  for (const n of nodes) {
    n.vulns = finding ? (n.members ? [finding] : []) : n.members ? [...new Set(n.members.flatMap(vulnsOf))] : n.type === "app" ? vulnsOfSystem(n.id) : [];
    n.worst = worst(n.vulns);
  }
  const at = new Map(nodes.map((n) => [n.key, n]));
  // Eine Kante führt vom unteren zum oberen Knoten und kennt die Anwendungen, für die sie steht
  const link = (low, high, apps) => (low && high ? [{ low, high, apps }] : []), common = (x, y) => x.filter((id) => y.includes(id));
  edges = nodes.filter((n) => n.apps).flatMap((n) => [...new Set(n.apps.map(anchorOf))].flatMap((key) => link(n, at.get(key), n.apps.filter((id) => anchorOf(id) === key))));
  const [upper, middle] = [departments, families].sort((x, y) => (x[0]?.layer ?? 0) - (y[0]?.layer ?? 0)), direct = middle.length ? middle : upper;
  for (const n of nodes.filter((x) => x.type === "app")) edges.push(...direct.filter((m) => m.own.includes(n.id)).flatMap((m) => link(n, m, [n.id])));
  if (middle.length) for (const m of middle) for (const u of upper) if (common(m.own, u.own).length) edges.push(...link(m, u, common(m.own, u.own)));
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

const sizeOf = (n) => n.members?.length ?? 0;
/** Größte Gruppe zuerst, einzelne Pakete am Ende, bei gleicher Größe nach dem Alphabet */
const bySize = (a, b) => sizeOf(b) - sizeOf(a) || a.label.localeCompare(b.label, "de") || a.key.localeCompare(b.key);

/** Der Reihe nach auf etwa gleich breite Zeilen verteilen, gelesen wird von links nach rechts und dann die nächste Zeile. */
function fillRows(list, width) {
  const all = list.reduce((sum, n) => sum + n.w + GAP_X, 0), count = Math.ceil(all / width), rows = Array.from({ length: count }, () => []);
  let used = 0;
  for (const n of list) { rows[Math.min(count - 1, Math.floor(((used + n.w / 2) / all) * count))].push(n); used += n.w + GAP_X; }
  return rows.filter((row) => row.length);
}

/** Zeile mit gleichen Abständen in die Mitte setzen */
function spread(row) {
  const wide = row.reduce((sum, n) => sum + n.w, 0), gap = Math.min(MAX_GAP, Math.max(GAP_X, (WIDTH - wide) / row.length));
  let x = (WIDTH - wide - gap * (row.length - 1)) / 2;
  for (const n of row) { n.tx = x + n.w / 2; x += n.w + gap; }
}

/** Schicht für Schicht. Abteilungen, Gruppen und Anwendungen behalten ihre Reihenfolge, darunter ordnet die Größe. */
function layout() {
  let y = 0;
  bands = [];
  LAYERS.forEach((layer, index) => {
    const own = nodes.filter((n) => n.layer === index);
    if (!own.length) return;
    const below = index > APPS, top = y;
    if (below) own.sort(bySize);
    else own.forEach((n, i) => { n.tx = ((i + 0.5) / own.length) * WIDTH; });
    const rows = fillRows(own, WIDTH * 0.92);
    if (below) rows.forEach(spread);
    y += LABEL;
    for (const row of rows) {
      const high = Math.max(...row.map((n) => n.h));
      placeRow(row, y + high / 2);
      y += high + GAP_Y;
    }
    bands.push({ label: layer.label, y: top, h: y - top });
    y += BAND;
  });
  const right = Math.max(WIDTH, ...nodes.map((n) => n.x + n.w / 2));
  box = [-20, -4, right + 40, y - BAND + 8];
}

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;
const TITLES = { app: tr("KI-Anwendung", "AI application"), family: tr("Anwendungsgruppe", "Application group"), dept: tr("Abteilung", "Department") };
const flaws = (n) => (n.vulns.length ? `, ${plural(n.vulns.length, tr("Sicherheitslücke", "Vulnerability"), tr("Sicherheitslücken", "Vulnerabilities"))}` : "");
const nameOf = (n) => (n.own ? `${word(n.label)}, ${TITLES[n.type]}${n.type === "app" ? "" : ` ${tr(`mit ${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}`, `with ${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}`)}`}${n.used ? "" : tr(", nicht betroffen", ", not affected")}`
  : n.type === "group" ? tr(`${n.members.length} ${n.label}, Pakete mit gleichen Verbindungen in ${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}`, `${n.members.length} ${word(n.label)}, packages with the same connections in ${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}`)
    : `${n.members[0].name}, ${kindOf(n.members[0])}, in ${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}`) + flaws(n);

/** Marke mit Ausrufezeichen am Knoten, Zahl der Lücken steht in Namen und Auswahl */
const warning = (n) => (n.worst ? `<g class="flaw flaw-${n.worst}" transform="translate(${n.own ? `${(n.w / 2 - 2).toFixed(1)} -17` : n.r < 14 ? `${n.r + 6} ${-n.r - 5}` : `${(n.r * 0.8).toFixed(1)} ${(-n.r * 0.8).toFixed(1)}`})"><circle r="8"/><text y="4">!</text></g>` : "");

function shape(n) {
  if (n.own) return `<rect class="ring" x="${-n.w / 2 - 5}" y="-22" width="${n.w + 10}" height="44"/><rect class="shape" x="${-n.w / 2}" y="-17" width="${n.w}" height="34"/><text y="5">${esc(word(n.label))}</text>`;
  const mark = n.type === "model" ? `<rect class="shape" x="-9" y="-9" width="18" height="18" transform="rotate(45)"/>` : `<circle class="shape" r="${n.r}"/>`;
  return `<circle class="ring" r="${n.r + 6}"/><circle r="${Math.max(n.r, 14)}" fill="transparent"/>${mark}${n.type === "group" ? `<text class="amount" y="5">${n.members.length}</text> ` : ""}<text y="${n.r + 16}">${esc(word(n.label))}</text>`;
}

/** Was zur Auswahl gehört: betroffene Anwendungen und die Kanten nach oben und unten */
function mark() {
  const svg = $("g-svg"), n = nodes.find((x) => x.key === selected), on = new Set([selected]), lit = new Set(), whole = !n && finding, affected = n ? n.own ?? n.apps : whole ? systemsOf(finding) : [];
  for (const e of n || whole ? edges : []) {
    const down = !!e.low.apps;       // Kante zu einem Paket
    if (down && whole) { lit.add(e); on.add(e.low.key).add(e.high.key); }      // eine Lücke: alle Wege von ihren Paketen bis zu den Abteilungen
    else if (down ? (n.own ? e.apps.some((id) => affected.includes(id)) : e.low === n) : e.apps.some((id) => affected.includes(id)) && (n?.type !== e.high.type || n === e.high)) { lit.add(e); on.add(e.low.key).add(e.high.key); }
  }
  svg.classList.toggle("focused", !!n || !!whole);
  svg.querySelectorAll(".node").forEach((el) => {
    el.classList.toggle("on", on.has(el.dataset.key));
    el.classList.toggle("selected", el.dataset.key === selected);
    el.setAttribute("aria-pressed", el.dataset.key === selected);
    el.setAttribute("tabindex", el.dataset.key === active ? 0 : -1);
  });
  svg.querySelectorAll(".edge").forEach((el, i) => el.classList.toggle("on", lit.has(edges[i])));
}

/** Auswirkung in einem Satz: wie viele Anwendungen und welche Abteilungen */
function impact(ids) {
  const field = fieldOf("department"), text = `${tr("Betrifft", "Affects")} <strong>${plural(ids.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}</strong>`;
  if (!field) return `<p class="impact">${text}.</p>`;
  const found = field.options.filter((o) => ids.some((id) => partsOf(id, "department").includes(o.id))), without = ids.filter((id) => partsOf(id, "department")[0] === NONE).length;
  return `<p class="impact">${text}${found.length ? ` in <strong>${plural(found.length, tr("Abteilung", "Department"), tr("Abteilungen", "Departments"))}</strong>: ${esc(found.map((o) => o.label).join(", "))}` : ""}.${without ? ` ${tr(`Ohne eingetragene Abteilung: ${without}.`, `Without a department: ${without}.`)}` : ""}</p>`;
}

const list = (packages) => `<ul>${packages.slice(0, MAX_LIST).map((p) => `<li><button type="button" class="expand" data-pick="${esc(keyOf(p))}">${esc(p.name)}</button><span class="sub">${allApps(p).length}</span></li>`).join("")}</ul>${packages.length > MAX_LIST ? `<p class="hint">${tr(`Gezeigt werden die ersten ${MAX_LIST}. Bitte die Suche eingrenzen.`, `Showing the first ${MAX_LIST}. Please narrow your search.`)}</p>` : ""}`;

/** Die schwersten Lücken zuerst, der Rest steht in der Tabelle */
const flawList = (vulns, link) => (vulns.length && !finding ? `<h3>${plural(vulns.length, tr("Sicherheitslücke", "Vulnerability"), tr("Sicherheitslücken", "Vulnerabilities"))}</h3>
  <ul class="flaws">${vulns.slice(0, 5).map((f) => `<li><button type="button" class="expand" data-vulns data-vuln-focus="${esc(f.id)}">${esc(f.id)}</button><span>${severity(f)}${exploitedHtml(f)}</span></li>`).join("")}</ul>
  <p><button type="button" class="secondary" data-vulns ${link}>${tr("Alle in der Tabelle", "All in the table")}</button></p>` : "");

function info() {
  const n = nodes.find((x) => x.key === selected);
  $("g-table").textContent = n ? tr("Auswahl als Excel-Tabelle", "Selection as Excel file") : tr("Graph als Excel-Tabelle", "Graph as Excel file");
  if (!n && finding) {
    const names = some(systemsOf(finding), (id) => `<a href="#${esc(id)}">${esc(systemOf(id)?.values.name)}</a>`);
    $("g-info").innerHTML = `<h2>${idHtml(finding)}</h2><p>${severity(finding)} ${exploitedHtml(finding)}</p>${impact(systemsOf(finding))}<p>${names}</p><p>${esc(finding.summary)}</p>
      <dl>${finding.hits.map((h) => `<div><dt><strong>${esc(h.name)}</strong> <span class="mono">${esc(h.version)}</span></dt><dd>${h.fixed ? `${tr("behoben ab", "fixed from")} <span class="mono">${esc(h.fixed)}</span>` : tr("keine Behebung bekannt", "no fix known")}</dd></div>`).join("")}</dl>
      <p class="sub">${tr(`Quelle: ${esc(finding.sources.join(", "))}`, `Source: ${esc(finding.sources.join(", "))}`)}</p>`;
    return;
  }
  if (!n) { $("g-info").innerHTML = tr('<h2>Nichts ausgewählt</h2><p class="hint">Paket auswählen: betroffene KI-Anwendungen und Versionen. KI-Anwendung auswählen: ihre Pakete.</p>', '<h2>Nothing selected</h2><p class="hint">Select a package: affected AI applications and versions. Select an AI application: its packages.</p>'); return; }
  if (n.type === "app") {
    const own = found.filter((p) => appsOf(p).includes(n.id)), kinds = Map.groupBy(own, (p) => p.kind);
    $("g-info").innerHTML = `<h2>${esc(word(n.label))}</h2><p><a href="#${esc(n.id)}">${tr("Factsheet öffnen", "Open factsheet")}</a></p>${flawList(n.vulns, `data-app="${esc(n.id)}"`)}<p class="sub">${plural(own.length, tr("Paket", "Package"), tr("Pakete", "Packages"))} ${tr("nach Suche und Filter. Die Zahl nennt die KI-Anwendungen mit diesem Paket.", "matching search and filters. The number shows the AI applications with this package.")}</p>
      ${[...kinds].sort((a, b) => (b[0] === "model") - (a[0] === "model") || b[1].length - a[1].length).map(([kind, ps]) => `<details ${ps.length <= 20 ? "open" : ""}><summary>${esc(state.schema.package_kinds[kind])}: ${ps.length}</summary>${list(ps)}</details>`).join("")}`;
  } else if (n.own) {
    const mine = new Set(n.every), own = found.filter((p) => allApps(p).some((id) => mine.has(id)));
    $("g-info").innerHTML = `<h2>${esc(n.type === "family" ? n.label.replace(/ \(\d+\)$/, "") : n.label)}</h2><p class="sub">${esc([TITLES[n.type], n.name].filter(Boolean).join(", "))}</p>
      ${n.type === "family" ? `<button type="button" class="secondary" data-fold="${esc(n.key)}">${collapsed.has(n.key) ? tr("Aufklappen", "Expand") : tr("Zu einem Knoten zuklappen", "Collapse into one node")}</button>` : ""}
      <p>${plural(n.every.length, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}: ${some(n.every, (id) => `<a href="#${esc(id)}">${esc(systemOf(id).values.name)}</a>`)}</p>
      ${n.blank ? `<p class="hint">${tr("Die Zuordnung steht im Factsheet der Anwendung.", "The assignment is in the factsheet of the application.")}</p>` : ""}<p class="sub">${plural(own.length, tr("Paket", "Package"), tr("Pakete", "Packages"))} ${tr("nach Suche und Filter.", "matching search and filters.")}</p>`;
  } else if (n.type === "group") {
    $("g-info").innerHTML = `<h2>${tr(`${esc(word(n.label))}: ${n.members.length} Pakete`, `${esc(word(n.label))}: ${n.members.length} packages`)}</h2>${impact(n.every)}<p>${tr("Stecken in:", "Contained in:")} ${some(n.every, (id) => `<a href="#${esc(id)}">${esc(systemOf(id)?.values.name)}</a>`)}.</p>${list(n.members)}`;
  } else {
    const p = n.members[0], count = Object.keys(p.versions).length;
    $("g-info").innerHTML = `<h2>${esc(p.name)}</h2><p class="sub">${esc(kindOf(p))}, in ${plural(p.systems, tr("KI-Anwendung", "AI application"), tr("KI-Anwendungen", "AI applications"))}, ${plural(count, "Version", tr("Versionen", "Versions"))}</p>${impact(n.every)}${flawList(n.vulns, `data-search="${esc(p.name)}"`)}${versionList(p)}`;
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
  $("g-svg").innerHTML = `<g aria-hidden="true">${bands.map((l) => `<rect class="band" x="-14" y="${f(l.y)}" width="${f(box[2] - 12)}" height="${f(l.h)}"/>`).join("")}${edges.map(({ low: n, high: app }) => { const middle = (n.y + app.y) / 2;
      return `<path class="edge" d="M${f(app.x)} ${f(app.y)}C${f(app.x)} ${f(middle)} ${f(n.x)} ${f(middle)} ${f(n.x)} ${f(n.y)}"/>`; }).join("")}${bands.map((l) => `<text class="band-label" x="-4" y="${f(l.y + 19)}">${esc(word(l.label))}</text>`).join("")}</g>`
    + nodes.map((n) => `<g class="node ${n.type}${n.own && !n.used ? " off" : ""}" data-key="${esc(n.key)}" role="button" aria-label="${esc(nameOf(n))}" transform="translate(${f(n.x)} ${f(n.y)})"><title>${esc(nameOf(n))}</title>${shape(n)}${warning(n)}</g>`).join("");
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

export function drawGraph(matching, packages, app, vulnerability = null) {
  if (vulnerability !== finding) { selected = picked = ""; finding = vulnerability; }
  found = matching;
  if (packages !== all) { all = packages; byKey = new Map(all.map((p) => [keyOf(p), p])); }
  placeApps(app);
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
  const fold = (keys, shut) => { for (const key of keys) if (shut) collapsed.add(key); else collapsed.delete(key); $("g-fold").textContent = collapsed.size ? tr("Gruppen aufklappen", "Expand groups") : tr("Gruppen zuklappen", "Collapse groups"); draw(); };
  $("g-fold").hidden = !fieldOf("family");
  $("g-fold").addEventListener("click", () => fold(nodes.filter((n) => n.type === "family" && !n.blank).map((n) => n.key), !collapsed.size));
  $("g-info").addEventListener("click", (e) => { const key = e.target.closest("[data-fold]")?.dataset.fold; if (key) { fold([key], !collapsed.has(key)); $("g-info").focus(); } });
  $("g-table").hidden = !edits("action.export");
  $("g-table").addEventListener("click", async () => {
    const n = nodes.find((x) => x.key === selected), mine = new Set(n?.own ? n.every : []), list = n?.members ?? (n ? found.filter((p) => allApps(p).some((id) => mine.has(id))) : found);
    $("g-msg").textContent = "";
    try { await api.exportPackages(list.map((p) => [p.kind, p.name]), n?.own ? n.every : null); } catch (err) { $("g-msg").innerHTML = errorHtml(err.message); }
  });
  $("g-info").addEventListener("click", (e) => { const key = e.target.closest("[data-pick]")?.dataset.pick; if (key && byKey.has(key)) { select(key); $("g-info").focus(); } });
  $("g-in").addEventListener("click", () => scale(zoom * 1.35));
  $("g-out").addEventListener("click", () => scale(zoom / 1.35));
  $("g-fit").addEventListener("click", () => scale(1));
  addEventListener("resize", () => { if (nodes.length && !$("p-graph").hidden && !$("packages").hidden) size(); });
}
