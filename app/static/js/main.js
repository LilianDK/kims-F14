// Einstieg: Anmeldung prüfen, Liste und Detailseite verdrahten. Die Adresse #<Kennung> öffnet eine Anwendung.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { initPreview, initSeasons } from "./seasons.js";
import { edits, reads, state } from "./state.js";
import { initTheme } from "./theme.js";
import { initNotes } from "./notes.js";
import { initChat } from "./chat.js";
import { initList, renderList } from "./list.js";
import { discard, hasUnsaved, initDetail, openDetail } from "./detail.js";
import { discardAi, aiDirty, initAi } from "./ai.js";
import { initKnowledge, openKnowledge } from "./knowledge.js";
import { switchLanguage, tr, translatePage } from "./lang.js";
import { initPackages, openPackages } from "./packages.js";
import { initSources, loadSources, openSources } from "./sources.js";
import { initStandards, loadStandards, openStandards } from "./standards.js";
import { initReport, openReport } from "./report.js";
import { discardAccess, accessDirty, initAccess } from "./access.js";
import { discardPrompt, initAdmin, openAdmin, promptDirty } from "./admin.js";
import { readFields } from "./fields.js";
import { initSections, newSheetHtml } from "./sheet.js";

function upsert(system) {
  const i = state.systems.findIndex((s) => s.id === system.id);
  if (i < 0) state.systems.push(system); else state.systems[i] = system;
}

const ADMIN = ["admin.prompt", "admin.catalog", "admin.ai", "admin.trail"];
const mayAdmin = () => state.user.admin || ADMIN.some(reads);
const ALLOWED = { daten: () => reads("source.name"), vorgaben: () => reads("area.standards"), pakete: () => reads("area.sbom"), wissen: () => reads("action.chat"), report: () => reads("area.report"), verwaltung: mayAdmin };
const unsaved = () => hasUnsaved() || promptDirty() || accessDirty() || aiDirty();
const VIEWS = { daten: "sources", vorgaben: "standards", pakete: "packages", wissen: "knowledge", report: "report", verwaltung: "admin" };   // Adresse und Abschnitt der Seite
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
  if (unsaved()) {              // zurück auf die Seite, erst entscheiden lassen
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
    if (ALLOWED[id] && !ALLOWED[id]()) throw new Error(tr(`Diese Ansicht darf die Rolle „${state.user.role}“ nicht sehen.`, `The role “${state.user.role}” may not see this view.`));
    await (id === "daten" ? openSources() : id === "vorgaben" ? openStandards() : id === "pakete" ? openPackages() : id === "wissen" ? openKnowledge() : id === "report" ? reload().then(openReport) : id === "verwaltung" ? reload().then(openAdmin) : Promise.all([loadSources(), loadStandards()]).then(() => openDetail(id)));
    scrollTo(0, 0);
    announce(true);
  } catch (err) {
    $("page-msg").innerHTML = `<h1>${tr("Nicht verfügbar", "Not available")}</h1>${errorHtml(err.message)} <a href="#">${tr("Zur Liste", "Back to the list")}</a>`;
  }
}

function initNew() {
  const dialog = $("new-dialog"), form = $("new-form");
  $("new-open").addEventListener("click", () => {
    $("new-fields").innerHTML = newSheetHtml();
    $("new-msg").textContent = "";
    dialog.showModal();
  });
  dialog.addEventListener("close", () => { $("new-fields").innerHTML = ""; });      // gleiche Kennungen wie im Factsheet, nie beide zugleich
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  initSections($("new-fields"));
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
  $("leave-go").addEventListener("click", () => { discard(); discardPrompt(); discardAccess(); discardAi(); $("leave").close(); location.hash = $("leave").dataset.target; });
}

/** Nur auf dem eigenen Rechner: mit einer anderen Rolle schauen. Im Betrieb liefert der Server keine Rollen dafür. */
function initLocalRole() {
  const roles = state.user.local_roles, select = $("local-role-select");
  $("local-role").hidden = !roles.length;
  select.innerHTML = roles.map((r) => `<option value="${esc(r.id)}" ${r.id === state.user.role_id ? "selected" : ""}>${esc(r.name)}</option>`).join("");
  if (roles.length) $("user-name").textContent = state.user.name;
  select.addEventListener("change", async () => { await api.localRole(select.value); location.reload(); });
}

/** Der Knopf nennt die andere Sprache, in dieser Sprache geschrieben */
function initLanguage() {
  const button = $("lang-toggle");
  button.innerHTML = tr('<span lang="en">EN</span>', '<span lang="de">DE</span>');
  button.setAttribute("aria-label", tr("EN, switch to English", "DE, auf Deutsch umschalten"));
  button.lang = tr("en", "de");
  button.addEventListener("click", switchLanguage);          // bei ungespeicherten Eingaben fragt der Browser nach
}

async function start() {
  const info = await api.info();
  $("prototype").hidden = !info.prototype;
  $("version").textContent = `v${info.version}`;
  $("portal-link").href = info.portal_url;
  try {
    state.user = await api.me();
  } catch (err) {
    $("page-msg").innerHTML = `${errorHtml(err.message)} <a href="${esc(info.portal_url)}">${tr("Zum Portal", "Go to the portal")}</a>`;
    return;
  }
  [state.schema, state.systems] = await Promise.all([api.schema(), api.systems()]);
  $("user-name").textContent = `${state.user.name} (${state.user.role})`;
  document.querySelectorAll("[data-can]").forEach((el) => { el.hidden = !reads(el.dataset.can); });
  document.querySelectorAll("[data-can-edit]").forEach((el) => { el.hidden = !edits(el.dataset.canEdit); });
  initLocalRole();
  $("notes-open").hidden = $("nav").hidden = false;
  initList();
  initChat();
  initKnowledge();
  initPackages();
  initSources();
  initStandards();
  initReport();
  initAdmin();
  initAccess();
  initAi();
  initPreview();
  $("nav-admin").hidden = !mayAdmin();
  initDetail(upsert, (id) => { state.systems = state.systems.filter((s) => s.id !== id); location.hash = ""; });
  initNew();
  initLeave();
  renderList();
  $("list").hidden = false;
  addEventListener("hashchange", route);
  addEventListener("beforeunload", (e) => { if (unsaved()) e.preventDefault(); });
  await route();
  announce(false);
}

translatePage();        // vor allem anderen, die Module lesen und füllen danach die Seite
initTheme();
initLanguage();
initSeasons();
initNotes();
start().catch((err) => { $("page-msg").innerHTML = errorHtml(tr(`Die Anwendung ist nicht erreichbar: ${err.message}`, `The application cannot be reached: ${err.message}`)); });
