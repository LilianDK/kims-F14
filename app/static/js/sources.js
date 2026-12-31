// Datenkatalog: alle Daten über alle KI-Anwendungen hinweg, dazu der Abschnitt „Genutzte Daten“ auf der Detailseite
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { api } from "./api.js";
import { control, fitTextareas, plain, readFields } from "./fields.js";
import { edits, empty, fieldOf, nameOf, reads, shown, state } from "./state.js";
import { tr, word } from "./lang.js";

const ROLES = { test: tr("Testdaten", "Test data"), validation: tr("Validierungsdaten", "Validation data"), training: tr("Trainingsdaten", "Training data") };
let data = { sources: [], datasets: [] }, models = [], view = "entries", target = null;     // models: Attribute je Anwendung aus dem Datenmodell

const fields = () => state.schema.source_fields, field = (key) => fields().find((f) => f.key === key);
const mayLink = () => edits("source.systems"), mayCreate = () => edits("source.name"), mayEdit = () => mayLink() || fields().some((f) => f.editable);
const text = (s, key) => (field(key) ? shown(field(key), s.values[key]) : "");
const flag = (value) => (value === "ja" ? tr('<span class="flagged"><span aria-hidden="true">⚑</span> Ja</span>', '<span class="flagged"><span aria-hidden="true">⚑</span> Yes</span>') : "");

export async function loadSources() {
  if (reads("source.name")) data = await api.sources();
}

// ---------- Ansicht ----------
/** Spalten der Übersicht. Fehlt der Rolle das Recht auf ein Feld, fehlt die Spalte. */
const COLUMNS = [
  { key: "dk_usage", label: tr("Verwendung", "Use"), dataset: (d) => ROLES[d.role] },
  { key: "dk_pii", label: "PII", cell: (s) => flag(s.values.dk_pii), dataset: (d) => esc(d.values["dataset_collection.PII"] ?? "") },
  { key: "dk_security", label: tr("Sicherheitsklasse", "Security class") }, { key: "dk_department", label: tr("Verantwortliche Abteilung", "Responsible department") }, { key: "dk_owner", label: tr("Verantwortliche Person", "Responsible person") }];
const columns = () => COLUMNS.filter((c) => field(c.key));
const apps = (ids) => ids.map((id) => `<a href="#${esc(id)}">${esc(nameOf(id))}</a>`).join(", ");
const open = tr('<span class="open">offen</span>', '<span class="open">open</span>');

const proposed = tr('<span class="flagged"><span aria-hidden="true">⚑</span> Ja</span> <span class="sub">Vorschlag</span>', '<span class="flagged"><span aria-hidden="true">⚑</span> Yes</span> <span class="sub">suggestion</span>');
const filled = (list, values) => tr(`${list.filter((f) => values[f.key]).length} von ${list.length} Angaben ausgefüllt`, `${list.filter((f) => values[f.key]).length} of ${list.length} details filled in`);
const lines = (value) => (value ?? "").split("\n").map((line) => line.trim()).filter(Boolean);
const count = (m) => m.objects.reduce((sum, o) => sum + o.attributes.length, 0);

/** Alle Attribute als flache Liste: aus den Datenmodellen, dazu was in Einträgen und Datensätzen als Attribute eingetragen ist */
const flat = () => [...models.flatMap((m) => m.objects.flatMap((o) => o.attributes.map((x) => ({ ...x, systems: m.system ? [m.system] : [], object: o.title })))),
  ...data.sources.flatMap((s) => lines(s.values.dk_attributes).map((label) => ({ id: s.number, label, type: "", meaning: "", note: tr("im Datenkatalog eingetragen", "entered in the data catalogue"), used: [], pii: false, systems: s.systems, object: s.values.name }))),
  ...data.datasets.flatMap((d) => lines(d.values["dataset_structure.fields"]).map((label) => ({ id: d.number, label, type: "", meaning: "", note: tr("im Datenprofil unter „Felder“ eingetragen", "entered in the data profile under “Fields”"), used: [], pii: false, systems: [d.system], object: d.values.dataset_name })))];

