import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function RutaProtegida({ children }) {
  const { perfil, cargandoSesion } = useAuth();
  const location = useLocation();

  if (cargandoSesion) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-fondo">
        <p className="text-sm text-texto-tenue">Cargando…</p>
      </div>
    );
  }

  if (!perfil) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}
