# TRASPASO DEL PROYECTO — Sistema de fichaje y producción audiovisual

> Documento de continuidad. Léelo entero antes de retomar el desarrollo.
> Recoge arquitectura, decisiones, estado real, pendientes y convenciones.
> Última actualización: junio 2026.

---

## 1. Qué es esto

Sistema web de **fichaje con geolocalización + gestión de personal +
gestión de producción audiovisual** (eventos, roles, material, alquileres,
irregularidades laborales, pactos con trabajadores externos). Pensado para
una empresa de ~16-50 trabajadores. Inspirado en herramientas tipo
Intratime pero ampliado a la operativa de producciones.

- **Backend**: Django 5.1 + Django REST Framework + JWT. BBDD configurable
  (SQLite o PostgreSQL).
- **Frontend**: React + Vite + Tailwind v4 (SPA independiente en `frontend/`).
- **Idioma de todo el código y la UI**: español (variables, modelos,
  comentarios, textos). Mantenerlo.
- **Repositorio GitHub del usuario**: https://github.com/pallop/fichaje-sistema
  (el usuario hace los `git push` manualmente desde su equipo).
- **Futuro**: apps móviles iOS/Android en React Native (no empezadas).

---

## 2. Cómo arrancar (desarrollo rápido)

```bash
# Backend
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.development .env            # usa SQLite, debug, email a consola
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver          # API en http://localhost:8000

# Frontend (otra terminal)
cd frontend
npm install
npm run dev                         # http://localhost:5173
```

El proxy de Vite redirige `/api` al backend en :8000, así que no hay
problemas de CORS en local. Login en `http://localhost:5173`.

Para despliegue en servidor: ver `DESPLIEGUE_VIRTUALMIN.md`.

---

## 3. Arquitectura del backend

### Apps Django (todas en español)

| App          | Responsabilidad |
|--------------|-----------------|
| `usuarios`   | User (email único), PerfilUsuario, EmpresaExterna, contratos, pactos de jornada de externos, recuperación de contraseña |
| `convenios`  | ConvenioColectivo, CategoriaConvenio, ResumenHorasAnual, DiaFestivo, ConfiguracionAnual, wizard anual |
| `calendario` | EventoTrabajo (+fases), RolProduccion, RolHabilitado, AsignacionEvento, BloqueoCalendario, SolicitudAusencia, Irregularidad, ChecklistItemEvento, MemoriaEvento, GeoZona, Proyecto, integración Google Calendar |
| `fichajes`   | Fichaje con geolocalización (Haversine + validación por geozona) |
| `material`   | CategoriaMaterial, Material, ProveedorAlquiler, ProveedorHabitualMaterial, AsignacionMaterial |
| `documentos` | Hojas de ruta, vehículos, tickets, documentos de material |
| `core`       | Notificacion, LogAuditoria, AuditoriaMiddleware, clases de permisos |
| `config`     | Proyecto Django (settings, urls, wsgi) |

### Decisiones de modelo importantes

- **PerfilUsuario** separa tipo (interno/externo) y rol de sistema
  (admin/gestor_rrhh/supervisor/trabajador). Tiene TipoJornada
  (completa/media/por_horas/personalizada) y PatronSemanal
  (lunes_viernes=5d / lunes_sabado=6d / lunes_domingo=7d). Property
  `dias_laborables_semana` y `horas_anuales_convenio`.
- **EventoTrabajo.Fase** (TextChoices) con transiciones controladas:
  `planificado → en_curso → terminado → pendiente_entrega → facturacion`,
  más `cancelado`. Hay un dict `TRANSICIONES_PERMITIDAS` y el método
  `transicion_fase_permitida()`. La fase es read-only en el serializer
  (arranca en planificado; se cambia solo vía endpoint cambiar-fase).
- **AsignacionEvento** usa rol FK (no texto) y fechas desnormalizadas
  (fecha_inicio/fecha_fin sincronizadas por señal) para una constraint
  EXCLUDE de PostgreSQL que evita solapamientos. OJO: esa constraint es
  Postgres-only; en SQLite la migración la omite (condicional por vendor).
- **Irregularidad**: tipos = descanso_entre_jornadas, descanso_semanal,
  exceso_horas_extra, solapamiento_forzado, bloqueo_no_respetado,
  asignacion_sin_rol. Gravedad = baja/media/alta. Se detectan
  automáticamente (signals + lógica en deteccion_irregularidades.py).
