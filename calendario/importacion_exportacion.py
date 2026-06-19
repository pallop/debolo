import io

import pandas as pd
from django.db import transaction
from django.utils import timezone

from usuarios.models import PerfilUsuario

from .models import AsignacionEvento, EventoTrabajo, GeoZona, Proyecto, RolProduccion

COLUMNAS_IMPORTACION_EVENTOS = [
    "titulo", "descripcion", "fecha_inicio", "fecha_fin",
    "ubicacion", "geozona", "proyecto", "fase", "encargado_dni",
    "trabajadores_dni", "rol",
]


def generar_plantilla_importacion_eventos():
    """
    Plantilla Excel para crear eventos y asignar personal en una sola
    fila. `trabajadores_dni` admite varios DNIs separados por comas;
    a todos se les asigna el mismo `rol` (nombre del RolProduccion).
    """
    ejemplo = {
        "titulo": "Montaje nave 3",
        "descripcion": "Instalación de estructura metálica",
        "fecha_inicio": "2026-07-01 08:00",
        "fecha_fin": "2026-07-01 16:00",
        "ubicacion": "Polígono Fuente del Jarro, Paterna",
        "geozona": "Nave central",
        "proyecto": "",
        "fase": "planificado",
        "encargado_dni": "00000000A",
        "trabajadores_dni": "12345678A,87654321B",
        "rol": "cámara",
    }
    df = pd.DataFrame([ejemplo], columns=COLUMNAS_IMPORTACION_EVENTOS)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Eventos")
    buffer.seek(0)
    return buffer


def importar_eventos_desde_excel(archivo, usuario):
    """
    Importa eventos de producción desde Excel, con encargado y
    asignación opcional de personal mediante DNI/NIE. Cada fila se
    procesa en su propia transacción.

    Devuelve dict con 'creados' (lista de títulos) y 'errores'
    (lista de dicts {fila, error}).
    """
    df = pd.read_excel(archivo, dtype=str).fillna("")

    columnas_faltantes = set(COLUMNAS_IMPORTACION_EVENTOS) - set(df.columns)
    if columnas_faltantes:
        return {
            "creados": [],
            "errores": [{
                "fila": 0,
                "error": f"Faltan columnas obligatorias: {', '.join(sorted(columnas_faltantes))}",
            }],
        }

    creados = []
    errores = []

    for idx, fila in df.iterrows():
        numero_fila = idx + 2
        try:
            with transaction.atomic():
                evento = _crear_evento_desde_fila(fila, usuario)
            creados.append(evento.titulo)
        except Exception as exc:
            errores.append({"fila": numero_fila, "error": str(exc)})

    return {"creados": creados, "errores": errores}


