// Sicherheitslücken: Tabelle der Lücken in den Paketen, Stand der Listen und Erfassung von Hand
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, fieldOf, nameOf, reads, some, state, systemOf } from "./state.js";
import { tr, word } from "./lang.js";

const MAX_ROWS = 200, OLD_AFTER = 3 * 24 * 3600 * 1000;        // ab drei Tagen gelten die Listen als veraltet
const HIGH = ["critical", "high"];
const none = { findings: [], feeds: [], unchecked: {}, checked: {}, notices: {}, manual: [], cleared: [], auto: false, running: false, step: "" };
let data = none, byPackage = new Map(), bySystem = new Map(), shownIds = [], changed = () => {}, timer = 0, clearing = null;

export const mayVulns = () => reads("area.vulns") && reads("area.sbom");
export const severity = (f) => `<span class="severity severity-${esc(f.severity)}">${esc(state.schema.severities[f.severity])}${f.score == null ? "" : ` ${String(f.score.toFixed(1)).replace(".", ",")}`}</span>`;
export const systemsOf = (f) => [...new Set(f.hits.flatMap((h) => h.systems))];
export const findingOf = (id) => data.findings.find((f) => f.id === id);
/** Lücken eines Pakets, schwerste zuerst */
export const vulnsOf = (p) => byPackage.get(`${p.kind}/${p.name}`) ?? [];
export const vulnsOfSystem = (id) => bySystem.get(id) ?? [];
export const worst = (list) => list.some((f) => f.exploited || f.severity === "critical") ? "critical" : list.some((f) => f.severity === "high") ? "high" : list.length ? "medium" : "";

function accept(next) {
  data = next;
  byPackage = new Map();
  for (const f of data.findings) for (const key of new Set(f.hits.map((h) => `${h.kind}/${h.name}`))) (byPackage.get(key) ?? byPackage.set(key, []).get(key)).push(f);
  bySystem = new Map();
  for (const f of data.findings) for (const id of systemsOf(f)) (bySystem.get(id) ?? bySystem.set(id, []).get(id)).push(f);
}

export async function loadVulns() {
  clearTimeout(timer);
  accept(mayVulns() ? await api.vulnerabilities() : none);
  if (data.running) timer = setTimeout(async () => { if ($("packages").hidden) return; try { await loadVulns(); changed(); } catch { /* beim nächsten Öffnen wieder */ } }, 5000);
}

