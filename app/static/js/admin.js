// Verwaltung: Rollen und Rechte (access.js), Prompt für die Prüfung nach Art. 3 Nr. 1 KI-Verordnung und Risikokatalog
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { openAccess } from "./access.js";
import { initModel, openModel } from "./model.js";
import { initCatalog, openCatalog } from "./risks.js";
import { reads, state } from "./state.js";

let prompt = null, dirty = false;

export const promptDirty = () => dirty;
export const discardPrompt = () => { dirty = false; };

function render() {
  $("prompt-text").value = prompt.text;
  $("prompt-fixed").textContent = prompt.fixed;
  $("prompt-model").textContent = prompt.address ? `${prompt.model} unter ${prompt.address}` : "noch nicht eingerichtet (LLM_BASE_URL)";
  $("prompt-state").textContent = prompt.version ? `Version ${prompt.version}, ${prompt.user}, ${moment(prompt.at)}${prompt.text === prompt.default ? ", entspricht dem Standard" : ""}` : "Standard, noch nie geändert.";
  $("prompt-versions").innerHTML = prompt.versions.filter((v) => v.version !== prompt.version)
    .map((v) => `<details><summary>Version ${v.version}, ${esc(v.user)}, ${moment(v.at)}</summary><pre>${esc(v.text)}</pre></details>`).join("");
  dirty = false;
}

export async function openAdmin() {
  if (reads("admin.prompt")) prompt = await api.prompt();
  if (state.user.admin) { await openModel(); await openAccess(); }
  $("prompt-msg").textContent = "";
  $("admin").hidden = false;
  if (prompt) render();
  if (reads("admin.catalog")) await openCatalog();
}

export function initAdmin() {
  initModel();
  initCatalog();
  $("prompt-text").addEventListener("input", () => { dirty = true; });
  $("prompt-default").addEventListener("click", () => {
    $("prompt-text").value = prompt.default;
    dirty = prompt.text !== prompt.default;
    $("prompt-msg").textContent = dirty ? "Standard eingesetzt, gilt erst nach dem Speichern." : "Der Standard ist schon eingestellt.";
  });
  $("prompt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      prompt = await api.savePrompt(prompt.version, $("prompt-text").value);
      render();
      $("prompt-msg").textContent = "Gespeichert, gilt ab dem nächsten Erzeugen.";
    } catch (err) {
      $("prompt-msg").innerHTML = errorHtml(err.message);
    }
  });
}
