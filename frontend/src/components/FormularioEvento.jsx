import { useEffect, useState } from "react";
import { crearEvento, actualizarEvento } from "../api/eventos";
import { listarGeozonas, listarProyectos, listarPerfiles } from "../api/catalogos";

// Convierte un ISO datetime del backend a formato datetime-local
// ("YYYY-MM-DDTHH:mm") respetando la hora local del navegador.
function isoALocal(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const offset = d.getTimezoneOffset();
  const local = new Date(d.getTime() - offset * 60000);
  return local.toISOString().slice(0, 16);
}

// Convierte el valor de un input datetime-local a ISO con zona.
function localAIso(valorLocal) {
  if (!valorLocal) return null;
  return new Date(valorLocal).toISOString();
}

const ESTADO_INICIAL = {
  titulo: "",
  descripcion: "",
  fecha_inicio: "",
  fecha_fin: "",
  ubicacion: "",
  geozona: "",
  proyecto: "",
  encargado: "",
  presupuesto_estimado: "",
};

export default function FormularioEvento({ evento, fechaInicial, onCerrar, onGuardado }) {
  const esEdicion = Boolean(evento);
  const [form, setForm] = useState(ESTADO_INICIAL);
  const [geozonas, setGeozonas] = useState([]);
  const [proyectos, setProyectos] = useState([]);
  const [perfiles, setPerfiles] = useState([]);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  const [erroresCampo, setErroresCampo] = useState({});

  useEffect(() => {
    Promise.all([listarGeozonas(), listarProyectos(), listarPerfiles()])
      .then(([gz, pr, pf]) => {
        setGeozonas(gz);
        setProyectos(pr);
        setPerfiles(pf.filter((p) => p.tipo === "interno"));
      })
      .catch(() => setError("No se han podido cargar los catálogos."));
  }, []);

  useEffect(() => {
    if (evento) {
      setForm({
        titulo: evento.titulo || "",
        descripcion: evento.descripcion || "",
        fecha_inicio: isoALocal(evento.fecha_inicio),
        fecha_fin: isoALocal(evento.fecha_fin),
        ubicacion: evento.ubicacion || "",
        geozona: evento.geozona || "",
        proyecto: evento.proyecto || "",
        encargado: evento.encargado || "",
        presupuesto_estimado: evento.presupuesto_estimado || "",
      });
    } else if (fechaInicial) {
      // Al crear desde un día del calendario: prerrellenar fechas a las
      // 9:00–14:00 de ese día como punto de partida razonable.
      const base = new Date(fechaInicial);
      const inicio = new Date(base);
      inicio.setHours(9, 0, 0, 0);
      const fin = new Date(base);
      fin.setHours(14, 0, 0, 0);
      setForm({ ...ESTADO_INICIAL, fecha_inicio: isoALocal(inicio.toISOString()), fecha_fin: isoALocal(fin.toISOString()) });
    }
  }, [evento, fechaInicial]);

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

    if (!form.titulo.trim()) {
      setErroresCampo({ titulo: "El título es obligatorio." });
      return;
    }
    if (!form.fecha_inicio || !form.fecha_fin) {
      setErroresCampo({ fecha_fin: "Indica fecha de inicio y fin." });
      return;
    }
    if (new Date(form.fecha_fin) <= new Date(form.fecha_inicio)) {
      setErroresCampo({ fecha_fin: "La fecha de fin debe ser posterior a la de inicio." });
      return;
    }

    const payload = {
      titulo: form.titulo.trim(),
      descripcion: form.descripcion.trim(),
      fecha_inicio: localAIso(form.fecha_inicio),
      fecha_fin: localAIso(form.fecha_fin),
      ubicacion: form.ubicacion.trim(),
      geozona: form.geozona || null,
      proyecto: form.proyecto || null,
      encargado: form.encargado || null,
      presupuesto_estimado: form.presupuesto_estimado || null,
    };

    setGuardando(true);
    try {
      const guardado = esEdicion
        ? await actualizarEvento(evento.id, payload)
        : await crearEvento(payload);
      onGuardado?.(guardado);
    } catch (err) {
      const datos = err.response?.data;
      if (datos && typeof datos === "object" && !datos.detail) {
        setErroresCampo(datos);
      } else {
        setError(datos?.detail || "No se ha podido guardar el evento.");
      }
    } finally {
      setGuardando(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4 sm:p-8"
      onClick={onCerrar}
    >
      <form
        onSubmit={guardar}
        className="w-full max-w-2xl rounded-xl border border-borde bg-panel shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between border-b border-borde px-6 py-4">
          <h2 className="text-lg font-semibold text-texto">
            {esEdicion ? "Editar evento" : "Nuevo evento"}
          </h2>
          <button
            type="button"
            onClick={onCerrar}
            className="rounded-md p-1 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
            aria-label="Cerrar"
          >
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
            </svg>
          </button>
        </header>

        <div className="flex flex-col gap-4 px-6 py-5">
          <Campo etiqueta="Título" error={erroresCampo.titulo}>
            <input
              type="text"
              value={form.titulo}
              onChange={(e) => actualizar("titulo", e.target.value)}
              className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              autoFocus
            />
          </Campo>

          <Campo etiqueta="Descripción">
            <textarea
              value={form.descripcion}
              onChange={(e) => actualizar("descripcion", e.target.value)}
              rows={2}
              className="w-full resize-none rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
            />
          </Campo>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Inicio" error={erroresCampo.fecha_inicio}>
              <input
                type="datetime-local"
                value={form.fecha_inicio}
                onChange={(e) => actualizar("fecha_inicio", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              />
            </Campo>
            <Campo etiqueta="Fin" error={erroresCampo.fecha_fin}>
              <input
                type="datetime-local"
                value={form.fecha_fin}
                onChange={(e) => actualizar("fecha_fin", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              />
            </Campo>
          </div>

          <Campo etiqueta="Ubicación">
            <input
              type="text"
              value={form.ubicacion}
              onChange={(e) => actualizar("ubicacion", e.target.value)}
              className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
            />
          </Campo>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Geozona">
              <Selector
                valor={form.geozona}
                onChange={(v) => actualizar("geozona", v)}
                opciones={geozonas.map((g) => ({ valor: g.id, texto: g.nombre }))}
                vacio="Sin geozona"
              />
            </Campo>
            <Campo etiqueta="Proyecto">
              <Selector
                valor={form.proyecto}
                onChange={(v) => actualizar("proyecto", v)}
                opciones={proyectos.map((p) => ({ valor: p.id, texto: p.nombre }))}
                vacio="Sin proyecto"
              />
            </Campo>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Encargado (jefe técnico)">
              <Selector
                valor={form.encargado}
                onChange={(v) => actualizar("encargado", v)}
                opciones={perfiles.map((p) => ({ valor: p.id, texto: `${p.nombre} ${p.apellidos}` }))}
                vacio="Sin asignar"
              />
            </Campo>
            <Campo etiqueta="Presupuesto estimado (€)">
              <input
                type="number"
                step="0.01"
                min="0"
                value={form.presupuesto_estimado}
                onChange={(e) => actualizar("presupuesto_estimado", e.target.value)}
                className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
              />
            </Campo>
          </div>

          {error && <p className="text-sm text-error">{error}</p>}
        </div>

        <footer className="flex justify-end gap-3 border-t border-borde px-6 py-4">
          <button
            type="button"
            onClick={onCerrar}
            className="rounded-md border border-borde px-4 py-2 text-sm text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={guardando}
            className="rounded-md bg-acento px-4 py-2 text-sm font-semibold text-fondo transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {guardando ? "Guardando…" : esEdicion ? "Guardar cambios" : "Crear evento"}
          </button>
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
      {error && <p className="text-xs text-error">{error}</p>}
    </div>
  );
}

function Selector({ valor, onChange, opciones, vacio }) {
  return (
    <select
      value={valor}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
    >
      <option value="">{vacio}</option>
      {opciones.map((o) => (
        <option key={o.valor} value={o.valor}>
          {o.texto}
        </option>
      ))}
    </select>
  );
}
