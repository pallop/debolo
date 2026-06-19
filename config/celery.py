import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


# --------------------------------------------------------------------
# Tareas periódicas
# --------------------------------------------------------------------
app.conf.beat_schedule = {
    "recalcular-resumen-horas-diario": {
        "task": "convenios.tasks.recalcular_resumenes_horas",
        "schedule": crontab(hour=2, minute=0),
    },
    "sincronizar-google-calendar": {
        "task": "calendario.tasks.sincronizar_google_calendar",
        "schedule": crontab(minute="*/15"),
    },
    "recordatorio-fichaje-pendiente": {
        "task": "fichajes.tasks.recordatorio_fichaje_pendiente",
        "schedule": crontab(minute=0, hour="*/1"),
    },
}
