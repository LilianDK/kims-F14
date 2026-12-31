// Paketansicht: welche Pakete aus den SBOMs stecken in wie vielen KI-Anwendungen
import { $, errorHtml, esc, settings } from "./dom.js";
import { api } from "./api.js";
import { bought, edits, state } from "./state.js";
import { drawGraph, initGraph } from "./graph.js";
import { exploitedHtml, findingOf, idHtml, initVulns, loadVulns, mayVulns, renderVulns, severity, vulnsOf } from "./vulns.js";
import { tr, word } from "./lang.js";

const MAX_ROWS = 300;
let packages = [], focus = "";      // focus: Kennung der Lücke, die der Graph gerade zeigt
const open = new Set();
const id = (p) => `${p.kind}/${p.name}`;
const appName = (s) => state.systems.find((x) => x.id === s)?.values.name ?? "";
const appsOf = (p) => state.systems.filter((s) => Object.values(p.versions).some((ids) => ids.includes(s.id)));
const link = (s) => `<a href="#${esc(s)}">${esc(appName(s))}</a>`;
const byVersion = (a, b) => b[0].localeCompare(a[0], undefined, { numeric: true });

/** Versionen eines Pakets und die Anwendungen dazu */
export const versionList = (p) => `<dl>${Object.entries(p.versions).sort(byVersion).map(([version, ids]) =>
    `<div><dt class="mono">${esc(version || tr("ohne Version", "no version"))}</dt><dd>${ids.map(link).join(", ")}</dd></div>`).join("")}</dl>
    ${p.license ? `<span class="sub">${tr(`Lizenz: ${esc(p.license)}`, `Licence: ${esc(p.license)}`)}</span>` : ""}`;
const versions = (p) => `<tr class="versions"><td colspan="5">${versionList(p)}</td></tr>`;

function row(p) {
  const all = Object.keys(p.versions).sort((a, b) => byVersion([a], [b])), names = appsOf(p).map((s) => s.values.name).join(", ");
  return `<tr data-package="${esc(id(p))}"><td><button type="button" class="line expand" aria-expanded="${open.has(id(p))}" title="${esc(p.name)}">${esc(p.name)}</button></td>
    <td class="nowrap">${esc(state.schema.package_kinds[p.kind])}</td><td class="number"><strong>${p.systems}</strong></td>
    <td><div class="line" title="${esc(names)}">${esc(names)}</div></td>
    <td><div class="line mono" title="${esc(all.join(", "))}">${all.length > 1 ? `${all.length}: ` : ""}${esc(all.join(", ") || tr("ohne Version", "no version"))}</div></td></tr>${open.has(id(p)) ? versions(p) : ""}`;
}

/** Nur die Pakete, Versionen und Anwendungen, die eine Lücke betrifft */
function hitBy(finding) {
  return packages.flatMap((p) => {
    const versions = Object.fromEntries(finding.hits.filter((h) => h.kind === p.kind && h.name === p.name).map((h) => [h.version, h.systems]));
    return Object.keys(versions).length ? [{ ...p, versions, systems: new Set(Object.values(versions).flat()).size }] : [];
  });
}

function show(view) { settings.set("kims-packages", view); render(); }

