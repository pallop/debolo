import { useEffect, useState } from "react";
import {
  listarIrregularidades,
  obtenerResumenIrregularidades,
  resolverIrregularidad,
  TIPOS_IRREGULARIDAD,
  GRAVEDADES,
} from "../api/irregularidades";

export default function Irregularidades() {
  const [irregularidades, setIrregularidades] = useState([]);
  const [resumen, setResumen] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [filtroTipo, setFiltroTipo] = useState("");
  const [filtroGravedad, setFiltroGravedad] = useState("");
  const [filtroResuelta, setFiltroResuelta] = useState("false");
  const [resolviendo, setResolviendo] = useState(null);
  const [notasResolucion, setNotasResolucion] = useState("");

  async function cargar() {
    setCargando(true);
    setError(null);
    try {
      const [lista, res] = await Promise.all([
        listarIrregularidades({
          tipo: filtroTipo || undefined,
          gravedad: filtroGravedad || undefined,
          resuelta: filtroResuelta,
        }),
        obtenerResumenIrregularidades(),
      ]);
      setIrregularidades(lista);
      setResumen(res);
    } catch {
      setError("No se han podido cargar las irregularidades.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtroTipo, filtroGravedad, filtroResuelta]);

  async function confirmarResolucion(id) {
    try {
      await resolverIrregularidad(id, notasResolucion.trim());
      setResolviendo(null);
      setNotasResolucion("");
      await cargar();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido resolver.");
    }
  }

  return (
    <div className="flex h-full flex-col px-6 py-6">
      <header className="mb-5">
        <h1 className="text-xl font-semibold text-texto">Irregularidades</h1>
        <p className="text-sm text-texto-tenue">
          Avisos de cumplimiento laboral detectados automáticamente por el sistema
        </p>
      </header>

      {resumen && (
        <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Tarjeta etiqueta="Total" valor={resumen.total} />
          <Tarjeta etiqueta="Sin resolver" valor={resumen.sin_resolver} acento={resumen.sin_resolver > 0} />
          <Tarjeta etiqueta="Gravedad alta" valor={resumen.por_gravedad?.alta || 0} color={GRAVEDADES.alta.color} />
          <Tarjeta etiqueta="Gravedad media" valor={resumen.por_gravedad?.media || 0} color={GRAVEDADES.media.color} />
          <Tarjeta etiqueta="Gravedad baja" valor={resumen.por_gravedad?.baja || 0} color={GRAVEDADES.baja.color} />
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <select value={filtroTipo} onChange={(e) => setFiltroTipo(e.target.value)}
          className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento">
          <option value="">Todos los tipos</option>
          {Object.entries(TIPOS_IRREGULARIDAD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={filtroGravedad} onChange={(e) => setFiltroGravedad(e.target.value)}
          className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento">
          <option value="">Todas las gravedades</option>
          {Object.entries(GRAVEDADES).map(([k, v]) => <option key={k} value={k}>{v.etiqueta}</option>)}
        </select>
        <select value={filtroResuelta} onChange={(e) => setFiltroResuelta(e.target.value)}
          className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento">
          <option value="false">Sin resolver</option>
          <option value="true">Resueltas</option>
          <option value="">Todas</option>
        </select>
      </div>

      {error && <p className="mb-4 rounded-md bg-error/10 px-4 py-3 text-sm text-error">{error}</p>}

      <div className="flex-1 overflow-auto">
        {cargando ? (
          <p className="py-8 text-center text-sm text-texto-tenue">Cargando…</p>
        ) : irregularidades.length === 0 ? (
          <div className="rounded-xl border border-borde bg-panel py-12 text-center">
            <p className="text-sm text-texto-tenue">No hay irregularidades que coincidan con el filtro.</p>
          </div>
        ) : (
          <ul className="flex flex-col gap-2">
            {irregularidades.map((irr) => {
              const grav = GRAVEDADES[irr.gravedad] || GRAVEDADES.baja;
              return (
                <li key={irr.id} className="rounded-xl border border-borde bg-panel p-4" style={{ borderLeft: `3px solid ${grav.color}` }}>
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <div className="mb-1 flex flex-wrap items-center gap-2">
                        <span className="rounded-full px-2 py-0.5 text-xs font-medium" style={{ backgroundColor: `${grav.color}20`, color: grav.color }}>
                          {grav.etiqueta}
                        </span>
                        <span className="text-sm font-medium text-texto">
                          {TIPOS_IRREGULARIDAD[irr.tipo] || irr.tipo}
                        </span>
                        {irr.resuelta && (
                          <span className="rounded-full bg-acento/15 px-2 py-0.5 text-xs text-acento">Resuelta</span>
                        )}
                      </div>
                      <p className="text-sm text-texto-tenue">{irr.descripcion}</p>
                      <p className="mt-1 text-xs text-texto-tenue">
                        {irr.perfil_nombre}
                        {irr.evento_titulo ? ` · ${irr.evento_titulo}` : ""}
                        {" · "}
                        {new Date(irr.detectada_en).toLocaleDateString("es-ES", { day: "numeric", month: "short", year: "numeric" })}
                      </p>
                      {irr.resuelta && irr.notas_resolucion && (
                        <p className="mt-2 rounded-md bg-panel-alt px-3 py-2 text-xs text-texto-tenue">
                          <span className="font-medium text-texto">Resolución:</span> {irr.notas_resolucion}
                        </p>
                      )}
                    </div>
                    {!irr.resuelta && (
                      <button
                        onClick={() => { setResolviendo(irr.id); setNotasResolucion(""); }}
                        className="shrink-0 rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue transition-colors hover:border-acento hover:bg-panel-alt hover:text-texto"
                      >
                        Resolver
                      </button>
                    )}
                  </div>

                  {resolviendo === irr.id && (
                    <div className="mt-3 border-t border-borde pt-3">
                      <label className="mb-1.5 block text-xs font-medium text-texto-tenue">
                        Notas de resolución (qué acción se tomó)
                      </label>
                      <textarea
                        value={notasResolucion}
                        onChange={(e) => setNotasResolucion(e.target.value)}
                        rows={2}
                        autoFocus
                        placeholder="Ej.: se concedió día de descanso compensatorio el 15/07"
                        className="w-full resize-none rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
                      />
                      <div className="mt-2 flex justify-end gap-2">
                        <button onClick={() => setResolviendo(null)} className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue hover:text-texto">
                          Cancelar
                        </button>
                        <button onClick={() => confirmarResolucion(irr.id)} className="rounded-md bg-acento px-3 py-1.5 text-sm font-semibold text-fondo hover:opacity-90">
                          Marcar como resuelta
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

function Tarjeta({ etiqueta, valor, acento, color }) {
  return (
    <div className="rounded-xl border border-borde bg-panel px-4 py-3">
      <p className="text-xs text-texto-tenue">{etiqueta}</p>
      <p className="mt-1 text-2xl font-semibold" style={{ color: color || (acento ? "var(--color-acento)" : "var(--color-texto)") }}>
        {valor}
      </p>
    </div>
  );
}
