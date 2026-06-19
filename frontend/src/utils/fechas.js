// Devuelve la matriz de semanas (cada una con 7 días) que componen la
// vista mensual, incluyendo los días de relleno del mes anterior y
// siguiente para completar las semanas. La semana empieza en lunes.

export function construirRejillaMes(anio, mes) {
  // mes: 0-11
  const primerDia = new Date(anio, mes, 1);
  const ultimoDia = new Date(anio, mes + 1, 0);

  // getDay(): 0=domingo..6=sábado. Queremos lunes=0..domingo=6.
  const desplazamientoInicio = (primerDia.getDay() + 6) % 7;

  const dias = [];

  // Relleno del mes anterior
  for (let i = desplazamientoInicio; i > 0; i--) {
    dias.push({ fecha: new Date(anio, mes, 1 - i), delMes: false });
  }

  // Días del mes actual
  for (let d = 1; d <= ultimoDia.getDate(); d++) {
    dias.push({ fecha: new Date(anio, mes, d), delMes: true });
  }

  // Relleno del mes siguiente hasta completar la última semana
  while (dias.length % 7 !== 0) {
    const ultima = dias[dias.length - 1].fecha;
    const siguiente = new Date(ultima);
    siguiente.setDate(ultima.getDate() + 1);
    dias.push({ fecha: siguiente, delMes: false });
  }

  // Agrupar en semanas
  const semanas = [];
  for (let i = 0; i < dias.length; i += 7) {
    semanas.push(dias.slice(i, i + 7));
  }
  return semanas;
}

export function mismaFecha(a, b) {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

export function claveFecha(fecha) {
  return `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, "0")}-${String(
    fecha.getDate()
  ).padStart(2, "0")}`;
}

export const NOMBRES_MES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

export const DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
