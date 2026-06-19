import { useEffect, useMemo, useState } from "react";
import { listarEventos, FASES } from "../api/eventos";
import {
  construirRejillaMes,
  claveFecha,
  mismaFecha,
  NOMBRES_MES,
  DIAS_SEMANA,
} from "../utils/fechas";
import FichaEvento from "../components/FichaEvento";
import FormularioEvento from "../components/FormularioEvento";

export default function Calendario() {
  const hoy = new Date();
  const [anio, setAnio] = useState(hoy.getFullYear());
  const [mes, setMes] = useState(hoy.getMonth());
  const [eventos, setEventos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const [filtroFase, setFiltroFase] = useState("");
  const [eventoAbierto, setEventoAbierto] = useState(null);
  // Estado del formulario: null = cerrado; {} = nuevo sin fecha;
  // {fechaInicial} = nuevo en un día; {evento} = edición.
  const [formulario, setFormulario] = useState(null);

  const semanas = useMemo(() => construirRejillaMes(anio, mes), [anio, mes]);

  async function cargar() {
    setCargando(true);
    setError(null);
    try {
      const datos = await listarEventos({ fase: filtroFase || undefined });
      setEventos(datos);
    } catch {
      setError("No se han podido cargar los eventos.");
    } finally {
      setCargando(false);
    }
  }

  useEffect(() => {
    cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtroFase]);

  // Agrupar eventos por día (clave YYYY-MM-DD de su fecha de inicio)
  const eventosPorDia = useMemo(() => {
    const mapa = {};
    for (const evento of eventos) {
      const clave = claveFecha(new Date(evento.fecha_inicio));
      (mapa[clave] ||= []).push(evento);
    }
    return mapa;
  }, [eventos]);

  function mesAnterior() {
    if (mes === 0) {
      setMes(11);
      setAnio((a) => a - 1);
    } else {
      setMes((m) => m - 1);
    }
  }

  function mesSiguiente() {
    if (mes === 11) {
      setMes(0);
      setAnio((a) => a + 1);
    } else {
      setMes((m) => m + 1);
    }
  }

  function irAHoy() {
    setAnio(hoy.getFullYear());
    setMes(hoy.getMonth());
  }

  return (
    <div className="flex h-full flex-col px-6 py-6">
      <header className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold text-texto">
            {NOMBRES_MES[mes]} {anio}
          </h1>
          <div className="flex items-center gap-1">
            <button
              onClick={mesAnterior}
              className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
              aria-label="Mes anterior"
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M15 18l-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
            <button
              onClick={mesSiguiente}
              className="rounded-md p-1.5 text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
              aria-label="Mes siguiente"
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M9 18l6-6-6-6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
          <button
            onClick={irAHoy}
            className="rounded-md border border-borde px-3 py-1.5 text-sm text-texto-tenue transition-colors hover:bg-panel-alt hover:text-texto"
          >
            Hoy
          </button>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={filtroFase}
            onChange={(e) => setFiltroFase(e.target.value)}
            className="rounded-md border border-borde bg-panel-alt px-3 py-1.5 text-sm text-texto outline-none focus:border-acento"
          >
            <option value="">Todas las fases</option>
            {Object.entries(FASES).map(([clave, info]) => (
              <option key={clave} value={clave}>
                {info.etiqueta}
              </option>
            ))}
          </select>

          <button
            onClick={() => setFormulario({})}
            className="flex items-center gap-1.5 rounded-md bg-acento px-3 py-1.5 text-sm font-semibold text-fondo transition-opacity hover:opacity-90"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.5">
              <path d="M12 5v14M5 12h14" strokeLinecap="round" />
            </svg>
            Nuevo evento
          </button>
        </div>
      </header>

      {error && (
        <p className="mb-4 rounded-md bg-error/10 px-4 py-3 text-sm text-error">{error}</p>
      )}

      <div className="flex flex-1 flex-col overflow-hidden rounded-xl border border-borde bg-panel">
        <div className="grid grid-cols-7 border-b border-borde">
          {DIAS_SEMANA.map((dia) => (
            <div key={dia} className="px-3 py-2 text-center text-xs font-medium text-texto-tenue">
              {dia}
            </div>
          ))}
        </div>

        <div className="grid flex-1 grid-rows-[repeat(6,minmax(0,1fr))]">
          {semanas.map((semana, i) => (
            <div key={i} className="grid grid-cols-7">
              {semana.map(({ fecha, delMes }) => {
                const clave = claveFecha(fecha);
                const eventosDia = eventosPorDia[clave] || [];
                const esHoy = mismaFecha(fecha, hoy);
                return (
                  <div
                    key={clave}
                    onDoubleClick={(e) => {
                      // Solo si el doble-click no fue sobre una píldora
                      if (e.target === e.currentTarget || e.target.dataset.zonaVacia) {
                        setFormulario({ fechaInicial: fecha });
                      }
                    }}
                    className={`flex min-h-[5.5rem] flex-col gap-1 border-b border-r border-borde p-1.5 last:border-r-0 ${
                      delMes ? "bg-panel" : "bg-fondo/40"
                    }`}
                  >
                    <span
                      data-zona-vacia="1"
                      className={`mb-0.5 flex h-6 w-6 items-center justify-center self-start rounded-full text-xs ${
                        esHoy
                          ? "bg-acento font-semibold text-fondo"
                          : delMes
                          ? "text-texto"
                          : "text-texto-tenue"
                      }`}
                    >
                      {fecha.getDate()}
                    </span>

                    <div data-zona-vacia="1" className="flex flex-col gap-1 overflow-hidden">
                      {eventosDia.slice(0, 3).map((evento) => (
                        <EventoPildora
                          key={evento.id}
                          evento={evento}
                          onAbrir={() => setEventoAbierto(evento.id)}
                        />
                      ))}
                      {eventosDia.length > 3 && (
                        <span className="px-1 text-xs text-texto-tenue">
                          +{eventosDia.length - 3} más
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      {cargando && <p className="mt-3 text-sm text-texto-tenue">Cargando eventos…</p>}

      {eventoAbierto && (
        <FichaEvento
          eventoId={eventoAbierto}
          onCerrar={() => setEventoAbierto(null)}
          onCambio={cargar}
          onEditar={(evento) => {
            setEventoAbierto(null);
            setFormulario({ evento });
          }}
        />
      )}

      {formulario && (
        <FormularioEvento
          evento={formulario.evento}
          fechaInicial={formulario.fechaInicial}
          onCerrar={() => setFormulario(null)}
          onGuardado={() => {
            setFormulario(null);
            cargar();
          }}
        />
      )}
    </div>
  );
}

function EventoPildora({ evento, onAbrir }) {
  const info = FASES[evento.fase] || { color: "#8b92a3" };
  const hora = new Date(evento.fecha_inicio).toLocaleTimeString("es-ES", {
    hour: "2-digit",
    minute: "2-digit",
  });
  return (
    <button
      onDoubleClick={onAbrir}
      onClick={onAbrir}
      title={`${evento.titulo} — doble clic para abrir`}
      className="flex items-center gap-1.5 truncate rounded px-1.5 py-1 text-left text-xs transition-colors hover:bg-panel-alt"
      style={{ borderLeft: `3px solid ${info.color}` }}
    >
      <span className="text-texto-tenue">{hora}</span>
      <span className="truncate text-texto">{evento.titulo}</span>
    </button>
  );
}
