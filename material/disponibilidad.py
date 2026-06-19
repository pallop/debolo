from .models import AsignacionMaterial, ProveedorHabitualMaterial


def cantidad_disponible_en_fechas(material, fecha_inicio, fecha_fin, excluir_evento_id=None):
    """
    Calcula cuánta cantidad de `material` queda libre de stock propio
    para el rango [fecha_inicio, fecha_fin], descontando lo ya
    asignado a otros eventos que se solapan en esas fechas (y que no
    estén ya cubiertos con alquiler, ya que eso no consume stock
    propio).
    """
    asignaciones_solapadas = AsignacionMaterial.objects.filter(
        material=material,
        cubierto_con_alquiler=False,
        evento__fecha_inicio__lt=fecha_fin,
        evento__fecha_fin__gt=fecha_inicio,
    )
    if excluir_evento_id:
        asignaciones_solapadas = asignaciones_solapadas.exclude(evento_id=excluir_evento_id)

    comprometido = sum((a.cantidad for a in asignaciones_solapadas), start=0)
    return material.cantidad_real - comprometido


def comprobar_disponibilidad_y_sugerir(material, cantidad_solicitada, fecha_inicio, fecha_fin, excluir_evento_id=None):
    """
    Comprueba si hay suficiente stock propio de `material` para cubrir
    `cantidad_solicitada` en esas fechas. Si no lo hay, calcula el
    déficit y sugiere el proveedor de alquiler habitual más reciente
    para ese material, si existe alguno registrado.

    Devuelve un dict:
      {
        "disponible": bool,
        "cantidad_disponible": Decimal,
        "deficit": Decimal,
        "proveedor_sugerido": ProveedorHabitualMaterial | None,
      }
    """
    disponible = cantidad_disponible_en_fechas(material, fecha_inicio, fecha_fin, excluir_evento_id)
    deficit = max(cantidad_solicitada - disponible, 0)

    proveedor_sugerido = None
    if deficit > 0:
        proveedor_sugerido = (
            ProveedorHabitualMaterial.objects.filter(material=material, proveedor__activo=True)
            .order_by("-ultima_vez_usado")
            .first()
        )

    return {
        "disponible": deficit <= 0,
        "cantidad_disponible": disponible,
        "deficit": deficit,
        "proveedor_sugerido": proveedor_sugerido,
    }


def registrar_uso_proveedor(material, proveedor, precio_alquiler_referencia=None, notas=""):
    """
    Tras alquilar `material` de `proveedor`, actualiza (o crea) el
    registro de ProveedorHabitualMaterial con la fecha de hoy, para
    que la próxima vez que falte ese material se vuelva a sugerir
    automáticamente este mismo proveedor.
    """
    from django.utils import timezone

    habitual, _ = ProveedorHabitualMaterial.objects.update_or_create(
        material=material,
        proveedor=proveedor,
        defaults={
            "precio_alquiler_referencia": precio_alquiler_referencia,
            "notas": notas,
            "ultima_vez_usado": timezone.now().date(),
        },
    )
    return habitual
