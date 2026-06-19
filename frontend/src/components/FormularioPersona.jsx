import { useEffect, useState } from "react";
import {
  crearUsuario,
  actualizarPerfil,
  TIPOS_TRABAJADOR,
  ROLES_SISTEMA,
  TIPOS_JORNADA,
} from "../api/personal";

const ESTADO_INICIAL = {
  username: "",
  email: "",
  password: "",
  nombre: "",
  apellidos: "",
  dni_nie: "",
  telefono: "",
  direccion: "",
  tipo: "interno",
  rol: "trabajador",
  fecha_alta: new Date().toISOString().slice(0, 10),
  tipo_jornada: "completa",
};

export default function FormularioPersona({ perfil, onCerrar, onGuardado }) {
  const esEdicion = Boolean(perfil);
  const [form, setForm] = useState(ESTADO_INICIAL);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState(null);
  const [erroresCampo, setErroresCampo] = useState({});

  useEffect(() => {
    if (perfil) {
      setForm({
        ...ESTADO_INICIAL,
        nombre: perfil.nombre || "",
        apellidos: perfil.apellidos || "",
        dni_nie: perfil.dni_nie || "",
        telefono: perfil.telefono || "",
        direccion: perfil.direccion || "",
        tipo: perfil.tipo || "interno",
        rol: perfil.rol || "trabajador",
        fecha_alta: perfil.fecha_alta || ESTADO_INICIAL.fecha_alta,
        tipo_jornada: perfil.tipo_jornada || "completa",
      });
    }
  }, [perfil]);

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

    const fallos = {};
    if (!form.nombre.trim()) fallos.nombre = "Obligatorio.";
    if (!form.apellidos.trim()) fallos.apellidos = "Obligatorio.";
    if (!form.dni_nie.trim()) fallos.dni_nie = "Obligatorio.";
    if (!esEdicion) {
      if (!form.username.trim()) fallos.username = "Obligatorio.";
      if (!form.email.trim()) fallos.email = "Obligatorio.";
      if (form.password.length < 8) fallos.password = "Mínimo 8 caracteres.";
    }
    if (Object.keys(fallos).length) {
      setErroresCampo(fallos);
      return;
    }

    setGuardando(true);
    try {
      if (esEdicion) {
        await actualizarPerfil(perfil.id, {
          nombre: form.nombre.trim(),
          apellidos: form.apellidos.trim(),
          dni_nie: form.dni_nie.trim(),
          telefono: form.telefono.trim(),
          direccion: form.direccion.trim(),
          tipo: form.tipo,
          rol: form.rol,
          tipo_jornada: form.tipo_jornada,
        });
      } else {
        await crearUsuario({
          username: form.username.trim(),
          email: form.email.trim(),
          password: form.password,
          nombre: form.nombre.trim(),
          apellidos: form.apellidos.trim(),
          dni_nie: form.dni_nie.trim(),
          telefono: form.telefono.trim(),
          direccion: form.direccion.trim(),
          tipo: form.tipo,
          rol: form.rol,
          fecha_alta: form.fecha_alta,
          tipo_jornada: form.tipo_jornada,
        });
      }
      onGuardado?.();
    } catch (err) {
      const datos = err.response?.data;
      if (datos && typeof datos === "object" && !datos.detail) {
        setErroresCampo(datos);
      } else {
        setError(datos?.detail || "No se ha podido guardar.");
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
            {esEdicion ? "Editar trabajador" : "Alta de trabajador"}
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
          {!esEdicion && (
            <div className="rounded-md border border-borde bg-panel-alt/50 p-4">
              <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-texto-tenue">
                Acceso al sistema
              </p>
              <div className="grid grid-cols-3 gap-4">
                <Campo etiqueta="Usuario" error={erroresCampo.username}>
                  <Input valor={form.username} onChange={(v) => actualizar("username", v)} />
                </Campo>
                <Campo etiqueta="Email" error={erroresCampo.email}>
                  <Input tipo="email" valor={form.email} onChange={(v) => actualizar("email", v)} />
                </Campo>
                <Campo etiqueta="Contraseña" error={erroresCampo.password}>
                  <Input tipo="password" valor={form.password} onChange={(v) => actualizar("password", v)} />
                </Campo>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Nombre" error={erroresCampo.nombre}>
              <Input valor={form.nombre} onChange={(v) => actualizar("nombre", v)} />
            </Campo>
            <Campo etiqueta="Apellidos" error={erroresCampo.apellidos}>
              <Input valor={form.apellidos} onChange={(v) => actualizar("apellidos", v)} />
            </Campo>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="DNI/NIE" error={erroresCampo.dni_nie}>
              <Input valor={form.dni_nie} onChange={(v) => actualizar("dni_nie", v)} />
            </Campo>
            <Campo etiqueta="Teléfono">
              <Input valor={form.telefono} onChange={(v) => actualizar("telefono", v)} />
            </Campo>
          </div>

          <Campo etiqueta="Dirección">
            <Input valor={form.direccion} onChange={(v) => actualizar("direccion", v)} />
          </Campo>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Tipo">
              <Selector valor={form.tipo} onChange={(v) => actualizar("tipo", v)} opciones={TIPOS_TRABAJADOR} />
            </Campo>
            <Campo etiqueta="Rol">
              <Selector valor={form.rol} onChange={(v) => actualizar("rol", v)} opciones={ROLES_SISTEMA} />
            </Campo>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Campo etiqueta="Tipo de jornada">
              <Selector valor={form.tipo_jornada} onChange={(v) => actualizar("tipo_jornada", v)} opciones={TIPOS_JORNADA} />
            </Campo>
            {!esEdicion && (
              <Campo etiqueta="Fecha de alta">
                <Input tipo="date" valor={form.fecha_alta} onChange={(v) => actualizar("fecha_alta", v)} />
              </Campo>
            )}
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
            {guardando ? "Guardando…" : esEdicion ? "Guardar cambios" : "Crear trabajador"}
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
      {error && <p className="text-xs text-error">{Array.isArray(error) ? error[0] : error}</p>}
    </div>
  );
}

function Input({ tipo = "text", valor, onChange }) {
  return (
    <input
      type={tipo}
      value={valor}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
    />
  );
}

function Selector({ valor, onChange, opciones }) {
  return (
    <select
      value={valor}
      onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento"
    >
      {Object.entries(opciones).map(([clave, texto]) => (
        <option key={clave} value={clave}>
          {texto}
        </option>
      ))}
    </select>
  );
}