const link = (id) => /^CVE-/.test(id) ? `https://nvd.nist.gov/vuln/detail/${encodeURIComponent(id)}` : /^(GHSA|GO|PYSEC|RUSTSEC|MAL|DSA|DLA|USN|RHSA|ALPINE)-/.test(id) ? `https://osv.dev/vulnerability/${encodeURIComponent(id)}` : "";
export const idHtml = (f) => { const url = link(f.id); return url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(f.id)}<span class="visually-hidden"> ${tr("(neues Fenster)", "(new window)")}</span></a>` : esc(f.id); };
export const exploitedHtml = (f) => (f.exploited ? `<span class="severity severity-critical" title="${tr(`Laut CISA seit ${esc(f.exploited.since.split("-").reverse().join("."))} bekannt${f.exploited.ransomware ? tr(", auch durch Erpresser", ", also used by ransomware") : ""}`, `Known since ${esc(f.exploited.since.split("-").reverse().join("."))} according to CISA${f.exploited.ransomware ? tr(", auch durch Erpresser", ", also used by ransomware") : ""}`)}">${tr("wird ausgenutzt", "is being exploited")}</span>` : "");

function departments(ids) {
  const field = fieldOf("department");
  if (!field) return "";
  const of = ids.map((id) => systemOf(id)?.values.department ?? "");
  const names = field.options.filter((o) => of.some((v) => v.split(",").includes(o.id))).map((o) => o.label);
  return [...names, ...(of.some((v) => !v) ? [tr("ohne Abteilung", "no department")] : [])].join(", ");
}

/** Treffer mit gleichem Paketnamen zusammenfassen: Name, eingesetzte Versionen, behoben ab */
const hitsHtml = (f) => [...Map.groupBy(f.hits, (h) => `${h.kind}/${h.name}`).values()].slice(0, 4).map((hs) =>
  `<div><strong>${esc(hs[0].name)}</strong> <span class="mono">${esc([...new Set(hs.map((h) => h.version || tr("ohne Version", "no version")))].join(", "))}</span></div>`).join("")
  + (new Set(f.hits.map((h) => h.name)).size > 4 ? `<span class="sub">${tr(`und ${new Set(f.hits.map((h) => h.name)).size - 4} weitere`, `and ${new Set(f.hits.map((h) => h.name)).size - 4} more`)}</span>` : "");
const fixedHtml = (f) => { const fixed = [...new Set(f.hits.map((h) => h.fixed).filter(Boolean))], open = f.hits.some((h) => !h.fixed);
  return `${fixed.slice(0, 3).map((v) => `<div class="mono">${esc(v)}</div>`).join("")}${fixed.length > 3 ? `<span class="sub">${tr(`und ${fixed.length - 3} weitere`, `and ${fixed.length - 3} more`)}</span>` : ""}${open ? `<span class="sub">${tr(`${fixed.length ? "teils " : ""}keine Behebung bekannt`, `${fixed.length ? "teils " : ""}no fix known`)}</span>` : ""}`; };

const certLink = (a) => `<a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${esc(a.id)}<span class="visually-hidden"> ${tr("(neues Fenster)", "(new window)")}</span></a>`;
const certHtml = (list) => (list.length ? `<span class="sub">CERT-Bund: ${list.slice(0, 2).map((a) => `${certLink(a)} ${esc(word(a.title))}`).join(", ")}${list.length > 2 ? ` ${tr(`und ${list.length - 2} weitere`, `and ${list.length - 2} more`)}` : ""}</span>` : "");

const row = (f) => { const ids = systemsOf(f); return `<tr><td>${idHtml(f)}${f.manual.length ? tr('<span class="sub">von Hand erfasst</span>', '<span class="sub">recorded by hand</span>') : ""}</td>
  <td>${severity(f)} ${exploitedHtml(f)}</td><td>${hitsHtml(f)}<span class="sub clamp" title="${esc(f.summary)}">${esc(f.summary)}</span>${certHtml(f.cert)}</td><td>${fixedHtml(f)}</td>
  <td>${some(ids, (id) => `<a href="#${esc(id)}">${esc(nameOf(id))}</a>`)}</td><td>${esc(departments(ids))}</td>
  <td><button type="button" class="secondary nowrap" data-graph="${esc(f.id)}">${tr("Im Graph", "In the graph")}<span class="visually-hidden">: ${esc(f.id)}</span></button>${edits("area.vulns") ? `<button type="button" class="ghost nowrap" data-clear="${esc(f.id)}">${tr("Nicht betroffen …", "Not affected …")}<span class="visually-hidden">: ${esc(f.id)}</span></button>` : ""}</td></tr>`; };

/** Wie alt die Listen sind. Veraltete oder fehlende Daten müssen auffallen, sonst wirkt „keine Lücke“ sicherer, als es ist. */
function renderState() {
  const old = data.feeds.filter((f) => !f.checked_at || Date.now() - new Date(f.checked_at) > OLD_AFTER), failed = data.feeds.filter((f) => f.error);
  const oldest = data.feeds.map((f) => f.checked_at).filter(Boolean).sort()[0];
  $("v-state").classList.toggle("warn", !!old.length || !!failed.length || !data.auto);
  $("v-state").innerHTML = [
    data.running ? `<strong>${tr("Listen werden geladen:", "Loading lists:")}</strong> ${tr(`${esc(data.step)}. Beim ersten Mal dauert das einige Minuten.`, `${esc(data.step)}. The first time takes a few minutes.`)}` : "",
    oldest ? `<strong>${tr("Stand:", "As of:")}</strong> ${tr(`alle Listen zuletzt am ${esc(moment(oldest))} oder später geladen, Aktualisierung einmal am Tag.`, `all lists last loaded on ${esc(moment(oldest))} or later, updated once a day.`)}` : data.running ? "" : tr("<strong>Noch keine Listen geladen.</strong>", "<strong>No lists loaded yet.</strong>"),
    old.length && !data.running ? `<strong>${tr("Veraltet oder noch nie geladen:", "Outdated or never loaded:")}</strong> ${tr(`${esc(old.map((f) => f.label).join(", "))}. Neue Lücken fehlen hier.`, `${esc(old.map((f) => f.label).join(", "))}. New vulnerabilities are missing here.`)}` : "",
    failed.length ? `<strong>${tr("Letzter Versuch fehlgeschlagen:", "Last attempt failed:")}</strong> ${esc(failed.map((f) => `${f.label} (${f.error})`).join(" "))}` : "",
    data.auto ? "" : tr("<strong>Das automatische Laden ist abgeschaltet.</strong>", "<strong>Automatic loading is switched off.</strong>")].filter(Boolean).join("<br>");
  $("v-feeds").innerHTML = data.feeds.map((f) => `<tr><td>${esc(word(f.label))}</td><td>${f.data_at ? esc(moment(f.data_at)) : ""}</td><td>${f.checked_at ? esc(moment(f.checked_at)) : tr("noch nie", "never")}</td><td>${esc(f.error)}</td></tr>`).join("");
  $("v-gaps").innerHTML = state.systems.slice(0, MAX_ROWS).map((s) => { const reasons = Object.entries(data.unchecked[s.id] ?? {});
    return `<tr><td><a href="#${esc(s.id)}">${esc(s.values.name)}</a></td><td class="number">${data.checked[s.id] ?? 0}</td><td>${s.packages ? reasons.map(([why, count]) => `<div>${esc(why)}${count > 1 ? ` (${count})` : ""}</div>`).join("") || "nichts" : tr("<strong>nicht prüfbar, es gibt keine SBOM</strong>", "<strong>cannot be checked, there is no SBOM</strong>")}</td></tr>`; }).join("");
  $("v-gaps-more").textContent = state.systems.length > MAX_ROWS ? tr(`Gezeigt werden die ersten ${MAX_ROWS}. Die Excel-Tabelle enthält alle ${state.systems.length}.`, `Showing the first ${MAX_ROWS}. The Excel file contains all ${state.systems.length}.`) : "";
  const noticed = Object.entries(data.notices);
  $("v-cert").hidden = !noticed.length;
  $("v-cert-rows").innerHTML = noticed.flatMap(([id, list]) => list.map((a) => `<tr><td><a href="#${esc(id)}">${esc(nameOf(id))}</a></td><td>${certLink(a)}</td><td>${esc(word(a.title))}</td><td>${severity({ severity: a.severity })}</td><td>${esc(a.updated.split("-").reverse().join("."))}</td></tr>`)).join("");
  $("v-cleared").hidden = !data.cleared.length;
  $("v-cleared-count").textContent = data.cleared.length;
  $("v-cleared-rows").innerHTML = data.cleared.map((m) => `<tr><td>${idHtml({ id: m.vuln })}</td><td>${severity(m)} ${exploitedHtml(m)}</td><td><strong>${esc(m.name)}</strong> <span class="mono">${esc(m.version)}</span></td>
    <td><a href="#${esc(m.system_id)}">${esc(nameOf(m.system_id))}</a></td><td>${esc(m.reason)}<span class="sub">${esc([m.user, moment(m.at)].filter(Boolean).join(", "))}</span></td>
    <td>${edits("area.vulns") ? `<button type="button" class="ghost nowrap" data-reopen="${esc(m.id)}">${tr("Zurücknehmen", "Undo")}<span class="visually-hidden">: ${esc(m.vuln)}, ${esc(m.name)}, ${esc(nameOf(m.system_id))}</span></button>` : ""}</td></tr>`).join("");
  $("v-refresh").disabled = data.running;
  $("v-manual").innerHTML = data.manual.map((m) => `<li><strong>${esc(m.cve)}</strong>: ${esc(m.name)} <span class="sub">${esc(m.user)}, ${esc(moment(m.at))}</span> <button type="button" class="ghost" data-drop="${esc(m.id)}">${tr("Entfernen", "Remove")}<span class="visually-hidden">: ${esc(m.cve)}</span></button></li>`).join("");
}

/** Tabelle nach Suche und Filter. Gibt die Zahl der Treffer zurück. */
export function renderVulns(words, kind, app) {
  const level = $("v-level").value;
  const found = data.findings.filter((f) => (!app || f.hits.some((h) => h.systems.includes(app))) && (!kind || f.hits.some((h) => h.kind === kind))
    && (level !== "high" || f.exploited || f.manual.length || HIGH.includes(f.severity)) && (level !== "exploited" || f.exploited) && (level !== "fixed" || f.hits.some((h) => h.fixed)) && (level !== "manual" || f.manual.length) && (level !== "cert" || f.cert.length)
    && words.every((w) => f.id.toLowerCase().includes(w) || f.hits.some((h) => h.name.toLowerCase().includes(w) || h.version.toLowerCase().startsWith(w))));
  shownIds = found.map((f) => f.id);
  $("v-rows").innerHTML = found.slice(0, MAX_ROWS).map(row).join("");
  $("v-more").textContent = found.length > MAX_ROWS ? tr(`Gezeigt werden die ersten ${MAX_ROWS}. Die Excel-Tabelle enthält alle ${found.length}.`, `Showing the first ${MAX_ROWS}. The Excel file contains all ${found.length}.`) : "";
  $("v-table").hidden = !found.length;
  $("v-empty").hidden = !!found.length || !data.feeds.some((f) => f.checked_at);
  $("v-export").hidden = !edits("action.export") || !found.length;
  renderState();
  return found.length;
}

/** Auswahl der Funde, die nicht betroffen sind. Bei nur einem ist er schon gewählt. */
function openClear(id) {
  const f = findingOf(id), all = f.hits.flatMap((h) => h.systems.map((system) => ({ kind: h.kind, name: h.name, version: h.version, system })));
  clearing = { id, all };
  $("vc-title").textContent = tr(`${id}: nicht betroffen`, `${id}: not affected`);
  $("vc-hits").innerHTML = all.map((h, i) => `<label><input type="checkbox" value="${i}" ${all.length === 1 ? "checked" : ""}> ${esc(nameOf(h.system))}: ${esc(h.name)} <span class="mono">${esc(h.version || tr("ohne Version", "no version"))}</span></label>`).join("");
  $("vc-warn").hidden = !f.exploited;
  $("vc-form").reset();
  $("vc-msg").textContent = "";
  $("vc-dialog").showModal();
}

export function initVulns(onChange, showInGraph) {
  changed = onChange;
  $("v-kind").innerHTML = Object.entries(state.schema.package_kinds).map(([k, label]) => `<option value="${esc(k)}">${esc(label)}</option>`).join("");
  $("v-severity").innerHTML = Object.entries(state.schema.severities).map(([k, label]) => `<option value="${esc(k)}">${esc(label)}</option>`).join("");
  $("v-refresh").hidden = $("v-add").hidden = !edits("area.vulns");
  const run = async (action, into = "v-msg") => { $(into).textContent = ""; try { await action(); return true; } catch (err) { $(into).innerHTML = errorHtml(err.message); return false; } };
  $("v-level").addEventListener("input", onChange);
  $("v-rows").addEventListener("click", (e) => { const id = e.target.closest("[data-graph]")?.dataset.graph; if (id) showInGraph(id); const mark = e.target.closest("[data-clear]")?.dataset.clear; if (mark) openClear(mark); });
  $("vc-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("vc-dialog").close()));
  $("vc-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const hits = [...$("vc-hits").querySelectorAll(":checked")].map((c) => clearing.all[c.value]);
    if (await run(async () => accept(await api.clearFindings({ vuln: clearing.id, reason: $("vc-reason").value, hits })), "vc-msg")) { $("vc-dialog").close(); onChange(); $("v-cleared").open = true; $("v-cleared").querySelector("summary").focus(); }
  });
  $("v-cleared-rows").addEventListener("click", async (e) => {
    const id = e.target.closest("[data-reopen]")?.dataset.reopen;
    if (id && await run(async () => accept(await api.reopenFinding(id)))) { onChange(); $("v-level").focus(); }
  });
  $("v-export").addEventListener("click", () => run(() => api.exportVulnerabilities(shownIds)));
  $("v-refresh").addEventListener("click", () => run(async () => { await api.refreshVulnerabilities(); await new Promise((done) => setTimeout(done, 1500)); await loadVulns(); onChange(); }));
  $("v-add").addEventListener("click", () => { $("v-form").reset(); $("v-form-msg").textContent = ""; $("v-dialog").showModal(); });
  $("v-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("v-dialog").close()));
  $("v-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run(async () => accept(await api.addVulnerability(Object.fromEntries(new FormData($("v-form"))))), "v-form-msg")) { $("v-dialog").close(); onChange(); }
  });
  $("v-manual").addEventListener("click", async (e) => {
    const button = e.target.closest("[data-drop]");
    if (!button) return;
    if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = tr("Wirklich entfernen", "Really remove"); return; }
    if (await run(async () => accept(await api.removeVulnerability(button.dataset.drop)))) { onChange(); $("v-add").focus(); }
  });
}
