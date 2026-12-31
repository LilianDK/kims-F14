// Kleine Hilfsfunktionen für DOM, Texte und Browser-Speicher
import { tr, word } from "./lang.js";

export const $ = (id) => document.getElementById(id);

/** Text für die Ausgabe in HTML entschärfen. */
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Fehlermeldung in einem Meldungsfeld anzeigen. */
export const errorHtml = (text) => `<span class="status-err">${esc(text)}</span>`;

/** Eintrag einer Auswahlliste, now ist der gewählte Wert */
export const option = (value, label, now) => `<option value="${esc(value)}" ${value === now ? "selected" : ""}>${esc(label)}</option>`;

export const moment = (iso) => new Date(iso).toLocaleString(tr("de-DE", "en-GB"), { dateStyle: "medium", timeStyle: "short" });

/** Marke mit der Risikostufe, ohne den Zusatz in Klammern */
export const riskTag = (level, label) => `<span class="risk risk-${esc(level || "offen")}">${esc(word(label || tr("offen", "open")).replace(/ \(.*/, ""))}</span>`;

// Einstellungen im Browser merken. Kann in privaten Fenstern fehlen, daher immer abgesichert.
export const settings = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* ohne Speicher weiterarbeiten */ } },
};
