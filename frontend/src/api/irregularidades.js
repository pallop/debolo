import api from "./client";

export const TIPOS_IRREGULARIDAD = {
  descanso_entre_jornadas: "Descanso entre jornadas",
  descanso_semanal: "Descanso semanal",
  exceso_horas_extra: "Exceso de horas extra",
  solapamiento_forzado: "Solapamiento forzado",
  bloqueo_no_respetado: "Bloqueo no respetado",
  asignacion_sin_rol: "Asignación sin rol habilitado",
};

export const GRAVEDADES = {
  baja: { etiqueta: "Baja", color: "#8b92a3" },
  media: { etiqueta: "Media", color: "#f0b94d" },
  alta: { etiqueta: "Alta", color: "#e5685f" },
};

function desempaquetar(data) {
  return data.results ?? data;
}

export async function listarIrregularidades({ tipo, gravedad, resuelta } = {}) {
  const params = {};
  if (tipo) params.tipo = tipo;
  if (gravedad) params.gravedad = gravedad;
  if (resuelta !== undefined && resuelta !== "") params.resuelta = resuelta;
  const { data } = await api.get("/calendario/irregularidades/", { params });
  return desempaquetar(data);
}

export async function obtenerResumenIrregularidades() {
  const { data } = await api.get("/calendario/irregularidades/resumen/");
  return data;
}

export async function resolverIrregularidad(id, notas) {
  const { data } = await api.post(`/calendario/irregularidades/${id}/resolver/`, {
    notas_resolucion: notas,
  });
  return data;
}