function render() {
  const view = settings.get("kims-packages") === "vulns" && !mayVulns() ? "graph" : settings.get("kims-packages") ?? "graph", finding = findingOf(focus);
  for (const name of ["graph", "table", "vulns"]) $(`p-as-${name}`).setAttribute("aria-pressed", view === name);
  $("p-vulns").hidden = view !== "vulns";
  $("v-level").hidden = view !== "vulns";
  $("p-only").hidden = view === "vulns";
  $("p-search").placeholder = view === "vulns" ? tr("Lücke oder Paket, zum Beispiel CVE-2026 oder openssl", "Vulnerability or package, for example CVE-2026 or openssl") : tr("Name und Version, zum Beispiel openssl 3.5", "Name and version, for example openssl 3.5");
  $("p-focus").hidden = !finding || view === "vulns";
  if (finding) $("p-focus-text").innerHTML = `${tr("Gezeigt wird nur", "Showing only")} <strong>${idHtml(finding)}</strong> ${severity(finding)} ${exploitedHtml(finding)}`;
  const words = $("p-search").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const kind = $("p-kind").value, app = $("p-app").value, only = $("p-only").value;
  // Jedes Wort muss im Namen oder in einer Version vorkommen, zum Beispiel "openssl 3.5"
  if (view === "vulns") {
    $("p-graph").hidden = $("p-table").hidden = $("p-more").hidden = $("p-empty").hidden = true;
    const count = renderVulns(words, kind, app);
    $("p-count").textContent = count;
    $("p-unit").textContent = count === 1 ? tr("Sicherheitslücke", "Vulnerability") : tr("Sicherheitslücken", "Vulnerabilities");
    return;
  }
  const found = finding ? hitBy(finding) : packages.filter((p) => (!kind || p.kind === kind) && (!app || Object.values(p.versions).some((ids) => ids.includes(app)))
    && (only !== "shared" || p.systems > 1) && (only !== "versions" || Object.keys(p.versions).length > 1) && (only !== "vulns" || vulnsOf(p).length)
    && words.every((w) => p.name.toLowerCase().includes(w) || Object.keys(p.versions).some((v) => v.toLowerCase().startsWith(w))));
  $("p-count").textContent = found.length;
  $("p-unit").textContent = found.length === 1 ? tr("Paket", "Package") : tr("Pakete", "Packages");
  $("p-rows").innerHTML = found.slice(0, MAX_ROWS).map(row).join("");
  $("p-more").textContent = found.length > MAX_ROWS ? tr(`Gezeigt werden die ersten ${MAX_ROWS}. Bitte die Suche eingrenzen.`, `Showing the first ${MAX_ROWS}. Please narrow your search.`) : "";
  const graph = view !== "table";
  $("p-graph").hidden = !graph || !found.length;
  $("p-more").hidden = graph;
  $("p-table").hidden = graph || !found.length;
  if (graph && found.length) drawGraph(found, packages, finding ? "" : app, finding);
  $("p-empty").hidden = !!found.length;
}

/** Was die SBOMs nicht abdecken: Fehlt eine Anwendung in einer Zeile, heißt das nicht immer, dass sie nicht betroffen ist. */
function renderGaps() {
  const has = (s, ...kinds) => packages.some((p) => kinds.includes(p.kind) && Object.values(p.versions).some((ids) => ids.includes(s.id)));
  const names = (list) => list.map((s) => s.values.name).join(", ");
  const none = state.systems.filter((s) => !s.packages && !bought(s)), closed = state.systems.filter((s) => !s.packages && bought(s)), partial = state.systems.filter((s) => s.packages && !has(s, "deb", "apk", "rpm"));
  $("p-gaps").hidden = !none.length && !closed.length && !partial.length;
  $("p-gaps").innerHTML = [none.length && `<strong>${tr("Ohne SBOM:", "Without SBOM:")}</strong> ${esc(names(none))}.`,
    closed.length && `<strong>SBOM ${esc(state.schema.not_supplied)}:</strong> ${esc(names(closed))}.`,
    partial.length && `<strong>${tr("Ohne Systempakete (Debian und andere) in der SBOM:", "Without system packages (Debian and others) in the SBOM:")}</strong> ${tr(`${esc(names(partial))}. Ob diese Anwendungen von einem Systempaket betroffen sind, ist hier nicht zu sehen.`, `${esc(names(partial))}. Whether a system package affects these applications is not visible here.`)}`]
    .filter(Boolean).join("<br>");
}

/** Aus dem Chat: den Graph gleich mit einem Paket oder einer Lücke öffnen */
export function showInGraph(target) {
  focus = target.vulnerability ?? "";
  $("p-search").value = target.package ?? "";
  for (const field of ["p-app", "p-kind", "p-only"]) $(field).value = "";
  settings.set("kims-packages", "graph");
}

export async function openPackages() {
  $("packages").hidden = false;
  [packages] = await Promise.all([api.packages(), loadVulns()]);
  const app = $("p-app").value;
  $("p-app").innerHTML = tr('<option value="">Alle Anwendungen</option>', '<option value="">All applications</option>') + state.systems.map((s) => `<option value="${esc(s.id)}">${esc(s.values.name)}</option>`).join("");
  $("p-app").value = state.systems.some((s) => s.id === app) ? app : "";
  renderGaps();
  render();
}

