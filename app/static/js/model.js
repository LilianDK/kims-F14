// Datenmodell in der Verwaltung: alle Objekte als Bild und Tabelle, eigene Felder und ihre Auswahlwerte pflegen
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { accessDirty, openAccess } from "./access.js";
import { api } from "./api.js";
import { renderList, setupList } from "./list.js";
import { state } from "./state.js";
import { tr, word } from "./lang.js";

const W = 188, H = 62, GAP_X = 58, GAP_Y = 22, PAD = 6;
const LISTS = ["choice", "multi", "tests"];       // Arten mit pflegbaren Werten
let data = null, selected = "system", editing = null;

const objectOf = (id) => data.objects.find((o) => o.id === id);

/** Linie zwischen zwei Kästen: waagerecht in einer Zeile, senkrecht zum Kasten darunter, sonst mit einem Knick im Zwischenraum.
    Weiter entfernte in derselben Spalte bekommen keine Linie, sie stehen im Text unter dem Bild. */
function path(a, b, x, y) {
  if (a.column === b.column) return Math.abs(a.row - b.row) === 1 ? { d: `M${x(a) + W / 2} ${Math.min(y(a), y(b)) + H}V${Math.max(y(a), y(b))}` } : null;
  const line = y(a.id === "system" ? b : a) + H / 2;
  if (a.id === "system" || b.id === "system" || a.row === b.row) return { d: `M${x(a) + W} ${line}H${x(b)}`, line };
  if (b.column - a.column > 1) return null;
  return { d: `M${x(a) + W} ${line + (b.row > a.row ? 12 : -12)}H${x(a) + W + GAP_X / 2}V${y(b) + H / 2 + (b.row > a.row ? -12 : 12)}H${x(b)}` };
}

/** Kästen in Spalten und Zeilen, die KI-Anwendung reicht über alle Zeilen. Auch die Seite „Wissensgraph“ zeichnet damit. */
export function drawModel(svg, model, chosen) {
  const { objects, relations } = model, find = (id) => objects.find((o) => o.id === id);
  const size = (o) => tr(`${o.size ?? o.attributes.length} Attribute`, `${o.size ?? o.attributes.length} attributes`);
  const linked = (o) => relations.filter((r) => [r.from, r.to].includes(o.id)).map((r) => ((name) => (r.from === o.id ? `${name} ${word(find(r.to).title)}` : `${word(find(r.from).title)} ${name}`))(tr(r.label, r.label_en ?? r.label))).join(", ");
  const rows = Math.max(...objects.map((o) => o.row)) + 1, columns = Math.max(...objects.map((o) => o.column)) + 1;
  const x = (o) => PAD + o.column * (W + GAP_X), y = (o) => PAD + o.row * (H + GAP_Y), tall = rows * (H + GAP_Y) - GAP_Y;
  svg.setAttribute("viewBox", `0 0 ${2 * PAD + columns * (W + GAP_X) - GAP_X} ${2 * PAD + tall}`);
  svg.innerHTML = relations.map((r) => {
    const [a, b] = [find(r.from), find(r.to)].sort((m, n) => m.column - n.column), way = path(a, b, x, y), flip = a.id !== r.from;
    if (!way) return "";
    const [left, right] = flip ? [r.to_count, r.from_count] : [r.from_count, r.to_count];
    return `<g aria-hidden="true"><path class="relation" d="${way.d}"/>${way.line ? `
      <text class="relation-count" x="${x(a) + W + 4}" y="${way.line - 5}">${esc(left)}</text><text class="relation-count" x="${x(b) - 4}" y="${way.line - 5}" text-anchor="end">${esc(right)}</text>` : ""}</g>`;
  }).join("") + objects.map((o) => {
    const high = o.id === "system" ? tall : H, middle = y(o) + high / 2;
    return `<g class="entity ${o.id === "system" ? "main" : ""}" role="button" tabindex="0" data-object="${o.id}" aria-pressed="${o.id === chosen}" aria-label="${esc(word(o.title))}, ${size(o)}. ${esc(linked(o))}">
      <rect x="${x(o)}" y="${y(o)}" width="${W}" height="${high}"/><text class="title" x="${x(o) + W / 2}" y="${middle - 2}">${esc(word(o.title))}</text> <text x="${x(o) + W / 2}" y="${middle + 17}">${size(o)}</text></g>`;
  }).join("");
}

