import io

import pandas as pd
from django.utils import timezone

from .models import Fichaje


def exportar_fichajes_a_excel(queryset):
    """
    Exporta fichajes a Excel con un formato pensado para revisión por
    administración o entrega a asesoría laboral (similar a un export
    de control horario tipo A3/Sage: una fila por fichaje con
    trabajador, tipo, fecha/hora, geolocalización y validez).
    """
    filas = []
    for fichaje in queryset.select_related("perfil", "perfil__user", "evento_asociado"):
        timestamp_local = timezone.localtime(fichaje.timestamp)
        filas.append({
            "DNI/NIE": fichaje.perfil.dni_nie,
            "Trabajador": str(fichaje.perfil),
            "Tipo": fichaje.get_tipo_display(),
            "Fecha": timestamp_local.date(),
            "Hora": timestamp_local.time().strftime("%H:%M:%S"),
            "Evento": fichaje.evento_asociado.titulo if fichaje.evento_asociado else "",
            "Latitud": float(fichaje.latitud) if fichaje.latitud is not None else "",
            "Longitud": float(fichaje.longitud) if fichaje.longitud is not None else "",
            "Dentro de geozona": "Sí" if fichaje.valido else "No",
            "Dispositivo": fichaje.get_dispositivo_display(),
            "Editado manualmente": "Sí" if fichaje.editado_manualmente else "No",
            "Motivo edición": fichaje.motivo_edicion,
        })

    df = pd.DataFrame(filas)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Fichajes")
        _autoajustar_columnas(writer.sheets["Fichajes"], df)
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
