import { useEffect, useState } from "react";
import { sugerirPersonal, asignarPersona } from "../api/eventos";
import { listarRoles } from "../api/catalogos";

export default function AsignarPersonal({ eventoId, onAsignado }) {
  const [roles, setRoles] = useState([]);
  const [rolSeleccionado, setRolSeleccionado] = useState("");
  const [sugerencias, setSugerencias] = useState([]);
  const [cargandoSugerencias, setCargandoSugerencias] = useState(false);
  const [asignando, setAsignando] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    listarRoles()
      .then((rs) => setRoles(rs.filter((r) => r.activo !== false)))
      .catch(() => setError("No se han podido cargar los roles."));
  }, []);

  async function pedirSugerencias(rolId) {
    if (!rolId) {
      setSugerencias([]);
      return;
    }
    setCargandoSugerencias(true);
    setError(null);
    try {
      const datos = await sugerirPersonal(eventoId, rolId);
      setSugerencias(datos);
    } catch (err) {
      setError(err.response?.data?.detail || "No se han podido obtener sugerencias.");
      setSugerencias([]);
    } finally {
      setCargandoSugerencias(false);
    }
  }

  function cambiarRol(rolId) {
    setRolSeleccionado(rolId);
    pedirSugerencias(rolId);
  }

  async function asignar(perfilId) {
    setAsignando(perfilId);
    setError(null);
    try {
      await asignarPersona(eventoId, perfilId, rolSeleccionado);
      onAsignado?.();
      // Refrescar sugerencias para quitar al ya asignado
      await pedirSugerencias(rolSeleccionado);
    } catch (err) {
      const datos = err.response?.data;
      const msg =
        datos?.detail ||
        (datos && typeof datos === "object" ? Object.values(datos).flat().join(" ") : null) ||
        "No se ha podido asignar.";
      setError(msg);
    } finally {
      setAsignando(null);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <select
        value={rolSeleccionado}
        onChange={(e) => cambiarRol(e.target.value)}
        className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
      >
        <option value="">Elige un rol para ver sugerencias…</option>
        {roles.map((r) => (
          <option key={r.id} value={r.id}>
            {r.nombre}
          </option>
        ))}
      </select>

      {error && <p className="text-sm text-error">{error}</p>}

      {cargandoSugerencias ? (
        <p className="text-sm text-texto-tenue">Calculando sugerencias…</p>
      ) : (
        rolSeleccionado &&
        sugerencias.length > 0 && (
          <ul className="flex flex-col gap-1.5">
            {sugerencias.map((s) => (
              <li
                key={s.perfil}
                className="flex items-center justify-between gap-3 rounded-md border border-borde bg-panel-alt px-3 py-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Semaforo disponible={s.disponible} puntuacion={s.puntuacion} />
                    <span className="truncate text-sm text-texto">{s.nombre}</span>
                  </div>
                  <p className="mt-0.5 truncate text-xs text-texto-tenue">{s.motivo}</p>
                </div>
                <button
                  onClick={() => asignar(s.perfil)}
                  disabled={asignando === s.perfil || !s.disponible}
                  title={!s.disponible ? "No disponible en estas fechas" : "Asignar"}
                  className="shrink-0 rounded-md bg-acento px-3 py-1.5 text-xs font-semibold text-fondo transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {asignando === s.perfil ? "Asignando…" : "Asignar"}
                </button>
              </li>
            ))}
          </ul>
        )
      )}

      {rolSeleccionado && !cargandoSugerencias && sugerencias.length === 0 && !error && (
        <p className="text-sm text-texto-tenue">No hay personal disponible para este rol.</p>
      )}
    </div>
  );
}

// Indicador visual de idoneidad: verde si disponible y buena puntuación,
// ámbar si disponible pero con penalizaciones, rojo si no disponible.
function Semaforo({ disponible, puntuacion }) {
  let color = "#2dd4a7"; // verde
  if (!disponible) color = "#e5685f"; // rojo
  else if (puntuacion < 50) color = "#f0b94d"; // ámbar
  return <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: color }} />;
}
