const state = {
  payload: null,
  selectedControlId: null,
};

const form = document.querySelector("#plan-form");
const statusEl = document.querySelector("#status");
const listEl = document.querySelector("#round-list");
const detailEl = document.querySelector("#round-detail");
const timelineEl = document.querySelector("#timeline");
const sqlEl = document.querySelector("#sql-output");
const aiButton = document.querySelector("#analyze-ai");
const aiStatusEl = document.querySelector("#ai-status");
const aiContentEl = document.querySelector("#ai-content");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  await generarPlan();
});

document.querySelector("#copy-sql").addEventListener("click", async () => {
  const sql = sqlEl.textContent;
  if (!sql || sql === "Aún no se ha generado SQL.") return;
  await navigator.clipboard.writeText(sql);
  setStatus("SQL copiado al portapapeles.", false);
});

aiButton.addEventListener("click", async () => {
  await analizarConIa();
});

generarPlan();

async function generarPlan() {
  const button = form.querySelector("button");
  button.disabled = true;
  setStatus("Generando planificación con los datos del reto...", false);
  try {
    const params = new URLSearchParams({
      start: normalizarFecha(document.querySelector("#start").value),
      end: normalizarFecha(document.querySelector("#end").value),
      zone: document.querySelector("#zone").value,
    });
    const response = await fetch(`/api/plan?${params.toString()}`);
    const payload = normalizarPayload(await response.json());
    if (!response.ok || payload.estado === "error") {
      throw new Error(payload.mensaje || "No se pudo generar la planificación.");
    }
    state.payload = payload;
    state.selectedControlId = payload.plan.rondas?.[0]?.control_id ?? null;
    renderizar(payload);
    prepararPanelIa();
    setStatus("Planificación generada y validada automáticamente.", false);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function analizarConIa() {
  if (!state.payload) {
    renderizarEstadoIa("Primero genera una planificación.", true);
    return;
  }
  aiButton.disabled = true;
  renderizarEstadoIa("Solicitando análisis IA sobre el plan validado...", false);
  aiContentEl.innerHTML = "";
  try {
    const params = new URLSearchParams({
      start: normalizarFecha(document.querySelector("#start").value),
      end: normalizarFecha(document.querySelector("#end").value),
      zone: document.querySelector("#zone").value,
    });
    const response = await fetch(`/api/ia?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok || payload.estado === "error") {
      throw new Error(payload.mensaje || "No se pudo generar el análisis IA.");
    }
    renderizarIa(payload.ia);
  } catch (error) {
    renderizarEstadoIa(error.message, true);
  } finally {
    aiButton.disabled = false;
  }
}

function renderizar(payload) {
  document.querySelector("#metric-rounds").textContent = payload.resumen.rondas;
  document.querySelector("#metric-points").textContent = payload.resumen.puntos;
  document.querySelector("#metric-warnings").textContent = payload.resumen.avisos;
  document.querySelector("#metric-validation").textContent = payload.resumen.validaciones === 0 ? "OK" : payload.resumen.validaciones;
  document.querySelector("#round-count").textContent = `${payload.resumen.rondas} rondas`;
  document.querySelector("#time-range").textContent = `${formatoHora(payload.plan.entrada.inicio)} - ${formatoHora(payload.plan.entrada.fin)}`;
  sqlEl.textContent = payload.sql || "No se han generado sentencias SQL.";
  renderizarLista(payload.plan.rondas);
  renderizarTimeline(payload.plan);
  renderizarValidacion(payload.plan);
  renderizarLecturaEjecutiva(payload);
  renderizarDetalle();
}

function prepararPanelIa() {
  aiButton.disabled = false;
  renderizarEstadoIa("Plan listo. El análisis IA revisará fortalezas, riesgos y mejoras sin tocar el SQL.", false);
  aiContentEl.innerHTML = "";
}

function normalizarPayload(payload) {
  if (!payload || !payload.plan) return payload;
  const plan = payload.plan;
  if (plan.rondas) {
    return payload;
  }
  const rondas = (plan.rounds || []).map((round) => ({
    control_id: round.control_id,
    cliente: {
      id: round.client?.id,
      nombre: round.client?.name || "",
    },
    operario: {
      id: round.operator?.id,
      nombre: round.operator?.name || "",
    },
    inicio: round.start,
    fin: round.end,
    puntuacion: round.score,
    puntos: (round.points || []).map((point) => ({
      codigo: point.code,
      familia: point.family,
      nombre: point.name || "",
      relevancia: point.relevance ?? 0,
      lecturas_esperadas: point.expected_reads ?? 0,
      orden: point.order ?? 0,
      motivo: point.reason || "",
    })),
    motivos: round.reasons || [],
  }));
  return {
    ...payload,
    visualizacion: payload.visualizacion || payload.visual || "",
    plan: {
      entrada: {
        inicio: plan.entrada?.inicio || plan.input?.start,
        fin: plan.entrada?.fin || plan.input?.end,
        zona_id: plan.entrada?.zona_id ?? plan.input?.zone_id,
      },
      rondas,
      avisos: plan.avisos || (plan.warnings || []).map((warning) => ({
        codigo: warning.code,
        mensaje: warning.message,
      })),
      validacion: plan.validacion || (plan.validation || []).map((issue) => ({
        codigo: issue.code,
        mensaje: issue.message,
      })),
    },
  };
}

function renderizarLista(rounds) {
  listEl.innerHTML = "";
  if (!rounds.length) {
    listEl.innerHTML = `<div class="round-detail empty">No hay rondas para mostrar.</div>`;
    return;
  }
  rounds.forEach((round) => {
    const button = document.createElement("button");
    button.className = `round-card ${round.control_id === state.selectedControlId ? "active" : ""}`;
    button.type = "button";
    button.innerHTML = `
      <strong>${escapeHtml(round.cliente.nombre)}</strong>
      <span>${escapeHtml(round.operario.nombre)} · ${formatoHora(round.inicio)}-${formatoHora(round.fin)}</span>
      <span>${round.puntos.length} puntos · puntuación ${round.puntuacion}</span>
    `;
    button.addEventListener("click", () => {
      state.selectedControlId = round.control_id;
      renderizarLista(state.payload.plan.rondas);
      renderizarDetalle();
    });
    listEl.appendChild(button);
  });
}

function renderizarTimeline(plan) {
  const rounds = plan.rondas;
  timelineEl.innerHTML = "";
  if (!rounds.length) {
    timelineEl.innerHTML = `<div class="empty">No hay planificación temporal disponible.</div>`;
    return;
  }
  const start = new Date(plan.entrada.inicio).getTime();
  const end = new Date(plan.entrada.fin).getTime();
  const total = Math.max(1, end - start);
  const groups = new Map();
  rounds.forEach((round) => {
    const key = `${round.operario.id} ${round.operario.nombre}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(round);
  });
  groups.forEach((items, operator) => {
    const row = document.createElement("div");
    row.className = "operator-row";
    const name = document.createElement("div");
    name.className = "operator-name";
    name.textContent = operator;
    const track = document.createElement("div");
    track.className = "track";
    items.forEach((round) => {
      const block = document.createElement("button");
      block.className = "block";
      block.classList.add(clasePrioridad(round));
      block.type = "button";
      const left = ((new Date(round.inicio).getTime() - start) / total) * 100;
      const width = ((new Date(round.fin).getTime() - new Date(round.inicio).getTime()) / total) * 100;
      block.style.left = `${Math.max(0, left)}%`;
      block.style.width = `${Math.max(1, width)}%`;
      block.textContent = round.cliente.nombre;
      block.title = `${round.cliente.nombre} · ${formatoHora(round.inicio)}-${formatoHora(round.fin)}`;
      block.addEventListener("click", () => {
        state.selectedControlId = round.control_id;
        renderizarLista(state.payload.plan.rondas);
        renderizarDetalle();
      });
      track.appendChild(block);
    });
    row.append(name, track);
    timelineEl.appendChild(row);
  });
}

function renderizarDetalle() {
  const round = state.payload?.plan.rondas.find((item) => item.control_id === state.selectedControlId);
  if (!round) {
    detailEl.className = "round-detail empty";
    detailEl.textContent = "Selecciona una ronda para ver sus puntos y justificación.";
    document.querySelector("#detail-score").textContent = "-";
    return;
  }
  detailEl.className = "round-detail";
  document.querySelector("#detail-score").textContent = `Puntuación ${round.puntuacion}`;
  detailEl.innerHTML = `
    <strong>${escapeHtml(round.cliente.nombre)}</strong>
    <p>${escapeHtml(round.operario.nombre)} · ${formatoFecha(round.inicio)} · ${formatoHora(round.inicio)}-${formatoHora(round.fin)}</p>
    <div class="route-map">
      ${round.puntos.map((point) => `
        <div class="route-step ${claseRelevancia(point.relevancia)}">
          <div class="route-index">${point.orden}</div>
          <div>
            <div class="route-title">${escapeHtml(point.nombre)}</div>
            <div class="route-subtitle">Código ${point.codigo}/${point.familia} · ${point.lecturas_esperadas} lectura(s) esperada(s)</div>
          </div>
          <span class="relevance-pill ${claseRelevancia(point.relevancia)}">Rel. ${point.relevancia}</span>
        </div>
      `).join("")}
    </div>
    <table class="point-table">
      <thead>
        <tr>
          <th>Orden</th>
          <th>Punto</th>
          <th>Relevancia</th>
          <th>Lecturas</th>
          <th>Motivo</th>
        </tr>
      </thead>
      <tbody>
        ${round.puntos.map((point) => `
          <tr>
            <td>${point.orden}</td>
            <td>${escapeHtml(point.nombre)}<br><span>${point.codigo}/${point.familia}</span></td>
            <td>${point.relevancia}</td>
            <td>${point.lecturas_esperadas}</td>
            <td>${escapeHtml(point.motivo)}</td>
          </tr>
        `).join("")}
      </tbody>
    </table>
    <ul class="reason-list">
      ${round.motivos.map((reason) => `<li>${escapeHtml(reason)}</li>`).join("")}
    </ul>
  `;
}

function renderizarLecturaEjecutiva(payload) {
  const content = document.querySelector("#insight-content");
  const rounds = payload.plan.rondas;
  const operators = new Set(rounds.map((round) => round.operario.id)).size;
  const critical = rounds.reduce((total, round) => total + round.puntos.filter((point) => point.relevancia >= 3).length, 0);
  const validation = payload.resumen.validaciones;
  document.querySelector("#insight-state").textContent = validation === 0 ? "Lista para demo" : "Revisar";
  content.innerHTML = `
    <div class="insight-card">
      <strong>${operators}</strong>
      <span>operario(s) asignados sin solapes detectados</span>
    </div>
    <div class="insight-card">
      <strong>${critical}</strong>
      <span>punto(s) críticos priorizados por relevancia</span>
    </div>
    <div class="insight-card">
      <strong>${validation === 0 ? "OK" : validation}</strong>
      <span>resultado de validación automática</span>
    </div>
  `;
}

function renderizarIa(ia) {
  const analysis = ia?.analisis || {};
  if (!ia || ia.estado === "sin_configurar") {
    renderizarEstadoIa(ia?.mensaje || "Configura una API key o inicia sesión en Codex CLI para activar el análisis IA.", true);
    aiContentEl.innerHTML = `
      <div class="ai-empty">
        <strong>Integración preparada</strong>
        <span>El backend ya está listo. Puedes usar API key o Codex CLI autenticado localmente.</span>
      </div>
    `;
    return;
  }
  if (ia.estado === "error") {
    renderizarEstadoIa(ia.mensaje || "El análisis IA no se pudo completar.", true);
    return;
  }
  renderizarEstadoIa(`${ia.mensaje} Modelo: ${ia.modelo}.`, false);
  aiContentEl.innerHTML = `
    <div class="ai-summary">
      <strong>${escapeHtml(analysis.veredicto || "Análisis generado")}</strong>
      <span>${escapeHtml(analysis.resumen_ejecutivo || "Sin resumen ejecutivo.")}</span>
    </div>
    ${renderizarBloqueIa("Fortalezas detectadas", analysis.fortalezas || [], "success")}
    ${renderizarRiesgosIa(analysis.riesgos || [])}
    ${renderizarMejorasIa(analysis.mejoras || [])}
    ${renderizarBloqueIa("Preguntas operativas", analysis.preguntas_operativas || [], "question")}
  `;
}

function renderizarBloqueIa(title, items, variant) {
  if (!items.length) return "";
  return `
    <section class="ai-block ${variant}">
      <h3>${escapeHtml(title)}</h3>
      <ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
    </section>
  `;
}

function renderizarRiesgosIa(items) {
  if (!items.length) return "";
  return `
    <section class="ai-block warning">
      <h3>Riesgos a revisar</h3>
      <div class="ai-grid">
        ${items.map((item) => `
          <article>
            <span class="ai-pill ${escapeHtml(item.severidad || "media")}">${escapeHtml(item.severidad || "media")}</span>
            <strong>${escapeHtml(item.titulo || "Riesgo")}</strong>
            <p>${escapeHtml(item.detalle || "")}</p>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderizarMejorasIa(items) {
  if (!items.length) return "";
  return `
    <section class="ai-block improvement">
      <h3>Mejoras propuestas</h3>
      <div class="ai-grid">
        ${items.map((item) => `
          <article>
            <span class="ai-pill ${escapeHtml(item.impacto || "medio")}">Impacto ${escapeHtml(item.impacto || "medio")}</span>
            <strong>${escapeHtml(item.titulo || "Mejora")}</strong>
            <p>${escapeHtml(item.accion_sugerida || "")}</p>
            <small>${item.requiere_revalidacion ? "Requiere revalidación antes de aplicar." : "No requiere cambios de planificación."}</small>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderizarEstadoIa(message, isError) {
  aiStatusEl.textContent = message;
  aiStatusEl.classList.toggle("error", isError);
}

function clasePrioridad(round) {
  const max = Math.max(...round.puntos.map((point) => point.relevancia), 0);
  if (max >= 3) return "prioridad-alta";
  if (max >= 1) return "prioridad-media";
  return "prioridad-baja";
}

function claseRelevancia(relevancia) {
  if (relevancia >= 3) return "high";
  if (relevancia <= 0) return "low";
  return "";
}

function renderizarValidacion(plan) {
  const list = document.querySelector("#validation-list");
  const issues = plan.validacion || [];
  const warnings = plan.avisos || [];
  document.querySelector("#validation-state").textContent = issues.length === 0 ? "Sin incidencias" : `${issues.length} incidencias`;
  list.innerHTML = "";
  if (issues.length === 0 && warnings.length === 0) {
    list.innerHTML = `<div class="message">Validación automática superada: sin solapes, sin rondas vacías y dentro del intervalo solicitado.</div>`;
    return;
  }
  issues.forEach((issue) => {
    const div = document.createElement("div");
    div.className = "message error";
    div.textContent = issue.mensaje;
    list.appendChild(div);
  });
  warnings.forEach((warning) => {
    const div = document.createElement("div");
    div.className = "message warn";
    div.textContent = warning.mensaje;
    list.appendChild(div);
  });
}

function setStatus(message, isError) {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
}

function normalizarFecha(value) {
  return value.replace("T", " ") + ":00";
}

function formatoHora(value) {
  return new Date(value).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
}

function formatoFecha(value) {
  return new Date(value).toLocaleDateString("es-ES", { dateStyle: "medium" });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
