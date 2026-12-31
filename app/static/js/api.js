// Alle Aufrufe an das Backend an einer Stelle
import { tr } from "./lang.js";
import { remember } from "./twolang.js";

async function request(path, method = "GET", data) {
  const options = data === undefined ? { method }
    : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
  return answer(await fetch(path, options));
}

async function answer(r) {
  const body = await r.json().catch(() => ({}));
  // FastAPI liefert Fehler als Text oder als Liste von Prüffehlern
  const detail = Array.isArray(body.detail) ? body.detail.map((d) => d.msg).join("; ") : body.detail;
  if (!r.ok) throw Object.assign(new Error(detail || tr(`Fehler ${r.status}`, `Error ${r.status}`)), { status: r.status });
  if (body.texts) remember(body.texts);
  return body;
}

/** Datei erzeugen lassen und speichern */
async function download(path, data) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  if (!r.ok) await answer(r);
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await r.blob()), download: r.headers.get("Content-Disposition").match(/filename="(.+)"/)[1] });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

const system = (id) => `api/systems/${encodeURIComponent(id)}`;

export const api = {
  info: () => request("api/info"),
  me: () => request("api/me"),
  releaseNotes: () => request("api/release-notes"),
  schema: () => request("api/schema"),
  systems: () => request("api/systems"),
  system: (id) => request(system(id)),
  create: (values) => request("api/systems", "POST", { values }),
  update: (s, values, ai = {}) => request(system(s.id), "PUT", { revision: s.revision, values, ai }),
  assist: (s, field, ask) => request(`${system(s.id)}/assist/${field}`, "POST", ask),
  confirmField: (s, field) => request(`${system(s.id)}/assist/${field}/confirm`, "POST", { revision: s.revision }),
  review: (s) => request(`${system(s.id)}/review`, "POST", { revision: s.revision }),
  remove: (s) => request(system(s.id), "DELETE"),
  saveChapter: (s, chapter, version, text) => request(`${system(s.id)}/chapters/${chapter}`, "PUT", { version, text }),
  addDataset: (s, role, testId, values) => request(`${system(s.id)}/datasets`, "POST", { role, test_id: testId, values }),
  updateDataset: (s, d, values) => request(`${system(s.id)}/datasets/${d.id}`, "PUT", { revision: d.revision, values }),
  removeDataset: (s, d) => request(`${system(s.id)}/datasets/${d.id}`, "DELETE"),
  sources: () => request("api/sources"),
  sourceAttributes: () => request("api/sources/attributes"),
  saveAttributeKind: (id, kind) => request("api/sources/attributes/kind", "PUT", { id, kind }),
  saveSource: (s, values, systems) => request(s ? `api/sources/${encodeURIComponent(s.id)}` : "api/sources", s ? "PUT" : "POST", { values, systems, ...(s ? { revision: s.revision } : {}) }),
  removeSource: (s) => request(`api/sources/${encodeURIComponent(s.id)}`, "DELETE"),
  standards: () => request("api/standards"),
  guidance: (id) => request(`api/standards/guidance/${encodeURIComponent(id)}`),
  saveStandards: (system, items) => request("api/standards/checks", "PUT", { system, items }),
  refreshStandards: () => request("api/standards/refresh", "POST"),
  packages: () => request("api/packages"),
  /** Excel-Tabelle zur Auswahl im Paketgraph. apps begrenzt auf einzelne Anwendungen */
  exportPackages: (packages, apps) => download("api/packages/export", { packages, apps }),
  vulnerabilities: () => request("api/vulnerabilities"),
  refreshVulnerabilities: () => request("api/vulnerabilities/refresh", "POST"),
  addVulnerability: (entry) => request("api/vulnerabilities/manual", "POST", entry),
  removeVulnerability: (id) => request(`api/vulnerabilities/manual/${encodeURIComponent(id)}`, "DELETE"),
  clearFindings: (mark) => request("api/vulnerabilities/cleared", "POST", mark),
  reopenFinding: (id) => request(`api/vulnerabilities/cleared/${encodeURIComponent(id)}`, "DELETE"),
  exportVulnerabilities: (ids) => download("api/vulnerabilities/export", { ids }),
  async addSbom(s, file) {
    const r = await fetch(`${system(s.id)}/sboms/${encodeURIComponent(file.name)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: file });
    return answer(r);
  },
  removeSbom: (s, sbom) => request(`${system(s.id)}/sboms/${sbom.id}`, "DELETE"),
  assess: (s, ratings) => request(`${system(s.id)}/assessment`, "PUT", { revision: s.assessment.revision, ratings }),
  saveRisks: (s, checks) => request(`${system(s.id)}/risks`, "PUT", { revision: s.risk_check.revision, checks }),
  causes: (s) => request(`${system(s.id)}/causes`),
  saveMeasure: (s, m, values) => request(`${system(s.id)}/measures${m ? `/${m.id}` : ""}`, m ? "PUT" : "POST", { ...values, ...(m ? { revision: m.revision } : {}) }),
  removeMeasure: (s, m) => request(`${system(s.id)}/measures/${m.id}`, "DELETE"),
  ask: (question, query, earlier) => request("api/chat", "POST", { question, query, earlier }),
  askText: (question, query) => request("api/chat/text", "POST", { question, query }),
  askTable: (question, query) => download("api/chat/table", { question, query }),
  settings: () => request("api/settings"),
  saveSettings: (revision, values) => request("api/settings", "PUT", { revision, values }),
  testService: (service) => request(`api/settings/test/${service}`, "POST"),
  chatLog: () => request("api/chat/log"),
  graph: () => request("api/graph"),
  graphNodes: (text) => request(`api/graph/nodes?q=${encodeURIComponent(text)}`),
  graphNode: (id) => request(`api/graph/node?node=${encodeURIComponent(id)}`),
  generateCriteria: (s, criteria) => request(`${system(s.id)}/criteria`, "POST", { revision: s.revision, criteria }),
  confirmCriterion: (s, id) => request(`${system(s.id)}/criteria/${id}/confirm`, "POST", { revision: s.revision }),
  localRole: (id) => request("api/local-role", "POST", { role_id: id }),
  access: () => request("api/access"),
  addRole: (name, copy) => request("api/access/roles", "POST", { name, copy_from: copy }),
  saveRole: (r) => request(`api/access/roles/${encodeURIComponent(r.id)}`, "PUT", { revision: r.revision, name: r.name, scope: r.scope, rights: r.rights }),
  removeRole: (id) => request(`api/access/roles/${encodeURIComponent(id)}`, "DELETE"),
  savePerson: (name, role, systems) => request("api/access/people", "PUT", { name, role_id: role, systems }),
  removePerson: (name) => request(`api/access/people/${encodeURIComponent(name)}`, "DELETE"),
  risks: () => request("api/risks"),
  saveRisk: (r) => request(r.id ? `api/risks/${encodeURIComponent(r.id)}` : "api/risks", r.id ? "PUT" : "POST", { title: r.title, category: r.category, text: r.text, source: r.source, ...(r.id ? { revision: r.revision, retired: r.retired } : {}) }),
  removeRisk: (id) => request(`api/risks/${encodeURIComponent(id)}`, "DELETE"),
  saveRiskLevels: (revision, starts) => request("api/risk-levels", "PUT", { revision, starts }),
  model: () => request("api/model"),
  saveField: (f) => request(f.key ? `api/model/fields/${encodeURIComponent(f.key)}` : "api/model/fields", f.key ? "PUT" : "POST", { label: f.label, type: f.type, hint: f.hint, group: f.group, column: f.column,
    filter: f.filter, optional: f.optional, options: f.options, object: f.object, ...(f.key ? { revision: f.revision, retired: f.retired } : { rights: f.rights }) }),
  removeField: (f) => request(`api/model/fields/${encodeURIComponent(f.key)}?revision=${f.revision}`, "DELETE"),
  prompt: () => request("api/prompt"),
  savePrompt: (key, version, text) => request(`api/prompt/${encodeURIComponent(key)}`, "PUT", { version, text }),
  chapterVersions: (s, chapter) => request(`${system(s.id)}/chapters/${chapter}/versions`),
  saveSlide: (s, texts, ai) => request(`${system(s.id)}/slide`, "PUT", { revision: s.marketing.slide.revision, texts, ai }),
  suggestPart: (s, part, notes) => request(`${system(s.id)}/slide/${part}/suggest`, "POST", { notes }),
  confirmPart: (s, part) => request(`${system(s.id)}/slide/${part}/confirm`, "POST", { revision: s.marketing.slide.revision }),
  marketing: (s, lang) => request(`${system(s.id)}/marketing?lang=${lang}`),
  marketingUrl: (s, file, lang) => `${system(s.id)}/${file}?lang=${lang}`,
  reportUrl: (s, r) => `${system(s.id)}/reports/${r.id}`,
  removeReport: (s, id) => request(`${system(s.id)}/reports/${id}`, "DELETE"),
  async addReport(s, chapter, file) {
    const r = await fetch(`${system(s.id)}/reports/${chapter}/${encodeURIComponent(file.name)}`, { method: "PUT", headers: { "Content-Type": "application/octet-stream" }, body: file });
    return answer(r);
  },
  async addMaterial(s, file) {
    const r = await fetch(`${system(s.id)}/materials/${encodeURIComponent(file.name)}`, { method: "PUT", headers: { "Content-Type": "application/octet-stream" }, body: file });
    return answer(r);
  },
  addLink: (s, title, url) => request(`${system(s.id)}/links`, "POST", { title, url }),
  changeMaterial: (s, m, title, alt, first) => request(`${system(s.id)}/materials/${m.id}/about`, "PUT", { title, alt, first }),
  removeMaterial: (s, m) => request(`${system(s.id)}/materials/${m.id}`, "DELETE"),
  materialUrl: (s, m) => `${system(s.id)}/materials/${m.id}/content`,
  pdfUrl: (s) => `${system(s.id)}/pdf`,
  trail: (filters) => request(`api/trail?${new URLSearchParams(filters)}`),
  trailCheck: () => request("api/trail/check"),
  trailState: (seq) => request(`api/trail/${seq}`),
  trailUrl: (kind, filters) => `api/trail/export.${kind}?${new URLSearchParams(filters)}`,
  saveKeep: (revision, keep) => request("api/trail/settings", "PUT", { revision, keep }),
  restore: (seq) => request(`api/trail/${seq}/restore`, "POST"),
  exportUrl: (s) => `${system(s.id)}/export`,
};
