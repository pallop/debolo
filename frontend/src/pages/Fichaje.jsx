import { useEffect, useState } from "react";
import { registrarFichaje, obtenerMisFichajesHoy, TIPO_FICHAJE } from "../api/fichajes";
import { useGeolocalizacion } from "../hooks/useGeolocalizacion";

const ETIQUETAS_TIPO = {
  entrada: "Entrada",
  salida: "Salida",
  inicio_pausa: "Inicio de pausa",
  fin_pausa: "Fin de pausa",
};

// Dado el último fichaje del día, determina cuál es la siguiente
// acción lógica disponible (no se puede fichar salida sin haber
// fichado entrada antes, etc.)
function siguienteAccion(ultimoTipo) {
  switch (ultimoTipo) {
    case TIPO_FICHAJE.ENTRADA:
      return { tipo: TIPO_FICHAJE.INICIO_PAUSA, etiqueta: "Iniciar pausa", secundaria: TIPO_FICHAJE.SALIDA };
    case TIPO_FICHAJE.INICIO_PAUSA:
      return { tipo: TIPO_FICHAJE.FIN_PAUSA, etiqueta: "Terminar pausa" };
    case TIPO_FICHAJE.FIN_PAUSA:
      return { tipo: TIPO_FICHAJE.SALIDA, etiqueta: "Fichar salida", secundaria: TIPO_FICHAJE.INICIO_PAUSA };
    case TIPO_FICHAJE.SALIDA:
    default:
      return { tipo: TIPO_FICHAJE.ENTRADA, etiqueta: "Fichar entrada" };
  }
}

export default function Fichaje() {
  const [fichajesHoy, setFichajesHoy] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);
  const [aviso, setAviso] = useState(null);
  const { obtenerPosicion, obteniendo } = useGeolocalizacion();

  async function cargarFichajesHoy() {
    try {
      const datos = await obtenerMisFichajesHoy();
      const ordenados = [...datos].sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
      setFichajesHoy(ordenados);
    } catch {
      setError("No se han podido cargar tus fichajes de hoy.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    cargarFichajesHoy();
  }, []);

  const ultimoFichaje = fichajesHoy[fichajesHoy.length - 1];
  const accion = siguienteAccion(ultimoFichaje?.tipo);
  const enJornada = ultimoFichaje && ultimoFichaje.tipo !== TIPO_FICHAJE.SALIDA;

  async function fichar(tipo) {
    setError(null);
    setAviso(null);
    setEnviando(true);
    try {
      const posicion = await obtenerPosicion();
      const resultado = await registrarFichaje({ tipo, ...posicion });

      if (resultado.valido === false) {
        setAviso(
          "Fichaje registrado, pero fuera de la geozona esperada. Quedará marcado para revisión."
        );
      }
      await cargarFichajesHoy();
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "No se ha podido registrar el fichaje.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-6 px-6 py-10">
      <div>
        <h1 className="text-xl font-semibold text-texto">Fichaje</h1>
        <p className="text-sm text-texto-tenue">
          {new Date().toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })}
        </p>
      </div>

      <div className="flex flex-col items-center gap-5 rounded-xl border border-borde bg-panel py-10">
        <button
          onClick={() => fichar(accion.tipo)}
          disabled={enviando || obteniendo}
          className={`relative flex h-32 w-32 items-center justify-center rounded-full text-sm font-semibold transition-all disabled:opacity-60 ${
            enJornada
              ? "bg-acento/15 text-acento ring-2 ring-acento"
              : "bg-panel-alt text-texto ring-2 ring-borde hover:ring-acento"
          }`}
        >
          {enJornada && (
            <span className="absolute inset-0 animate-pulse rounded-full bg-acento/10" />
          )}
          <span className="relative">
            {enviando || obteniendo ? "Un momento…" : accion.etiqueta}
          </span>
        </button>

        <p className="text-xs text-texto-tenue">
          {enJornada
            ? `En jornada desde las ${formatearHora(primeraEntrada(fichajesHoy))}`
            : "Aún no has fichado entrada hoy"}
        </p>

        {accion.secundaria && (
          <button
            onClick={() => fichar(accion.secundaria)}
            disabled={enviando || obteniendo}
            className="text-xs font-medium text-texto-tenue underline-offset-2 hover:text-texto hover:underline disabled:opacity-50"
          >
            {ETIQUETAS_TIPO[accion.secundaria]}
          </button>
        )}
      </div>

      {error && (
        <p className="rounded-md bg-error/10 px-4 py-3 text-sm text-error" role="alert">
          {error}
        </p>
      )}
      {aviso && (
        <p className="rounded-md bg-aviso/10 px-4 py-3 text-sm text-aviso" role="status">
          {aviso}
        </p>
      )}

      <div className="rounded-xl border border-borde bg-panel">
        <h2 className="border-b border-borde px-5 py-3 text-sm font-medium text-texto">
          Hoy
        </h2>
        {cargando ? (
          <p className="px-5 py-6 text-sm text-texto-tenue">Cargando…</p>
        ) : fichajesHoy.length === 0 ? (
          <p className="px-5 py-6 text-sm text-texto-tenue">Todavía no hay fichajes hoy.</p>
        ) : (
          <ul>
            {fichajesHoy.map((f) => (
              <li
                key={f.id}
                className="flex items-center justify-between border-b border-borde px-5 py-3 text-sm last:border-b-0"
              >
                <span className="text-texto">{ETIQUETAS_TIPO[f.tipo]}</span>
                <span className="flex items-center gap-2 text-texto-tenue">
                  {formatearHora(f)}
                  {f.valido === false && (
                    <span className="rounded-full bg-aviso/15 px-2 py-0.5 text-xs text-aviso">
                      fuera de zona
                    </span>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function primeraEntrada(fichajes) {
  return fichajes.find((f) => f.tipo === TIPO_FICHAJE.ENTRADA);
}

function formatearHora(fichaje) {
  if (!fichaje) return "";
  return new Date(fichaje.timestamp).toLocaleTimeString("es-ES", {
    hour: "2-digit",
    minute: "2-digit",
  });
}