function modelRow(m) {
  const cells = { dk_usage: esc(field("dk_usage")?.options[0]?.label), dk_pii: m.objects.some((o) => o.attributes.some((x) => x.pii)) ? proposed : "" };
  return `<tr><td>${tr("Modell", "Model")}</td><th scope="row">${m.objects.length ? `<button type="button" class="link" data-model="${esc(m.system)}">${tr(`Datenmodell von ${esc(m.name)}`, `Data model of ${esc(m.name)}`)}</button><span class="sub">${tr(`${m.objects.length} Objekte, ${count(m)} Attribute`, `${m.objects.length} objects, ${count(m)} attributes`)}${m.stand ? tr(`, Stand ${esc(m.stand)}`, `, as of ${esc(m.stand)}`) : ""}</span>`
    : `${tr(`Datenmodell von ${esc(m.name)}`, `Data model of ${esc(m.name)}`)}<span class="sub"><span class="open">${tr("Attribute offen", "Attributes open")}</span>${tr(", es ist kein Datenmodell bekannt", ", no data model is known")}</span>`}</th>
    ${columns().map((c) => `<td>${(m.objects.length && cells[c.key]) || (c.key in cells && m.objects.length ? "" : open)}</td>`).join("")}<td>${m.system ? apps([m.system]) : "KIMS"}</td></tr>`;
}

/** Datenprofil eines Datensatzes vollständig, auch was noch offen ist */
function openSet(d) {
  const list = state.schema.dataset_fields;
  $("ob-title").textContent = `${d.number} ${d.values.dataset_name}`;
  $("ob-body").innerHTML = `<p class="hint">${tr(`${ROLES[d.role]} von ${apps([d.system])}, ${filled(list, d.values)}. Ändern geht bei der KI-Anwendung im Abschnitt „Datensätze“.`, `${ROLES[d.role]} of ${apps([d.system])}, ${filled(list, d.values)}. Edit it at the AI application in the section “Data sets”.`)}</p>
    <dl class="profile">${list.map((f) => `<div><dt>${f.number ? `${f.number} ` : ""}${esc(word(f.label))}</dt><dd class="${d.values[f.key] ? "" : "open"}">${esc(d.values[f.key]) || tr("offen", "open")}</dd></div>`).join("")}</dl>`;
  $("ob-dialog").showModal();
}

function rows() {
  const words = $("dk-search").value.trim().toLowerCase(), app = $("dk-app").value, origin = $("dk-origin").value;
  const wanted = [...$("dk-filters").querySelectorAll("select")].filter((x) => x.value).map((x) => [x.dataset.field, x.value]);
  const inText = (parts) => !words || parts.join(" ").toLowerCase().includes(words);
  const sources = ["ds", "dm"].includes(origin) ? [] : data.sources.filter((s) => (!app || s.systems.includes(app)) && wanted.every(([k, v]) => (s.values[k] || "(offen)").split(",").includes(v))
    && inText([s.number, ...fields().map((f) => shown(f, s.values[f.key])), ...s.systems.map(nameOf)]));
  // Datensätze der Anwendungen kennen von den Filtern nur die Verwendung
  const usage = (d) => field("dk_usage")?.options.find((o) => o.label === ROLES[d.role])?.id;
  const sets = ["dk", "dm"].includes(origin) ? [] : data.datasets.filter((d) => (!app || d.system === app) && wanted.every(([k, v]) => k === "dk_usage" && usage(d) === v) && inText([d.number, nameOf(d.system), ROLES[d.role], ...Object.values(d.values)]));
  const live = field("dk_usage")?.options[0]?.id, personal = (m) => m.objects.some((o) => o.attributes.some((x) => x.pii));
  const known = ["dk", "ds"].includes(origin) ? [] : models.filter((m) => (!app || m.system === app) && wanted.every(([k, v]) => (k === "dk_usage" && v === live) || (k === "dk_pii" && v === (personal(m) ? "ja" : "(offen)"))) && inText([tr("Datenmodell von", "Data model of"), m.name]));
  return { sources, sets, known };
}

