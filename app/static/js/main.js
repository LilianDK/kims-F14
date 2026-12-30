// Einstieg: Anmeldung prüfen, Liste und Detailseite verdrahten. Die Adresse #<Kennung> öffnet eine Anwendung.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { initTheme } from "./theme.js";
import { initNotes } from "./notes.js";
import { initList, renderList } from "./list.js";
import { discard, hasUnsaved, initDetail, openDetail } from "./detail.js";
import { initPackages, openPackages } from "./packages.js";
import { initReport, openReport } from "./report.js";
import { discardPrompt, initAdmin, openAdmin, promptDirty } from "./admin.js";
import { fieldsHtml, readFields } from "./fields.js";

function upsert(system) {
  const i = state.systems.findIndex((s) => s.id === system.id);
  if (i < 0) state.systems.push(system); else state.systems[i] = system;
}

const VIEWS = { pakete: "packages", report: "report", verwaltung: "admin" };   // Adresse und Abschnitt der Seite
const current = (id, on) => { if (on) $(id).setAttribute("aria-current", "page"); else $(id).removeAttribute("aria-current"); };
/** Titel des Fensters und Fokus auf die Überschrift, damit auch ein Screenreader den Seitenwechsel meldet */
function announce(focus) {
  const heading = [...document.querySelectorAll("main h1")].find((h) => h.offsetParent);
  document.title = heading ? `${heading.textContent.trim().replace(/\s+/g, " ")} · KIMS-F14` : "KIMS-F14";
  if (focus) heading?.focus({ preventScroll: true });
}
const reload = async () => { state.systems = await api.systems(); };   // Katalog und Report immer mit dem neuesten Stand
let shownHash = "";
async function route() {
  const id = location.hash.slice(1);
  if (id === "inhalt") { history.replaceState(null, "", `#${shownHash}`); $("inhalt").focus(); return; }     // Sprunglink
  if (id === shownHash) return;
  if (hasUnsaved() || promptDirty()) {              // zurück auf die Seite, erst entscheiden lassen
    history.replaceState(null, "", `#${shownHash}`);
    $("leave").dataset.target = id;
    $("leave").showModal();
    return;
  }
  shownHash = id;
  $("list").hidden = !!id;
  $("detail").hidden = true;
  current("nav-list", !VIEWS[id]);
  for (const [address, view] of Object.entries(VIEWS)) {
    $(view).hidden = true;
    current(`nav-${view}`, id === address);
  }
  $("page-msg").textContent = "";
  if (!id) { renderList(); announce(true); return; }
  try {
    await (id === "pakete" ? openPackages() : id === "report" ? reload().then(openReport) : id === "verwaltung" ? reload().then(openAdmin) : openDetail(id));
    scrollTo(0, 0);
    announce(true);
  } catch (err) {
    $("page-msg").innerHTML = `${errorHtml(err.message)} <a href="#">Zur Liste</a>`;
  }
}

function initNew() {
  const dialog = $("new-dialog"), form = $("new-form");
  $("new-open").addEventListener("click", () => {
    $("new-fields").innerHTML = fieldsHtml();
    $("new-msg").textContent = "";
    dialog.showModal();
  });
  dialog.addEventListener("close", () => { $("new-fields").innerHTML = ""; });      // gleiche Kennungen wie im Factsheet, nie beide zugleich
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const system = await api.create(readFields(form));
      upsert(system);
      dialog.close();
      location.hash = system.id;
    } catch (err) {
      $("new-msg").innerHTML = errorHtml(err.message);
    }
  });
}

function initLeave() {
  $("leave-stay").addEventListener("click", () => $("leave").close());
  $("leave-go").addEventListener("click", () => { discard(); discardPrompt(); $("leave").close(); location.hash = $("leave").dataset.target; });
}

async function start() {
  const info = await api.info();
  $("version").textContent = `v${info.version}`;
  $("portal-link").href = info.portal_url;
  try {
    state.user = await api.me();
  } catch (err) {
    $("page-msg").innerHTML = `${errorHtml(err.message)} <a href="${esc(info.portal_url)}">Zum Portal</a>`;
    return;
  }
  [state.schema, state.systems] = await Promise.all([api.schema(), api.systems()]);
  $("user-name").textContent = state.user.name + (state.user.admin ? " (admin)" : "");
  $("notes-open").hidden = $("nav").hidden = false;
  initList();
  initPackages();
  initReport();
  initAdmin();
  $("nav-admin").hidden = !state.user.admin;
  initDetail(upsert, (id) => { state.systems = state.systems.filter((s) => s.id !== id); location.hash = ""; });
  initNew();
  initLeave();
  renderList();
  $("list").hidden = false;
  addEventListener("hashchange", route);
  addEventListener("beforeunload", (e) => { if (hasUnsaved() || promptDirty()) e.preventDefault(); });
  await route();
  announce(false);
}

initTheme();
initNotes();
start().catch((err) => { $("page-msg").innerHTML = errorHtml(`Die Anwendung ist nicht erreichbar: ${err.message}`); });
