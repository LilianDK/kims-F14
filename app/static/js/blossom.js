// Kirschblüte aus feinen Punkten in der Ecke der Statistikkacheln, gezeichnet wie der Dackel in docsi: Erst entsteht eine kleine
// Graufläche mit einem Bildpunkt je Rasterpunkt, daraus werden Punkte. In Ruhe steht das Bild. Beim Laden, Darüberfahren und
// Fokussieren verweht ein Teil der Punkte für gut zwei Sekunden und sammelt sich wieder. Reine Zierde, für Vorleseprogramme verborgen.
const SIZE = 88, RADIUS = 47, LENGTH = 2400;                 // Zeichenfläche und Blüte in Pixeln, Dauer in Millisekunden
const ORDER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];     // Reihenfolge, in der ein Feld aus 4 × 4 Punkten voll wird
const PETAL = new Path2D("M0 0C-5-4-13-12-13-22C-12.500-27-9-32-4-31.500C-2-31-1-30-0-28.500C1-30 3-31.500 5-31.300C10-30.500 13.500-26 13-20C12-11 5-4 0 0Z");
const noise = (x, y) => { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); };    // je Stelle immer dieselbe Zufallszahl
const still = matchMedia("(prefers-reduced-motion: reduce)");
const grey = document.createElement("canvas").getContext("2d", { willReadFrequently: true });

/** Dichte der Punkte als Helligkeit, sway dreht die Blüte leicht */
function shade(cols, unit, sway) {
  grey.canvas.width = grey.canvas.height = cols;
  const base = (turn = 0) => { grey.setTransform(unit, 0, 0, unit, cols * 0.6, cols * 0.61); grey.rotate(sway + turn); };
  const tone = (dark) => { const v = Math.round(dark * 255); return `rgb(${v} ${v} ${v})`; };
  [0, 144, 288, 72, 216].forEach((turn, n) => {
    base((turn * Math.PI) / 180);
    grey.fillStyle = tone(n % 2 ? 0.8 : 0.42);
    grey.strokeStyle = tone(0);                               // leere Linie trennt die Blütenblätter
    grey.lineWidth = 3.4;
    grey.stroke(PETAL);
    grey.fill(PETAL);
  });
  for (let n = 0; n < 10; n++) {                              // Staubfäden als leere Linien mit vollem Punkt am Ende
    base((n * 2 * Math.PI) / 10);
    const long = n % 2 ? 9 : 14;
    grey.strokeStyle = tone(0);
    grey.lineWidth = 1.6;
    grey.beginPath(); grey.moveTo(0, -2); grey.quadraticCurveTo(2, -long / 2, 0, -long); grey.stroke();
    grey.fillStyle = tone(1);
    grey.beginPath(); grey.arc(0, -long, 1.6, 0, 7); grey.fill();
  }
  return grey.getImageData(0, 0, cols, cols).data;
}

function paint(canvas, time, loose) {
  const ratio = devicePixelRatio || 1, step = Math.max(1.5 * ratio, 2), dot = Math.max(1, step * 0.7), cols = Math.floor((SIZE * ratio) / step);
  const out = canvas.getContext("2d"), side = Math.ceil(cols * step), unit = (RADIUS * ratio) / 32 / step;
  if (canvas.width !== side) { canvas.width = canvas.height = side; canvas.style.width = canvas.style.height = `${side / ratio}px`; }
  const data = shade(cols, unit, 0.25 + Math.sin(time / 420) * 0.09 * loose);
  out.clearRect(0, 0, side, side);
  out.fillStyle = getComputedStyle(canvas).color;
  for (let y = 0; y < cols; y++) for (let x = 0; x < cols; x++) {
    const at = (y * cols + x) * 4;
    if (data[at + 3] < 110 || (data[at] / 255) * 16 <= ORDER[(y % 4) * 4 + (x % 4)] + 0.5) continue;
    // Links oben lösen sich die meisten Punkte und verwehen nach links oben
    const share = loose * Math.max(0, 0.62 - (x + y) / (cols * 2.6)), h = noise(x, y);
    if (h >= share) { out.globalAlpha = 0.8; out.fillRect(x * step, y * step, dot, dot); continue; }
    const t = (time / 1500 + h / share + noise(y, x)) % 1, far = t * loose * cols;
    out.globalAlpha = 0.8 * (1 - t);
    out.fillRect(Math.round(x - far * (0.15 + 0.4 * noise(x + 7, y)) + Math.sin(time / 260 + x) * t) * step, Math.round(y - far * (0.05 + 0.3 * noise(x, y + 7))) * step, dot, dot);
  }
  out.globalAlpha = 1;
}

const running = new WeakSet();
/** Einmal verwehen und wieder sammeln, etwa 20 Bilder je Sekunde */
function blow(canvas) {
  if (still.matches || running.has(canvas)) return;
  running.add(canvas);
  const start = performance.now();
  let last = 0;
  const tick = (now) => {
    const t = (now - start) / LENGTH;
    if (!canvas.isConnected || t >= 1) { running.delete(canvas); if (canvas.isConnected) paint(canvas, 0, 0); return; }
    if (now - last >= 50) { last = now; paint(canvas, now - start, Math.sin(Math.min(1, t) * Math.PI)); }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

const canvases = (root) => root.querySelectorAll("canvas.blossom");
let started = false;
/** Blüten in die Kacheln setzen. Beim ersten Mal geht ein Windstoß durch alle Kacheln. */
export function plant(root) {
  root.querySelectorAll(".stat").forEach((tile) => {
    const canvas = document.createElement("canvas");
    canvas.className = "blossom";
    canvas.setAttribute("aria-hidden", "true");
    tile.prepend(canvas);
    paint(canvas, 0, 0);
  });
  if (started) return;
  started = true;
  for (const event of ["pointerover", "focusin"]) root.addEventListener(event, (e) => { const tile = e.target.closest(".stat"); if (tile && !tile.contains(e.relatedTarget)) blow(tile.querySelector("canvas")); });
  new MutationObserver(() => canvases(root).forEach((c) => paint(c, 0, 0))).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  addEventListener("resize", () => canvases(root).forEach((c) => paint(c, 0, 0)));
  canvases(root).forEach((c, n) => setTimeout(() => c.isConnected && blow(c), 300 + n * 140));
}
