import api from "./client";

export const TIPOS_TRABAJADOR = {
  interno: "Interno",
  externo: "Externo",
};

export const ROLES_SISTEMA = {
  admin: "Administrador",
  gestor_rrhh: "Gestor RRHH",
  supervisor: "Supervisor",
  trabajador: "Trabajador",
};

export const TIPOS_JORNADA = {
  completa: "Completa",
  media: "Media jornada",
  por_horas: "Por horas",
  personalizada: "Personalizada",
};

function desempaquetar(data) {
  return data.results ?? data;
}

export async function listarPersonal({ tipo, rol, bloqueado } = {}) {
  const params = {};
  if (tipo) params.tipo = tipo;
  if (rol) params.rol = rol;
  if (bloqueado !== undefined && bloqueado !== "") params.bloqueado = bloqueado;
  const { data } = await api.get("/usuarios/perfiles/", { params });
  return desempaquetar(data);
}

export async function obtenerPerfil(id) {
  const { data } = await api.get(`/usuarios/perfiles/${id}/`);
  return data;
}

export async function crearUsuario(payload) {
  const { data } = await api.post("/usuarios/alta/", payload);
  return data;
}

export async function actualizarPerfil(id, payload) {
  const { data } = await api.patch(`/usuarios/perfiles/${id}/`, payload);
  return data;
}

export async function bloquearUsuario(id, bloqueado, motivo = "") {
  const { data } = await api.post(`/usuarios/${id}/bloquear/`, { bloqueado, motivo });
  return data;
}
