// Läuft vor dem ersten Rendern (klassisches Skript im <head>), damit Pfade und Farben stimmen.
(function () {
  // Unterpfad-Betrieb hinter einem Proxy: Alle Pfade sind relativ und brauchen den Schrägstrich am Ende.
  if (!/\/$|\.html$/.test(location.pathname)) {
    location.replace(location.pathname + "/" + location.search + location.hash);
  }
  var t = null;
  try { t = localStorage.getItem("theme"); } catch (e) {}
  if (t !== "light" && t !== "dark") t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.documentElement.dataset.theme = t;
  // Hintergrund nach Jahreszeit, Datum in Deutschland
  var month = +new Intl.DateTimeFormat("en", { timeZone: "Europe/Berlin", month: "numeric" }).format(new Date());
  document.documentElement.dataset.year = ["winter", "spring", "summer", "autumn"][Math.floor((month % 12) / 3)];
  try { if (localStorage.getItem("motion") === "off") document.documentElement.dataset.motion = "off"; } catch (e) {}
})();
