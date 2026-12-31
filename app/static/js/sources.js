// Datenkatalog: alle Daten über alle KI-Anwendungen hinweg, dazu der Abschnitt „Genutzte Daten“ auf der Detailseite
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { control, fitTextareas, plain, readFields } from "./fields.js";
import { edits, empty, fieldOf, nameOf, reads, shown, state } from "./state.js";

const ROLES = { test: "Testdaten", validation: "Validierungsdaten", training: "Trainingsdaten" };
let data = { sources: [], datasets: [], objects: [] }, target = null;

const fields = () => state.schema.source_fields, field = (key) => fields().find((f) => f.key === key);
const mayLink = () => edits("source.systems"), mayCreate = () => edits("source.name"), mayEdit = () => mayLink() || fields().some((f) => f.editable);
const text = (s, key) => (field(key) ? shown(field(key), s.values[key]) : "");
const flag = (value) => (value === "ja" ? '<span class="flagged"><span aria-hidden="true">⚑</span> Ja</span>' : "");

export async function loadSources() {
  if (reads("source.name")) data = await api.sources();
}

// ---------- Ansicht ----------
/** Spalten der Übersicht. Fehlt der Rolle das Recht auf ein Feld, fehlt die Spalte. */
const COLUMNS = [
  { key: "dk_usage", label: "Verwendung", dataset: (d) => ROLES[d.role] },
  { key: "dk_pii", label: "PII", cell: (s) => flag(s.values.dk_pii), dataset: (d) => esc(d.values["dataset_collection.PII"] ?? "") },
  { key: "dk_security", label: "Sicherheitsklasse" }, { key: "dk_department", label: "Verantwortliche Abteilung" }, { key: "dk_owner", label: "Verantwortliche Person" }];
const columns = () => COLUMNS.filter((c) => field(c.key));
const apps = (ids) => ids.map((id) => `<a href="#${esc(id)}">${esc(nameOf(id))}</a>`).join(", ");
const open = '<span class="open">offen</span>';

/** Objekte von KIMS selbst: Attribute aus dem Datenmodell */
const own = () => state.systems.find((s) => s.values.name === "KIMS-F14");
const hasNames = (o) => o.attributes.some((a) => a.pii);
const proposed = '<span class="flagged"><span aria-hidden="true">⚑</span> Ja</span> <span class="sub">Vorschlag</span>';

function objectRow(o, words) {
  const hits = words ? o.attributes.filter((a) => `${a.id} ${a.label} ${a.meaning} ${a.note}`.toLowerCase().includes(words)).map((a) => a.label) : [];
  const cells = { dk_usage: esc(field("dk_usage")?.options[0]?.label), dk_pii: hasNames(o) ? proposed : "" };
  return `<tr><td class="mono nowrap">KIMS</td><th scope="row"><button type="button" class="link" data-object="${esc(o.id)}">${esc(o.title)}</button><span class="sub">${o.attributes.length} Attribute${hits.length ? `, Treffer: ${esc(hits.slice(0, 5).join(", "))}${hits.length > 5 ? " …" : ""}` : ""}</span></th>
    ${columns().map((c) => `<td>${cells[c.key] || (c.key in cells ? "" : open)}</td>`).join("")}<td>${own() ? apps([own().id]) : "KIMS"}</td></tr>`;
}

function openObject(o) {
  $("ob-title").textContent = `${o.title}, ${o.attributes.length} Attribute`;
  $("ob-body").innerHTML = `<p>${esc(o.text)}</p><p class="hint">Kommt aus dem Datenmodell von KIMS. Neue Felder legt ein Admin in der Verwaltung unter „Datenmodell“ an. PII ist ein Vorschlag und nicht geprüft, in freien Texten können auch Namen stehen.</p>
    <div class="table-wrap" tabindex="0" role="region" aria-label="Attribute von ${esc(o.title)}"><table class="model-table"><thead><tr><th scope="col">ID</th><th scope="col">Attribut</th><th scope="col">Art</th><th scope="col">Bedeutung und Angaben</th><th scope="col">PII</th></tr></thead><tbody>
    ${o.attributes.map((a) => `<tr><td class="mono nowrap">${esc(a.id)}</td><th scope="row">${esc(a.label)}</th><td>${esc(a.type)}</td><td>${a.meaning ? `${esc(a.meaning)}<br>` : ""}<span class="sub">${esc(a.note)}</span></td><td>${a.pii ? proposed : ""}</td></tr>`).join("")}</tbody></table></div>`;
  $("ob-dialog").showModal();
}

