import { useState } from "react";

export function useGeolocalizacion() {
  const [obteniendo, setObteniendo] = useState(false);
  const [error, setError] = useState(null);

  function obtenerPosicion() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        const mensaje = "Este navegador no admite geolocalización.";
        setError(mensaje);
        reject(new Error(mensaje));
        return;
      }

      setObteniendo(true);
      setError(null);

      navigator.geolocation.getCurrentPosition(
        (posicion) => {
          setObteniendo(false);
          resolve({
            latitud: posicion.coords.latitude,
            longitud: posicion.coords.longitude,
            precisionMetros: posicion.coords.accuracy,
          });
        },
        (err) => {
          setObteniendo(false);
          const mensaje =
            err.code === err.PERMISSION_DENIED
              ? "Has denegado el acceso a tu ubicación. Actívala para poder fichar."
              : "No se ha podido obtener tu ubicación. Inténtalo de nuevo.";
          setError(mensaje);
          reject(new Error(mensaje));
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
      );
    });
  }

  return { obtenerPosicion, obteniendo, error };
}
