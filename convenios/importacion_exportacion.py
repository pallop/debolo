import io

import pandas as pd
from django.utils import timezone


def exportar_resumen_horas_a_excel(queryset):
    """
    Exporta el resumen anual de horas (trabajadas, extra, ausencias,
    vacaciones y diferencia sobre convenio) a Excel. Útil para revisar
    de un vistazo quién tiene horas de más o de menos.
    """
    filas = []
    for resumen in queryset.select_related("perfil", "perfil__user", "perfil__categoria_convenio"):
        filas.append({
            "DNI/NIE": resumen.perfil.dni_nie,
            "Trabajador": str(resumen.perfil),
            "Categoría convenio": (
                resumen.perfil.categoria_convenio.nombre
                if resumen.perfil.categoria_convenio else ""
            ),
            "Año": resumen.anio,
            "Horas convenio asignadas": float(resumen.horas_convenio_asignadas),
            "Horas trabajadas": float(resumen.horas_trabajadas),
            "Horas extra": float(resumen.horas_extra),
            "Horas ausencia justificada": float(resumen.horas_ausencia_justificada),
            "Horas vacaciones disfrutadas": float(resumen.horas_vacaciones_disfrutadas),
            "Diferencia (trabajadas - convenio)": float(resumen.diferencia_horas),
            "Última actualización": timezone.localtime(resumen.ultima_actualizacion).replace(tzinfo=None),
        })

    df = pd.DataFrame(filas)

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Resumen horas")
        _autoajustar_columnas(writer.sheets["Resumen horas"], df)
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
