// Sicherheitslücken: Tabelle der Lücken in den Paketen, Stand der Listen und Erfassung von Hand
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, fieldOf, nameOf, reads, state } from "./state.js";

const MAX_ROWS = 200, OLD_AFTER = 3 * 24 * 3600 * 1000;        // ab drei Tagen gelten die Listen als veraltet
const HIGH = ["critical", "high"];
const none = { findings: [], feeds: [], unchecked: {}, checked: {}, notices: {}, manual: [], cleared: [], auto: false, running: false, step: "" };
let data = none, byPackage = new Map(), shownIds = [], changed = () => {}, timer = 0, clearing = null;

export const mayVulns = () => reads("area.vulns") && reads("area.sbom");
export const severity = (f) => `<span class="severity severity-${esc(f.severity)}">${esc(state.schema.severities[f.severity])}${f.score == null ? "" : ` ${String(f.score.toFixed(1)).replace(".", ",")}`}</span>`;
export const systemsOf = (f) => [...new Set(f.hits.flatMap((h) => h.systems))];
export const findingOf = (id) => data.findings.find((f) => f.id === id);
/** Lücken eines Pakets, schwerste zuerst */
export const vulnsOf = (p) => byPackage.get(`${p.kind}/${p.name}`) ?? [];
export const vulnsOfSystem = (id) => data.findings.filter((f) => f.hits.some((h) => h.systems.includes(id)));
export const worst = (list) => list.some((f) => f.exploited || f.severity === "critical") ? "critical" : list.some((f) => f.severity === "high") ? "high" : list.length ? "medium" : "";

function accept(next) {
  data = next;
  byPackage = new Map();
  for (const f of data.findings) for (const key of new Set(f.hits.map((h) => `${h.kind}/${h.name}`))) (byPackage.get(key) ?? byPackage.set(key, []).get(key)).push(f);
}

export async function loadVulns() {
  clearTimeout(timer);
  accept(mayVulns() ? await api.vulnerabilities() : none);
  if (data.running) timer = setTimeout(async () => { if ($("packages").hidden) return; try { await loadVulns(); changed(); } catch { /* beim nächsten Öffnen wieder */ } }, 5000);
}