function drawEntries() {
  const { sources, sets, known } = rows(), total = data.sources.length + data.datasets.length + models.length;
  $("dk-head").innerHTML = `<tr><th scope="col">${tr("Nr.", "No.")}</th><th scope="col">Name</th>${columns().map((c) => `<th scope="col">${c.label}</th>`).join("")}<th scope="col">${tr("KI-Anwendungen", "AI applications")}</th></tr>`;
  $("dk-rows").innerHTML = sources.map((s) => `<tr><td class="mono nowrap">${esc(s.number)}</td><th scope="row"><button type="button" class="link" data-source="${esc(s.id)}">${esc(s.values.name)}</button>${text(s, "dk_description") ? `<span class="sub clip">${esc(text(s, "dk_description"))}</span>` : ""}<span class="sub">${filled(fields(), s.values)}</span></th>
    ${columns().map((c) => `<td>${c.cell?.(s) || esc(text(s, c.key)) || open}</td>`).join("")}<td>${apps(s.systems) || (reads("source.systems") ? tr('<span class="open">keine</span>', '<span class="open">none</span>') : "")}</td></tr>`).join("")
    + sets.map((d) => `<tr><td class="mono nowrap">${esc(d.number)}</td><th scope="row"><button type="button" class="link" data-set="${esc(d.id)}">${esc(d.values.dataset_name)}</button><span class="sub clip">${tr("Datensatz der Anwendung", "Data set of the application")}${d.values["dataset_description.summary"] ? `. ${esc(d.values["dataset_description.summary"])}` : ""}</span><span class="sub">${filled(state.schema.dataset_fields, d.values)}</span></th>
    ${columns().map((c) => `<td>${c.dataset ? `<span class="clip">${c.dataset(d)}</span>` || open : ""}</td>`).join("")}<td>${apps([d.system])}</td></tr>`).join("")
    + known.map(modelRow).join("");
  return [sources.length + sets.length + known.length, total, tr("Einträge", "Entries")];
}

/** Vorschlag nach Regeln oder von Hand gewählt. Wer den Katalog pflegt, ändert es mit einem Klick. */
function kindHtml(x) {
  const text = `${x.kind ? `<span class="kind kind-${x.kind}">${x.kind}</span>` : open}${x.kind && !x.chosen ? tr(' <span class="sub">Vorschlag</span>', ' <span class="sub">suggestion</span>') : ""}`;
  return x.chosen === undefined || !mayCreate() ? text : `${text}<button type="button" class="expand" data-kind="${esc(x.id)}" aria-label="${tr(`${esc(word(x.label))}: fachlich oder technisch ändern`, `${esc(word(x.label))}: change business or technical`)}">${tr("Ändern", "Change")}</button>`;
}

/** Auswahl anstelle des Knopfes, erst beim Klick, sonst stünden Tausende Auswahlfelder in der Tabelle */
function editKind(button) {
  const { kind: id } = button.dataset, x = models.flatMap((m) => m.objects.flatMap((o) => o.attributes)).find((a) => a.id === id), cell = button.closest("td");
  cell.innerHTML = `<select class="input" aria-label="${tr(`${esc(word(x.label))}: fachlich oder technisch`, `${esc(word(x.label))}: business or technical`)}">${[["", tr("Vorschlag von KIMS", "Suggestion by KIMS")], ["fachlich", "fachlich"], ["technisch", "technisch"]].map(([value, label]) => option(value, label, x.chosen ? x.kind : "")).join("")}</select>`;
  const select = cell.firstChild;
  select.focus();
  const back = () => { cell.innerHTML = kindHtml(x); };
  select.addEventListener("change", async () => {
    try { Object.assign(x, await api.saveAttributeKind(id, select.value)); $("dk-msg").textContent = tr(`${x.label}: gespeichert.`, `${x.label}: saved.`); } catch (err) { $("dk-msg").innerHTML = errorHtml(err.message); }
    back();
    cell.querySelector("button")?.focus();
  });
  select.addEventListener("keydown", (e) => { if (e.key === "Escape") { back(); cell.querySelector("button").focus(); } });
}

