// Menú lateral en móvil
document.querySelector("[data-toggle-menu]")?.addEventListener("click", () =>
  document.querySelector(".dai-sidebar").classList.toggle("abierto"));

// Notificaciones: contador cada 30 s; el panel se carga al abrirlo y marca todo como leído
(() => {
  const fab = document.getElementById("notif-fab");
  if (!fab) return;
  const badge = document.getElementById("notif-badge"), lista = document.getElementById("notif-lista");
  const pintar = (n) => { badge.textContent = n > 99 ? "99+" : n; badge.classList.toggle("d-none", !n); };
  const contar = () => fetch(fab.dataset.urlContador).then(r => r.json()).then(d => pintar(d.no_leidas)).catch(() => {});
  const cookie = (k) => document.cookie.split("; ").find(c => c.startsWith(k + "="))?.split("=")[1];
  document.getElementById("notif-panel").addEventListener("show.bs.offcanvas", async () => {
    lista.innerHTML = '<div class="p-3 text-secondary">Cargando…</div>';
    try {
      lista.innerHTML = await (await fetch(fab.dataset.urlPanel)).text();
      await fetch(fab.dataset.urlLeer, { method: "POST", headers: { "X-CSRFToken": cookie("csrftoken") || "" } });
      pintar(0);
    } catch { lista.innerHTML = '<div class="p-3 text-danger">No se pudieron cargar las notificaciones.</div>'; }
  });
  contar(); setInterval(contar, 30000);
})();

// Filas de tabla clicables: abren el ticket al pulsar en cualquier parte (salvo enlaces y botones).
document.addEventListener("click", (e) => {
  const fila = e.target.closest("tr[data-href]");
  if (fila && !e.target.closest("a, button, input, select, label")) window.location = fila.dataset.href;
});