function renderObject() {
  const o = objectOf(selected), retired = data.fields.filter((f) => f.retired && f.object === selected);
  $("m-object").innerHTML = `<h3>${esc(word(o.title))}</h3><p>${esc(o.text)}</p>${o.airo ? `<p class="hint">${tr("In der AI Risk Ontology (AIRO):", "In the AI Risk Ontology (AIRO):")} <span class="mono">${esc(o.airo)}</span></p>` : ""}
    <h4>${tr("Beziehungen", "Relations")}</h4><ul class="relations">${data.relations.filter((r) => [r.from, r.to].includes(o.id)).map((r) => `<li>${esc(word(objectOf(r.from).title))} <strong>${esc(tr(r.label, r.label_en))}</strong> ${esc(word(objectOf(r.to).title))} <span class="sub">${tr(`${esc(r.from_count)} zu ${esc(r.to_count)}`, `${esc(r.from_count)} to ${esc(r.to_count)}`)}${r.airo ? `, AIRO: ${esc(r.airo)}` : ""}</span></li>`).join("")}</ul>
    <div class="table-wrap" tabindex="0" role="region" aria-label="${tr(`Attribute von ${esc(word(o.title))}`, `Attributes of ${esc(word(o.title))}`)}"><table class="model-table"><thead><tr><th scope="col">ID</th><th scope="col">${tr("Attribut", "Attribute")}</th><th scope="col">${tr("Art", "Type")}</th><th scope="col">${tr("Angaben", "Details")}</th></tr></thead><tbody>
    ${o.attributes.map((a) => `<tr><td class="mono nowrap">${esc(a.id)}</td><th scope="row">${esc(word(a.label))}</th><td>${esc(a.type)}</td><td>${esc(a.note)}${a.key ? ` <button type="button" class="expand" data-edit="${esc(a.key)}" aria-label="${tr(`${esc(word(a.label))} bearbeiten`, `Edit ${esc(word(a.label))}`)}">${tr("Bearbeiten", "Edit")}</button>` : ""}</td></tr>`).join("")}
    ${retired.map((f) => `<tr><td class="mono nowrap">${esc(f.id)}</td><th scope="row">${esc(word(f.label))}</th><td>${esc(data.types[f.type])}</td><td>${tr("stillgelegt", "retired")} <button type="button" class="expand" data-edit="${esc(f.key)}" aria-label="${tr(`${esc(word(f.label))} bearbeiten`, `Edit ${esc(word(f.label))}`)}">${tr("Bearbeiten", "Edit")}</button></td></tr>`).join("")}</tbody></table></div>`;
}

function render() {
  $("m-lists").innerHTML = data.fields.filter((f) => LISTS.includes(f.type) && !f.retired && !f.shared).map((f) => {
    const count = f.options.filter((o) => !o.retired).length;
    return `<button type="button" class="secondary" data-edit="${esc(f.key)}">${esc(word(f.label))}${f.object === "system" ? "" : `, ${esc(word(data.own_objects[f.object]))}`} (${count})</button>`;
  }).join("");
  drawModel($("m-svg"), data, selected);
  renderObject();
  $("m-log").innerHTML = data.log.map((l) => `<li>${esc(word(l.detail))}<span class="sub">${esc(l.user)}, ${moment(l.at)}</span></li>`).join("") || tr("<li>Noch keine Änderungen.</li>", "<li>No changes yet.</li>");
}

export async function openModel() {
  data = await api.model();
  $("model-panel").hidden = false;
  $("m-msg").textContent = "";
  render();
}

// ---------- Feld anlegen oder ändern ----------
function addOption(o = { id: "", label: "", name: "", retired: false }) {
  $("m-option-rows").insertAdjacentHTML("beforeend", `<div class="option-row" data-option="${esc(o.id)}"><input class="input" data-part="label" maxlength="60" value="${esc(o.label)}" placeholder="${tr("Kürzel oder Wert", "Code or value")}" aria-label="${tr("Kürzel oder Wert", "Code or value")}">
    <input class="input" data-part="name" maxlength="200" value="${esc(o.name)}" placeholder="${tr("langer Name", "long name")}" aria-label="${tr("Langer Name", "Long name")}">
    <label><input type="checkbox" data-part="retired" ${o.retired ? "checked" : ""}> ${tr("stillgelegt", "retired")}</label><button type="button" class="ghost" data-remove-option aria-label="${esc(o.label || tr("Wert", "Value"))} entfernen">✕</button></div>`);
}
const readOptions = () => [...$("m-option-rows").children].map((row) => {
  const part = (name) => row.querySelector(`[data-part=${name}]`);
  return { id: row.dataset.option, label: part("label").value.trim(), name: part("name").value.trim(), retired: part("retired").checked };
}).filter((o) => o.id || o.label || o.name);       // leere neue Zeilen zählen nicht

function showType() {
  const type = $("m-type").value;
  const list = LISTS.includes(type);
  $("m-options").hidden = !list || !!editing?.shared;
  $("m-shared").hidden = !editing?.shared;
  $("m-filter-label").hidden = !["choice", "multi", "flag"].includes(type);
  if (list && !$("m-option-rows").children.length) addOption();
}

/** Gruppen und Arten hängen davon ab, zu welchem Objekt das Feld gehört */
function showObject() {
  const object = $("m-for").value;
  $("m-group").innerHTML = data.groups[object].map((g) => option(g, g, editing?.group)).join("");
  $("m-type").innerHTML = Object.entries(data.types).filter(([k]) => k !== "tests" || object === "system").map(([k, label]) => option(k, label, editing?.type ?? "text")).join("");
  $("m-column").closest("label").hidden = object !== "system";
}

