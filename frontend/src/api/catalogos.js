import api from "./client";

function desempaquetar(data) {
  return data.results ?? data;
}

export async function listarGeozonas() {
  const { data } = await api.get("/calendario/geozonas/");
  return desempaquetar(data);
}

export async function listarProyectos() {
  const { data } = await api.get("/calendario/proyectos/");
  return desempaquetar(data);
}

export async function listarRoles() {
  const { data } = await api.get("/calendario/roles/");
  return desempaquetar(data);
}

// Perfiles internos visibles para administración, usados para elegir
// el encargado del evento.
export async function listarPerfiles() {
  const { data } = await api.get("/usuarios/perfiles/");
  return desempaquetar(data);
}
