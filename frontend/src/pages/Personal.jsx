import { useEffect, useMemo, useState } from "react";
import {
  listarPersonal,
  TIPOS_TRABAJADOR,
  ROLES_SISTEMA,
} from "../api/personal";
import FichaPersona from "../components/FichaPersona";
import FormularioPersona from "../components/FormularioPersona";

export default function Personal() {
  const [personal, setPersonal] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [busqueda, setBusqueda] = useState("");
  const [filtroTipo, setFiltroTipo] = useState("");
  const [filtroRol, setFiltroRol] = useState("");
  const [filtroBloqueado, setFiltroBloqueado] = useState("");
  const [personaAbierta, setPersonaAbierta] = useState(null);
  const [formulario, setFormulario] = useState(null);

  async function cargar() {
    setCargando(true);
    setError(null);
    try {
      const datos = await listarPersonal({
        tipo: filtroTipo || undefined,
        rol: filtroRol || undefined,
        bloqueado: filtroBloqueado,
      });
      setPersonal(datos);
    } catch {
      setError("No se ha podido cargar el personal.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtroTipo, filtroRol, filtroBloqueado]);

  const personalFiltrado = useMemo(() => {
    const q = busqueda.trim().toLowerCase();
    if (!q) return personal;
    return personal.filter((p) =>
      `${p.nombre} ${p.apellidos} ${p.dni_nie} ${p.email}`.toLowerCase().includes(q)
    );
  }, [personal, busqueda]);

  return (
    <div className="flex h-full flex-col px-6 py-6">
      <header className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-xl font-semibold text-texto">Personal</h1>
        <button
          onClick={() => setFormulario({})}
          className="flex items-center gap-1.5 rounded-md bg-acento px-3 py-1.5 text-sm font-semibold text-fondo transition-opacity hover:opacity-90"
        >
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5">
            <path d="M12 5v14M5 12h14" strokeLinecap="round" />
          </svg>
          Alta de trabajador
        </button>
      </header>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="search"
          placeholder="Buscar por nombre, DNI o email…"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          className="min-w-[16rem] flex-1 rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
        />
        <Filtro valor={filtroTipo} onChange={setFiltroTipo} vacio="Todos los tipos" opciones={TIPOS_TRABAJADOR} />
        <Filtro valor={filtroRol} onChange={setFiltroRol} vacio="Todos los roles" opciones={ROLES_SISTEMA} />
        <Filtro
          valor={filtroBloqueado}
          onChange={setFiltroBloqueado}
          vacio="Todos los estados"
          opciones={{ false: "Activos", true: "Bloqueados" }}
        />
      </div>

      {error && <p className="mb-4 rounded-md bg-error/10 px-4 py-3 text-sm text-error">{error}</p>}

      <div className="flex-1 overflow-auto rounded-xl border border-borde bg-panel">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-panel-alt text-left text-xs uppercase tracking-wide text-texto-tenue">
            <tr>
              <th className="px-4 py-3 font-medium">Nombre</th>
              <th className="px-4 py-3 font-medium">DNI/NIE</th>
              <th className="px-4 py-3 font-medium">Tipo</th>
              <th className="px-4 py-3 font-medium">Rol</th>
              <th className="px-4 py-3 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody>
            {cargando ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-texto-tenue">
                  Cargando…
                </td>
              </tr>
            ) : personalFiltrado.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-texto-tenue">
                  No hay personal que coincida.
                </td>
              </tr>
            ) : (
              personalFiltrado.map((p) => (
                <tr
                  key={p.id}
                  onClick={() => setPersonaAbierta(p.id)}
                  className="cursor-pointer border-t border-borde transition-colors hover:bg-panel-alt"
                >
                  <td className="px-4 py-3">
                    <p className="text-texto">{p.nombre} {p.apellidos}</p>
                    <p className="text-xs text-texto-tenue">{p.email}</p>
                  </td>
                  <td className="px-4 py-3 text-texto-tenue">{p.dni_nie}</td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-panel-alt px-2 py-0.5 text-xs text-texto-tenue">
                      {TIPOS_TRABAJADOR[p.tipo] || p.tipo}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-texto-tenue">{ROLES_SISTEMA[p.rol] || p.rol}</td>
                  <td className="px-4 py-3">
                    {p.bloqueado ? (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-error/15 px-2 py-0.5 text-xs text-error">
                        <span className="h-1.5 w-1.5 rounded-full bg-error" />
                        Bloqueado
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-acento/15 px-2 py-0.5 text-xs text-acento">
                        <span className="h-1.5 w-1.5 rounded-full bg-acento" />
                        Activo
                      </span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-xs text-texto-tenue">
        {personalFiltrado.length} {personalFiltrado.length === 1 ? "persona" : "personas"}
      </p>

      {personaAbierta && (
        <FichaPersona
          perfilId={personaAbierta}
          onCerrar={() => setPersonaAbierta(null)}
          onCambio={cargar}
          onEditar={(perfil) => {
            setPersonaAbierta(null);
            setFormulario({ perfil });
          }}
        />
      )}

      {formulario && (
        <FormularioPersona
          perfil={formulario.perfil}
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

function Filtro({ valor, onChange, vacio, opciones }) {
  return (
    <select
      value={valor}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
    >
      <option value="">{vacio}</option>
      {Object.entries(opciones).map(([clave, texto]) => (
        <option key={clave} value={clave}>
          {texto}
        </option>
      ))}
    </select>
  );
}