const link = (id) => /^CVE-/.test(id) ? `https://nvd.nist.gov/vuln/detail/${encodeURIComponent(id)}` : /^(GHSA|GO|PYSEC|RUSTSEC|MAL|DSA|DLA|USN|RHSA|ALPINE)-/.test(id) ? `https://osv.dev/vulnerability/${encodeURIComponent(id)}` : "";
export const idHtml = (f) => { const url = link(f.id); return url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(f.id)}<span class="visually-hidden"> (neues Fenster)</span></a>` : esc(f.id); };
export const exploitedHtml = (f) => (f.exploited ? `<span class="severity severity-critical" title="Laut CISA seit ${esc(f.exploited.since.split("-").reverse().join("."))} bekannt${f.exploited.ransomware ? ", auch durch Erpresser" : ""}">wird ausgenutzt</span>` : "");

function departments(ids) {
  const field = fieldOf("department");
  if (!field) return "";
  const of = ids.map((id) => state.systems.find((s) => s.id === id)?.values.department ?? "");
  const names = field.options.filter((o) => of.some((v) => v.split(",").includes(o.id))).map((o) => o.label);
  return [...names, ...(of.some((v) => !v) ? ["ohne Abteilung"] : [])].join(", ");
}

/** Treffer mit gleichem Paketnamen zusammenfassen: Name, eingesetzte Versionen, behoben ab */
const hitsHtml = (f) => [...Map.groupBy(f.hits, (h) => `${h.kind}/${h.name}`).values()].slice(0, 4).map((hs) =>
  `<div><strong>${esc(hs[0].name)}</strong> <span class="mono">${esc([...new Set(hs.map((h) => h.version || "ohne Version"))].join(", "))}</span></div>`).join("")
  + (new Set(f.hits.map((h) => h.name)).size > 4 ? `<span class="sub">und ${new Set(f.hits.map((h) => h.name)).size - 4} weitere</span>` : "");
const fixedHtml = (f) => { const fixed = [...new Set(f.hits.map((h) => h.fixed).filter(Boolean))], open = f.hits.some((h) => !h.fixed);
  return `${fixed.slice(0, 3).map((v) => `<div class="mono">${esc(v)}</div>`).join("")}${fixed.length > 3 ? `<span class="sub">und ${fixed.length - 3} weitere</span>` : ""}${open ? `<span class="sub">${fixed.length ? "teils " : ""}keine Behebung bekannt</span>` : ""}`; };

const certLink = (a) => `<a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${esc(a.id)}<span class="visually-hidden"> (neues Fenster)</span></a>`;
const certHtml = (list) => (list.length ? `<span class="sub">CERT-Bund: ${list.slice(0, 2).map((a) => `${certLink(a)} ${esc(a.title)}`).join(", ")}${list.length > 2 ? ` und ${list.length - 2} weitere` : ""}</span>` : "");

const row = (f) => { const ids = systemsOf(f); return `<tr><td>${idHtml(f)}${f.manual.length ? '<span class="sub">von Hand erfasst</span>' : ""}</td>
  <td>${severity(f)} ${exploitedHtml(f)}</td><td>${hitsHtml(f)}<span class="sub clamp" title="${esc(f.summary)}">${esc(f.summary)}</span>${certHtml(f.cert)}</td><td>${fixedHtml(f)}</td>
  <td>${ids.map((id) => `<a href="#${esc(id)}">${esc(nameOf(id))}</a>`).join(", ")}</td><td>${esc(departments(ids))}</td>
  <td><button type="button" class="secondary nowrap" data-graph="${esc(f.id)}">Im Graph<span class="visually-hidden">: ${esc(f.id)}</span></button>${edits("area.vulns") ? `<button type="button" class="ghost nowrap" data-clear="${esc(f.id)}">Nicht betroffen …<span class="visually-hidden">: ${esc(f.id)}</span></button>` : ""}</td></tr>`; };

/** Wie alt die Listen sind. Veraltete oder fehlende Daten müssen auffallen, sonst wirkt „keine Lücke“ sicherer, als es ist. */
function renderState() {
  const old = data.feeds.filter((f) => !f.checked_at || Date.now() - new Date(f.checked_at) > OLD_AFTER), failed = data.feeds.filter((f) => f.error);
  const oldest = data.feeds.map((f) => f.checked_at).filter(Boolean).sort()[0];
  $("v-state").classList.toggle("warn", !!old.length || !!failed.length || !data.auto);
  $("v-state").innerHTML = [
    data.running ? `<strong>Listen werden geladen:</strong> ${esc(data.step)}. Beim ersten Mal dauert das einige Minuten.` : "",
    oldest ? `<strong>Stand:</strong> alle Listen zuletzt am ${esc(moment(oldest))} oder später geladen, Aktualisierung einmal am Tag.` : data.running ? "" : "<strong>Noch keine Listen geladen.</strong>",
    old.length && !data.running ? `<strong>Veraltet oder noch nie geladen:</strong> ${esc(old.map((f) => f.label).join(", "))}. Neue Lücken fehlen hier.` : "",
    failed.length ? `<strong>Letzter Versuch fehlgeschlagen:</strong> ${esc(failed.map((f) => `${f.label} (${f.error})`).join(" "))}` : "",
    data.auto ? "" : "<strong>Das automatische Laden ist abgeschaltet.</strong>"].filter(Boolean).join("<br>");
  $("v-feeds").innerHTML = data.feeds.map((f) => `<tr><td>${esc(f.label)}</td><td>${f.data_at ? esc(moment(f.data_at)) : ""}</td><td>${f.checked_at ? esc(moment(f.checked_at)) : "noch nie"}</td><td>${esc(f.error)}</td></tr>`).join("");
  $("v-gaps").innerHTML = state.systems.map((s) => { const reasons = Object.entries(data.unchecked[s.id] ?? {});
    return `<tr><td><a href="#${esc(s.id)}">${esc(s.values.name)}</a></td><td class="number">${data.checked[s.id] ?? 0}</td><td>${s.packages ? reasons.map(([why, count]) => `<div>${esc(why)}${count > 1 ? ` (${count})` : ""}</div>`).join("") || "nichts" : "<strong>nicht prüfbar, es gibt keine SBOM</strong>"}</td></tr>`; }).join("");
  const noticed = Object.entries(data.notices);
  $("v-cert").hidden = !noticed.length;
  $("v-cert-rows").innerHTML = noticed.flatMap(([id, list]) => list.map((a) => `<tr><td><a href="#${esc(id)}">${esc(nameOf(id))}</a></td><td>${certLink(a)}</td><td>${esc(a.title)}</td><td>${severity({ severity: a.severity })}</td><td>${esc(a.updated.split("-").reverse().join("."))}</td></tr>`)).join("");
  $("v-cleared").hidden = !data.cleared.length;
  $("v-cleared-count").textContent = data.cleared.length;
  $("v-cleared-rows").innerHTML = data.cleared.map((m) => `<tr><td>${idHtml({ id: m.vuln })}</td><td>${severity(m)} ${exploitedHtml(m)}</td><td><strong>${esc(m.name)}</strong> <span class="mono">${esc(m.version)}</span></td>
    <td><a href="#${esc(m.system_id)}">${esc(nameOf(m.system_id))}</a></td><td>${esc(m.reason)}<span class="sub">${esc([m.user, moment(m.at)].filter(Boolean).join(", "))}</span></td>
    <td>${edits("area.vulns") ? `<button type="button" class="ghost nowrap" data-reopen="${esc(m.id)}">Zurücknehmen<span class="visually-hidden">: ${esc(m.vuln)}, ${esc(m.name)}, ${esc(nameOf(m.system_id))}</span></button>` : ""}</td></tr>`).join("");
  $("v-refresh").disabled = data.running;
  $("v-manual").innerHTML = data.manual.map((m) => `<li><strong>${esc(m.cve)}</strong>: ${esc(m.name)} <span class="sub">${esc(m.user)}, ${esc(moment(m.at))}</span> <button type="button" class="ghost" data-drop="${esc(m.id)}">Entfernen<span class="visually-hidden">: ${esc(m.cve)}</span></button></li>`).join("");
}

/** Tabelle nach Suche und Filter. Gibt die Zahl der Treffer zurück. */
export function renderVulns(words, kind, app) {
  const level = $("v-level").value;
  const found = data.findings.filter((f) => (!app || f.hits.some((h) => h.systems.includes(app))) && (!kind || f.hits.some((h) => h.kind === kind))
    && (level !== "high" || f.exploited || f.manual.length || HIGH.includes(f.severity)) && (level !== "exploited" || f.exploited) && (level !== "fixed" || f.hits.some((h) => h.fixed)) && (level !== "manual" || f.manual.length) && (level !== "cert" || f.cert.length)
    && words.every((w) => f.id.toLowerCase().includes(w) || f.hits.some((h) => h.name.toLowerCase().includes(w) || h.version.toLowerCase().startsWith(w))));
  shownIds = found.map((f) => f.id);
  $("v-rows").innerHTML = found.slice(0, MAX_ROWS).map(row).join("");
  $("v-more").textContent = found.length > MAX_ROWS ? `Gezeigt werden die ersten ${MAX_ROWS}. Die Excel-Tabelle enthält alle ${found.length}.` : "";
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
  $("vc-title").textContent = `${id}: nicht betroffen`;
  $("vc-hits").innerHTML = all.map((h, i) => `<label><input type="checkbox" value="${i}" ${all.length === 1 ? "checked" : ""}> ${esc(nameOf(h.system))}: ${esc(h.name)} <span class="mono">${esc(h.version || "ohne Version")}</span></label>`).join("");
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
    if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = "Wirklich entfernen"; return; }
    if (await run(async () => accept(await api.removeVulnerability(button.dataset.drop)))) { onChange(); $("v-add").focus(); }
  });
}