- **Material.nombre** es TextField (sin límite) porque el inventario real
  del usuario tenía nombres larguísimos. Las cantidades son Decimal y la
  importación cuantiza con Decimal para evitar errores de coma flotante.
- **SolicitudAusencia.fijada_por_empresa** (bool): distingue vacaciones
  impuestas por la empresa (sujetas a límite legal) de las pedidas por el
  trabajador (sin límite).

### Lógica de negocio destacable (no romper sin entenderla)

- **Motor de sugerencia de personal** (`calendario/motor_sugerencia.py`):
  puntúa candidatos para un rol en un evento. +100 si habilitado + nivel*5,
  -50 si no habilitado (último recurso), +0.5*déficit_horas (prioriza a
  quien va corto de horas), -15 por irregularidad reciente (90d), -1000 si
  no disponible. Ordena por puntuación.
- **Disponibilidad de material** (`material/disponibilidad.py`):
  `comprobar_disponibilidad_y_sugerir` calcula déficit por fechas solapadas
  y sugiere el proveedor de alquiler habitual más reciente. Al confirmar
  alquiler se registra el proveedor para recordarlo la próxima vez.
- **Límite legal de vacaciones de empresa**
  (`calendario/gestion_vacaciones.py`): el convenio define
  `porcentaje_max_vacaciones_fijadas_empresa` (def. 50%, ET art. 38). La
  empresa solo puede imponer ese % de los días anuales. La asignación en
  bloque valida a TODOS antes de crear nada: si uno excede, se bloquea
  toda la operación (lanza `LimiteVacacionesExcedidoError` con .errores
  estructurado).
- **Congelación de horas en bloqueos** (`gestion_bloqueos.py`): idempotente
  (comprueba horas_congeladas>0 antes de recalcular).
- **Clonado de eventos** (`clonado_eventos.py`): copia personal+rol +
  material + checklist (reiniciado), fase=planificado, enlaza vía
  `clonado_desde`. La memoria del evento origen queda consultable desde el
  clon.
- **Wizard anual** (`convenios/wizard.py`): comprueba si el año está
  configurado; pasos = confirmar convenio + festivos; solo se completa si
  hay convenio confirmado.

---

## 4. API REST — endpoints principales

Base: `/api/`. Auth JWT: `POST /api/token/` y `/api/token/refresh/`.
Listas paginadas (PageNumberPagination, PAGE_SIZE=50) → respuesta
`{count, next, previous, results}`. **El frontend lee `data.results ?? data`.**

### usuarios (`/api/usuarios/`)
- `perfiles/` (CRUD, filtros: tipo, rol, empresa_externa, bloqueado)
- `mi-perfil/`, `perfiles-visibles/`
- `alta/` (POST, crea User+PerfilUsuario)
- `<id>/bloquear/` (POST, body: bloqueado, motivo — motivo obligatorio al bloquear)
- `password/reset/`, `password/reset/confirmar/`
- `importar/`, `importar/plantilla/`, `exportar/`
- `pactos-jornada/`, `fichajes-manuales-externos/`

### convenios (`/api/convenios/`)
- `convenios/`, `categorias/`, `resumenes-horas/`, `festivos/`, `configuraciones-anuales/`
- `mis-horas/`
- `wizard/estado/`, `wizard/confirmar-convenio/`, `wizard/guardar-festivos/`, `wizard/completar/`

### calendario (`/api/calendario/`)
- `eventos/` (CRUD; fase read-only)
- `eventos/<id>/cambiar-fase/` (POST, body: fase, notas)
- `eventos/<id>/sugerir-personal/?rol=<id>` (GET → sugerencias puntuadas)
- `eventos/<id>/clonar/` (POST)
- `asignaciones/` (CRUD personal↔evento), `asignar-personal-bloque/`
- `asignar-vacaciones-bloque/` (POST, varios perfiles a la vez)
- `geozonas/`, `proyectos/`, `roles/`, `roles-habilitados/`
- `bloqueos/`, `solicitudes-ausencia/`
- `irregularidades/` (solo lectura), `irregularidades/<id>/resolver/`, `irregularidades/resumen/`
- `checklist/`, `memorias/`, `plantillas-evento/`
- `google/conectar|callback|estado|desconectar|sincronizar/`

### fichajes (`/api/fichajes/`)
- `registrar/` (POST: tipo, timestamp, latitud, longitud, precision_metros, dispositivo, evento_asociado)
- `mis-fichajes/?desde=YYYY-MM-DD&hasta=YYYY-MM-DD`
- `<id>/editar/`, `exportar/`, `admin/` (viewset)
- tipos de fichaje: entrada, salida, inicio_pausa, fin_pausa