function drawAttributes() {
  const words = $("dk-search").value.trim().toLowerCase(), app = $("dk-app").value, all = flat();
  const kind = $("dk-kind").value;
  const found = all.filter((x) => (!app || x.systems.includes(app)) && (!kind || (x.kind || "offen") === kind) && (!words || [x.id, x.label, x.object, x.type, x.meaning, x.note, x.kind, x.filled, ...x.used, ...x.systems.map(nameOf)].map((t) => `${t} ${word(t)}`).join(" ").toLowerCase().includes(words)));
  const gaps = models.filter((m) => !m.objects.length && (!app || m.system === app) && !all.some((x) => x.systems.includes(m.system)));
  $("dk-gaps").textContent = gaps.length ? tr(`Noch ohne Attribute: ${gaps.map((m) => m.name).join(", ")}. Mit einem Eintrag im Datenkatalog lassen sie sich ergänzen.`, `Without attributes so far: ${gaps.map((m) => m.name).join(", ")}. Add them with an entry in the data catalogue.`) : "";
  $("dk-head").innerHTML = [tr("Attribut", "Attribute"), tr("Objekt", "Object"), tr("Datentyp", "Data type"), tr("Bedeutung", "Meaning"), tr("Fachlich oder technisch", "Business or technical"), tr("Befüllt durch", "Filled by"), tr("Verwendet für", "Used for"), "PII", tr("KI-Anwendungen", "AI applications")].map((h) => `<th scope="col">${h}</th>`).join("");
  $("dk-rows").innerHTML = found.map((x) => `<tr><th scope="row">${esc(word(x.label))}<span class="sub mono">${esc(x.id)}</span></th><td>${esc(x.object)}</td><td>${esc(x.type) || open}</td>
    <td>${esc(x.meaning) || (x.note ? "" : open)}${x.note ? `<span class="sub">${esc(x.note)}</span>` : ""}</td>
    <td>${kindHtml(x)}</td><td>${esc(x.filled) || open}</td><td>${x.used.map(esc).join(", ")}</td><td>${x.pii ? proposed : ""}</td><td>${apps(x.systems) || "KIMS"}</td></tr>`).join("");
  return [found.length, all.length, tr("Attribute", "Attributes")];
}

function render() {
  const attributes = view === "attributes", [found, total, what] = attributes ? drawAttributes() : drawEntries();
  $("dk-view").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
  $("dk-origin").hidden = $("dk-filters").hidden = attributes;
  $("dk-kind").hidden = $("dk-kinds").hidden = !attributes;
  $("dk-gaps").hidden = !attributes || !$("dk-gaps").textContent;
  $("dk-count").textContent = found === total ? total : tr(`${found} von ${total}`, `${found} of ${total}`);
  $("dk-what").textContent = what;
  $("dk-table").classList.toggle("attributes", attributes);
  $("dk-table").hidden = !found;
  $("dk-empty").hidden = !!found;
  $("dk-empty").textContent = total ? tr(`${attributes ? tr("Kein Attribut", "No attribute") : tr("Kein Eintrag", "No entry")} passt zu Suche und Filter.`, `${attributes ? tr("Kein Attribut", "No attribute") : tr("Kein Eintrag", "No entry")} matches search and filters.`) : tr(`Noch keine Daten erfasst.${mayCreate() ? tr(" Mit „+ Neuer Eintrag“ geht es los.", " Start with “+ New entry”.") : ""}`, `No data recorded yet.${mayCreate() ? tr(" Mit „+ Neuer Eintrag“ geht es los.", " Start with “+ New entry”.") : ""}`);
}

