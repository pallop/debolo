import api from "./client";

function desempaquetar(data) {
  return data.results ?? data;
}

export async function listarMaterial({ categoria, activo, favorito } = {}) {
  const params = {};
  if (categoria) params.categoria = categoria;
  if (activo !== undefined && activo !== "") params.activo = activo;
  if (favorito !== undefined && favorito !== "") params.favorito = favorito;
  const { data } = await api.get("/material/material/", { params });
  return desempaquetar(data);
}

export async function obtenerMaterial(id) {
  const { data } = await api.get(`/material/material/${id}/`);
  return data;
}

export async function crearMaterial(payload) {
  const { data } = await api.post("/material/material/", payload);
  return data;
}

export async function actualizarMaterial(id, payload) {
  const { data } = await api.patch(`/material/material/${id}/`, payload);
  return data;
}

export async function eliminarMaterial(id) {
  const { data } = await api.delete(`/material/material/${id}/`);
  return data;
}

export async function listarCategoriasMaterial() {
  const { data } = await api.get("/material/categorias/");
  return desempaquetar(data);
}

export async function listarProveedoresAlquiler() {
  const { data } = await api.get("/material/proveedores-alquiler/");
  return desempaquetar(data);
}

export async function crearProveedorAlquiler(payload) {
  const { data } = await api.post("/material/proveedores-alquiler/", payload);
  return data;
}

// Importación configurable: modo "actualizar" (añade/actualiza) o
// "reemplazar" (desactiva lo que no venga en el archivo).
export async function importarMaterial(archivo, modo = "actualizar") {
  const formData = new FormData();
  formData.append("archivo", archivo);
  formData.append("modo", modo);
  const { data } = await api.post("/material/importar/", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

// --- Material en eventos ---

export async function listarMaterialDeEvento(eventoId) {
  const { data } = await api.get("/material/material-evento/", {
    params: { evento: eventoId },
  });
  return desempaquetar(data);
}

// Asigna material a un evento comprobando disponibilidad. Si falta
// stock y no se confirma alquiler, el backend devuelve
// requiere_confirmacion=true con el déficit y el proveedor sugerido.
export async function asignarMaterialAEvento(eventoId, payload) {
  const { data } = await api.post(
    `/material/eventos/${eventoId}/asignar-material/`,
    payload
  );
  return data;
}

export async function quitarMaterialDeEvento(asignacionId) {
  await api.delete(`/material/material-evento/${asignacionId}/`);
}
