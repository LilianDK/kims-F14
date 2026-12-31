// Sprache der Oberfläche. Texte im Code stehen als Paar an Ort und Stelle: tr("Risiken", "Risks").
// Feste Texte aus index.html und vom Server stehen mit ihrer englischen Fassung in en.json und werden erst beim Anzeigen übersetzt.
// Die API liefert und speichert immer den deutschen Wortlaut, deshalb kann eine Übersetzung keinen gespeicherten Wert überschreiben.
const COOKIE = "kims_lang", PLACES = ["placeholder", "aria-label", "title", "alt"], SKIP = "script, style, textarea, [data-raw]";
export const lang = /(?:^|; )kims_lang=en(?:;|$)/.test(document.cookie) ? "en" : "de";
export const tr = (de, en) => (lang === "en" ? en : de);

const words = new Map(lang === "en" ? Object.entries(await (await fetch("en.json")).json()) : []);
const known = new Set(words.keys());           // words merkt sich später auch Unbekanntes
const plain = (text) => text.replace(/\s+/g, " ").trim();
const quoted = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/** Muster mit {} für eingesetzte Werte. Das genaueste zuerst. Steht wenig fester Text darin, passen nur Zahlen, damit kein fremder Text getroffen wird. */
const patterns = [...words].filter(([de]) => de.includes("{}")).sort(([a], [b]) => b.length - a.length).map(([de, en]) => {
  const parts = de.split("{}"), fixed = parts.join(""), value = fixed.includes("„") || (fixed.match(/\p{L}/gu) ?? []).length >= 8 ? "(.+?)" : "([\\d.,]+)";
  return [new RegExp(`^${parts.map((p) => quoted(plain(p) && p.replace(/\s+/g, " "))).join(value)}$`, "su"), en];
});

/** Eingesetzter Wert. Aufzählungen Stück für Stück, das längste bekannte zuerst, weil Bezeichnungen selbst Kommas enthalten. */
function inserted(value) {
  const whole = word(value);
  if (whole !== value || !value.includes(", ")) return whole;
  let parts = value.split(", ");
  const result = [];
  while (parts.length) {
    let size = parts.length;
    while (size > 1 && !known.has(parts.slice(0, size).join(", "))) size--;
    result.push(word(parts.slice(0, size).join(", ")));
    parts = parts.slice(size);
  }
  return result.join(", ").replace(/ (bearbeiten|lesen|kein Zugriff|erlaubt)(?=,|$)/g, (_, right) => ` ${word(right)}`);      // „Architect lesen“ in der Historie der Rollen
}

/** Fester Text in der gewählten Sprache, Unbekanntes bleibt, wie es ist */
export function word(text) {
  if (lang !== "en" || typeof text !== "string" || !/\p{L}/u.test(text)) return text;
  const key = plain(text);
  if (!words.has(key)) {
    let found = key;
    for (const [pattern, en] of patterns) {
      const match = key.match(pattern);
      if (match) { let i = 1; found = en.replace(/\{\}/g, () => inserted(match[i++])); break; }
    }
    if (found === key) {        // ": Zweck" im Verlauf, "4. Zweck" und "A3 Risiken" mit Nummer, "Zweck (3)" als Zwischenüberschrift
      const [, before = "", middle, after = ""] = key.match(/^(: |\d+\. |[A-Z]\d? |F-\d+ )?(.+?)( \(\d+\))?$/su);
      if (before || after) found = before + word(middle) + after;
    }
    words.set(key, found);
  }
  const en = words.get(key);
  return en === key ? text : `${/^\s/.test(text) ? " " : ""}${plain(en) === en ? en : en.trim()}${/\s$/.test(text) ? " " : ""}`;
}

function translate(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    const parent = node.parentElement;
    if (!parent || parent.closest(SKIP)) return;
    const en = word(node.data);
    if (en === node.data) return;
    if (parent.tagName === "OPTION" && !parent.hasAttribute("value")) parent.value = parent.textContent;      // der gespeicherte Wert bleibt deutsch
    node.data = en;
  } else if (node.nodeType === Node.ELEMENT_NODE && !node.closest(SKIP.replace("textarea, ", ""))) {
    for (const name of PLACES) if (node.hasAttribute(name)) attribute(node, name);
    node.childNodes.forEach(translate);
  }
}

function attribute(el, name) {
  const old = el.getAttribute(name), en = word(old);
  if (en !== old) el.setAttribute(name, en);
}

/** Seite übersetzen und ab dann alles, was dazukommt. Läuft vor dem Zeichnen, deshalb blitzt kein Deutsch auf. */
export function translatePage() {
  document.documentElement.lang = lang;
  if (lang !== "en") return;
  document.title = word(document.title);
  document.querySelectorAll("[data-en]").forEach((el) => { el.textContent = el.dataset.en; });
  for (const name of PLACES) document.querySelectorAll(`[data-en-${name}]`).forEach((el) => el.setAttribute(name, el.getAttribute(`data-en-${name}`)));
  translate(document.body);
  new MutationObserver((changes) => changes.forEach((c) => {
    if (c.type === "childList") c.addedNodes.forEach(translate);
    else if (c.type === "attributes") attribute(c.target, c.attributeName);
    else translate(c.target);
  })).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: PLACES });
}

/** Sprache wechseln. Die Seite lädt neu, bei ungespeicherten Eingaben fragt der Browser vorher. */
export function switchLanguage() {
  document.cookie = `${COOKIE}=${tr("en", "de")}; path=/; max-age=31536000; samesite=lax`;
  location.reload();
}
