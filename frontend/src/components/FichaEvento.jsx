import { useEffect, useState } from "react";
import { obtenerEvento, cambiarFaseEvento, eliminarEvento, eliminarAsignacion, FASES, TRANSICIONES } from "../api/eventos";
import AsignarPersonal from "./AsignarPersonal";
import AsignarMaterial from "./AsignarMaterial";
import { listarMaterialDeEvento, quitarMaterialDeEvento } from "../api/material";

export default function FichaEvento({ eventoId, onCerrar, onCambio, onEditar }) {
  const [evento, setEvento] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [cambiandoFase, setCambiandoFase] = useState(false);
  const [confirmandoBorrado, setConfirmandoBorrado] = useState(false);
  const [eliminando, setEliminando] = useState(false);
  const [materialEvento, setMaterialEvento] = useState([]);

  async function cargarMaterial() {
    try {
      const datos = await listarMaterialDeEvento(eventoId);
      setMaterialEvento(datos);
    } catch {
      // silencioso: el material es secundario en la ficha
    }
  }

  async function recargar() {
    try {
      const datos = await obtenerEvento(eventoId);
      setEvento(datos);
    } catch {
      setError("No se ha podido recargar el evento.");
    }
  }

  useEffect(() => {
    let activo = true;
    setCargando(true);
    obtenerEvento(eventoId)
      .then((datos) => activo && setEvento(datos))
      .catch(() => activo && setError("No se ha podido cargar el evento."))
      .finally(() => activo && setCargando(false));
    cargarMaterial();
    return () => {
      activo = false;
    };
  }, [eventoId]);

  async function quitarMaterial(asignacionId) {
    setError(null);
    try {
      await quitarMaterialDeEvento(asignacionId);
      await cargarMaterial();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido quitar el material.");
    }
  }

  async function quitarAsignacion(asignacionId) {
    setError(null);
    try {
      await eliminarAsignacion(asignacionId);
      await recargar();
      onCambio?.();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido quitar la asignación.");
    }
  }

  useEffect(() => {
    function onKey(e) {
      if (e.key === "Escape") onCerrar();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCerrar]);

  async function pasarAFase(fase) {
    setCambiandoFase(true);
    setError(null);
    try {
      const actualizado = await cambiarFaseEvento(eventoId, fase);
      setEvento((prev) => ({ ...prev, ...actualizado }));
      onCambio?.();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido cambiar la fase.");
    } finally {
      setCambiandoFase(false);
    }
  }

  async function eliminar() {
    setEliminando(true);
    setError(null);
    try {
      await eliminarEvento(eventoId);
      onCambio?.();
      onCerrar();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido eliminar el evento.");
      setEliminando(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 sm:p-8"
      onClick={onCerrar}
    >
      <div
        className="w-full max-w-2xl rounded-xl border border-borde bg-panel shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        {cargando ? (
          <p className="px-6 py-10 text-sm text-texto-tenue">Cargando…</p>
        ) : !evento ? (
          <p className="px-6 py-10 text-sm text-error">{error}</p>
        ) : (
          <>
            <header className="flex items-start justify-between gap-4 border-b border-borde px-6 py-4">
              <div>
                <div className="mb-1.5 flex items-center gap-2">
                  <EtiquetaFase fase={evento.fase} />
                  {evento.es_plantilla && (
                    <span className="rounded-full bg-panel-alt px-2 py-0.5 text-xs text-texto-tenue">
                      Plantilla
                    </span>
                  )}
                </div>
                <h2 className="text-lg font-semibold text-texto">{evento.titulo}</h2>
                <p className="text-sm text-texto-tenue">{rangoFechas(evento)}</p>
              </div>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => onEditar?.(evento)}
                  className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
                  aria-label="Editar"
                  title="Editar evento"
                >
                  <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
                <button
                  onClick={() => setConfirmandoBorrado(true)}
                  className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-error"
                  aria-label="Eliminar"
                  title="Eliminar evento"
                >
                  <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m2 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
                <button
                  onClick={onCerrar}
                  className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
                  aria-label="Cerrar"
                >
                  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                  </svg>
                </button>
              </div>
            </header>

            <div className="flex flex-col gap-5 px-6 py-5">
              {evento.descripcion && (
                <p className="text-sm text-texto">{evento.descripcion}</p>
              )}

              <div className="grid grid-cols-2 gap-4 text-sm">
                <Dato etiqueta="Ubicación" valor={evento.ubicacion || "—"} />
                <Dato etiqueta="Encargado" valor={evento.encargado_nombre || "Sin asignar"} />
              </div>

              <Seccion titulo={`Personal asignado (${evento.asignaciones?.length || 0})`}>
                {evento.asignaciones?.length ? (
                  <ul className="flex flex-col gap-1.5">
                    {evento.asignaciones.map((a) => (
                      <li key={a.id} className="flex items-center justify-between gap-2 text-sm">
                        <span className="text-texto">{a.perfil_nombre}</span>
                        <div className="flex items-center gap-2">
                          <span className="text-texto-tenue">{a.rol_nombre || "Sin rol"}</span>
                          <button
                            onClick={() => quitarAsignacion(a.id)}
                            className="rounded p-1 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-error"
                            title="Quitar del evento"
                          >
                            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2">
                              <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                            </svg>
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-texto-tenue">Nadie asignado todavía.</p>
                )}

                <div className="mt-3 border-t border-borde pt-3">
                  <p className="mb-2 text-xs font-medium text-texto-tenue">Añadir personal</p>
                  <AsignarPersonal
                    eventoId={eventoId}
                    onAsignado={() => {
                      recargar();
                      onCambio?.();
                    }}
                  />
                </div>
              </Seccion>

              <Seccion titulo={`Material (${materialEvento.length})`}>
                {materialEvento.length > 0 ? (
                  <ul className="flex flex-col gap-1.5">
                    {materialEvento.map((m) => (
                      <li key={m.id} className="flex items-center justify-between gap-2 text-sm">
                        <span className="text-texto">
                          {m.material_nombre}
                          <span className="ml-2 text-texto-tenue">×{Number(m.cantidad)}</span>
                          {m.cubierto_con_alquiler && (
                            <span className="ml-2 rounded-full bg-aviso/15 px-2 py-0.5 text-xs text-aviso">
                              alquiler{m.proveedor_alquiler_nombre ? `: ${m.proveedor_alquiler_nombre}` : ""}
                            </span>
                          )}
                        </span>
                        <button
                          onClick={() => quitarMaterial(m.id)}
                          className="rounded p-1 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-error"
                          title="Quitar material"
                        >
                          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2">
                            <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                          </svg>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-texto-tenue">Sin material asignado.</p>
                )}

                <div className="mt-3 border-t border-borde pt-3">
                  <p className="mb-2 text-xs font-medium text-texto-tenue">Añadir material</p>
                  <AsignarMaterial eventoId={eventoId} onAsignado={cargarMaterial} />
                </div>
              </Seccion>

              {evento.checklist?.length > 0 && (
                <Seccion titulo="Checklist">
                  <ul className="flex flex-col gap-1.5">
                    {evento.checklist.map((item) => (
                      <li key={item.id} className="flex items-center gap-2 text-sm">
                        <span
                          className={`flex h-4 w-4 items-center justify-center rounded border ${
                            item.completado
                              ? "border-acento bg-acento/20 text-acento"
                              : "border-borde"
                          }`}
                        >
                          {item.completado && (
                            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="3">
                              <path d="M5 13l4 4L19 7" strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                          )}
                        </span>
                        <span className={item.completado ? "text-texto-tenue line-through" : "text-texto"}>
                          {item.texto}
                        </span>
                      </li>
                    ))}
                  </ul>
                </Seccion>
              )}

              {evento.memoria && (
                <Seccion titulo="Memoria del evento">
                  <p className="text-sm text-texto">{evento.memoria.notas}</p>
                </Seccion>
              )}

              {TRANSICIONES[evento.fase]?.length > 0 && (
                <Seccion titulo="Cambiar fase">
                  <div className="flex flex-wrap gap-2">
                    {TRANSICIONES[evento.fase].map((fase) => (
                      <button
                        key={fase}
                        onClick={() => pasarAFase(fase)}
                        disabled={cambiandoFase}
                        className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto transition-colors hover:border-acento hover:bg-panel-alt disabled:opacity-50"
                      >
                        {FASES[fase]?.etiqueta || fase}
                      </button>
                    ))}
                  </div>
                </Seccion>
              )}

              {error && <p className="text-sm text-error">{error}</p>}

              {confirmandoBorrado && (
                <div className="rounded-md border border-error/40 bg-error/10 p-4">
                  <p className="mb-3 text-sm text-texto">
                    ¿Seguro que quieres eliminar este evento? Esta acción no se puede deshacer.
                  </p>
                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => setConfirmandoBorrado(false)}
                      className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue hover:text-texto"
                    >
                      Cancelar
                    </button>
                    <button
                      onClick={eliminar}
                      disabled={eliminando}
                      className="rounded-md bg-error px-3 py-1.5 text-sm font-semibold text-fondo hover:opacity-90 disabled:opacity-50"
                    >
                      {eliminando ? "Eliminando…" : "Sí, eliminar"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function EtiquetaFase({ fase }) {
  const info = FASES[fase] || { etiqueta: fase, color: "#8b92a3" };
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium"
      style={{ backgroundColor: `${info.color}20`, color: info.color }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: info.color }} />
      {info.etiqueta}
    </span>
  );
}

function Dato({ etiqueta, valor }) {
  return (
    <div>
      <p className="text-xs text-texto-tenue">{etiqueta}</p>
      <p className="text-texto">{valor}</p>
    </div>
  );
}

function Seccion({ titulo, children }) {
  return (
    <div className="border-t border-borde pt-4">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-texto-tenue">
        {titulo}
      </h3>
      {children}
    </div>
  );
}

function rangoFechas(evento) {
  const inicio = new Date(evento.fecha_inicio);
  const fin = new Date(evento.fecha_fin);
  const opcionesFecha = { day: "numeric", month: "long" };
  const opcionesHora = { hour: "2-digit", minute: "2-digit" };

  const mismaJornada = inicio.toDateString() === fin.toDateString();
  if (mismaJornada) {
    return `${inicio.toLocaleDateString("es-ES", opcionesFecha)}, ${inicio.toLocaleTimeString(
      "es-ES",
      opcionesHora
    )} - ${fin.toLocaleTimeString("es-ES", opcionesHora)}`;
  }
  return `${inicio.toLocaleDateString("es-ES", opcionesFecha)} - ${fin.toLocaleDateString(
    "es-ES",
    opcionesFecha
  )}`;
}
