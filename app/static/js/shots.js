// Bilder der Anwendung rechts neben der Detailseite, zum Durchblättern und Vergrößern
import { $, esc } from "./dom.js";
import { api } from "./api.js";
import { edits } from "./state.js";
import { tr, word } from "./lang.js";

let system = null, images = [], at = 0;

function draw() {
  const m = images[at], url = m ? api.materialUrl(system, m) : "";
  for (const id of ["shots", "shot-dialog"]) {
    const box = $(id), image = box.querySelector("img");
    if (m) { image.src = url; image.alt = m.alt || m.title; }
    box.querySelector("figcaption").innerHTML = m ? `<strong>${esc(word(m.title))}</strong>${m.alt ? `<span class="sub">${esc(m.alt)}</span>` : ""}` : "";
    box.querySelector(".shot-count").textContent = m ? tr(`Bild ${at + 1} von ${images.length}`, `Image ${at + 1} of ${images.length}`) : "";
    box.querySelectorAll("[data-turn]").forEach((b) => { b.hidden = images.length < 2; });
  }
}

export function renderShots(now) {
  if (system?.id !== now.id) at = 0;
  system = now;
  images = (now.marketing?.materials ?? []).filter((m) => m.kind === "image");
  at = Math.min(at, Math.max(images.length - 1, 0));
  $("shots").hidden = !images.length && !edits("area.marketing");
  $("shots").querySelector("figure").hidden = !images.length;
  $("shots-none").hidden = images.length > 0;
  draw();
}

function turn(step) {
  at = (at + step + images.length) % images.length;
  draw();
}

function enlarge(id) {
  if (id) at = images.findIndex((m) => m.id === id);
  draw();
  $("shot-dialog").showModal();
}

/** addImages führt zum Hochladen im Reiter Marketing Material */
export function initShots(addImages) {
  for (const id of ["shots", "shot-dialog"]) {
    $(id).addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (button?.dataset.turn) turn(Number(button.dataset.turn));
      if (button && "enlarge" in button.dataset) enlarge();
      if (button && "close" in button.dataset) $("shot-dialog").close();
      if (button?.id === "shots-add") addImages();
    });
  }
  $("shot-dialog").addEventListener("keydown", (e) => { const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (step && images.length > 1) { e.preventDefault(); turn(step); } });
  $("mk-images").addEventListener("click", (e) => { const id = e.target.closest("[data-shot]")?.dataset.shot; if (id) enlarge(id); });
}
