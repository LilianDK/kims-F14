// Vorgabenkatalog: Stand je Anforderung aus Grundschutz++ und ISO 27001, für die Organisation und je KI-Anwendung
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, fieldOf, reads, state } from "./state.js";
import { tr, word } from "./lang.js";

const ORG = "", OPEN = "offen";
let data = null, scope = ORG, standard = "gspp", byId = new Map(), timer = 0;
const guidance = new Map();

const titleOf = (id) => (id === ORG ? "Organisation" : state.systems.find((s) => s.id === id)?.values.name ?? "");
const mayEdit = () => edits("area.standards") && (scope !== ORG || data.org_editable);
const entry = (id, r) => data.checks[id]?.[r.id] ?? { revision: 0, state: "", note: "" };

// Was für wen in Frage kommt, wie in app/standards.py
const goalsOf = (systems) => Object.keys(data.goals).filter((k) => systems.some((s) => data.high.includes(s.values[`protection_${k}`])));
const highOf = (id) => goalsOf(id === ORG ? state.systems : state.systems.filter((s) => s.id === id));
const applies = (r, id, high) => r.area === (id === ORG ? "org" : "app") && !r.withdrawn && (!r.raised || high.some((k) => r.goals[k] > 0));

function summary(id, which) {
  const high = highOf(id), mine = data.requirements.filter((r) => r.standard === which && applies(r, id, high)), count = (s) => mine.filter((r) => entry(id, r).state === s).length;
  return { total: mine.length, done: mine.length - count(""), met: count("erfuellt"), part: count("teilweise"), failed: count("nicht"), none: count("entfaellt") };
}
const figures = (s) => (s.total ? `${tr(`${s.done} von ${s.total} bearbeitet`, `${s.done} of ${s.total} completed`)}<span class="sub">${tr(`${s.met} erfüllt, ${s.part} teilweise, ${s.failed} nicht, ${s.none} nicht anwendbar`, `${s.met} met, ${s.part} partly, ${s.failed} not met, ${s.none} not applicable`)}</span>` : tr('<span class="open">noch nicht geladen</span>', '<span class="open">not loaded yet</span>'));

/** Alle Vorgaben zur Auswahl bei einer Maßnahme */
export const requirementOptions = () => (data?.requirements ?? []).filter((r) => !r.withdrawn).map((r) => ({ ref: r.id, label: `${r.label} ${r.title}` }));

export async function loadStandards() {
  clearTimeout(timer);
  if (!reads("area.standards")) return;
  data = await api.standards();
  byId = new Map(data.requirements.map((r) => [r.id, r]));
  // Beim ersten Start lädt der Katalog noch
  if (data.running) timer = setTimeout(async () => { if ($("standards").hidden) return; try { await loadStandards(); render(); } catch { /* beim nächsten Öffnen wieder */ } }, 4000);
}

// ---------- Übersicht ----------
function renderOverview() {
  $("st-overview").innerHTML = [ORG, ...state.systems.map((s) => s.id)].map((id) => `<tr ${id === scope ? 'class="current"' : ""}><th scope="row"><button type="button" class="link" data-scope="${esc(id)}" ${id === scope ? 'aria-current="true"' : ""}>${esc(titleOf(id))}</button></th>
    ${Object.keys(data.standards).map((k) => `<td>${figures(summary(id, k))}</td>`).join("")}</tr>`).join("");
  const { version, checked_at: at, error } = data.feed;
  $("st-feed").innerHTML = data.running ? tr("Grundschutz++ wird gerade vom BSI geladen.", "Grundschutz++ is being loaded from the BSI.") : `Grundschutz++: ${version ? tr(`Stand ${version.split("-").reverse().join(".")}, zuletzt geladen ${moment(at)}`, `As of ${version.split("-").reverse().join(".")}, last loaded ${moment(at)}`) : data.auto ? "noch nicht geladen" : tr("nicht geladen, das Laden ist abgeschaltet", "not loaded, loading is switched off")}.${error ? ` <strong>${tr("Letzter Versuch fehlgeschlagen:", "Last attempt failed:")}</strong> ${esc(error)}` : ""}`;
  $("st-refresh").hidden = !edits("area.standards") || !data.auto || data.running;
}

