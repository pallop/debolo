import api, { guardarTokens, limpiarTokens } from "./client";

export async function iniciarSesion(username, password) {
  const { data } = await api.post("/token/", { username, password });
  guardarTokens({ access: data.access, refresh: data.refresh });
  return data;
}

export function cerrarSesion() {
  limpiarTokens();
}

export async function obtenerMiPerfil() {
  const { data } = await api.get("/usuarios/mi-perfil/");
  return data;
}