export async function openSources() {
  [models] = await Promise.all([api.sourceAttributes(), loadSources()]);
  $("dk-filters").innerHTML = fields().filter((f) => f.filter && f.options?.length).map((f) => `<select class="input" data-field="${esc(f.key)}" aria-label="${tr(`Nach ${esc(word(f.label))} filtern`, `Filter by ${esc(word(f.label))}`)}"><option value="">${tr(`${esc(word(f.label))}: alle`, `${esc(word(f.label))}: all`)}</option>
    ${f.options.map((o) => `<option value="${esc(o.id)}">${esc(word(o.label))}</option>`).join("")}<option value="(offen)">${tr("offen", "open")}</option></select>`).join("");
  $("dk-app").innerHTML = `<option value="">${tr("Alle KI-Anwendungen", "All AI applications")}</option>${state.systems.map((s) => `<option value="${esc(s.id)}">${esc(s.values.name)}</option>`).join("")}`;
  $("dk-add").hidden = !mayCreate();
  $("dk-msg").textContent = "";
  $("sources").hidden = false;
  render();
}

// ---------- Eintrag ----------
function fieldRow(f, value, edit) {
  const grouped = ["multi", "tests"].includes(f.type) || !edit;
  return `<div class="field">${grouped ? `<span class="label-text">${esc(word(f.label))}</span>` : `<label for="dk-f-${esc(f.key)}">${esc(word(f.label))}${f.required ? tr(" (Pflicht)", " (required)") : ""}</label>`}
    ${f.hint && edit ? `<p class="hint">${esc(f.hint)}</p>` : ""}${edit ? control(f, value, "dk-f") : plain(f, value)}</div>`;
}

function openEntry(source) {
  target = source;
  const values = source?.values ?? {}, edit = (f) => f.editable, linked = source?.systems ?? [];
  $("dk-title").textContent = source ? `${source.number} ${source.values.name}` : tr("Neuer Eintrag im Datenkatalog", "New entry in the data catalogue");
  $("dk-fields").innerHTML = state.schema.source_groups.map((g) => {
    const list = fields().filter((f) => f.group === g && (source || f.editable));
    return list.length ? `<h3>${esc(g)}</h3>${list.map((f) => fieldRow(f, values[f.key] ?? "", edit(f))).join("")}` : "";
  }).join("") + (reads("source.systems") && (source || mayLink()) ? `<h3>${tr("Genutzt von", "Used by")}</h3><div class="field">${mayLink() ? `<div class="checks" role="group" aria-label="${tr("Genutzt von KI-Anwendungen", "Used by AI applications")}">
    ${state.systems.map((s) => `<label><input type="checkbox" data-system="${esc(s.id)}" ${linked.includes(s.id) ? "checked" : ""}> ${esc(s.values.name)}</label>`).join("")}</div>` : `<div class="read">${apps(linked) || tr("keine", "none")}</div>`}</div>` : "")
    + (source?.history.length ? `<details><summary>${tr("Verlauf", "History")}</summary><ol class="history">${source.history.map((h) => `<li><strong>${esc(word(h.action))}</strong>${h.detail ? `: ${esc(word(h.detail))}` : ""}<span class="sub">${esc(h.user)}, ${moment(h.at)}</span></li>`).join("")}</ol></details>` : "");
  $("dk-save").hidden = !mayEdit();
  $("dk-remove").hidden = !source || !mayCreate();
  $("dk-remove").textContent = tr("Löschen", "Delete");
  $("dk-form-msg").textContent = "";
  $("dk-dialog").showModal();
  fitTextareas($("dk-form"));
}

async function run(action, message) {
  try {
    const answer = await action();
    data = answer;
    $("dk-dialog").close();
    render();
    $("dk-msg").textContent = message;
    ($("dk-rows").querySelector(`[data-source="${answer.id}"]`) ?? $("dk-search")).focus();      // die Liste wurde neu gezeichnet
  } catch (err) {
    $("dk-form-msg").innerHTML = errorHtml(err.message);
  }
}

