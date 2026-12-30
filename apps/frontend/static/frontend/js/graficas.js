// Gráficos del panel (Chart.js). Los datos llegan por json_script.
(() => {
  const d = JSON.parse(document.getElementById("datos-graficas").textContent);
  const paleta = d.paleta;
  Chart.defaults.font.family = '"DM Sans", Arial, sans-serif';
  Chart.defaults.color = "#041E42";
  const base = { responsive: true, maintainAspectRatio: false };
  const sinVacios = (arr) => arr.length ? arr : [{ etiqueta: "Sin datos", n: 0 }];

  new Chart(document.getElementById("g-estado"), {
    type: "doughnut",
    data: { labels: d.por_estado.map(e => e.estado), datasets: [{ data: d.por_estado.map(e => e.n), backgroundColor: d.por_estado.map(e => e.color), borderWidth: 2, borderColor: "#fff" }] },
    options: { ...base, cutout: "62%", plugins: { legend: { position: "right" } } },
  });

  new Chart(document.getElementById("g-serie"), {
    type: "bar",
    data: { labels: d.serie.etiquetas, datasets: [
      { label: "Creados", data: d.serie.creados, backgroundColor: "#0057B8", borderRadius: 4 },
      { label: "Terminados", data: d.serie.terminados, backgroundColor: "#198754", borderRadius: 4 } ] },
    options: { ...base, scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } }, plugins: { legend: { position: "top", align: "end" } } },
  });

  const horizontal = (id, items, color) => document.getElementById(id) && new Chart(document.getElementById(id), {
    type: "bar",
    data: { labels: sinVacios(items).map(i => i.etiqueta), datasets: [{ data: sinVacios(items).map(i => i.n), backgroundColor: color, borderRadius: 4 }] },
    options: { ...base, indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } },
  });
  horizontal("g-subcategoria", d.por_subcategoria, "#0057B8");
  horizontal("g-modulo", d.por_modulo, "#001489");
  horizontal("g-categoria", d.por_categoria, "#0057B8");
  horizontal("g-unidad", d.por_unidad, "#001489");
  horizontal("g-trabajador", d.por_trabajador, "#041E42");

  const ent = document.getElementById("g-entidad");
  if (ent) new Chart(ent, {
    type: "pie",
    data: { labels: sinVacios(d.por_entidad).map(i => i.etiqueta), datasets: [{ data: sinVacios(d.por_entidad).map(i => i.n), backgroundColor: paleta, borderWidth: 2, borderColor: "#fff" }] },
    options: { ...base, plugins: { legend: { position: "right" } } },
  });
})();