// ---------- Liste ----------
function filtered() {
  const words = $("st-search").value.trim().toLowerCase(), wanted = $("st-state").value, group = $("st-group").value, all = $("st-all").checked, high = highOf(scope);
  return data.requirements.filter((r) => r.standard === standard && (all || applies(r, scope, high) || (entry(scope, r).state && !r.withdrawn))
    && (!group || r.group === group) && (!wanted || (entry(scope, r).state || OPEN) === wanted)
    && (!words || [r.label, r.title, r.text, r.group, r.part, ...r.objects, entry(scope, r).note].map((t) => `${t} ${word(t)}`).join(" ").toLowerCase().includes(words)));
}

const linksHtml = (r) => (r.links.length ? `<p class="hint">${tr("Entspricht laut BSI:", "Equivalent according to the BSI:")} ${r.links.map((i) => byId.get(i)).filter(Boolean).map((x) => { const s = entry(scope, x).state; return `<button type="button" class="link" data-goto="${esc(x.id)}">${esc(word(x.label))}</button>${s ? ` (${esc(data.states[s])})` : ""}`; }).join(", ")}</p>` : "");

function item(r) {
  const now = entry(scope, r), edit = mayEdit(), id = esc(r.id);
  return `<div class="requirement" data-requirement="${id}"><div>
      <h3><span class="mono">${esc(word(r.label))}</span> ${esc(word(r.title))}${r.raised ? tr(' <span class="tag">erhöht</span>', ' <span class="tag">elevated</span>') : ""}${r.withdrawn ? tr(' <span class="tag">vom BSI zurückgezogen</span>', ' <span class="tag">withdrawn by the BSI</span>') : ""}</h3>
      ${r.text ? `<p>${esc(r.text)}</p>` : ""}${linksHtml(r)}
      ${r.standard === "gspp" ? `<details data-guidance="${id}"><summary>${tr("Hinweise des BSI", "Notes by the BSI")}<span class="visually-hidden"> ${tr(`zu ${esc(word(r.label))}`, `on ${esc(word(r.label))}`)}</span></summary><p></p></details>` : ""}</div>
    <div>${edit ? `<select class="input" data-part="state" aria-label="${tr(`Stand von ${esc(word(r.label))}`, `State of ${esc(word(r.label))}`)}"><option value="">${OPEN}</option>${Object.entries(data.states).map(([k, label]) => `<option value="${k}" ${k === now.state ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>
      <textarea class="input" rows="2" data-part="note" maxlength="${data.max_note}" placeholder="${tr("Nachweis oder Begründung", "Evidence or reason")}" aria-label="${tr(`Nachweis oder Begründung zu ${esc(word(r.label))}`, `Evidence or reason for ${esc(word(r.label))}`)}">${esc(now.note)}</textarea>`
    : `<strong>${esc(data.states[now.state] ?? OPEN)}</strong><p>${esc(now.note)}</p>`}
      <span class="sub" data-part="who">${who(now)}</span><span class="msg" data-part="msg" role="status"></span></div></div>`;
}
const who = (c) => (c.at ? `${c.user ? `${esc(c.user)}, ` : ""}${moment(c.at)}` : "");

function groupHead(items) {
  const done = items.filter((r) => entry(scope, r).state).length;
  return tr(`${done} von ${items.length} bearbeitet`, `${done} of ${items.length} completed`);
}

function renderList(open = [...$("st-list").querySelectorAll("details[data-group][open]")].map((d) => d.dataset.group)) {
  const found = filtered(), groups = Map.groupBy(found, (r) => r.group), few = found.length <= 25;
  $("st-title").textContent = `${data.standards[standard].title}: ${titleOf(scope)}`;
  $("st-count").textContent = found.length;
  $("st-list").innerHTML = [...groups].map(([name, items]) => `<details data-group="${esc(name)}" ${few || open.includes(name) ? "open" : ""}><summary><strong>${esc(name)}</strong> <span class="sub" data-count>${groupHead(items)}</span></summary><div data-items></div></details>`).join("");
  $("st-list").querySelectorAll("details[data-group][open]").forEach(fill);
  $("st-empty").hidden = found.length > 0;
  $("st-empty").textContent = data.requirements.some((r) => r.standard === standard) ? tr("Keine Vorgabe passt zu Suche und Filter.", "No requirement matches search and filters.") : tr("Grundschutz++ ist noch nicht geladen. KIMS holt den Katalog vom BSI, dafür braucht der Rechner Internet.", "Grundschutz++ has not been loaded yet. KIMS fetches the catalogue from the BSI, which requires internet access.");
  $("st-bulk").hidden = !mayEdit() || !found.length;
  $("st-bulk-count").textContent = found.length;
  $("st-export").href = `api/standards/export?system=${encodeURIComponent(scope)}`;
  $("st-note").textContent = data.standards[standard].note;
  const high = highOf(scope), asked = ["c", "i", "a"].filter((k) => fieldOf(`protection_${k}`)), app = state.systems.find((s) => s.id === scope);
  const missing = app && asked.some((k) => !app.values[`protection_${k}`]);
  $("st-scope-note").textContent = `${tr(`${scope === ORG ? tr("Gezeigt sind Vorgaben, die für die ganze Organisation gelten: Leitung, Personal, Gebäude, Netze.", "Shown are requirements for the whole organisation: management, staff, buildings, networks.") : tr("Gezeigt sind Vorgaben, die eine einzelne Anwendung und ihre Daten betreffen. Der Rest steht bei der Organisation.", "Shown are requirements for a single application and its data. The rest is listed under the organisation.")} ${high.length ? tr(`Erhöhte Anforderungen sind dabei für: ${high.map((k) => data.goals[k]).join(", ")}.`, `Elevated requirements are included for: ${high.map((k) => data.goals[k]).join(", ")}.`) : missing ? tr("Der Schutzbedarf ist im Factsheet noch offen, deshalb fehlen die erhöhten Anforderungen.", "The protection needs are still open in the factsheet, so the elevated requirements are missing.") : tr("Erhöhte Anforderungen fehlen, weil kein hoher Schutzbedarf eingetragen ist.", "Elevated requirements are missing because no high protection need has been entered.")} Die Auswahl ist ein Vorschlag von KIMS.`, `${scope === ORG ? tr("Gezeigt sind Vorgaben, die für die ganze Organisation gelten: Leitung, Personal, Gebäude, Netze.", "Shown are requirements for the whole organisation: management, staff, buildings, networks.") : tr("Gezeigt sind Vorgaben, die eine einzelne Anwendung und ihre Daten betreffen. Der Rest steht bei der Organisation.", "Shown are requirements for a single application and its data. The rest is listed under the organisation.")} ${high.length ? tr(`Erhöhte Anforderungen sind dabei für: ${high.map((k) => data.goals[k]).join(", ")}.`, `Elevated requirements are included for: ${high.map((k) => data.goals[k]).join(", ")}.`) : missing ? tr("Der Schutzbedarf ist im Factsheet noch offen, deshalb fehlen die erhöhten Anforderungen.", "The protection needs are still open in the factsheet, so the elevated requirements are missing.") : tr("Erhöhte Anforderungen fehlen, weil kein hoher Schutzbedarf eingetragen ist.", "Elevated requirements are missing because no high protection need has been entered.")} The selection is a suggestion by KIMS.`)}`;
}

/** Erst beim Aufklappen zeichnen, Grundschutz++ hat rund tausend Anforderungen */
function fill(details) {
  const box = details.querySelector("[data-items]");
  if (!box.children.length) box.innerHTML = filtered().filter((r) => r.group === details.dataset.group).map(item).join("");
}

function render() {
  renderOverview();
  $("st-standard").innerHTML = Object.entries(data.standards).map(([k, s]) => `<button type="button" class="ghost" data-standard="${k}" aria-pressed="${k === standard}">${esc(word(s.title))}</button>`).join("");
  const group = $("st-group").value, groups = [...new Set(data.requirements.filter((r) => r.standard === standard).map((r) => r.group))];
  $("st-group").innerHTML = `<option value="">${tr("Alle Themen", "All topics")}</option>${groups.map((g) => `<option value="${esc(g)}" ${g === group ? "selected" : ""}>${esc(g)}</option>`).join("")}`;
  renderList();
}

export async function openStandards() {
  await loadStandards();
  $("st-state").innerHTML = `<option value="">${tr("Jeder Stand", "Any state")}</option><option value="${OPEN}">${OPEN}</option>${Object.entries(data.states).map(([k, label]) => `<option value="${k}">${esc(label)}</option>`).join("")}`;
  $("st-bulk-state").innerHTML = Object.entries(data.states).map(([k, label]) => `<option value="${k}" ${k === "entfaellt" ? "selected" : ""}>${esc(label)}</option>`).join("");
  if (scope !== ORG && !titleOf(scope)) scope = ORG;
  $("st-msg").textContent = "";
  $("standards").hidden = false;
  render();
}

async function save(items) {
  const saved = await api.saveStandards(scope, items.map(([r, next]) => ({ id: r.id, revision: entry(scope, r).revision, ...next })));
  data.checks[scope] = { ...data.checks[scope], ...saved };
}

/** Jede Änderung wird sofort gespeichert. „Nicht anwendbar“ wartet auf die Begründung. */
async function changed(box) {
  const r = byId.get(box.dataset.requirement), part = (name) => box.querySelector(`[data-part=${name}]`), next = { state: part("state").value, note: part("note").value };
  if (next.state === "entfaellt" && !next.note.trim()) { part("msg").textContent = tr("Bitte noch begründen, dann wird gespeichert.", "Please add a reason, then it will be saved."); part("note").focus(); return; }
  try {
    await save([[r, next]]);
    part("msg").textContent = tr("Gespeichert.", "Saved.");
    part("who").innerHTML = who(entry(scope, r));
    const group = box.closest("details[data-group]");
    group.querySelector("[data-count]").textContent = groupHead(filtered().filter((x) => x.group === r.group));
    renderOverview();
  } catch (err) {
    part("msg").innerHTML = errorHtml(err.message);
  }
}

function choose(id) {
  scope = id;
  render();
  $("st-title").focus();
}

function goTo(id) {
  const r = byId.get(id);
  standard = r.standard;
  $("st-search").value = r.label;
  $("st-group").value = $("st-state").value = "";
  $("st-all").checked = true;
  render();
  $("st-title").focus();
}

// ---------- Detailseite einer Anwendung ----------
export function renderStandards(system) {
  if (!data) return;
  $("used-standards").innerHTML = Object.entries(data.standards).map(([k, s]) => `<div class="ds-entry"><div><strong>${esc(word(s.title))}</strong><br>${figures(summary(system.id, k))}</div></div>`).join("");
  $("standards-link").dataset.system = system.id;
}

export function initStandards() {
  for (const id of ["st-search", "st-state", "st-group", "st-all"]) $(id).addEventListener("input", () => renderList());
  $("standards-link").addEventListener("click", (e) => { scope = e.currentTarget.dataset.system; });
  $("st-overview").addEventListener("click", (e) => { const el = e.target.closest("[data-scope]"); if (el) choose(el.dataset.scope); });
  $("st-standard").addEventListener("click", (e) => { const key = e.target.closest("[data-standard]")?.dataset.standard; if (!key) return; standard = key; $("st-group").value = ""; render(); $("st-standard").querySelector(`[data-standard="${key}"]`).focus(); });
  $("st-list").addEventListener("toggle", async (e) => {
    if (!e.target.open) return;
    if (e.target.dataset.group !== undefined) fill(e.target);
    const id = e.target.dataset.guidance;
    if (!id) return;
    try {
      if (!guidance.has(id)) guidance.set(id, (await api.guidance(id)).text);
      e.target.querySelector("p").textContent = guidance.get(id) || tr("Keine weiteren Hinweise.", "No further notes.");
    } catch (err) { e.target.querySelector("p").innerHTML = errorHtml(err.message); }
  }, true);
  $("st-list").addEventListener("change", (e) => { const box = e.target.closest("[data-requirement]"); if (box) changed(box); });
  $("st-list").addEventListener("click", (e) => { const id = e.target.closest("[data-goto]")?.dataset.goto; if (id) goTo(id); });
  $("st-refresh").addEventListener("click", async () => {
    try { await api.refreshStandards(); await loadStandards(); render(); } catch (err) { $("st-msg").innerHTML = errorHtml(err.message); }
  });
  $("st-bulk").addEventListener("submit", async (e) => {
    e.preventDefault();
    const items = filtered().filter((r) => !entry(scope, r).state), next = { state: $("st-bulk-state").value, note: $("st-bulk-note").value };
    if (!items.length) { $("st-bulk-msg").textContent = tr("In der Auswahl ist nichts mehr offen.", "Nothing is open in the selection any more."); return; }
    try {
      await save(items.map((r) => [r, next]));
      $("st-bulk-note").value = "";
      render();
      $("st-bulk-msg").textContent = tr(`${items.length} offene Vorgaben eingetragen.`, `${items.length} open requirements recorded.`);
    } catch (err) { $("st-bulk-msg").innerHTML = errorHtml(err.message); }
  });
}
