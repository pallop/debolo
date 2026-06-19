import api from "./client";

export const FASES = {
  planificado: { etiqueta: "Planificado", color: "#6b8aff" },
  en_curso: { etiqueta: "En curso", color: "#2dd4a7" },
  terminado: { etiqueta: "Terminado", color: "#8b92a3" },
  pendiente_entrega: { etiqueta: "Pendiente de entregar", color: "#f0b94d" },
  facturacion: { etiqueta: "Facturación", color: "#b78bff" },
  cancelado: { etiqueta: "Cancelado", color: "#e5685f" },
};

// Transiciones de fase permitidas (espejo del backend), para mostrar
// solo las acciones válidas en la ficha del evento.
export const TRANSICIONES = {
  planificado: ["en_curso", "cancelado"],
  en_curso: ["terminado", "cancelado"],
  terminado: ["pendiente_entrega", "facturacion"],
  pendiente_entrega: ["facturacion", "terminado"],
  facturacion: [],
  cancelado: [],
};

function desempaquetar(data) {
  return data.results ?? data;
}

export async function listarEventos({ desde, hasta, fase } = {}) {
  const params = {};
  if (fase) params.fase = fase;
  const { data } = await api.get("/calendario/eventos/", { params });
  let eventos = desempaquetar(data);

  // El backend no filtra por rango en este endpoint; acotamos en
  // cliente al rango visible del calendario.
  if (desde && hasta) {
    eventos = eventos.filter((e) => {
      const inicio = new Date(e.fecha_inicio);
      return inicio >= new Date(desde) && inicio <= new Date(hasta);
    });
  }
  return eventos;
}

export async function obtenerEvento(id) {
  const { data } = await api.get(`/calendario/eventos/${id}/`);
  return data;
}

export async function crearEvento(payload) {
  const { data } = await api.post("/calendario/eventos/", payload);
  return data;
}

export async function actualizarEvento(id, payload) {
  const { data } = await api.patch(`/calendario/eventos/${id}/`, payload);
  return data;
}

export async function eliminarEvento(id) {
  await api.delete(`/calendario/eventos/${id}/`);
}

export async function cambiarFaseEvento(id, fase, notas = "") {
  const { data } = await api.post(`/calendario/eventos/${id}/cambiar-fase/`, { fase, notas });
  return data;
}

// --- Asignación de personal a eventos ---

export async function sugerirPersonal(eventoId, rolId) {
  const { data } = await api.get(`/calendario/eventos/${eventoId}/sugerir-personal/`, {
    params: { rol: rolId },
  });
  return data;
}

export async function asignarPersona(eventoId, perfilId, rolId) {
  const { data } = await api.post("/calendario/asignaciones/", {
    evento: eventoId,
    perfil: perfilId,
    rol: rolId,
  });
  return data;
}

export async function eliminarAsignacion(asignacionId) {
  await api.delete(`/calendario/asignaciones/${asignacionId}/`);
}