// ---------- Detailseite einer Anwendung ----------
/** Angaben aus dem Katalog, die nicht zum Factsheet passen. Nur Hinweise, KIMS ändert nichts von selbst. */
function hints(system, used) {
  const result = [], pii = fieldOf("pii"), level = fieldOf("security_class"), order = (id) => level.options.findIndex((o) => o.id === id);
  const personal = used.filter((s) => s.values.dk_pii === "ja");
  if (pii && personal.length && system.values.pii !== "ja") result.push(tr(`Personenbezogene Daten in ${personal.map((s) => s.values.name).join(", ")}. Im Factsheet steht „${pii.label}“ auf ${shown(pii, system.values.pii) || "offen"}.`, `Personal data in ${personal.map((s) => s.values.name).join(", ")}. In the factsheet, “${pii.label}” is set to ${shown(pii, system.values.pii) || "offen"}.`));
  const top = level && used.filter((s) => s.values.dk_security).sort((a, b) => order(b.values.dk_security) - order(a.values.dk_security))[0];
  if (top && order(top.values.dk_security) > order(system.values.security_class)) result.push(tr(`${top.values.name} ist „${shown(level, top.values.dk_security)}“. Im Factsheet steht „${level.label}“ auf ${shown(level, system.values.security_class) || "offen"}.`, `${top.values.name} is “${shown(level, top.values.dk_security)}”. In the factsheet, “${level.label}” is set to ${shown(level, system.values.security_class) || "offen"}.`));
  return result;
}

export function renderUsed(system) {
  const used = data.sources.filter((s) => s.systems.includes(system.id));
  $("used-sources").innerHTML = `${hints(system, used).map((h) => `<div class="notice warn">${esc(h)}</div>`).join("")}
    ${used.map((s) => `<div class="ds-entry"><div><strong>${esc(s.values.name)}</strong> <span class="mono">${esc(s.number)}</span><span class="sub">${esc(["dk_usage", "dk_security"].map((k) => text(s, k)).filter(Boolean).join(", "))}${s.values.dk_pii === "ja" ? tr(" · PII enthalten", " · contains PII") : ""}</span></div></div>`).join("")
    || tr('<p class="hint">Noch keine Daten aus dem Datenkatalog zugeordnet.</p>', '<p class="hint">No data from the data catalogue assigned yet.</p>')}`;
}

export function initSources() {
  for (const id of ["dk-search", "dk-app", "dk-kind", "dk-origin", "dk-filters"]) $(id).addEventListener("input", render);
  $("dk-add").addEventListener("click", () => openEntry(null));
  $("dk-view").addEventListener("click", (e) => { const wanted = e.target.closest("[data-view]")?.dataset.view; if (wanted) { view = wanted; render(); } });
  $("dk-rows").addEventListener("click", (e) => {
    const { model, set } = e.target.closest("button")?.dataset ?? {};
    if (e.target.dataset.kind) editKind(e.target);
    if (set) openSet(data.datasets.find((d) => d.id === set));
    if (model === undefined) return;
    view = "attributes"; $("dk-app").value = model; $("dk-search").value = "";
    render();
    $("dk-search").focus();
  });
  $("ob-body").addEventListener("click", (e) => { if (e.target.closest("a[href^='#']")) $("ob-dialog").close(); });
  $("ob-dialog").querySelector("[data-close]").addEventListener("click", () => $("ob-dialog").close());
  $("dk-rows").addEventListener("click", (e) => { const id = e.target.closest("[data-source]")?.dataset.source; if (id) openEntry(data.sources.find((s) => s.id === id)); });
  $("dk-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("dk-dialog").close()));
  $("dk-dialog").addEventListener("click", (e) => { if (e.target.closest("a[href^='#']")) $("dk-dialog").close(); });
  $("dk-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const systems = mayLink() ? [...$("dk-fields").querySelectorAll("[data-system]:checked")].map((c) => c.dataset.system) : null;
    run(() => api.saveSource(target, readFields($("dk-form")), systems), tr("Gespeichert.", "Saved."));
  });
  $("dk-remove").addEventListener("click", () => {
    if ($("dk-remove").textContent === tr("Löschen", "Delete")) { $("dk-remove").textContent = tr("Endgültig löschen", "Delete permanently"); return; }      // erst der zweite Klick löscht
    run(() => api.removeSource(target), tr("Gelöscht.", "Deleted."));
  });
}