### material (`/api/material/`)
- `material/` (CRUD; destroy desactiva si hay historial), `categorias/`
- `proveedores-alquiler/`, `proveedores-habituales/`
- `material-evento/` (CRUD asignaciones)
- `eventos/<id>/asignar-material/` (POST con detección de déficit:
  si falta stock y `confirmar_con_alquiler=false`, responde
  `requiere_confirmacion=true` + deficit + proveedor_sugerido)
- `importar/` (multipart: archivo + modo=actualizar|reemplazar), `importar/plantilla/`, `exportar/`

### documentos (`/api/documentos/`)
- `documentos/`, `vehiculos/`, `asignaciones-vehiculo/`, `mis-documentos/`, `documentos/<id>/validar/`

---

## 5. Frontend — estado actual

Stack: Vite + React + Tailwind v4 (plugin `@tailwindcss/vite`, NO postcss).
Tema oscuro técnico propio en `src/index.css` con variables `@theme`
(`--color-fondo/panel/panel-alt/borde/texto/texto-tenue/acento(#2dd4a7)/
aviso/error`). Acento verde-menta tipo "grabación". Todo en español.

### Estructura `frontend/src/`
- `api/`: `client.js` (axios + JWT con refresh automático en 401, baseURL
  configurable vía `VITE_API_BASE_URL`, default `/api`), `auth.js`,
  `fichajes.js`, `eventos.js`, `catalogos.js`, `personal.js`, `material.js`,
  `irregularidades.js`.
- `context/AuthContext.jsx`: sesión, login, logout, restaura al recargar.
- `components/`: `Layout.jsx` (nav lateral con iconos inline),
  `RutaProtegida.jsx`, `BadgeFase.jsx`, `FichaEvento.jsx`,
  `FormularioEvento.jsx`, `AsignarPersonal.jsx`, `AsignarMaterial.jsx`,
  `FichaPersona.jsx`, `FormularioPersona.jsx`, `FormularioMaterial.jsx`.
- `hooks/useGeolocalizacion.js`, `utils/fechas.js`.
- `pages/`: `Login`, `Fichaje`, `Calendario`, `Personal`, `Material`,
  `Irregularidades`.

### Pantallas COMPLETADAS y validadas E2E (contra API real)
1. **Login** — JWT, refresh automático, rutas protegidas.
2. **Fichaje** — botón circular tipo grabación, geolocalización real,
   determina siguiente acción lógica (entrada→pausa/salida...), avisa si
   fuera de geozona, lista del día.
3. **Calendario** — vista mensual (lunes-domingo), navegación de meses,
   "Hoy", filtro por fase, píldoras de evento con color por fase, doble
   clic en día vacío → nuevo evento, clic en evento → ficha.
4. **Ficha de evento** — detalle, cambio de fase (solo transiciones
   legales), editar/eliminar con confirmación, **asignar/quitar personal**
   (con motor de sugerencia y semáforo de idoneidad), **asignar/quitar
   material** (con detección de déficit y sugerencia de alquiler).
5. **Formulario de evento** — crear/editar, datetime-local con zona
   horaria, desplegables de geozona/proyecto/encargado.
6. **Personal** — listado con búsqueda y filtros, alta de trabajador,
   edición, bloqueo/desbloqueo (motivo obligatorio).
7. **Material** — inventario con búsqueda/filtros, alta/edición/borrado,
   importación CSV/Excel (modo actualizar o reemplazar).
8. **Irregularidades** — tarjetas-resumen (total, sin resolver, por
   gravedad), lista filtrable, resolución con notas.

---

## 6. PENDIENTE (lo que falta por hacer)

### Frontend (backend ya listo para todo esto)
- **Wizard de configuración anual** (UI): convenio + festivos del año.
  Endpoints `wizard/*` listos.
- **Asignar vacaciones en bloque** (UI): selección múltiple de
  trabajadores con el límite legal. Endpoint `asignar-vacaciones-bloque/`.
- **Pactos de jornada de externos** (UI): alta, confirmación, consentimiento.
- **Plantillas / clonado de eventos** (UI): botón "clonar" en la ficha.
- **Gestión de bloqueos de calendario y solicitudes de ausencia** (UI).
- **Documentos y vehículos** (UI): hojas de ruta, tickets.
- **Integración Google Calendar** (UI): conectar/desconectar/sincronizar.
- **Mejoras**: paginación real en listas largas (ahora se trae la 1ª
  página de 50 y se filtra en cliente); pasar el filtro de fechas del
  calendario al backend en vez de filtrar en cliente.

