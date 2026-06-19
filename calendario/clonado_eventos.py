from .models import AsignacionEvento, ChecklistItemEvento, EventoTrabajo


def clonar_evento_como_nuevo(evento_origen, fecha_inicio, fecha_fin, usuario, titulo=None):
    """
    Crea un nuevo EventoTrabajo a partir de uno existente (plantilla o
    evento anterior de uno cíclico), copiando:

      - Datos básicos (descripción, ubicación, geozona, proyecto).
      - Asignaciones de personal con su rol (el encargado también se
        copia si lo tenía).
      - Material asignado, con las mismas cantidades (no copia si
        estaba cubierto con alquiler: en el nuevo evento se vuelve a
        comprobar disponibilidad real, ya que el alquiler anterior no
        tiene por qué seguir disponible).
      - Checklist, reiniciado a completado=False.

    No copia el histórico de fases, las irregularidades ni la memoria
    del evento origen (esos pertenecen al evento concreto pasado), pero
    el nuevo evento queda enlazado a él vía `clonado_desde`, de forma
    que su memoria sigue siendo consultable como referencia.

    El nuevo evento siempre se crea en fase PLANIFICADO,
    independientemente de en qué fase estuviera el origen.
    """
    nuevo_evento = EventoTrabajo.objects.create(
        titulo=titulo or evento_origen.titulo,
        descripcion=evento_origen.descripcion,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        ubicacion=evento_origen.ubicacion,
        geozona=evento_origen.geozona,
        proyecto=evento_origen.proyecto,
        encargado=evento_origen.encargado,
        fase=EventoTrabajo.Fase.PLANIFICADO,
        clonado_desde=evento_origen,
        creado_por=usuario,
    )

    for asignacion in evento_origen.asignaciones.select_related("perfil", "rol").all():
        AsignacionEvento.objects.create(
            evento=nuevo_evento,
            perfil=asignacion.perfil,
            rol=asignacion.rol,
            creado_por=usuario,
        )

    from material.models import AsignacionMaterial

    for material_asignado in evento_origen.material_asignado.select_related("material").all():
        AsignacionMaterial.objects.create(
            evento=nuevo_evento,
            material=material_asignado.material,
            cantidad=material_asignado.cantidad,
            cubierto_con_alquiler=False,
            notas=f"Copiado de '{evento_origen.titulo}' (revisar disponibilidad)",
            creado_por=usuario,
        )

    for item in evento_origen.checklist.all():
        ChecklistItemEvento.objects.create(
            evento=nuevo_evento,
            texto=item.texto,
            orden=item.orden,
            completado=False,
        )

    return nuevo_evento
