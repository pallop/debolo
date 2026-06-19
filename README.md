# Sistema de fichaje y gestión de producción audiovisual

Sistema web para control de fichaje con geolocalización, gestión de personal
y producción audiovisual (eventos, roles, material, alquileres, irregularidades
laborales, pactos con trabajadores externos, etc.).

- **Backend**: Django + Django REST Framework + PostgreSQL, desplegable con Docker.
- **Frontend**: React + Vite + Tailwind (carpeta `frontend/`).

## Requisitos

- Python 3.12+
- Node.js 20+
- PostgreSQL 16 (o Docker)

## Arranque del backend (desarrollo)

### Opción rápida (SQLite, sin instalar nada más)

```bash
python -m venv venv
source venv/bin/activate        # En Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.development .env        # En Windows: copy .env.development .env

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Esto usa SQLite (un archivo local), email a la consola y modo debug.
No requiere PostgreSQL ni Redis.

### Opción producción (PostgreSQL)

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env            # Editar .env: DB_ENGINE=postgresql y credenciales

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

La API queda disponible en `http://localhost:8000/api/` y el panel de
administración de Django en `http://localhost:8000/admin/`.

Para desplegar en un servidor con Virtualmin, consulta
`DESPLIEGUE_VIRTUALMIN.md`.

## Arranque del frontend (desarrollo)

```bash
cd frontend
npm install
npm run dev
```

El frontend arranca en `http://localhost:5173`. En desarrollo, las llamadas a
`/api` se redirigen automáticamente al backend de Django (puerto 8000) mediante
el proxy de Vite, así que no hace falta configurar nada de CORS en local.

## Despliegue con Docker

```bash
docker compose up -d --build
```

Esto levanta PostgreSQL, Redis, el backend (Gunicorn), los workers de Celery y
Nginx como proxy inverso.

## Estructura del proyecto

| Carpeta        | Contenido |
|----------------|-----------|
| `usuarios/`    | Usuarios, perfiles, contratos, pactos de jornada de externos |
| `convenios/`   | Convenios colectivos, resumen de horas, festivos, wizard anual |
| `calendario/`  | Eventos, fases, roles de producción, asignaciones, irregularidades, vacaciones, Google Calendar |
| `fichajes/`    | Fichaje con geolocalización |
| `material/`    | Inventario, proveedores de alquiler, asignación de material a eventos |
| `documentos/`  | Hojas de ruta, tickets, material, vehículos |
| `core/`        | Notificaciones, auditoría, permisos |
| `frontend/`    | Aplicación React (SPA) |

## Estado actual

Backend funcional completo (modelos, API REST, admin, import/export Excel/CSV,
integración con Google Calendar, motor de sugerencia de personal, detección de
irregularidades, wizard de configuración anual). Frontend en desarrollo: por
ahora incluye login y el panel de fichaje.