### Backend (menor)
- Conectar `verificar_descanso_bloqueo` y `detectar_exceso_horas_extra` a
  tareas Celery periódicas / cron (las funciones existen, no se llaman
  por cron todavía).

### Más adelante
- Apps móviles iOS/Android (React Native) + notificaciones push (FCM).

---

## 7. Bugs ya corregidos (no reintroducir)

- `creado_por` debía ser `blank=True` en varios modelos.
- Constraint EXCLUDE de solapamiento: sin subconsultas, usando fechas
  desnormalizadas; migración condicional `vendor != 'postgresql'` para
  que SQLite no falle.
- pandas: datetime con timezones en export Excel → usar
  `timezone.localtime`.
- Importación de material: cuantizar con `Decimal(str(v)).quantize()` para
  evitar errores de coma flotante; `nombre` pasado a TextField.
- Doble descuento de horas en bloqueos → idempotencia.
- **Alta de usuario devolvía 500**: la vista serializaba la respuesta con
  `CrearUsuarioSerializer` (que no sabe representar un PerfilUsuario).
  Arreglado: devuelve el perfil con `PerfilUsuarioSerializer`.
- **PATCH parcial de perfil fallaba** pidiendo todos los campos:
  `partial_update = update` perdía `partial=True`. Arreglado con un
  `partial_update` propio que fija `kwargs["partial"]=True`.

---

## 8. Convenciones y forma de trabajar

- **Idioma**: todo en español, incluido el código. Mantenerlo.
- **Confirmar diseño antes de tocar modelos migrados**: preguntar al
  usuario antes de cambios de BBDD que requieran migración.
- **Validación sin Docker/Postgres en el sandbox de desarrollo**: se usa
  SQLite temporal (`/tmp/test_db*.sqlite3` con un settings temporal que
  hereda de config.settings y cambia DATABASES) + `manage.py check`.
- **Tests E2E**: como los servidores no persisten entre comandos, se
  arrancan Django (runserver) + Vite en UNA sola invocación de shell con
  `&`, se hacen las llamadas con curl, y se matan al final.
- **Tras cada avance**: `npm run build` para detectar errores de
  compilación; test E2E si aplica; reempaquetar el `.tar.gz` en
  `/mnt/user-data/outputs/`; el usuario lo sube a git manualmente.
- **Empaquetado**: excluir venv, node_modules, __pycache__, *.sqlite3,
  .env (real), frontend/dist, staticfiles.
- **Estilo de respuesta esperado por el usuario**: conciso, en español,
  mostrando avances concretos.

---

## 9. Configuración / despliegue

- **DB_ENGINE** en `.env`: `sqlite` o `postgresql`. SQLite vale para
  16-50 trabajadores; Postgres si hay más carga.
- Tres plantillas de entorno: `.env.development` (SQLite, debug),
  `.env.virtualmin` (servidor, SQLite por defecto con opción Postgres),
  `.env.example` (producción genérica con Postgres).
- **WhiteNoise** sirve los estáticos del admin desde Gunicorn (no hace
  falta Nginx solo para estáticos).
- `.gitignore` protege cualquier `.env` real; solo se versionan las
  plantillas `.env.example`, `.env.development`, `.env.virtualmin`.
- Guía completa de servidor: `DESPLIEGUE_VIRTUALMIN.md` (Gunicorn +
  systemd + proxy Apache; frontend compilado en public_html con rewrite
  SPA; /api, /admin, /static al backend).

---

## 10. Primeros pasos para quien retome esto

1. Arranca en local con SQLite (sección 2) y entra como superusuario.
2. Crea desde el admin (`/admin/`) o la UI: un convenio activo, alguna
   geozona, roles de producción, y un par de trabajadores, para tener
   datos con los que ver las pantallas.
3. Revisa las pantallas existentes (sección 5) para entender el patrón:
   cada página tiene su módulo en `api/`, y los formularios/fichas son
   modales reutilizables.
4. Para la siguiente pantalla, replica el patrón: módulo API → componente
   modal (ficha/formulario) → integración en la página → `npm run build`
   → test E2E → empaquetar.
5. El backend de lo pendiente (sección 6) ya está hecho y probado; es
   sobre todo trabajo de frontend conectando endpoints existentes.
