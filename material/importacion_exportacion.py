import io

import pandas as pd
from django.db import transaction

from .models import CategoriaMaterial, Material

# Columnas tal como vienen del export típico de Odoo/inventario:
# Favorito, Nombre, Referencia interna, Etiquetas de la plantilla de
# producto, Precio de venta, Coste, Cantidad real, Cantidad
# pronosticada, Unidad de medida. Se aceptan también nombres en
# snake_case por si se genera el CSV desde otro origen.

MAPEO_COLUMNAS = {
    "favorito": "favorito",
    "nombre": "nombre",
    "referencia interna": "referencia_interna",
    "precio de venta": "precio_venta",
    "coste": "coste",
    "cantidad real": "cantidad_real",
    "cantidad pronosticada": "cantidad_pronosticada",
    "unidad de medida": "unidad_medida",
}


def generar_plantilla_csv_material():
    """
    Plantilla CSV vacía (solo cabeceras) para que, si el inventario se
    recrea desde cero, se parta de una base limpia con el formato
    correcto en lugar de arrastrar datos de ejemplo.
    """
    columnas = [
        "Nombre", "Referencia interna", "Categoría",
        "Precio de venta", "Coste", "Cantidad real",
        "Cantidad pronosticada", "Unidad de medida", "Favorito",
    ]
    buffer = io.StringIO()
    pd.DataFrame(columns=columnas).to_csv(buffer, index=False)
    return io.BytesIO(buffer.getvalue().encode("utf-8"))


def _normalizar_columnas(df):
    df = df.rename(columns={c: c.strip().lower() for c in df.columns})
    df = df.rename(columns=MAPEO_COLUMNAS)
    return df


def _categoria_desde_referencia(referencia):
    """
    Deriva una categoría a partir del prefijo de la referencia interna
    (p.ej. 'AV / CAP / 001' -> 'AV'), normalizando mayúsculas/espacios.
    Si no hay '/' en la referencia, no asigna categoría.
    """
    if not referencia or "/" not in referencia:
        return None
    prefijo = referencia.split("/")[0].strip().upper()
    if not prefijo:
        return None
    categoria, _ = CategoriaMaterial.objects.get_or_create(nombre=prefijo)
    return categoria


def importar_material_desde_csv(archivo, modo="actualizar"):
    """
    Importa material desde un CSV (o Excel, se detecta por extensión).

    modo:
      - "actualizar": añade los materiales nuevos (por referencia
        interna o, si no tiene, por nombre exacto) y actualiza los
        existentes, sin borrar nada que no aparezca en el archivo.
      - "reemplazar": tras importar, desactiva (activo=False) todo el
        material que no haya aparecido en el archivo. No se borra
        físicamente para no perder el histórico de asignaciones a
        eventos pasados.

    Devuelve dict con 'creados', 'actualizados', 'desactivados', 'errores'.
    """
    nombre_archivo = getattr(archivo, "name", "") or ""
    if nombre_archivo.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(archivo)
    else:
        df = pd.read_csv(archivo)

    df = _normalizar_columnas(df).fillna("")

    creados = []
    actualizados = []
    errores = []
    referencias_o_nombres_en_archivo = set()

    for idx, fila in df.iterrows():
        numero_fila = idx + 2
        try:
            with transaction.atomic():
                material, fue_creado = _crear_o_actualizar_material_desde_fila(fila)
            clave = material.referencia_interna or material.nombre
            referencias_o_nombres_en_archivo.add(clave)
            (creados if fue_creado else actualizados).append(material.nombre)
        except Exception as exc:
            errores.append({"fila": numero_fila, "error": str(exc)})

    desactivados = []
    if modo == "reemplazar" and not errores:
        qs_a_desactivar = Material.objects.filter(activo=True).exclude(
            referencia_interna__in=referencias_o_nombres_en_archivo
        ).exclude(nombre__in=referencias_o_nombres_en_archivo)
        desactivados = list(qs_a_desactivar.values_list("nombre", flat=True))
        qs_a_desactivar.update(activo=False)

    return {
        "creados": creados,
        "actualizados": actualizados,
        "desactivados": desactivados,
        "errores": errores,
    }


def _crear_o_actualizar_material_desde_fila(fila):
    nombre = str(fila.get("nombre", "")).strip()
    if not nombre:
        raise ValueError("El nombre del material es obligatorio")

    referencia = str(fila.get("referencia_interna", "")).strip()

    busqueda = {"referencia_interna": referencia} if referencia else {"nombre": nombre}
    material = Material.objects.filter(**busqueda).first()
    fue_creado = material is None
    if material is None:
        material = Material()

    material.nombre = nombre
    material.referencia_interna = referencia
    material.unidad_medida = str(fila.get("unidad_medida", "") or "Unidades").strip() or "Unidades"
    material.cantidad_real = _decimal_seguro(fila.get("cantidad_real", 0))
    material.cantidad_pronosticada = _decimal_seguro(fila.get("cantidad_pronosticada", 0))
    material.precio_venta = _decimal_o_none(fila.get("precio_venta"))
    material.coste = _decimal_o_none(fila.get("coste"))
    material.favorito = bool(fila.get("favorito")) if fila.get("favorito") != "" else False
    material.activo = True

    if not material.categoria_id:
        material.categoria = _categoria_desde_referencia(referencia)

    material.full_clean(exclude=["categoria"])
    material.save()
    return material, fue_creado


def _decimal_seguro(valor):
    from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
    try:
        if valor == "":
            return Decimal("0.00")
        return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def _decimal_o_none(valor):
    from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
    if valor in ("", None):
        return None
    try:
        return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return None


def exportar_material_a_csv(queryset):
    filas = []
    for material in queryset.select_related("categoria"):
        filas.append({
            "Nombre": material.nombre,
            "Referencia interna": material.referencia_interna,
            "Categoría": material.categoria.nombre if material.categoria else "",
            "Precio de venta": material.precio_venta,
            "Coste": material.coste,
            "Cantidad real": material.cantidad_real,
            "Cantidad pronosticada": material.cantidad_pronosticada,
            "Unidad de medida": material.unidad_medida,
            "Favorito": material.favorito,
            "Activo": material.activo,
        })

    df = pd.DataFrame(filas)
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    return io.BytesIO(buffer.getvalue().encode("utf-8"))
