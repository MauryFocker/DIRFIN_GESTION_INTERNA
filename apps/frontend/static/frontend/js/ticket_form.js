// Muestra los campos extra (módulo / nombre de programa) según la categoría elegida.
(() => {
  const cat = document.getElementById("id_categoria");
  const mod = document.getElementById("grupo-modulo"), prog = document.getElementById("grupo-programa");
  const etiqueta = { programa: "Nombre del programa a actualizar", reporte: "Nombre del reporte a actualizar", programa_nuevo: "Nombre del programa nuevo" };
  const actualizar = () => {
    const extra = cat.selectedOptions[0]?.dataset.extra || "";
    if (!mod.dataset.fijo) mod.classList.toggle("d-none", extra !== "modulo");  // en Contabilidad siempre visible
    prog.classList.toggle("d-none", !etiqueta[extra]);
    if (etiqueta[extra]) prog.querySelector("label").textContent = etiqueta[extra];
    if (extra !== "modulo" && !mod.dataset.fijo) mod.querySelector("select").value = "";
    if (!etiqueta[extra]) prog.querySelector("input").value = "";
  };
  cat.addEventListener("change", actualizar);
  actualizar();
})();

// Adjuntos acumulables: cada selección se suma a la lista (y se puede quitar uno a uno).
(() => {
  const input = document.getElementById("id_archivos"), lista = document.getElementById("lista-adjuntos");
  const dt = new DataTransfer();
  const tam = (b) => b < 1048576 ? Math.max(1, Math.round(b / 1024)) + " KB" : (b / 1048576).toFixed(1) + " MB";
  const pintar = () => {
    lista.replaceChildren(...[...dt.files].map((f, i) => {
      const li = document.createElement("li");
      li.className = "adjunto-item";
      const ico = document.createElement("i"); ico.className = "bi bi-file-earmark-check";
      const nom = document.createElement("span"); nom.className = "flex-grow-1 text-truncate"; nom.textContent = f.name;
      const peso = document.createElement("small"); peso.className = "text-secondary"; peso.textContent = tam(f.size);
      const x = document.createElement("button"); x.type = "button"; x.className = "btn-close btn-sm"; x.title = "Quitar";
      x.onclick = () => { const n = new DataTransfer(); [...dt.files].forEach((g, k) => k !== i && n.items.add(g)); dt.items.clear(); [...n.files].forEach(g => dt.items.add(g)); input.files = dt.files; pintar(); };
      li.append(ico, nom, peso, x);
      return li;
    }));
  };
  document.getElementById("btn-adjuntar").addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    const ya = new Set([...dt.files].map(f => [f.name, f.size, f.lastModified].join()));
    [...input.files].forEach(f => { if (!ya.has([f.name, f.size, f.lastModified].join())) dt.items.add(f); });
    input.files = dt.files;
    pintar();
  });
})();

// Panel «Crear ticket con asignación»: solo muestra a los funcionarios de la sección de la categoría elegida.
(() => {
  const items = [...document.querySelectorAll(".asig-item[data-secciones]")];
  if (!items.length) return;
  const cat = document.getElementById("id_categoria");
  const filtrar = () => {
    const s = cat.selectedOptions[0]?.dataset.seccion || "";
    items.forEach((i) => {
      const ok = !s || i.dataset.secciones.split(",").includes(s);
      i.classList.toggle("d-none", !ok);
      if (!ok) i.querySelector("input").checked = false;
    });
    if (!document.querySelector("input[name=asignado_a]:checked")) document.querySelector("input[name=asignado_a][value='']").checked = true;
  };
  cat.addEventListener("change", filtrar);
  filtrar();
})();