function rows() {
  const words = $("dk-search").value.trim().toLowerCase(), app = $("dk-app").value, origin = $("dk-origin").value;
  const wanted = [...$("dk-filters").querySelectorAll("select")].filter((x) => x.value).map((x) => [x.dataset.field, x.value]);
  const inText = (parts) => !words || parts.join(" ").toLowerCase().includes(words);
  const sources = ["ds", "ob"].includes(origin) ? [] : data.sources.filter((s) => (!app || s.systems.includes(app)) && wanted.every(([k, v]) => (s.values[k] || "(offen)").split(",").includes(v))
    && inText([s.number, ...fields().map((f) => shown(f, s.values[f.key])), ...s.systems.map(nameOf)]));
  // Datensätze der Anwendungen kennen von den Filtern nur die Verwendung
  const usage = (d) => field("dk_usage")?.options.find((o) => o.label === ROLES[d.role])?.id;
  const sets = ["dk", "ob"].includes(origin) ? [] : data.datasets.filter((d) => (!app || d.system === app) && wanted.every(([k, v]) => k === "dk_usage" && usage(d) === v) && inText([d.number, nameOf(d.system), ROLES[d.role], ...Object.values(d.values)]));
  const live = field("dk_usage")?.options[0]?.id, self = own();
  const objects = ["dk", "ds"].includes(origin) || (app && app !== self?.id) ? [] : data.objects.filter((o) => wanted.every(([k, v]) => (k === "dk_usage" && v === live) || (k === "dk_pii" && v === (hasNames(o) ? "ja" : "(offen)")))
    && inText([o.title, o.text, ...o.attributes.map((a) => `${a.id} ${a.label} ${a.meaning} ${a.note}`)]));
  return { sources, sets, objects, words };
}

function render() {
  const { sources, sets, objects, words } = rows(), total = data.sources.length + data.datasets.length + data.objects.length, count = sources.length + sets.length + objects.length;
  $("dk-count").textContent = count === total ? total : `${count} von ${total}`;
  $("dk-head").innerHTML = `<tr><th scope="col">Nr.</th><th scope="col">Name</th>${columns().map((c) => `<th scope="col">${c.label}</th>`).join("")}<th scope="col">KI-Anwendungen</th></tr>`;
  $("dk-rows").innerHTML = sources.map((s) => `<tr><td class="mono nowrap">${esc(s.number)}</td><th scope="row"><button type="button" class="link" data-source="${esc(s.id)}">${esc(s.values.name)}</button>${text(s, "dk_description") ? `<span class="sub clip">${esc(text(s, "dk_description"))}</span>` : ""}</th>
    ${columns().map((c) => `<td>${c.cell?.(s) || esc(text(s, c.key)) || open}</td>`).join("")}<td>${apps(s.systems) || (reads("source.systems") ? '<span class="open">keine</span>' : "")}</td></tr>`).join("")
    + sets.map((d) => `<tr><td class="mono nowrap">${esc(d.number)}</td><th scope="row">${esc(d.values.dataset_name)}<span class="sub clip">Datensatz der Anwendung${d.values["dataset_description.summary"] ? `. ${esc(d.values["dataset_description.summary"])}` : ""}</span></th>
    ${columns().map((c) => `<td>${c.dataset ? `<span class="clip">${c.dataset(d)}</span>` || open : ""}</td>`).join("")}<td>${apps([d.system])}</td></tr>`).join("")
    + objects.map((o) => objectRow(o, words)).join("");
  $("dk-table").hidden = !count;
  $("dk-empty").hidden = !!count;
  $("dk-empty").textContent = total ? "Kein Eintrag passt zu Suche und Filter." : `Noch keine Daten erfasst.${mayCreate() ? " Mit „+ Neuer Eintrag“ geht es los." : ""}`;
}

