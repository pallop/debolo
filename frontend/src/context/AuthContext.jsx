import { createContext, useContext, useEffect, useState } from "react";
import { iniciarSesion, cerrarSesion, obtenerMiPerfil } from "../api/auth";
import { obtenerAccessToken } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [perfil, setPerfil] = useState(null);
  const [cargandoSesion, setCargandoSesion] = useState(true);
  const [errorSesion, setErrorSesion] = useState(null);

  useEffect(() => {
    async function restaurarSesion() {
      if (!obtenerAccessToken()) {
        setCargandoSesion(false);
        return;
      }
      try {
        const datosPerfil = await obtenerMiPerfil();
        setPerfil(datosPerfil);
      } catch {
        setPerfil(null);
      } finally {
        setCargandoSesion(false);
      }
    }
    restaurarSesion();
  }, []);

  async function login(username, password) {
    setErrorSesion(null);
    try {
      await iniciarSesion(username, password);
      const datosPerfil = await obtenerMiPerfil();
      setPerfil(datosPerfil);
      return true;
    } catch (err) {
      const mensaje =
        err.response?.status === 401
          ? "Usuario o contraseña incorrectos."
          : "No se ha podido conectar con el servidor. Inténtalo de nuevo.";
      setErrorSesion(mensaje);
      return false;
    }
  }

  function logout() {
    cerrarSesion();
    setPerfil(null);
  }

  return (
    <AuthContext.Provider value={{ perfil, cargandoSesion, errorSesion, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const contexto = useContext(AuthContext);
  if (!contexto) {
    throw new Error("useAuth debe usarse dentro de un AuthProvider");
  }
  return contexto;
}
