// Datensätze einer KI-Anwendung: Testdatensätze, je mit Validierungs- und Trainingsdatensatz
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { fitTextareas } from "./fields.js";
import { bought, edits, state } from "./state.js";
import { tr, word } from "./lang.js";

const ROLES = { test: tr("Testdatensatz", "Test data set"), validation: tr("Validierungsdatensatz", "Validation data set"), training: tr("Trainingsdatensatz", "Training data set") };
let system = null, target = null, accept = () => {};

const canEdit = () => state.schema.dataset_fields.some((f) => f.editable), canAdd = () => edits("dataset.dataset_name"), sees = (key) => state.schema.dataset_fields.some((f) => f.key === key);
const profile = () => state.schema.dataset_fields.filter((f) => f.number);
const location = (text) => (/^https?:\/\//.test(text) ? `<a href="${esc(text)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text));

const entry = (d) => `<div class="ds-entry"><div><span class="label">${ROLES[d.role]}</span>
    <strong>${esc(d.values.dataset_name ?? "")}</strong>${d.values.version ? ` ${esc(d.values.version)}` : ""} <span class="mono">${esc(d.number)}</span>
    ${sees("location") ? `<span class="sub">${tr(`Ablageort: ${location(d.values.location) || tr("offen", "open")}`, `Storage location: ${location(d.values.location) || tr("offen", "open")}`)}</span>` : ""}
    <details><summary>${tr(`Datenprofil, ${d.filled} von ${profile().length} ausgefüllt`, `Data profile, ${d.filled} of ${profile().length} filled in`)}</summary><dl class="profile">${profile().map((f) =>
    `<div><dt title="${esc(word(f.label))}">${f.number} ${esc(f.key)}</dt><dd class="${d.values[f.key] ? "" : "open"}">${esc(d.values[f.key]) || tr("offen", "open")}</dd></div>`).join("")}</dl></details></div>
  ${canEdit() ? `<button class="ghost" type="button" data-edit="${d.id}" aria-label="${tr(`Bearbeiten: ${esc(d.values.dataset_name ?? d.number)}`, `Edit: ${esc(d.values.dataset_name ?? d.number)}`)}">${tr("Bearbeiten", "Edit")}</button>` : ""}</div>`;

const missing = (role, test) => `<div class="ds-entry"><div><span class="label">${ROLES[role]}</span> <span class="open">${tr("nicht vorhanden", "not available")}</span></div>
  ${canAdd() ? `<button class="ghost" type="button" data-add="${role}" data-test="${test.id}" aria-label="${tr(`Hinzufügen: ${ROLES[role]} zu ${esc(test.values.dataset_name)}`, `Add: ${ROLES[role]} to ${esc(test.values.dataset_name)}`)}">${tr("Hinzufügen", "Add")}</button>` : ""}</div>`;

export function renderDatasets(current) {
  system = current;
  const tests = current.datasets.filter((d) => d.role === "test");
  $("datasets").innerHTML = tests.map((test) => `<div class="ds">${entry(test)}${["validation", "training"].map((role) => {
    const linked = current.datasets.find((d) => d.test_id === test.id && d.role === role);
    return linked ? entry(linked) : missing(role, test);
  }).join("")}</div>`).join("") || (bought(current) ? `<p class="hint">${tr(`Testdatensatz: ${esc(state.schema.not_supplied)}.`, `Test data set: ${esc(state.schema.not_supplied)}.`)}${canAdd() ? tr(" Eigene Testdaten lassen sich trotzdem eintragen.", " You can still enter your own test data.") : ""}</p>`
    : tr('<div class="notice warn">Der Testdatensatz fehlt. Jedes KI-System braucht mindestens einen.</div>', '<div class="notice warn">The test data set is missing. Every AI system needs at least one.</div>'));
}

function open(role, testId, dataset) {
  target = { role, testId, dataset };
  $("ds-title").textContent = dataset ? `${ROLES[role]} ${dataset.number}` : tr(`Neuer ${ROLES[role]}`, `New ${ROLES[role]}`);
  for (const f of state.schema.dataset_fields) $("ds-form").elements[f.key].value = dataset?.values[f.key] ?? "";
  $("ds-remove").hidden = !dataset || !canAdd();
  $("ds-remove").textContent = tr("Löschen", "Delete");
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
    const common = `class="input" id="ds-${esc(f.key)}" name="${esc(f.key)}" maxlength="${state.schema.dataset_limits[f.key]}" placeholder="${tr("offen", "open")}" ${f.editable ? "" : "disabled"}`;
    return `<div class="field"><label for="ds-${esc(f.key)}">${f.number ? `<span class="mono">${f.number}</span> ` : ""}${esc(word(f.label))}${f === name ? tr(" (Pflicht)", " (required)") : ""}${f.number ? ` <span class="mono key">${esc(f.key)}</span>` : ""}</label>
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
    if ($("ds-remove").textContent === tr("Löschen", "Delete")) {      // erst beim zweiten Klick wirklich löschen
      $("ds-remove").textContent = tr("Endgültig löschen", "Delete permanently");
      $("ds-msg").textContent = linked ? tr("Die Angaben zu Validierungs- und Trainingsdatensatz werden mit gelöscht.", "The details of the validation and training data sets will be deleted too.") : "";
    } else run(() => api.removeDataset(system, dataset));
  });
}