export async function openSources() {
  await loadSources();
  $("dk-filters").innerHTML = fields().filter((f) => f.filter && f.options?.length).map((f) => `<select class="input" data-field="${esc(f.key)}" aria-label="Nach ${esc(f.label)} filtern"><option value="">${esc(f.label)}: alle</option>
    ${f.options.map((o) => `<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("")}<option value="(offen)">offen</option></select>`).join("");
  $("dk-app").innerHTML = `<option value="">Alle KI-Anwendungen</option>${state.systems.map((s) => `<option value="${esc(s.id)}">${esc(s.values.name)}</option>`).join("")}`;
  $("dk-add").hidden = !mayCreate();
  $("dk-msg").textContent = "";
  $("sources").hidden = false;
  render();
}

// ---------- Eintrag ----------
function fieldRow(f, value, edit) {
  const grouped = ["multi", "tests"].includes(f.type) || !edit;
  return `<div class="field">${grouped ? `<span class="label-text">${esc(f.label)}</span>` : `<label for="dk-f-${esc(f.key)}">${esc(f.label)}${f.required ? " (Pflicht)" : ""}</label>`}
    ${f.hint && edit ? `<p class="hint">${esc(f.hint)}</p>` : ""}${edit ? control(f, value, "dk-f") : plain(f, value)}</div>`;
}

function openEntry(source) {
  target = source;
  const values = source?.values ?? {}, edit = (f) => f.editable, linked = source?.systems ?? [];
  $("dk-title").textContent = source ? `${source.number} ${source.values.name}` : "Neuer Eintrag im Datenkatalog";
  $("dk-fields").innerHTML = state.schema.source_groups.map((g) => {
    const list = fields().filter((f) => f.group === g && (source || f.editable));
    return list.length ? `<h3>${esc(g)}</h3>${list.map((f) => fieldRow(f, values[f.key] ?? "", edit(f))).join("")}` : "";
  }).join("") + (reads("source.systems") && (source || mayLink()) ? `<h3>Genutzt von</h3><div class="field">${mayLink() ? `<div class="checks" role="group" aria-label="Genutzt von KI-Anwendungen">
    ${state.systems.map((s) => `<label><input type="checkbox" data-system="${esc(s.id)}" ${linked.includes(s.id) ? "checked" : ""}> ${esc(s.values.name)}</label>`).join("")}</div>` : `<div class="read">${apps(linked) || "keine"}</div>`}</div>` : "")
    + (source?.history.length ? `<details><summary>Verlauf</summary><ol class="history">${source.history.map((h) => `<li><strong>${esc(h.action)}</strong>${h.detail ? `: ${esc(h.detail)}` : ""}<span class="sub">${esc(h.user)}, ${moment(h.at)}</span></li>`).join("")}</ol></details>` : "");
  $("dk-save").hidden = !mayEdit();
  $("dk-remove").hidden = !source || !mayCreate();
  $("dk-remove").textContent = "Löschen";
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
  if (pii && personal.length && system.values.pii !== "ja") result.push(`Personenbezogene Daten in ${personal.map((s) => s.values.name).join(", ")}. Im Factsheet steht „${pii.label}“ auf ${shown(pii, system.values.pii) || "offen"}.`);
  const top = level && used.filter((s) => s.values.dk_security).sort((a, b) => order(b.values.dk_security) - order(a.values.dk_security))[0];
  if (top && order(top.values.dk_security) > order(system.values.security_class)) result.push(`${top.values.name} ist „${shown(level, top.values.dk_security)}“. Im Factsheet steht „${level.label}“ auf ${shown(level, system.values.security_class) || "offen"}.`);
  return result;
}

export function renderUsed(system) {
  const used = data.sources.filter((s) => s.systems.includes(system.id));
  $("used-sources").innerHTML = `${hints(system, used).map((h) => `<div class="notice warn">${esc(h)}</div>`).join("")}
    ${used.map((s) => `<div class="ds-entry"><div><strong>${esc(s.values.name)}</strong> <span class="mono">${esc(s.number)}</span><span class="sub">${esc(["dk_usage", "dk_security"].map((k) => text(s, k)).filter(Boolean).join(", "))}${s.values.dk_pii === "ja" ? " · PII enthalten" : ""}</span></div></div>`).join("")
    || '<p class="hint">Noch keine Daten aus dem Datenkatalog zugeordnet.</p>'}`;
}

export function initSources() {
  for (const id of ["dk-search", "dk-app", "dk-origin", "dk-filters"]) $(id).addEventListener("input", render);
  $("dk-add").addEventListener("click", () => openEntry(null));
  $("dk-rows").addEventListener("click", (e) => { const object = e.target.closest("[data-object]")?.dataset.object; if (object) openObject(data.objects.find((o) => o.id === object)); });
  $("ob-dialog").querySelector("[data-close]").addEventListener("click", () => $("ob-dialog").close());
  $("dk-rows").addEventListener("click", (e) => { const id = e.target.closest("[data-source]")?.dataset.source; if (id) openEntry(data.sources.find((s) => s.id === id)); });
  $("dk-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("dk-dialog").close()));
  $("dk-dialog").addEventListener("click", (e) => { if (e.target.closest("a[href^='#']")) $("dk-dialog").close(); });
  $("dk-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const systems = mayLink() ? [...$("dk-fields").querySelectorAll("[data-system]:checked")].map((c) => c.dataset.system) : null;
    run(() => api.saveSource(target, readFields($("dk-form")), systems), "Gespeichert.");
  });
  $("dk-remove").addEventListener("click", () => {
    if ($("dk-remove").textContent === "Löschen") { $("dk-remove").textContent = "Endgültig löschen"; return; }      // erst der zweite Klick löscht
    run(() => api.removeSource(target), "Gelöscht.");
  });
}
