import api from "./client";

export const TIPO_FICHAJE = {
  ENTRADA: "entrada",
  SALIDA: "salida",
  INICIO_PAUSA: "inicio_pausa",
  FIN_PAUSA: "fin_pausa",
};

export async function registrarFichaje({ tipo, latitud, longitud, precisionMetros, eventoAsociado }) {
  const { data } = await api.post("/fichajes/registrar/", {
    tipo,
    timestamp: new Date().toISOString(),
    latitud,
    longitud,
    precision_metros: precisionMetros ?? null,
    dispositivo: "web",
    evento_asociado: eventoAsociado ?? null,
  });
  return data;
}

export async function obtenerMisFichajesHoy() {
  const hoy = new Date().toISOString().slice(0, 10);
  const { data } = await api.get("/fichajes/mis-fichajes/", {
    params: { desde: hoy, hasta: hoy },
  });
  return data.results ?? data;
}

export async function obtenerMisFichajesRecientes() {
  const { data } = await api.get("/fichajes/mis-fichajes/");
  return data.results ?? data;
}
