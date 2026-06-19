import { useEffect, useState } from "react";
import {
  obtenerPerfil,
  bloquearUsuario,
  TIPOS_TRABAJADOR,
  ROLES_SISTEMA,
  TIPOS_JORNADA,
} from "../api/personal";

export default function FichaPersona({ perfilId, onCerrar, onCambio, onEditar }) {
  const [perfil, setPerfil] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [accionBloqueo, setAccionBloqueo] = useState(false);
  const [motivoBloqueo, setMotivoBloqueo] = useState("");
  const [procesando, setProcesando] = useState(false);

  useEffect(() => {
    let activo = true;
    setCargando(true);
    obtenerPerfil(perfilId)
      .then((d) => activo && setPerfil(d))
      .catch(() => activo && setError("No se ha podido cargar el perfil."))
      .finally(() => activo && setCargando(false));
    return () => {
      activo = false;
    };
  }, [perfilId]);

  useEffect(() => {
    function onKey(e) {
      if (e.key === "Escape") onCerrar();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCerrar]);

  async function alternarBloqueo() {
    // Si está activo y vamos a bloquear, exigimos motivo
    if (!perfil.bloqueado && !motivoBloqueo.trim()) {
      setAccionBloqueo(true);
      return;
    }
    setProcesando(true);
    setError(null);
    try {
      await bloquearUsuario(perfilId, !perfil.bloqueado, motivoBloqueo.trim());
      const actualizado = await obtenerPerfil(perfilId);
      setPerfil(actualizado);
      setAccionBloqueo(false);
      setMotivoBloqueo("");
      onCambio?.();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido cambiar el estado.");
    } finally {
      setProcesando(false);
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
        ) : !perfil ? (
          <p className="px-6 py-10 text-sm text-error">{error}</p>
        ) : (
          <>
            <header className="flex items-start justify-between gap-4 border-b border-borde px-6 py-4">
              <div>
                <div className="mb-1.5 flex items-center gap-2">
                  <span className="rounded-full bg-panel-alt px-2 py-0.5 text-xs text-texto-tenue">
                    {TIPOS_TRABAJADOR[perfil.tipo] || perfil.tipo}
                  </span>
                  <span className="text-xs text-texto-tenue">{ROLES_SISTEMA[perfil.rol] || perfil.rol}</span>
                  {perfil.bloqueado && (
                    <span className="rounded-full bg-error/15 px-2 py-0.5 text-xs text-error">Bloqueado</span>
                  )}
                </div>
                <h2 className="text-lg font-semibold text-texto">
                  {perfil.nombre} {perfil.apellidos}
                </h2>
                <p className="text-sm text-texto-tenue">{perfil.email}</p>
              </div>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => onEditar?.(perfil)}
                  className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
                  title="Editar"
                >
                  <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z" strokeLinecap="round" strokeLinejoin="round" />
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

            <div className="grid grid-cols-2 gap-4 px-6 py-5 text-sm">
              <Dato etiqueta="DNI/NIE" valor={perfil.dni_nie} />
              <Dato etiqueta="Teléfono" valor={perfil.telefono || "—"} />
              <Dato etiqueta="Fecha de alta" valor={perfil.fecha_alta || "—"} />
              <Dato etiqueta="Tipo de jornada" valor={TIPOS_JORNADA[perfil.tipo_jornada] || perfil.tipo_jornada || "—"} />
              {perfil.empresa_externa_nombre && (
                <Dato etiqueta="Empresa externa" valor={perfil.empresa_externa_nombre} />
              )}
              {perfil.categoria_convenio_nombre && (
                <Dato etiqueta="Categoría convenio" valor={perfil.categoria_convenio_nombre} />
              )}
              <Dato etiqueta="Horas anuales convenio" valor={perfil.horas_anuales_convenio ?? "—"} />
              <Dato etiqueta="Dirección" valor={perfil.direccion || "—"} />
            </div>

            {perfil.bloqueado && perfil.motivo_bloqueo && (
              <div className="mx-6 mb-4 rounded-md bg-error/10 px-4 py-3 text-sm text-error">
                <span className="font-medium">Motivo del bloqueo:</span> {perfil.motivo_bloqueo}
              </div>
            )}

            {accionBloqueo && !perfil.bloqueado && (
              <div className="mx-6 mb-4 rounded-md border border-borde bg-panel-alt p-4">
                <label className="mb-1.5 block text-sm font-medium text-texto-tenue">
                  Motivo del bloqueo (obligatorio)
                </label>
                <input
                  type="text"
                  value={motivoBloqueo}
                  onChange={(e) => setMotivoBloqueo(e.target.value)}
                  className="w-full rounded-md border border-borde bg-panel px-3 py-2 text-sm text-texto outline-none focus:border-acento"
                  autoFocus
                />
              </div>
            )}

            {error && <p className="mx-6 mb-4 text-sm text-error">{error}</p>}

            <footer className="flex justify-end gap-3 border-t border-borde px-6 py-4">
              {accionBloqueo && (
                <button
                  onClick={() => {
                    setAccionBloqueo(false);
                    setMotivoBloqueo("");
                  }}
                  className="rounded-md border border-borde px-4 py-2 text-sm text-texto-tenue hover:text-texto"
                >
                  Cancelar
                </button>
              )}
              <button
                onClick={alternarBloqueo}
                disabled={procesando}
                className={`rounded-md px-4 py-2 text-sm font-semibold transition-opacity hover:opacity-90 disabled:opacity-50 ${
                  perfil.bloqueado
                    ? "bg-acento text-fondo"
                    : "border border-error text-error hover:bg-error/10"
                }`}
              >
                {procesando
                  ? "Procesando…"
                  : perfil.bloqueado
                  ? "Desbloquear acceso"
                  : "Bloquear acceso"}
              </button>
            </footer>
          </>
        )}
      </div>
    </div>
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