function openField(field) {
  editing = field;
  $("m-title").textContent = field ? field.label : tr("Neues Feld", "New field");
  $("m-for").innerHTML = Object.entries(data.own_objects).map(([k, label]) => option(k, label, field?.object ?? selected)).join("");
  $("m-for").disabled = !!field;
  showObject();
  $("m-label").value = field?.label ?? "";
  $("m-type").disabled = !!field;
  $("m-type-note").hidden = !!field;
  $("m-hint").value = field?.hint ?? "";
  $("m-column").checked = field?.column ?? true;
  $("m-filter").checked = field?.filter ?? false;
  $("m-optional").checked = field?.optional ?? false;
  $("m-option-rows").innerHTML = "";
  (field?.options ?? []).forEach(addOption);
  $("m-rights").hidden = !!field;
  $("m-right-rows").innerHTML = field ? "" : data.roles.map((r, n) => `<div class="right-row"><label for="m-right-${n}">${esc(r.name)}</label><select class="right" id="m-right-${n}" data-role="${esc(r.id)}">${option("", tr("kein Zugriff", "no access"), r.start)}${option("read", "lesen", r.start)}${option("edit", "bearbeiten", r.start)}</select></div>`).join("");
  $("m-remove").hidden = $("m-retire").hidden = !field;
  $("m-retire").textContent = field?.retired ? tr("Wieder aktivieren", "Reactivate") : tr("Stilllegen", "Retire");
  $("m-remove").textContent = tr("Löschen", "Delete");
  delete $("m-remove").dataset.sure;
  $("m-form-msg").textContent = "";
  showType();
  $("m-dialog").showModal();
}

/** Nach jeder Änderung gelten neues Formular, neue Spalten und neue Rechte sofort */
async function done(action, message) {
  try {
    data = await action();
    [state.schema, state.user, state.systems] = await Promise.all([api.schema(), api.me(), api.systems()]);
    setupList();
    renderList();
    render();
    $("m-dialog").close();
    $("m-msg").textContent = message;
    if (!accessDirty()) await openAccess();
  } catch (err) {
    $("m-form-msg").innerHTML = errorHtml(err.message);
  }
}

const read = (retired) => ({ key: editing?.key, revision: editing?.revision, retired, object: $("m-for").value, label: $("m-label").value, type: $("m-type").value, hint: $("m-hint").value, group: $("m-group").value,
  column: $("m-column").checked, filter: $("m-filter").checked, optional: $("m-optional").checked, options: LISTS.includes($("m-type").value) ? readOptions() : [],
  rights: Object.fromEntries([...$("m-right-rows").querySelectorAll("select")].map((s) => [s.dataset.role, s.value])) });

export function initModel() {
  const pick = (el) => {
    selected = el.dataset.object;
    render();
    $("m-svg").querySelector(`[data-object="${selected}"]`).focus();
  };
  $("m-svg").addEventListener("click", (e) => { const el = e.target.closest("[data-object]"); if (el) pick(el); });
  $("m-svg").addEventListener("keydown", (e) => { const el = e.target.closest("[data-object]"); if (el && ["Enter", " "].includes(e.key)) { e.preventDefault(); pick(el); } });
  $("model-panel").addEventListener("click", (e) => { const key = e.target.closest("[data-edit]")?.dataset.edit; if (key) openField(data.fields.find((f) => f.key === key)); });
  $("m-add").addEventListener("click", () => openField(null));
  $("m-type").addEventListener("change", showType);
  $("m-for").addEventListener("change", () => { showObject(); showType(); });
  $("m-option-add").addEventListener("click", () => { addOption(); $("m-option-rows").lastElementChild.querySelector("input").focus(); });
  $("m-option-rows").addEventListener("click", (e) => { if (e.target.closest("[data-remove-option]")) { e.target.closest(".option-row").remove(); $("m-option-add").focus(); } });
  $("m-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("m-dialog").close()));
  $("m-form").addEventListener("submit", (e) => { e.preventDefault(); done(() => api.saveField(read(editing?.retired ?? false)), tr("Gespeichert, gilt ab sofort.", "Saved, effective immediately.")); });
  $("m-retire").addEventListener("click", () => done(() => api.saveField(read(!editing.retired)), editing.retired ? tr("Das Feld ist wieder aktiv.", "The field is active again.") : tr("Stillgelegt. Die Eingaben bleiben gespeichert.", "Retired. The entries stay stored.")));
  $("m-remove").addEventListener("click", () => {
    if (!$("m-remove").dataset.sure) { $("m-remove").dataset.sure = "1"; $("m-remove").textContent = tr("Wirklich löschen", "Really delete"); return; }      // erst der zweite Klick löscht
    done(() => api.removeField(editing), tr("Gelöscht.", "Deleted."));
  });
}
