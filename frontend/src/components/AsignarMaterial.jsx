import { useEffect, useState } from "react";
import {
  listarMaterial,
  listarProveedoresAlquiler,
  asignarMaterialAEvento,
} from "../api/material";

export default function AsignarMaterial({ eventoId, onAsignado }) {
  const [material, setMaterial] = useState([]);
  const [proveedores, setProveedores] = useState([]);
  const [materialSel, setMaterialSel] = useState("");
  const [cantidad, setCantidad] = useState("1");
  const [error, setError] = useState(null);
  const [enviando, setEnviando] = useState(false);
  // Cuando hay déficit, el backend pide confirmación de alquiler:
  const [confirmacion, setConfirmacion] = useState(null);
  const [proveedorElegido, setProveedorElegido] = useState("");
  const [costeAlquiler, setCosteAlquiler] = useState("");

  useEffect(() => {
    listarMaterial({ activo: "true" }).then(setMaterial).catch(() => {});
    listarProveedoresAlquiler().then(setProveedores).catch(() => {});
  }, []);

  function reset() {
    setConfirmacion(null);
    setProveedorElegido("");
    setCosteAlquiler("");
    setCantidad("1");
    setMaterialSel("");
  }

  async function intentarAsignar(confirmarAlquiler = false) {
    if (!materialSel || !cantidad) return;
    setEnviando(true);
    setError(null);
    try {
      const payload = {
        material: Number(materialSel),
        cantidad,
        confirmar_con_alquiler: confirmarAlquiler,
      };
      if (confirmarAlquiler) {
        if (proveedorElegido) payload.proveedor_alquiler = Number(proveedorElegido);
        if (costeAlquiler) payload.coste_alquiler = costeAlquiler;
      }
      const resultado = await asignarMaterialAEvento(eventoId, payload);

      // Si el backend pide confirmación, hay déficit de stock.
      if (resultado.requiere_confirmacion) {
        setConfirmacion(resultado);
        if (resultado.proveedor_sugerido?.proveedor) {
          setProveedorElegido(String(resultado.proveedor_sugerido.proveedor));
        }
        return;
      }

      // Asignación completada
      onAsignado?.();
      reset();
    } catch (err) {
      const datos = err.response?.data;
      setError(
        datos?.detail ||
          (datos && typeof datos === "object" ? Object.values(datos).flat().join(" ") : null) ||
          "No se ha podido asignar el material."
      );
    } finally {
      setEnviando(false);
    }
  }

  const matSel = material.find((m) => String(m.id) === String(materialSel));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex gap-2">
        <select
          value={materialSel}
          onChange={(e) => {
            setMaterialSel(e.target.value);
            setConfirmacion(null);
          }}
          className="min-w-0 flex-1 rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
        >
          <option value="">Elige material…</option>
          {material.map((m) => (
            <option key={m.id} value={m.id}>
              {m.nombre} ({Number(m.cantidad_disponible_ahora)} {m.unidad_medida} disp.)
            </option>
          ))}
        </select>
        <input
          type="number"
          step="0.01"
          min="0.01"
          value={cantidad}
          onChange={(e) => {
            setCantidad(e.target.value);
            setConfirmacion(null);
          }}
          className="w-24 rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
        />
        {!confirmacion && (
          <button
            onClick={() => intentarAsignar(false)}
            disabled={enviando || !materialSel}
            className="shrink-0 rounded-md bg-acento px-3 py-2 text-sm font-semibold text-fondo transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            {enviando ? "…" : "Añadir"}
          </button>
        )}
      </div>

      {error && <p className="text-sm text-error">{error}</p>}

      {confirmacion && (
        <div className="rounded-md border border-aviso/40 bg-aviso/10 p-4">
          <p className="text-sm text-texto">{confirmacion.detail}</p>

          <div className="mt-3 flex flex-col gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-texto-tenue">
                Proveedor de alquiler
                {confirmacion.proveedor_sugerido && (
                  <span className="ml-1 text-acento">
                    (sugerido: {confirmacion.proveedor_sugerido.proveedor_nombre})
                  </span>
                )}
              </label>
              <select
                value={proveedorElegido}
                onChange={(e) => setProveedorElegido(e.target.value)}
                className="w-full rounded-md border border-borde bg-panel px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              >
                <option value="">Sin especificar</option>
                {proveedores.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nombre}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium text-texto-tenue">Coste del alquiler (€, opcional)</label>
              <input
                type="number"
                step="0.01"
                min="0"
                value={costeAlquiler}
                onChange={(e) => setCosteAlquiler(e.target.value)}
                className="w-full rounded-md border border-borde bg-panel px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              />
            </div>

            <div className="flex justify-end gap-2">
              <button
                onClick={reset}
                className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue hover:text-texto"
              >
                Cancelar
              </button>
              <button
                onClick={() => intentarAsignar(true)}
                disabled={enviando}
                className="rounded-md bg-aviso px-3 py-1.5 text-sm font-semibold text-fondo hover:opacity-90 disabled:opacity-50"
              >
                {enviando ? "Asignando…" : "Confirmar con alquiler"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
