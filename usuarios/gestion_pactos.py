from django.utils import timezone

from .models import ConsentimientoPactoExterno, PactoJornadaExterno


def obtener_pacto_vigente(perfil, evento=None):
    """
    Devuelve el pacto de jornada aplicable a un trabajador externo:
    primero busca un pacto específico para `evento` (el más reciente),
    y si no existe, cae al pacto por defecto del trabajador (el más
    reciente con evento=None).

    Devuelve None si nunca se ha pactado nada con ese trabajador.
    """
    if evento is not None:
        pacto_evento = (
            PactoJornadaExterno.objects.filter(perfil=perfil, evento=evento)
            .order_by("-creado_en")
            .first()
        )
        if pacto_evento:
            return pacto_evento

    return (
        PactoJornadaExterno.objects.filter(perfil=perfil, evento__isnull=True)
        .order_by("-creado_en")
        .first()
    )


def crear_nuevo_pacto(perfil, usuario_administracion, tipo_calculo, numero_jornadas=None,
                       horas_pactadas=None, notas="", evento=None, generar_enlace_consentimiento=True):
    """
    Crea un NUEVO registro de pacto de jornada (nunca edita uno
    existente, para conservar el histórico completo de cómo se pactó
    en cada momento). Queda pendiente de doble confirmación
    (administración + trabajador).

    Si `generar_enlace_consentimiento=True`, crea también el enlace
    público de consentimiento, pensado para externos que no usan la
    aplicación.
    """
    pacto = PactoJornadaExterno.objects.create(
        perfil=perfil,
        evento=evento,
        tipo_calculo=tipo_calculo,
        numero_jornadas=numero_jornadas,
        horas_pactadas=horas_pactadas,
        notas=notas,
        creado_por=usuario_administracion,
        confirmado_administracion=True,
        confirmado_administracion_en=timezone.now(),
    )

    if generar_enlace_consentimiento:
        ConsentimientoPactoExterno.objects.create(
            pacto=pacto,
            expira_en=timezone.now() + timezone.timedelta(days=30),
        )

    return pacto


def confirmar_pacto_desde_app(pacto, perfil_que_confirma):
    """
    El propio trabajador externo confirma el pacto desde la
    aplicación (si la usa).
    """
    if pacto.perfil_id != perfil_que_confirma.id:
        raise ValueError("Este pacto no corresponde a este trabajador.")

    pacto.confirmado_trabajador = True
    pacto.confirmado_trabajador_en = timezone.now()
    pacto.save(update_fields=["confirmado_trabajador", "confirmado_trabajador_en"])
    return pacto


def confirmar_pacto_via_enlace_publico(consentimiento, dni_nie_introducido, ip):
    """
    Confirma el pacto a través del enlace público de consentimiento
    (sin login), validando que el DNI/NIE introducido coincide con el
    del perfil del trabajador. No revela si el DNI es incorrecto por
    motivos distintos a la simple validación (mensaje genérico).
    """
    pacto = consentimiento.pacto

    if dni_nie_introducido.strip().upper() != pacto.perfil.dni_nie.strip().upper():
        return False, "El DNI/NIE introducido no coincide con el registrado para este acuerdo."

    if consentimiento.expira_en and timezone.now() > consentimiento.expira_en:
        return False, "Este enlace de consentimiento ha caducado. Solicita uno nuevo a administración."

    if consentimiento.aceptado:
        return False, "Este acuerdo ya fue aceptado anteriormente."

    consentimiento.dni_nie_introducido = dni_nie_introducido.strip().upper()
    consentimiento.aceptado = True
    consentimiento.aceptado_en = timezone.now()
    consentimiento.ip_aceptacion = ip
    consentimiento.save()

    pacto.confirmado_trabajador = True
    pacto.confirmado_trabajador_en = timezone.now()
    pacto.save(update_fields=["confirmado_trabajador", "confirmado_trabajador_en"])

    return True, "Acuerdo aceptado correctamente."
