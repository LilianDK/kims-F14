// Gemeinsamer Zustand der Oberfläche
import { esc } from "./dom.js";
import { tr, word } from "./lang.js";
export const state = {
  user: null,      // {name, admin, role, scope, rights}
  schema: null,    // Felder, Längen und Kapitel aus app/schema.py
  systems: [],
};

/** Rechte der angemeldeten Person. Durchgesetzt wird auf dem Server, hier geht es nur ums Ausblenden. */
export const reads = (key) => !!state.user.rights[key];
export const edits = (key) => ["edit", "yes"].includes(state.user.rights[key]);
/** Die Einstufung setzt sich aus drei Feldern zusammen. Fehlt eines, wäre jede Aussage dazu falsch. */
export const classified = () => ["eu_ai", "exclusion", "risk"].every((k) => reads(`field.${k}`));
let places = new Map();         // Kennung zu Platz in state.systems
/** Eine KI-Anwendung nach ihrer Kennung. Ohne Verzeichnis würde jede Suche alle durchgehen, bei tausend Anwendungen steht die Seite dann still. */
export const systemOf = (id) => {
  const at = () => { const s = state.systems[places.get(id)]; return s?.id === id ? s : undefined; };
  if (!at() && places.of !== state.systems.length + (state.systems[0]?.id ?? "")) { places = new Map(state.systems.map((s, i) => [s.id, i])); places.of = state.systems.length + (state.systems[0]?.id ?? ""); }
  return at() ?? state.systems.find((s) => s.id === id);
};
/** Name einer KI-Anwendung, leer bei fremden */
export const nameOf = (id) => systemOf(id)?.values.name ?? "";
/** Aufzählung, die auch bei tausend Einträgen lesbar bleibt: die ersten und wie viele noch kommen */
export const some = (list, make = (x) => x, most = 50) => list.slice(0, most).map(make).join(", ") + (list.length > most ? tr(` und ${list.length - most} weitere`, ` and ${list.length - most} more`) : "");
/** Auswahl in einem Filter: stillgelegte Werte nur, solange ein Eintrag sie nutzt */
export const filterOptions = (f, entries) => f.options.filter((o) => !o.retired || entries.some((e) => (e.values[f.key] ?? "").split(",").includes(o.id)))
  .map((o) => `<option value="${esc(o.id)}">${esc(word(o.label))}${o.retired ? tr(" (stillgelegt)", " (retired)") : ""}</option>`).join("");
export const fieldOf = (key) => state.schema.fields.find((f) => f.key === key);

export const excluded = (s) => !["", "keiner"].includes(s.values.exclusion);

/** Eingekauft: SBOM und Testdaten liefert meist der Anbieter nicht mit, das ist kein eigenes Versäumnis */
export const bought = (s) => s.values.sourcing === "eingekauft";
export const missing = (s) => (bought(s) ? state.schema.not_supplied : tr("fehlt", "missing"));

/** Mögliche Ergebnisse nach KI-Verordnung, für Marke, Filter und Statistik */
export const results = () => [...(fieldOf("risk")?.options ?? []).map((o) => ({ ...o, label: word(o.label) })),
  { id: "kein", label: tr("Kein KI-System (Art. 3 Nr. 1 KI-VO)", "Not an AI system (Art. 3(1) AI Act)") },
  { id: "ausgenommen", label: tr("Ausgeschlossen (Art. 2 KI-VO)", "Excluded (Art. 2 AI Act)") },
  { id: "offen", label: tr("Offen (noch nicht eingestuft)", "Open (not classified yet)") }];
export const resultOf = (s) => (s.values.eu_ai === "nein" ? "kein" : excluded(s) ? "ausgenommen" : s.values.risk || "offen");
export const resultLabel = (s) => results().find((r) => r.id === resultOf(s)).label;

/** Wert so, wie ihn Menschen lesen: bei Auswahlfeldern die Bezeichnung. */
export const testsOf = (value) => (value ? JSON.parse(value) : {});
const german = (day) => tr(day.split("-").reverse().join("."), day);
export const shown = (field, value) => {
  if (field.type === "tests") return Object.entries(testsOf(value)).map(([k, t]) => `${word(field.options.find((o) => o.id === k)?.label ?? "")}: ${word(state.schema.test_states[t.state])}${t.date ? ` (${german(t.date)})` : ""}${t.result ? `. ${t.result}` : ""}${t.origin ? tr(" [über die Schnittstelle]", " [through the interface]") : ""}`).join("; ");
  if (field.type === "multi") return field.options.filter((o) => (value ?? "").split(",").includes(o.id)).map((o) => word(o.label)).join(", ");
  if (field.options) return word(field.options.find((o) => o.id === value)?.label ?? "");
  if (field.type === "date" && value) return german(value);
  return field.type === "number" ? tr((value ?? "").replace(".", ","), value ?? "") : value;
};
/** Leere Felder heißen "offen", außer sie dürfen leer bleiben */
export const empty = (field) => (field.optional ? "–" : tr("offen", "open"));
