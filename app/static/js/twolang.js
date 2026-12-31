// Eingaben in zwei Sprachen: Hinweis unter einem Text, den jemand in der anderen Sprache geschrieben hat, mit Original und Herkunft der Übersetzung
import { esc, moment } from "./dom.js";
import { tr } from "./lang.js";
import { state } from "./state.js";

const seen = new Map();           // gezeigter Text: Angaben dazu vom Server
export const remember = (texts) => { for (const [text, about] of Object.entries(texts ?? {})) seen.set(text, about); };

/** editing: Der Text steht gerade in einem Eingabefeld */
export function aboutHtml(text, editing = false) {
  const t = seen.get(text);
  if (!t) return "";
  const english = t.source === "en";
  if (t.state === "pending") {
    return `<p class="sub twolang">${tr(`Übersetzung ausstehend, hier steht noch das ${english ? "englische" : "deutsche"} Original.`, `Translation pending, this is still the ${english ? "English" : "German"} original.`)}${state.schema.ai ? "" : tr(" Es ist noch kein Sprachmodell eingerichtet.", " No language model has been set up yet.")}</p>`;
  }
  const by = [t.user && tr(`Geschrieben von ${esc(t.user)}.`, `Written by ${esc(t.user)}.`), t.prompt_version === "mitgeliefert" ? tr(`Übersetzung von ${esc(t.model)}, mitgeliefert.`, `Translated by ${esc(t.model)}, supplied.`)
    : tr(`Übersetzt am ${moment(t.at)} von ${esc(t.model)}, Fassung der Anweisung ${esc(t.prompt_version)}.`, `Translated on ${moment(t.at)} by ${esc(t.model)}, instruction version ${esc(t.prompt_version)}.`)].filter(Boolean).join(" ");
  return `<details class="folded twolang"><summary>${english ? tr("Aus dem Englischen übersetzt", "Translated from English") : tr("Aus dem Deutschen übersetzt", "Translated from German")}</summary>
    <p class="read" data-raw lang="${t.source}">${esc(t.original)}</p><p class="sub">${by}${editing ? tr(" Änderst du den Text, gilt deine Fassung, und das Original wird daraus neu übersetzt.", " If you change the text, your version applies and the original is translated from it again.") : ""}</p></details>`;
}
