// Sprache der Oberfläche. Texte stehen als Paar an Ort und Stelle: tr("Risiken", "Risks"). Feste Texte in index.html tragen die englische Fassung in data-en.
export const lang = /(?:^|; )kims_lang=en(?:;|$)/.test(document.cookie) ? "en" : "de";
export const tr = (de, en) => (lang === "en" ? en : de);

/** Feste Texte der Seite übersetzen. data-en ersetzt den Text, data-en-placeholder und data-en-aria-label das jeweilige Attribut. */
export function translatePage(root = document) {
  if (lang !== "en") return;
  document.documentElement.lang = "en";
  root.querySelectorAll("[data-en]").forEach((el) => { el.textContent = el.dataset.en; });
  for (const name of ["placeholder", "aria-label"]) root.querySelectorAll(`[data-en-${name}]`).forEach((el) => el.setAttribute(name, el.getAttribute(`data-en-${name}`)));
}
