import { useEffect, useState } from "react";
import { crearMaterial, actualizarMaterial, eliminarMaterial } from "../api/material";

const ESTADO_INICIAL = {
  nombre: "",
  referencia_interna: "",
  categoria: "",
  unidad_medida: "Unidades",
  cantidad_real: "0",
  cantidad_pronosticada: "0",
  precio_venta: "",
  coste: "",
  favorito: false,
};

export default function FormularioMaterial({ material, categorias, onCerrar, onGuardado }) {
  const esEdicion = Boolean(material);
  const [form, setForm] = useState(ESTADO_INICIAL);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  const [erroresCampo, setErroresCampo] = useState({});
  const [confirmandoBorrado, setConfirmandoBorrado] = useState(false);

  useEffect(() => {
    if (material) {
      setForm({
        nombre: material.nombre || "",
        referencia_interna: material.referencia_interna || "",
        categoria: material.categoria || "",
        unidad_medida: material.unidad_medida || "Unidades",
        cantidad_real: String(material.cantidad_real ?? "0"),
        cantidad_pronosticada: String(material.cantidad_pronosticada ?? "0"),
        precio_venta: material.precio_venta ?? "",
        coste: material.coste ?? "",
        favorito: Boolean(material.favorito),
      });
    }
  }, [material]);

  useEffect(() => {
    function onKey(e) {
      if (e.key === "Escape") onCerrar();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCerrar]);

  function actualizar(campo, valor) {
    setForm((f) => ({ ...f, [campo]: valor }));
  }

  async function guardar(e) {
    e.preventDefault();
    setError(null);
    setErroresCampo({});
    if (!form.nombre.trim()) {
      setErroresCampo({ nombre: "El nombre es obligatorio." });
      return;
    }

    const payload = {
      nombre: form.nombre.trim(),
      referencia_interna: form.referencia_interna.trim(),
      categoria: form.categoria || null,
      unidad_medida: form.unidad_medida.trim() || "Unidades",
      cantidad_real: form.cantidad_real || "0",
      cantidad_pronosticada: form.cantidad_pronosticada || "0",
      precio_venta: form.precio_venta || null,
      coste: form.coste || null,
      favorito: form.favorito,
    };

    setGuardando(true);
    try {
      if (esEdicion) await actualizarMaterial(material.id, payload);
      else await crearMaterial(payload);
      onGuardado?.();
    } catch (err) {
      const datos = err.response?.data;
      if (datos && typeof datos === "object" && !datos.detail) setErroresCampo(datos);
      else setError(datos?.detail || "No se ha podido guardar.");
    } finally {
      setGuardando(false);
    }
  }

  async function borrar() {
    setGuardando(true);
    try {
      await eliminarMaterial(material.id);
      onGuardado?.();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido eliminar.");
      setGuardando(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 sm:p-8" onClick={onCerrar}>
      <form onSubmit={guardar} className="w-full max-w-xl rounded-xl border border-borde bg-panel shadow-xl" onClick={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-borde px-6 py-4">
          <h2 className="text-lg font-semibold text-texto">{esEdicion ? "Editar material" : "Nuevo material"}</h2>
          <button type="button" onClick={onCerrar} className="rounded-md p-1 text-texto-tenue hover:bg-panel-alt hover:text-texto" aria-label="Cerrar">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" /></svg>
          </button>
        </header>

        <div className="flex flex-col gap-4 px-6 py-5">
          <Campo etiqueta="Nombre" error={erroresCampo.nombre}>
            <input type="text" value={form.nombre} onChange={(e) => actualizar("nombre", e.target.value)} autoFocus
              className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
          </Campo>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Referencia interna" error={erroresCampo.referencia_interna}>
              <input type="text" value={form.referencia_interna} onChange={(e) => actualizar("referencia_interna", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
            <Campo etiqueta="Categoría">
              <select value={form.categoria} onChange={(e) => actualizar("categoria", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento">
                <option value="">Sin categoría</option>
                {categorias.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
              </select>
            </Campo>
          </div>

          <div className="grid grid-cols-3 gap-4">
            <Campo etiqueta="Stock real">
              <input type="number" step="0.01" min="0" value={form.cantidad_real} onChange={(e) => actualizar("cantidad_real", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
            <Campo etiqueta="Pronosticado">
              <input type="number" step="0.01" min="0" value={form.cantidad_pronosticada} onChange={(e) => actualizar("cantidad_pronosticada", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
            <Campo etiqueta="Unidad">
              <input type="text" value={form.unidad_medida} onChange={(e) => actualizar("unidad_medida", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Coste (€)">
              <input type="number" step="0.01" min="0" value={form.coste} onChange={(e) => actualizar("coste", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
            <Campo etiqueta="Precio de venta (€)">
              <input type="number" step="0.01" min="0" value={form.precio_venta} onChange={(e) => actualizar("precio_venta", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento" />
            </Campo>
          </div>

          <label className="flex items-center gap-2 text-sm text-texto">
            <input type="checkbox" checked={form.favorito} onChange={(e) => actualizar("favorito", e.target.checked)}
              className="h-4 w-4 rounded border-borde bg-panel-alt accent-acento" />
            Marcar como favorito
          </label>

          {error && <p className="text-sm text-error">{error}</p>}

          {confirmandoBorrado && (
            <div className="rounded-md border border-error/40 bg-error/10 p-4">
              <p className="mb-3 text-sm text-texto">¿Eliminar este material? Si tiene historial de uso en eventos, se desactivará en lugar de borrarse.</p>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setConfirmandoBorrado(false)} className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue hover:text-texto">Cancelar</button>
                <button type="button" onClick={borrar} disabled={guardando} className="rounded-md bg-error px-3 py-1.5 text-sm font-semibold text-fondo hover:opacity-90 disabled:opacity-50">Sí, eliminar</button>
              </div>
            </div>
          )}
        </div>

        <footer className="flex items-center justify-between border-t border-borde px-6 py-4">
          <div>
            {esEdicion && !confirmandoBorrado && (
              <button type="button" onClick={() => setConfirmandoBorrado(true)} className="text-sm text-texto-tenue transition-colors hover:text-error">
                Eliminar
              </button>
            )}
          </div>
          <div className="flex gap-3">
            <button type="button" onClick={onCerrar} className="rounded-md border border-borde px-4 py-2 text-sm text-texto-tenue hover:bg-panel-alt hover:text-texto">Cancelar</button>
            <button type="submit" disabled={guardando} className="rounded-md bg-acento px-4 py-2 text-sm font-semibold text-fondo hover:opacity-90 disabled:opacity-50">
              {guardando ? "Guardando…" : esEdicion ? "Guardar" : "Crear"}
            </button>
          </div>
        </footer>
      </form>
    </div>
  );
}

function Campo({ etiqueta, error, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-sm font-medium text-texto-tenue">{etiqueta}</label>
      {children}
      {error && <p className="text-xs text-error">{Array.isArray(error) ? error[0] : error}</p>}
    </div>
  );
}
