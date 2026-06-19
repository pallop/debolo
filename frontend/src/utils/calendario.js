// Utilidades de fechas para el calendario mensual. Semana empieza en
// lunes (convención española).

export const NOMBRES_MES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];

export const DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];

function aClaveDia(fecha) {
  const anio = fecha.getFullYear();
  const mes = String(fecha.getMonth() + 1).padStart(2, "0");
  const dia = String(fecha.getDate()).padStart(2, "0");
  return `${anio}-${mes}-${dia}`;
}

// Devuelve una matriz de semanas; cada semana es un array de 7 objetos
// { fecha, clave, esDelMes }. Incluye días de relleno del mes anterior
// y siguiente para completar la rejilla.
export function construirRejillaMes(anio, mes) {
  const primerDia = new Date(anio, mes, 1);
  // getDay() devuelve 0=domingo..6=sábado; lo convertimos a 0=lunes..6=domingo
  const desplazamiento = (primerDia.getDay() + 6) % 7;

  const inicio = new Date(anio, mes, 1 - desplazamiento);

  const semanas = [];
  const cursor = new Date(inicio);

  for (let s = 0; s < 6; s++) {
    const semana = [];
    for (let d = 0; d < 7; d++) {
      semana.push({
        fecha: new Date(cursor),
        clave: aClaveDia(cursor),
        esDelMes: cursor.getMonth() === mes,
      });
      cursor.setDate(cursor.getDate() + 1);
    }
    semanas.push(semana);
    if (cursor.getMonth() !== mes && s >= 4) break;
  }

  return semanas;
}

export function rangoVisibleMes(anio, mes) {
  const semanas = construirRejillaMes(anio, mes);
  const primera = semanas[0][0].clave;
  const ultimaSemana = semanas[semanas.length - 1];
  const ultima = ultimaSemana[ultimaSemana.length - 1].clave;
  return { desde: primera, hasta: ultima };
}

export function esHoy(fecha) {
  const hoy = new Date();
  return (
    fecha.getDate() === hoy.getDate() &&
    fecha.getMonth() === hoy.getMonth() &&
    fecha.getFullYear() === hoy.getFullYear()
  );
}

// Agrupa una lista de eventos por día (clave YYYY-MM-DD). Un evento que
// dura varios días aparece en cada día de su intervalo.
export function agruparEventosPorDia(eventos) {
  const mapa = {};
  for (const evento of eventos) {
    const inicio = new Date(evento.fecha_inicio);
    const fin = new Date(evento.fecha_fin);

    const cursor = new Date(inicio.getFullYear(), inicio.getMonth(), inicio.getDate());
    const ultimo = new Date(fin.getFullYear(), fin.getMonth(), fin.getDate());

    while (cursor <= ultimo) {
      const clave = aClaveDia(cursor);
      if (!mapa[clave]) mapa[clave] = [];
      mapa[clave].push(evento);
      cursor.setDate(cursor.getDate() + 1);
    }
  }
  return mapa;
}
