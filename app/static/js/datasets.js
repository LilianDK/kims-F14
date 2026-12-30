// Datensätze einer KI-Anwendung: Testdatensätze, je mit Validierungs- und Trainingsdatensatz
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { fitTextareas } from "./fields.js";
import { bought, edits, state } from "./state.js";

const ROLES = { test: "Testdatensatz", validation: "Validierungsdatensatz", training: "Trainingsdatensatz" };
let system = null, target = null, accept = () => {};

const canEdit = () => state.schema.dataset_fields.some((f) => f.editable), canAdd = () => edits("dataset.dataset_name"), sees = (key) => state.schema.dataset_fields.some((f) => f.key === key);
const profile = () => state.schema.dataset_fields.filter((f) => f.number);
const location = (text) => (/^https?:\/\//.test(text) ? `<a href="${esc(text)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text));

const entry = (d) => `<div class="ds-entry"><div><span class="label">${ROLES[d.role]}</span>
    <strong>${esc(d.values.dataset_name ?? "")}</strong>${d.values.version ? ` ${esc(d.values.version)}` : ""} <span class="mono">${esc(d.number)}</span>
    ${sees("location") ? `<span class="sub">Ablageort: ${location(d.values.location) || "offen"}</span>` : ""}
    <details><summary>Datenprofil, ${d.filled} von ${profile().length} ausgefüllt</summary><dl class="profile">${profile().map((f) =>
    `<div><dt title="${esc(f.label)}">${f.number} ${esc(f.key)}</dt><dd class="${d.values[f.key] ? "" : "open"}">${esc(d.values[f.key]) || "offen"}</dd></div>`).join("")}</dl></details></div>
  ${canEdit() ? `<button class="ghost" type="button" data-edit="${d.id}" aria-label="Bearbeiten: ${esc(d.values.dataset_name ?? d.number)}">Bearbeiten</button>` : ""}</div>`;

const missing = (role, test) => `<div class="ds-entry"><div><span class="label">${ROLES[role]}</span> <span class="open">nicht vorhanden</span></div>
  ${canAdd() ? `<button class="ghost" type="button" data-add="${role}" data-test="${test.id}" aria-label="Hinzufügen: ${ROLES[role]} zu ${esc(test.values.dataset_name)}">Hinzufügen</button>` : ""}</div>`;

export function renderDatasets(current) {
  system = current;
  const tests = current.datasets.filter((d) => d.role === "test");
  $("datasets").innerHTML = tests.map((test) => `<div class="ds">${entry(test)}${["validation", "training"].map((role) => {
    const linked = current.datasets.find((d) => d.test_id === test.id && d.role === role);
    return linked ? entry(linked) : missing(role, test);
  }).join("")}</div>`).join("") || (bought(current) ? `<p class="hint">Testdatensatz: ${esc(state.schema.not_supplied)}.${canAdd() ? " Eigene Testdaten lassen sich trotzdem eintragen." : ""}</p>`
    : '<div class="notice warn">Der Testdatensatz fehlt. Jedes KI-System braucht mindestens einen.</div>');
}

function open(role, testId, dataset) {
  target = { role, testId, dataset };
  $("ds-title").textContent = dataset ? `${ROLES[role]} ${dataset.number}` : `Neuer ${ROLES[role]}`;
  for (const f of state.schema.dataset_fields) $("ds-form").elements[f.key].value = dataset?.values[f.key] ?? "";
  $("ds-remove").hidden = !dataset || !canAdd();
  $("ds-remove").textContent = "Löschen";
  $("ds-msg").textContent = "";
  $("ds-dialog").showModal();
  fitTextareas($("ds-form"));
}

async function run(action) {
  try {
    const { dataset, role, testId } = target;
    accept(await action());
    $("ds-dialog").close();
    const shown = system.datasets.find((d) => (dataset ? d.id === dataset.id : d.role === role && d.test_id === testId));
    (document.querySelector(`[data-edit="${shown?.id}"]`) ?? $("ds-add")).focus();     // die Liste wurde neu gezeichnet
  } catch (err) {
    $("ds-msg").innerHTML = errorHtml(err.message);
  }
}

export function initDatasets(onChange) {
  accept = onChange;
  // Zuerst der Name, dann die Angaben von KIMS, dann das übrige Profil
  const name = profile().find((f) => f.key === "dataset_name"), rest = profile().filter((f) => f !== name), extra = state.schema.dataset_fields.filter((f) => !f.number);
  $("ds-fields").innerHTML = [name, ...extra, ...rest].filter(Boolean).map((f) => {
    const common = `class="input" id="ds-${esc(f.key)}" name="${esc(f.key)}" maxlength="${state.schema.dataset_limits[f.key]}" placeholder="offen" ${f.editable ? "" : "disabled"}`;
    return `<div class="field"><label for="ds-${esc(f.key)}">${f.number ? `<span class="mono">${f.number}</span> ` : ""}${esc(f.label)}${f === name ? " (Pflicht)" : ""}${f.number ? ` <span class="mono key">${esc(f.key)}</span>` : ""}</label>
      ${f.hint ? `<p class="hint">${esc(f.hint)}</p>` : ""}${f.long ? `<textarea ${common} rows="2"></textarea>` : `<input ${common} ${f === name ? "required" : ""}>`}</div>`;
  }).join("");
  $("ds-add").addEventListener("click", () => open("test", null));
  $("datasets").addEventListener("click", (e) => {
    const { edit, add, test } = e.target.closest("button")?.dataset ?? {};
    const dataset = system.datasets.find((d) => d.id === edit);
    if (dataset) open(dataset.role, dataset.test_id, dataset);
    else if (add) open(add, test);
  });
  $("ds-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const values = Object.fromEntries(new FormData($("ds-form"))), { role, testId, dataset } = target;
    run(() => (dataset ? api.updateDataset(system, dataset, values) : api.addDataset(system, role, testId, values)));
  });
  $("ds-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("ds-dialog").close()));
  $("ds-remove").addEventListener("click", () => {
    const { dataset } = target, linked = system.datasets.filter((d) => d.test_id === dataset.id).length;
    if ($("ds-remove").textContent === "Löschen") {      // erst beim zweiten Klick wirklich löschen
      $("ds-remove").textContent = "Endgültig löschen";
      $("ds-msg").textContent = linked ? "Die Angaben zu Validierungs- und Trainingsdatensatz werden mit gelöscht." : "";
    } else run(() => api.removeDataset(system, dataset));
  });
}
