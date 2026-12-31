// Verwaltung: Rollen und Rechte (access.js), Prompts für die Prüfung nach Art. 3 Nr. 1 KI-Verordnung und Risikokatalog
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { api } from "./api.js";
import { openAccess } from "./access.js";
import { openAi } from "./ai.js";
import { initModel, openModel } from "./model.js";
import { initCatalog, openCatalog } from "./risks.js";
import { reads, state } from "./state.js";
import { tr, word } from "./lang.js";
import { initTrail, openTrail } from "./trail.js";

let prompts = null, chosen = "";
const drafts = new Map();           // noch nicht gespeicherte Texte je Prompt

export const promptDirty = () => drafts.size > 0;
export const discardPrompt = () => drafts.clear();

const partsOf = (check) => [check.common, ...check.parts];
const checkOf = (key) => prompts.checks.find((c) => partsOf(c).some((p) => p.key === key));
const partOf = (key) => partsOf(checkOf(key)).find((p) => p.key === key);
const textOf = (part) => drafts.get(part.key) ?? part.text;

/** Auswahl mit Hinweis, was vom Standard abweicht oder noch nicht gespeichert ist */
function renderChoice() {
  $("prompt-part").innerHTML = prompts.checks.map((c) => `<optgroup label="${esc(word(c.title))}">${partsOf(c).map((p, i) =>
    option(p.key, `${i ? `${i}. ` : ""}${word(p.title)}${drafts.has(p.key) ? tr(" (nicht gespeichert)", " (not saved)") : p.text === p.default ? "" : tr(" (geändert)", " (changed)")}`, chosen)).join("")}</optgroup>`).join("");
}

/** Der ganze Prompt, wie ihn das Sprachmodell bekommt. Beim gemeinsamen Teil mit dem ersten Merkmal als Beispiel. */
function renderWhole() {
  const check = checkOf(chosen), own = chosen === check.common.key ? check.parts[0] : partOf(chosen);
  $("prompt-whole-title").textContent = tr(`Ganzer Prompt für „${own.title}“`, `Complete prompt for “${word(own.title)}”`);
  $("prompt-whole").textContent = [textOf(check.common), textOf(own), own.fixed].join("\n\n");
}

function render() {
  chosen ||= prompts.checks[0].common.key;
  const p = partOf(chosen), common = p === checkOf(chosen).common;
  renderChoice();
  $("prompt-text").value = textOf(p);
  $("prompt-note").textContent = common ? tr("Gilt für alles in dieser Gruppe und steht immer am Anfang.", "Applies to everything in this group and always comes first.") : tr("Steht hinter dem gemeinsamen Teil.", "Follows the common part.");
  $("prompt-model").textContent = prompts.address ? tr(`${prompts.model} unter ${prompts.address}`, `${prompts.model} at ${prompts.address}`) : tr("noch nicht eingerichtet, die Adresse steht oben unter „KI und Suche“", "not set up yet, the address is above under “AI and search”");
  $("prompt-state").textContent = p.version ? `Version ${p.version}, ${p.user}, ${moment(p.at)}${p.text === p.default ? tr(", entspricht dem Standard", ", same as the default") : ""}` : tr("Standard, noch nie geändert.", "Default, never changed.");
  $("prompt-versions").innerHTML = p.versions.filter((v) => v.version !== p.version)
    .map((v) => `<details><summary>Version ${v.version}, ${esc(v.user)}, ${moment(v.at)}</summary><pre>${esc(v.text)}</pre></details>`).join("") || tr("Noch keine.", "None yet.");
  renderWhole();
}

/** Eingabe merken, damit sie beim Wechsel zu einem anderen Prompt nicht verloren geht */
function keep(text) {
  const had = drafts.has(chosen);
  if (text === partOf(chosen).text) drafts.delete(chosen); else drafts.set(chosen, text);
  if (had !== drafts.has(chosen)) renderChoice();
  renderWhole();
}

/** Inhaltsverzeichnis aus den Überschriften, die für diese Rolle sichtbar sind */
function renderNav() {
  const heads = [...$("admin").querySelectorAll("h2")].filter((h) => !h.closest("[hidden]"));
  $("admin-nav").innerHTML = `<p class="label-text">${tr("Inhalt", "Contents")}</p><ul>${heads.map((h, i) => `<li><button type="button" class="secondary" data-go="${i}">${esc(h.textContent)}</button></li>`).join("")}</ul>`;
  $("admin-nav").onclick = (e) => {
    const head = heads[e.target.dataset.go];
    if (!head) return;
    head.scrollIntoView({ block: "start" });
    head.focus({ preventScroll: true });
  };
}

/** Gesamtexport: nur für Admins, und auch für sie erst mit dem Exportrecht */
function renderExport() {
  $("export-panel").hidden = !state.user.admin;
  const may = reads("action.export"), now = $("ex-system").value;
  $("ex-system").innerHTML = option("", tr("Alle KI-Anwendungen", "All AI applications"), now) + state.systems.map((s) => option(s.id, `${s.number} ${s.values.name}`, now)).join("");
  $("ex-go").disabled = !may;
  $("ex-msg").textContent = may ? "" : tr("Dafür fehlt deiner Rolle das Recht „Exportieren“. Setze es oben unter „Rollen und Rechte“ in der Gruppe „Aktionen“ und lade die Seite neu.", "Your role lacks the right “Exportieren”. Set it above under “Rollen und Rechte” in the group “Aktionen” and reload the page.");
}

function initExport() {
  $("ex-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const system = $("ex-system").value;
    $("ex-msg").textContent = tr("Der Download startet, sobald der Export fertig ist. Das dauert ein paar Sekunden.", "The download starts as soon as the export is ready. This takes a few seconds.");
    location.assign(`api/export/package.zip${system ? `?system=${encodeURIComponent(system)}` : ""}`);
  });
  $("ac-pdf-form").addEventListener("submit", (e) => {
    e.preventDefault();
    location.assign(`api/access/roles.pdf?people=${$("ac-pdf-people").checked}&changes=${$("ac-pdf-changes").checked}`);
  });
}

export async function openAdmin() {
  if (reads("admin.prompt")) prompts = await api.prompt();
  if (state.user.admin) { await openModel(); await openAccess(); }
  if (reads("admin.ai")) await openAi();
  $("prompt-msg").textContent = "";
  $("admin").hidden = false;
  if (prompts) render();
  if (reads("admin.catalog")) await openCatalog();
  if (reads("admin.trail")) await openTrail();
  renderExport();
  renderNav();
}

export function initAdmin() {
  initExport();
  initTrail();
  initModel();
  initCatalog();
  $("prompt-part").addEventListener("change", (e) => { chosen = e.target.value; $("prompt-msg").textContent = ""; render(); });
  $("prompt-text").addEventListener("input", (e) => keep(e.target.value));
  $("prompt-default").addEventListener("click", () => {
    const p = partOf(chosen);
    $("prompt-text").value = p.default;
    keep(p.default);
    $("prompt-msg").textContent = drafts.has(chosen) ? tr("Standard eingesetzt, gilt erst nach dem Speichern.", "Default inserted, takes effect after saving.") : tr("Der Standard ist schon eingestellt.", "The default is already set.");
  });
  $("prompt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      prompts = await api.savePrompt(chosen, partOf(chosen).version, $("prompt-text").value);
      drafts.delete(chosen);
      render();
      $("prompt-msg").textContent = tr("Gespeichert, gilt ab dem nächsten Erzeugen.", "Saved, takes effect the next time text is generated.");
    } catch (err) {
      $("prompt-msg").innerHTML = errorHtml(err.message);
    }
  });
}
