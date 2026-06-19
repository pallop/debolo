import axios from "axios";

const ACCESS_TOKEN_KEY = "fichaje_access_token";
const REFRESH_TOKEN_KEY = "fichaje_refresh_token";

export function guardarTokens({ access, refresh }) {
  localStorage.setItem(ACCESS_TOKEN_KEY, access);
  if (refresh) localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
}

export function obtenerAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function obtenerRefreshToken() {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function limpiarTokens() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
});

// Adjunta el access token a cada petición saliente, si existe.
api.interceptors.request.use((config) => {
  const token = obtenerAccessToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Si una petición falla por token caducado (401), intenta refrescarlo
// una sola vez y repite la petición original. Si el refresh también
// falla, limpia la sesión y redirige a login.
let refrescoEnCurso = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const peticionOriginal = error.config;

    if (error.response?.status !== 401 || peticionOriginal._reintentada) {
      return Promise.reject(error);
    }

    const refreshToken = obtenerRefreshToken();
    if (!refreshToken) {
      limpiarTokens();
      window.location.href = "/login";
      return Promise.reject(error);
    }

    peticionOriginal._reintentada = true;

    try {
      if (!refrescoEnCurso) {
        const baseURL = import.meta.env.VITE_API_BASE_URL || "/api";
        refrescoEnCurso = axios
          .post(`${baseURL}/token/refresh/`, { refresh: refreshToken })
          .then((res) => {
            guardarTokens({ access: res.data.access });
            return res.data.access;
          })
          .finally(() => {
            refrescoEnCurso = null;
          });
      }

      const nuevoAccess = await refrescoEnCurso;
      peticionOriginal.headers.Authorization = `Bearer ${nuevoAccess}`;
      return api(peticionOriginal);
    } catch (refreshError) {
      limpiarTokens();
      window.location.href = "/login";
      return Promise.reject(refreshError);
    }
  }
);

export default api;
