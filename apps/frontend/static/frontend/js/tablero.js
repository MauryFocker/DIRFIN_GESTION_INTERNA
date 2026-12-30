// Tablero de tareas diarias: arrastrar y soltar (o menú "Mover a…"), con registro en la trazabilidad.
(() => {
  const tablero = document.getElementById("kanban");
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const editable = tablero.dataset.editable === "1";
  const url = (base, id) => base.replace(/0\/(mover\/)?$/, id + "/$1");
  const cols = () => [...tablero.querySelectorAll(".kb-col")];
  const contar = () => cols().forEach(c => c.querySelector(".kb-n").textContent = c.querySelectorAll(".kb-card").length);
  const modal = new bootstrap.Modal(document.getElementById("m-bloqueo"));
  let pendiente = null;

  async function mover(card, col, observacion = "") {
    const origen = card.parentElement;
    col.querySelector(".kb-body").appendChild(card); contar();           // optimista
    const r = await fetch(url(tablero.dataset.mover, card.dataset.id), {
      method: "POST", headers: { "X-CSRFToken": csrf, "Content-Type": "application/json" },
      body: JSON.stringify({ estado: col.dataset.estado, observacion }),
    });
    if (!r.ok) {
      origen.appendChild(card); contar();
      alert((await r.json().catch(() => ({}))).error || "No se pudo mover la tarea.");
    }
  }
  function pedirMover(card, col) {
    if (card.parentElement === col.querySelector(".kb-body")) return;
    if (col.dataset.tipo === "bloqueada") {
      pendiente = { card, col }; document.getElementById("m-obs").value = ""; document.getElementById("m-err").classList.add("d-none"); modal.show();
    } else mover(card, col);
  }
  document.getElementById("m-ok").addEventListener("click", () => {
    const obs = document.getElementById("m-obs").value.trim();
    if (!obs) return document.getElementById("m-err").classList.remove("d-none");
    modal.hide(); mover(pendiente.card, pendiente.col, obs);
  });

  if (editable) {
    tablero.addEventListener("dragstart", e => { const c = e.target.closest(".kb-card"); if (c) { e.dataTransfer.setData("text/plain", c.dataset.id); c.classList.add("arrastrando"); } });
    tablero.addEventListener("dragend", e => { e.target.closest?.(".kb-card")?.classList.remove("arrastrando"); tablero.querySelectorAll(".sobre").forEach(b => b.classList.remove("sobre")); });
    tablero.addEventListener("dragover", e => { const b = e.target.closest(".kb-body"); if (b) { e.preventDefault(); b.classList.add("sobre"); } });
    tablero.addEventListener("dragleave", e => e.target.closest(".kb-body")?.classList.remove("sobre"));
    tablero.addEventListener("drop", e => {
      const b = e.target.closest(".kb-body"); if (!b) return; e.preventDefault(); b.classList.remove("sobre");
      const card = tablero.querySelector(`.kb-card[data-id="${e.dataTransfer.getData("text/plain")}"]`);
      if (card) pedirMover(card, b.closest(".kb-col"));
    });
    tablero.addEventListener("click", e => {
      const op = e.target.closest("[data-mover-a]");
      if (op) pedirMover(op.closest(".kb-card"), tablero.querySelector(`.kb-col[data-estado="${op.dataset.moverA}"]`));
    });
  }

  // Marcar una revisión cuando toca (queda registrada la hora real)
  tablero.addEventListener("click", async e => {
    const b = e.target.closest(".rev");
    if (!b) return;
    e.stopPropagation();
    if (!editable || b.disabled) return;
    const r = await fetch(tablero.dataset.marcar.replace("/0/", "/" + b.dataset.rev + "/"), { method: "POST", headers: { "X-CSRFToken": csrf } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) return alert(d.error || "No se pudo marcar la revisión.");
    b.className = "rev rev-hecha"; b.disabled = true; b.title = "Revisada " + d.hora;
    b.replaceChildren(el("i", "", "bi bi-check-lg"), document.createTextNode(" " + b.dataset.hora));
    const card = b.closest(".kb-card"), todas = card.querySelectorAll(".rev");
    card.querySelector(".kb-revs > span").textContent = `Revisiones ${card.querySelectorAll(".rev-hecha").length}/${todas.length}`;
  }, true);

  // Panel de detalle con la trazabilidad
  const panel = new bootstrap.Offcanvas(document.getElementById("detalle"));
  const el = (tag, txt, cls) => { const n = document.createElement(tag); if (txt) n.textContent = txt; if (cls) n.className = cls; return n; };
  tablero.addEventListener("click", async e => {
    const card = e.target.closest(".kb-card");
    if (!card || e.target.closest(".dropdown, .rev, a")) return;
    const d = await (await fetch(url(tablero.dataset.detalle, card.dataset.id))).json();
    document.getElementById("d-titulo").textContent = d.titulo;
    const est = el("span", d.estado, "pill"); est.style.background = d.color; est.style.color = "#fff";
    document.getElementById("d-estado").replaceChildren(est);
    document.getElementById("d-desc").textContent = d.descripcion || "Sin descripción.";
    const datos = [["Fecha", d.fecha], ["Responsable principal", d.principal || "Sin definir"], ["Responsable secundario", d.secundario || "Sin definir"], ["Hora límite", d.limite || "—"]];
    document.getElementById("d-datos").replaceChildren(...datos.flatMap(([k, v]) => [el("dt", k), el("dd", v)]));
    document.getElementById("d-revs").replaceChildren(...(d.revisiones.length ? d.revisiones.map(r => {
      const li = el("li"); li.append(el("div", "Programada " + r.hora, "fw-medium"),
        el("div", r.realizada ? "Revisada " + r.realizada + (r.usuario ? " · " + r.usuario : "") : "Sin revisar", "small " + (r.realizada ? "text-success" : "text-secondary")));
      return li;
    }) : [el("li", "Esta tarea no tiene horarios de revisión.", "small text-secondary")]));
    document.getElementById("d-movs").replaceChildren(...(d.movimientos.length ? d.movimientos.map(m => {
      const li = el("li"); li.append(el("div", (m.de ? m.de + " → " : "") + m.a, "fw-medium"), el("div", m.fecha + (m.usuario ? " · " + m.usuario : ""), "small text-secondary"));
      if (m.observacion) li.append(el("div", m.observacion, "small mt-1"));
      return li;
    }) : [el("li", "Sin movimientos todavía.", "small text-secondary")]));
    panel.show();
  });
})();
