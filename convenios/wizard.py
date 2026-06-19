from django.utils import timezone

from .models import ConfiguracionAnual, ConvenioColectivo, DiaFestivo


def obtener_estado_wizard(anio=None):
    """
    Devuelve el estado del wizard para el año indicado (por defecto el
    año actual): si existe configuración, si está completada, qué
    convenio tiene asociado y cuántos festivos hay cargados.

    Se considera que el wizard "debe mostrarse" si no existe
    ConfiguracionAnual para ese año o si existe pero no está marcada
    como completada.
    """
    anio = anio or timezone.now().year

    configuracion = ConfiguracionAnual.objects.filter(anio=anio).first()
    convenio_activo = ConvenioColectivo.objects.filter(activo=True).order_by("-anio_vigencia").first()
    festivos_count = DiaFestivo.objects.filter(fecha__year=anio).count()

    return {
        "anio": anio,
        "debe_mostrarse": configuracion is None or not configuracion.completado,
        "configuracion_existe": configuracion is not None,
        "completado": configuracion.completado if configuracion else False,
        "convenio_activo_id": convenio_activo.id if convenio_activo else None,
        "convenio_activo_nombre": str(convenio_activo) if convenio_activo else None,
        "festivos_cargados": festivos_count,
    }


def confirmar_convenio_para_anio(anio, convenio, usuario):
    """
    Paso 1 del wizard: confirma (o cambia) el convenio vigente para el
    año. Si se indica un convenio distinto al actualmente activo, lo
    marca como el único activo (desactivando los demás), ya que solo
    puede haber un convenio activo a la vez en el sistema.
    """
    if not convenio.activo:
        ConvenioColectivo.objects.exclude(pk=convenio.pk).update(activo=False)
        convenio.activo = True
        convenio.save(update_fields=["activo"])

    configuracion, _ = ConfiguracionAnual.objects.get_or_create(anio=anio)
    configuracion.convenio = convenio
    configuracion.save(update_fields=["convenio"])

    return configuracion


def guardar_festivos_anio(anio, festivos_data, usuario):
    """
    Paso 2 del wizard: sustituye los festivos de empresa registrados
    para `anio` por la lista indicada (festivos_data: lista de dicts
    con 'fecha', 'nombre', 'tipo'). Se sustituyen en bloque porque
    suele revisarse la lista completa cada año, no festivo a festivo.
    """
    DiaFestivo.objects.filter(fecha__year=anio).delete()

    creados = []
    for item in festivos_data:
        festivo = DiaFestivo.objects.create(
            fecha=item["fecha"], nombre=item["nombre"], tipo=item.get("tipo", DiaFestivo.Tipo.NACIONAL)
        )
        creados.append(festivo)

    return creados


def completar_wizard(anio, usuario):
    """
    Marca la configuración del año como completada. Solo se permite si
    ya hay un convenio asociado (paso 1 hecho); los festivos son
    opcionales (una empresa podría no tener festivos propios más allá
    de los nacionales, que se pueden cargar después).
    """
    configuracion, _ = ConfiguracionAnual.objects.get_or_create(anio=anio)

    if configuracion.convenio_id is None:
        raise ValueError("Debes confirmar el convenio aplicable antes de completar el wizard.")

    configuracion.completado = True
    configuracion.completado_por = usuario
    configuracion.completado_en = timezone.now()
    configuracion.save()

    return configuracion