def _crear_evento_desde_fila(fila, usuario):
    titulo = fila["titulo"].strip()
    if not titulo:
        raise ValueError("titulo es obligatorio")

    fecha_inicio_raw = fila["fecha_inicio"].strip()
    fecha_fin_raw = fila["fecha_fin"].strip()
    if not fecha_inicio_raw or not fecha_fin_raw:
        raise ValueError("fecha_inicio y fecha_fin son obligatorias")

    fecha_inicio = timezone.make_aware(pd.to_datetime(fecha_inicio_raw).to_pydatetime())
    fecha_fin = timezone.make_aware(pd.to_datetime(fecha_fin_raw).to_pydatetime())

    if fecha_fin <= fecha_inicio:
        raise ValueError("fecha_fin debe ser posterior a fecha_inicio")

    geozona = None
    nombre_geozona = fila.get("geozona", "").strip()
    if nombre_geozona:
        geozona = GeoZona.objects.filter(nombre__iexact=nombre_geozona).first()
        if geozona is None:
            raise ValueError(f"No existe ninguna geozona llamada '{nombre_geozona}'")

    proyecto = None
    nombre_proyecto = fila.get("proyecto", "").strip()
    if nombre_proyecto:
        proyecto = Proyecto.objects.filter(nombre__iexact=nombre_proyecto).first()
        if proyecto is None:
            raise ValueError(f"No existe ningún proyecto llamado '{nombre_proyecto}'")

    fase = fila.get("fase", "").strip().lower() or EventoTrabajo.Fase.PLANIFICADO
    if fase not in EventoTrabajo.Fase.values:
        raise ValueError(f"Fase inválida: '{fase}'")

    encargado = None
    dni_encargado = fila.get("encargado_dni", "").strip()
    if dni_encargado:
        try:
            encargado = PerfilUsuario.objects.get(dni_nie=dni_encargado)
        except PerfilUsuario.DoesNotExist:
            raise ValueError(f"No existe ningún trabajador con DNI/NIE '{dni_encargado}' para encargado")

    evento = EventoTrabajo.objects.create(
        titulo=titulo,
        descripcion=fila.get("descripcion", "").strip(),
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        ubicacion=fila.get("ubicacion", "").strip(),
        geozona=geozona,
        proyecto=proyecto,
        fase=fase,
        encargado=encargado,
        creado_por=usuario,
    )

    dnis_raw = fila.get("trabajadores_dni", "").strip()
    nombre_rol = fila.get("rol", "").strip()
    rol = None
    if nombre_rol:
        rol = RolProduccion.objects.filter(nombre__iexact=nombre_rol).first()
        if rol is None:
            raise ValueError(f"No existe ningún rol de producción llamado '{nombre_rol}'")

    if dnis_raw:
        for dni in [d.strip() for d in dnis_raw.split(",") if d.strip()]:
            try:
                perfil = PerfilUsuario.objects.get(dni_nie=dni)
            except PerfilUsuario.DoesNotExist:
                raise ValueError(f"No existe ningún trabajador con DNI/NIE '{dni}'")

            asignacion = AsignacionEvento(
                evento=evento, perfil=perfil, rol=rol, creado_por=usuario
            )
            asignacion.full_clean()
            asignacion.save()

    return evento


def exportar_eventos_a_excel(queryset):
    """
    Exporta eventos de producción con sus asignaciones (una fila por
    asignación; eventos sin asignar aparecen con una fila y campos de
    trabajador vacíos).
    """
    filas = []
    for evento in queryset.prefetch_related("asignaciones__perfil", "asignaciones__rol").select_related(
        "geozona", "proyecto", "encargado"
    ):
        asignaciones = list(evento.asignaciones.all())
        base = {
            "ID evento": evento.id,
            "Título": evento.titulo,
            "Descripción": evento.descripcion,
            "Fecha inicio": timezone.localtime(evento.fecha_inicio).replace(tzinfo=None),
            "Fecha fin": timezone.localtime(evento.fecha_fin).replace(tzinfo=None),
            "Ubicación": evento.ubicacion,
            "Geozona": evento.geozona.nombre if evento.geozona else "",
            "Proyecto": evento.proyecto.nombre if evento.proyecto else "",
            "Fase": evento.get_fase_display(),
            "Encargado": str(evento.encargado) if evento.encargado else "",
        }

        if not asignaciones:
            filas.append({**base, "Trabajador": "", "DNI/NIE": "", "Rol": "", "Confirmado": ""})
            continue

        for asignacion in asignaciones:
            filas.append({
                **base,
                "Trabajador": str(asignacion.perfil),
                "DNI/NIE": asignacion.perfil.dni_nie,
                "Rol": asignacion.rol.nombre if asignacion.rol else "",
                "Confirmado": "Sí" if asignacion.confirmado else "No",
            })

    df = pd.DataFrame(filas)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Eventos")
        _autoajustar_columnas(writer.sheets["Eventos"], df)
    buffer.seek(0)
    return buffer


def _autoajustar_columnas(worksheet, df):
    for i, columna in enumerate(df.columns, start=1):
        longitud_max = max(
            [len(str(columna))] + [len(str(v)) for v in df[columna].astype(str)]
        ) if not df.empty else len(str(columna))
        worksheet.column_dimensions[worksheet.cell(row=1, column=i).column_letter].width = min(
            longitud_max + 2, 40
        )
