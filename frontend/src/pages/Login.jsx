import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { perfil, login, errorSesion } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [enviando, setEnviando] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  if (perfil) {
    const destino = location.state?.from?.pathname || "/fichaje";
    return <Navigate to={destino} replace />;
  }

  async function manejarEnvio(e) {
    e.preventDefault();
    setEnviando(true);
    const ok = await login(username, password);
    setEnviando(false);
    if (ok) {
      navigate(location.state?.from?.pathname || "/fichaje", { replace: true });
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-fondo px-4">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex flex-col items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-acento text-lg font-bold text-fondo">
            P
          </span>
          <h1 className="text-lg font-semibold text-texto">Producción</h1>
          <p className="text-sm text-texto-tenue">Accede con tu usuario para fichar</p>
        </div>

        <form
          onSubmit={manejarEnvio}
          className="flex flex-col gap-4 rounded-xl border border-borde bg-panel p-6"
        >
          <div className="flex flex-col gap-1.5">
            <label htmlFor="username" className="text-sm font-medium text-texto-tenue">
              Usuario o email
            </label>
            <input
              id="username"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              className="rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento focus:ring-1 focus:ring-acento"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-sm font-medium text-texto-tenue">
              Contraseña
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              className="rounded-md border border-borde bg-panel-alt px-3 py-2 text-sm text-texto outline-none focus:border-acento focus:ring-1 focus:ring-acento"
            />
          </div>

          {errorSesion && (
            <p className="rounded-md bg-error/10 px-3 py-2 text-sm text-error" role="alert">
              {errorSesion}
            </p>
          )}

          <button
            type="submit"
            disabled={enviando}
            className="mt-1 rounded-md bg-acento px-3 py-2.5 text-sm font-semibold text-fondo transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {enviando ? "Entrando…" : "Entrar"}
          </button>
        </form>
      </div>
    </div>
  );
}
