import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const enlaces = [
  { to: "/calendario", etiqueta: "Calendario", icono: IconoCalendario },
  { to: "/personal", etiqueta: "Personal", icono: IconoPersonal },
  { to: "/material", etiqueta: "Material", icono: IconoMaterial },
  { to: "/irregularidades", etiqueta: "Irregularidades", icono: IconoAviso },
  { to: "/fichaje", etiqueta: "Fichaje", icono: IconoReloj },
];

export default function Layout() {
  const { perfil, logout } = useAuth();

  return (
    <div className="flex min-h-screen bg-fondo text-texto">
      <aside className="flex w-60 flex-col border-r border-borde bg-panel px-4 py-6">
        <div className="mb-8 flex items-center gap-2 px-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-acento text-sm font-bold text-fondo">
            P
          </span>
          <span className="text-sm font-semibold tracking-wide text-texto">
            Producción
          </span>
        </div>

        <nav className="flex flex-1 flex-col gap-1">
          {enlaces.map(({ to, etiqueta, icono: Icono }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                  isActive
                    ? "bg-panel-alt text-texto"
                    : "text-texto-tenue hover:bg-panel-alt hover:text-texto"
                }`
              }
            >
              <Icono className="h-4 w-4" />
              {etiqueta}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto border-t border-borde pt-4">
          <p className="truncate px-2 text-sm font-medium text-texto">
            {perfil?.nombre} {perfil?.apellidos}
          </p>
          <p className="truncate px-2 text-xs text-texto-tenue">{perfil?.email}</p>
          <button
            onClick={logout}
            className="mt-3 w-full rounded-md px-3 py-2 text-left text-sm text-texto-tenue transition-colors hover:bg-panel-alt hover:text-error"
          >
            Cerrar sesión
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}

function IconoReloj(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" {...props}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3.5 2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconoCalendario(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" {...props}>
      <rect x="3" y="4.5" width="18" height="16" rx="2" />
      <path d="M3 9h18M8 3v3M16 3v3" strokeLinecap="round" />
    </svg>
  );
}

function IconoPersonal(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" {...props}>
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconoMaterial(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" {...props}>
      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M3.27 6.96 12 12.01l8.73-5.05M12 22.08V12" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconoAviso(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" {...props}>
      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M12 9v4M12 17h.01" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
