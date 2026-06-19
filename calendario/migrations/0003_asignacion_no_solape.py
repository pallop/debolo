from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations


def crear_constraint_postgres(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        """
        ALTER TABLE calendario_asignacionevento
        ADD CONSTRAINT asignacion_sin_solape
        EXCLUDE USING gist (
            perfil_id WITH =,
            tsrange(fecha_inicio, fecha_fin) WITH &&
        );
        """
    )


def eliminar_constraint_postgres(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute(
        "ALTER TABLE calendario_asignacionevento DROP CONSTRAINT IF EXISTS asignacion_sin_solape;"
    )


class CondicionalBtreeGistExtension(BtreeGistExtension):
    """
    Variante de BtreeGistExtension que no falla en motores distintos de
    PostgreSQL (p.ej. SQLite en tests). En PostgreSQL se comporta
    exactamente igual que la operación original.
    """

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor != "postgresql":
            return
        super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor != "postgresql":
            return
        super().database_backwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):
    """
    Refuerzo a nivel de base de datos de la regla de negocio "un
    trabajador no puede tener dos eventos asignados con fechas
    solapadas". La validación principal ocurre en
    AsignacionEventoSerializer / AsignacionEvento.clean(); este
    constraint actúa como red de seguridad ante inserciones directas
    en BBDD (importaciones, scripts, etc.).

    Usa las columnas desnormalizadas fecha_inicio/fecha_fin de
    AsignacionEvento (sincronizadas automáticamente en
    AsignacionEvento.save() y mediante señal post_save de
    EventoTrabajo), ya que PostgreSQL no permite subconsultas dentro de
    un constraint EXCLUDE.

    Esta migración solo tiene efecto en PostgreSQL (producción); en
    otros motores (p.ej. SQLite usado en tests) es un no-op, por lo que
    la validación de aplicación sigue siendo la única protección.
    """

    dependencies = [
        ("calendario", "0002_initial"),
    ]

    operations = [
        CondicionalBtreeGistExtension(),
        migrations.RunPython(crear_constraint_postgres, eliminar_constraint_postgres),
    ]
