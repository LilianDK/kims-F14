// Gemeinsamer Zustand der Oberfläche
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
/** Name einer KI-Anwendung, leer bei fremden */
export const nameOf = (id) => state.systems.find((s) => s.id === id)?.values.name ?? "";
export const fieldOf = (key) => state.schema.fields.find((f) => f.key === key);

export const excluded = (s) => !["", "keiner"].includes(s.values.exclusion);

/** Eingekauft: SBOM und Testdaten liefert meist der Anbieter nicht mit, das ist kein eigenes Versäumnis */
export const bought = (s) => s.values.sourcing === "eingekauft";
export const missing = (s) => (bought(s) ? state.schema.not_supplied : "fehlt");

/** Mögliche Ergebnisse nach KI-Verordnung, für Marke, Filter und Statistik */
export const results = () => [...(fieldOf("risk")?.options ?? []),
  { id: "kein", label: "Kein KI-System (Art. 3 Nr. 1 KI-VO)" },
  { id: "ausgenommen", label: "Ausgeschlossen (Art. 2 KI-VO)" },
  { id: "offen", label: "Offen (noch nicht eingestuft)" }];
export const resultOf = (s) => (s.values.eu_ai === "nein" ? "kein" : excluded(s) ? "ausgenommen" : s.values.risk || "offen");
export const resultLabel = (s) => results().find((r) => r.id === resultOf(s)).label;

/** Wert so, wie ihn Menschen lesen: bei Auswahlfeldern die Bezeichnung. */
export const testsOf = (value) => (value ? JSON.parse(value) : {});
const german = (day) => day.split("-").reverse().join(".");
export const shown = (field, value) => {
  if (field.type === "tests") return Object.entries(testsOf(value)).map(([k, t]) => `${field.options.find((o) => o.id === k)?.label}: ${state.schema.test_states[t.state]}${t.date ? ` (${german(t.date)})` : ""}${t.result ? `. ${t.result}` : ""}${t.origin ? " [über die Schnittstelle]" : ""}`).join("; ");
  if (field.type === "multi") return field.options.filter((o) => (value ?? "").split(",").includes(o.id)).map((o) => o.label).join(", ");
  if (field.options) return field.options.find((o) => o.id === value)?.label ?? "";
  if (field.type === "date" && value) return german(value);
  return field.type === "number" ? (value ?? "").replace(".", ",") : value;
};
/** Leere Felder heißen "offen", außer sie dürfen leer bleiben */
export const empty = (field) => (field.optional ? "–" : "offen");