export function initPackages() {
  $("p-kind").innerHTML = tr('<option value="">Alle Arten</option>', '<option value="">All kinds</option>') + Object.entries(state.schema.package_kinds).map(([k, label]) => `<option value="${esc(k)}">${esc(label)}</option>`).join("");
  initGraph();
  initVulns(render, (id) => { focus = id; show("graph"); $("p-focus-off").focus(); });
  $("p-only").querySelector('[value="vulns"]').hidden = !mayVulns();
  for (const view of ["graph", "table", "vulns"]) $(`p-as-${view}`).addEventListener("click", () => show(view));
  $("p-focus-off").addEventListener("click", () => { focus = ""; render(); $("p-as-graph").focus(); });
  // Liste mit Lücken aus dem Graph öffnen, für ein Paket oder eine Anwendung
  $("g-info").addEventListener("click", (e) => {
    const to = e.target.closest("[data-vulns]")?.dataset;
    if (to?.vulnFocus) { focus = to.vulnFocus; render(); }
    else if (to) { $("p-search").value = to.search ?? ""; $("p-app").value = to.app ?? ""; $("p-kind").value = ""; $("v-level").value = ""; focus = ""; show("vulns"); $("p-as-vulns").focus(); }
  });
  // Wer nach einem Paket sucht oder eine Anwendung wählt, will alle Treffer sehen, nicht nur die geteilten
  for (const field of ["p-search", "p-app"]) $(field).addEventListener("input", () => { if ($(field).value.trim() && $("p-only").value === "shared") $("p-only").value = ""; });
  for (const field of ["p-search", "p-kind", "p-app", "p-only"]) $(field).addEventListener("input", () => { focus = ""; render(); });
  $("p-rows").addEventListener("click", (e) => {
    const key = e.target.closest("tr")?.dataset.package;
    if (!key || getSelection().toString()) return;
    if (!open.delete(key)) open.add(key);
    render();
    document.querySelector(`[data-package="${CSS.escape(key)}"] button`)?.focus();
  });
}

// ---------- SBOMs auf der Detailseite ----------
let system = null;

export function renderSboms(current) {
  system = current;
  $("sboms").innerHTML = current.sboms.map((b) => `<div class="ds-entry"><div><strong>${esc(b.name)}</strong>
      <span class="sub">${tr(`${b.components} Einträge: ${b.kinds.map((k) => esc(state.schema.package_kinds[k])).join(", ")}`, `${b.components} entries: ${b.kinds.map((k) => esc(word(state.schema.package_kinds[k]))).join(", ")}`)}</span>
      <span class="sub">${esc(b.note || tr(`${b.format}, hochgeladen von ${b.user}`, `${b.format}, uploaded by ${b.user}`))}</span></div>
    ${edits("area.sbom") ? `<button class="ghost" type="button" data-sbom="${b.id}">${tr("Entfernen", "Remove")}<span class="visually-hidden">: ${esc(b.name)}</span></button>` : ""}</div>`).join("") || (bought(current) ? `<p class="hint">SBOM: ${esc(state.schema.not_supplied)}.</p>` : tr('<div class="notice warn">Die SBOM fehlt.</div>', '<div class="notice warn">The SBOM is missing.</div>'));
}

export function initSboms(accept) {
  const run = async (action) => {
    $("sbom-msg").textContent = "";
    try { accept(await action()); } catch (err) { $("sbom-msg").innerHTML = errorHtml(err.message); }
  };
  $("sbom-add").addEventListener("click", () => $("sbom-file").click());
  $("sbom-file").addEventListener("change", async () => {
    for (const file of $("sbom-file").files) await run(() => api.addSbom(system, file));
    $("sbom-file").value = "";
  });
  $("sboms").addEventListener("click", (e) => {
    const button = e.target.closest("[data-sbom]");
    if (!button) return;
    if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = tr("Wirklich entfernen", "Really remove"); $("sbom-msg").textContent = tr("Noch einmal drücken, um die SBOM zu entfernen.", "Press again to remove the SBOM."); return; }   // erst der zweite Klick löscht
    run(() => api.removeSbom(system, { id: button.dataset.sbom })).then(() => $("sbom-add").focus());
  });
}
