# Despliegue en Virtualmin — Sistema de Fichaje

## Flujo completo: de cero a funcionando

### Requisitos previos en el servidor
- Virtualmin con Apache + PHP (cualquier versión ≥ 7.4)
- Python 3.9+ instalado en el servidor (`python3 --version`)
- `mod_proxy` y `mod_proxy_http` habilitados en Apache
- PostgreSQL disponible (local o remoto)

---

## Paso 1 — Crear el dominio en Virtualmin

1. Virtualmin → *Create Virtual Server*
2. Rellena dominio, contraseña, activa Apache
3. Anota el usuario del sistema (`/home/USUARIO/`)

---

## Paso 2 — Subir los archivos del proyecto

Clona o sube el proyecto a la **raíz del dominio** (no dentro de `public_html/`):

```bash
# Opción A: git clone
git clone https://tu-repo.git /home/USUARIO/domains/TU_DOMINIO/

# Opción B: subir ZIP por SFTP/FTP y descomprimir
# Los archivos deben quedar así:
# /home/USUARIO/domains/TU_DOMINIO/
# ├── public_html/
# │   └── index.php   ← el instalador PHP
# ├── manage.py
# ├── config/
# ├── requirements.txt
# └── ...
```

**Importante:** La carpeta `public_html/` ya viene en el repositorio con el instalador.
Apache la sirve directamente sin necesidad de Gunicorn.

---

## Paso 3 — Entrar en la URL y seguir el instalador

Abre tu navegador y ve a:

```
https://TU_DOMINIO.com
```

Verás el **instalador PHP** que:

1. Comprueba que Python 3 esté disponible
2. Crea el entorno virtual Python (`venv/`)
3. Instala todas las dependencias (`pip install -r requirements.txt`)
4. Arranca Gunicorn en modo demonio (puerto 8001)
5. Configura el inicio automático (cron @reboot)
6. Crea `.htaccess` para que Apache proxy-pase las rutas del backend

Tras completarse, te redirige automáticamente al **wizard Django** (`/setup/`) donde configuras:
- Dominio y hosts permitidos
- Base de datos PostgreSQL
- Email (opcional)
- Usuario administrador

---

## Paso 4 — Compilar y subir el frontend React

En tu máquina de desarrollo:

```bash
cd frontend
npm install
npm run build
# Se genera la carpeta frontend/dist/
```

Sube el **contenido** de `frontend/dist/` a `public_html/`:

```
public_html/
├── index.html       ← build de React (Apache lo sirve en lugar de index.php)
├── assets/
│   ├── index-XXXX.js
│   └── index-XXXX.css
└── index.php        ← instalador (puedes borrarlo ya, Apache usa index.html)
```

Una vez subido `index.html`, Apache lo sirve automáticamente como página principal
(tiene prioridad sobre `index.php` según `DirectoryIndex`).

---

## Configuración Apache recomendada en Virtualmin

Ve a *Server Configuration → Apache Directives* y asegúrate de que el vhost tiene:

```apache
<Directory /home/USUARIO/domains/TU_DOMINIO/public_html>
    AllowOverride All
    Options +FollowSymLinks
</Directory>

# Habilitar mod_proxy si no está en el .htaccess
# (el instalador escribe el .htaccess automáticamente)
```

Si el `.htaccess` no funciona, añade manualmente al vhost:

```apache
ProxyPreserveHost On
ProxyPass /api/    http://127.0.0.1:8001/api/
ProxyPass /admin/  http://127.0.0.1:8001/admin/
ProxyPass /static/ http://127.0.0.1:8001/static/
ProxyPass /setup/  http://127.0.0.1:8001/setup/
```

---

## Gestión de Gunicorn

```bash
# Ver si está corriendo
cat /home/USUARIO/domains/TU_DOMINIO/gunicorn.pid | xargs ps -p

# Parar
kill $(cat /home/USUARIO/domains/TU_DOMINIO/gunicorn.pid)

# Arrancar manualmente
cd /home/USUARIO/domains/TU_DOMINIO
venv/bin/gunicorn config.wsgi:application \
    --bind 127.0.0.1:8001 --workers 3 --daemon \
    --pid gunicorn.pid --log-file gunicorn.log

# Ver logs
tail -f /home/USUARIO/domains/TU_DOMINIO/gunicorn.log
```

---

## Resumen del flujo completo

| Paso | Quién | Qué hace |
|------|-------|----------|
| 1 | Tú en Virtualmin | Crear dominio |
| 2 | Tú por FTP/SSH | Subir archivos del repo |
| 3 | **Navegador** | Abrir la URL → instalador PHP se encarga del resto |
| 4 | **Navegador** | Wizard Django: configurar BD, dominio, admin |
| 5 | Tú local + FTP | Compilar React y subir `dist/` a `public_html/` |
