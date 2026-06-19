import { useEffect, useMemo, useRef, useState } from "react";
import {
  listarMaterial,
  listarCategoriasMaterial,
  importarMaterial,
} from "../api/material";
import FormularioMaterial from "../components/FormularioMaterial";

export default function Material() {
  const [material, setMaterial] = useState([]);
  const [categorias, setCategorias] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [busqueda, setBusqueda] = useState("");
  const [filtroCategoria, setFiltroCategoria] = useState("");
  const [filtroActivo, setFiltroActivo] = useState("true");
  const [formulario, setFormulario] = useState(null);
  const [importando, setImportando] = useState(false);
  const [resultadoImport, setResultadoImport] = useState(null);
  const inputArchivo = useRef(null);
  const [modoImport, setModoImport] = useState("actualizar");

  async function cargar() {
    setCargando(true);
    setError(null);
    try {
      const datos = await listarMaterial({
        categoria: filtroCategoria || undefined,
        activo: filtroActivo,
      });
      setMaterial(datos);
    } catch {
      setError("No se ha podido cargar el inventario.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    listarCategoriasMaterial().then(setCategorias).catch(() => {});
  }, []);

  useEffect(() => {
    cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtroCategoria, filtroActivo]);

  const materialFiltrado = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    if (!q) return material;
    return material.filter((m) =>
      `${m.nombre} ${m.referencia_interna}`.toLowerCase().includes(q)
    );
  }, [material, busqueda]);

  async function manejarImportacion(e) {
    const archivo = e.target.files?.[0];
    if (!archivo) return;
    setImportando(true);
    setResultadoImport(null);
    setError(null);
    try {
      const resultado = await importarMaterial(archivo, modoImport);
      setResultadoImport(resultado);
      await cargar();
    } catch (err) {
      setError(err.response?.data?.detail || "No se ha podido importar el archivo.");
    } finally {
      setImportando(false);
      if (inputArchivo.current) inputArchivo.current.value = "";
    }
  }

  return (
    <div className="flex h-full flex-col px-6 py-6">
      <header className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-xl font-semibold text-texto">Material</h1>
        <div className="flex items-center gap-2">
          <select
            value={modoImport}
            onChange={(e) => setModoImport(e.target.value)}
            className="rounded-md border border-borde bg-panel-alt px-2 py-1.5 text-xs text-texto outline-none focus:border-acento"
            title="Modo de importación"
          >
            <option value="actualizar">Importar: añadir/actualizar</option>
            <option value="reemplazar">Importar: reemplazar todo</option>
          </select>
          <input
            ref={inputArchivo}
            type="file"
            accept=".csv,.xlsx,.xls"
            onChange={manejarImportacion}
            className="hidden"
          />
          <button
            onClick={() => inputArchivo.current?.click()}
            disabled={importando}
            className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto disabled:opacity-50"
          >
            {importando ? "Importando…" : "Importar CSV/Excel"}
          </button>
          <button
            onClick={() => setFormulario({})}
            className="flex items-center gap-1.5 rounded-md bg-acento px-3 py-1.5 text-sm font-semibold text-fondo transition-opacity hover:opacity-90"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5">
              <path d="M12 5v14M5 12h14" strokeLinecap="round" />
            </svg>
            Nuevo material
          </button>
        </div>
      </header>

      {resultadoImport && (
        <div className="mb-4 rounded-md bg-acento/10 px-4 py-3 text-sm text-texto">
          Importación completada: {resultadoImport.creados?.length || 0} creados,{" "}
          {resultadoImport.actualizados?.length || 0} actualizados
          {resultadoImport.desactivados?.length ? `, ${resultadoImport.desactivados.length} desactivados` : ""}
          {resultadoImport.errores?.length ? (
            <span className="text-error"> · {resultadoImport.errores.length} con error</span>
          ) : null}
          .
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="search"
          placeholder="Buscar por nombre o referencia…"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          className="min-w-[16rem] flex-1 rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
        />
        <select
          value={filtroCategoria}
          onChange={(e) => setFiltroCategoria(e.target.value)}
          className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
        >
          <option value="">Todas las categorías</option>
          {categorias.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nombre}
            </option>
          ))}
        </select>
        <select
          value={filtroActivo}
          onChange={(e) => setFiltroActivo(e.target.value)}
          className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
        >
          <option value="true">Activos</option>
          <option value="false">Inactivos</option>
          <option value="">Todos</option>
        </select>
      </div>

      {error && <p className="mb-4 rounded-md bg-error/10 px-4 py-3 text-sm text-error">{error}</p>}

      <div className="flex-1 overflow-auto rounded-xl border border-borde bg-panel">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel-alt text-left text-xs uppercase tracking-wide text-texto-tenue">
            <tr>
              <th className="px-4 py-3 font-medium">Material</th>
              <th className="px-4 py-3 font-medium">Referencia</th>
              <th className="px-4 py-3 font-medium">Categoría</th>
              <th className="px-4 py-3 text-right font-medium">Stock real</th>
              <th className="px-4 py-3 text-right font-medium">Disponible ahora</th>
            </tr>
          </thead>
          <tbody>
            {cargando ? (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-texto-tenue">Cargando…</td></tr>
            ) : materialFiltrado.length === 0 ? (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-texto-tenue">No hay material que coincida.</td></tr>
            ) : (
              materialFiltrado.map((m) => (
                <tr
                  key={m.id}
                  onClick={() => setFormulario({ material: m })}
                  className={`cursor-pointer border-t border-borde transition-colors hover:bg-panel-alt ${
                    !m.activo ? "opacity-50" : ""
                  }`}
                >
                  <td className="px-4 py-3">
                    <span className="text-texto">{m.nombre}</span>
                    {m.favorito && <span className="ml-2 text-aviso">★</span>}
                  </td>
                  <td className="px-4 py-3 text-texto-tenue">{m.referencia_interna || "—"}</td>
                  <td className="px-4 py-3 text-texto-tenue">{m.categoria_nombre || "—"}</td>
                  <td className="px-4 py-3 text-right text-texto">
                    {Number(m.cantidad_real)} <span className="text-texto-tenue">{m.unidad_medida}</span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <span className={Number(m.cantidad_disponible_ahora) <= 0 ? "text-error" : "text-acento"}>
                      {Number(m.cantidad_disponible_ahora)}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-xs text-texto-tenue">
        {materialFiltrado.length} {materialFiltrado.length === 1 ? "artículo" : "artículos"}
      </p>

      {formulario && (
        <FormularioMaterial
          material={formulario.material}
          categorias={categorias}
          onCerrar={() => setFormulario(null)}
          onGuardado={() => {
            setFormulario(null);
            cargar();
          }}
        />
      )}
    </div>
  );
}
