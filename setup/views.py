"""
Wizard de instalación integrado en Django.
Solo accesible mientras SETUP_MODE=True (no existe .env configurado).
Tras escribir .env y ejecutar las tareas iniciales, envía SIGHUP a
Gunicorn para que recargue la configuración automáticamente.
"""

import json
import os
import secrets
import signal
import subprocess
import sys
import threading
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt

BASE_DIR = Path(settings.BASE_DIR)

# ── Estado global de la instalación (proceso-local, una sola a la vez) ────────
_install_log: list = []
_install_done = False
_install_ok = False
_install_lock = threading.Lock()
_install_cond = threading.Condition(_install_lock)


def _solo_en_setup(fn):
    """Decorator: devuelve 403 si ya está configurado."""
    def wrapper(request, *args, **kwargs):
        if not getattr(settings, "SETUP_MODE", False):
            return HttpResponseForbidden("El sistema ya está configurado.")
        return fn(request, *args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper


# ─────────────────────────────────────────────────────────────────────────────
# Vista principal — devuelve el HTML del wizard
# ─────────────────────────────────────────────────────────────────────────────

@_solo_en_setup
def wizard(request):
    return HttpResponse(WIZARD_HTML, content_type="text/html; charset=utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# API — generar clave secreta
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@_solo_en_setup
def api_generar_clave(request):
    if request.method != "POST":
        return HttpResponse(status=405)
    clave = secrets.token_urlsafe(50)
    return _json({"clave": clave})


# ─────────────────────────────────────────────────────────────────────────────
# API — comprobar conexión PostgreSQL
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@_solo_en_setup
def api_comprobar_bd(request):
    if request.method != "POST":
        return HttpResponse(status=405)
    try:
        cfg = json.loads(request.body)
    except Exception:
        return _json({"ok": False, "error": "JSON inválido"})

    script = (
        "import psycopg2; "
        f"c=psycopg2.connect(dbname='{cfg.get('nombre','')}', "
        f"user='{cfg.get('usuario','')}', password='{cfg.get('password','')}', "
        f"host='{cfg.get('host','localhost')}', port={cfg.get('puerto',5432)}, "
        "connect_timeout=5); c.close(); print('OK')"
    )
    try:
        r = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True, timeout=10,
        )
        if "OK" in r.stdout:
            return _json({"ok": True})
        return _json({"ok": False, "error": r.stderr.strip() or "Sin respuesta"})
    except Exception as e:
        return _json({"ok": False, "error": str(e)})


# ─────────────────────────────────────────────────────────────────────────────
# API — iniciar instalación
# ─────────────────────────────────────────────────────────────────────────────

@csrf_exempt
@_solo_en_setup
def api_instalar(request):
    if request.method != "POST":
        return HttpResponse(status=405)
    global _install_log, _install_done, _install_ok

    try:
        cfg = json.loads(request.body)
    except Exception:
        return _json({"ok": False, "error": "JSON inválido"})

    # Reiniciar estado por si se reintenta
    with _install_cond:
        _install_log = []
        _install_done = False
        _install_ok = False

    threading.Thread(target=_ejecutar_instalacion, args=(cfg,), daemon=True).start()
    return _json({"ok": True})


# ─────────────────────────────────────────────────────────────────────────────
# API — stream SSE del log de instalación
# ─────────────────────────────────────────────────────────────────────────────

@_solo_en_setup
def api_log(request):
    def event_stream():
        sent = 0
        while True:
            with _install_cond:
                while sent < len(_install_log):
                    msg = _install_log[sent]
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                    sent += 1

                if _install_done and sent >= len(_install_log):
                    fin = json.dumps({"tipo": "fin", "ok": _install_ok})
                    yield f"data: {fin}\n\n"
                    return

                _install_cond.wait(timeout=15)

            yield ": heartbeat\n\n"

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    response["Content-Encoding"] = "identity"
    return response


# ─────────────────────────────────────────────────────────────────────────────
# Lógica de instalación (hilo separado)
# ─────────────────────────────────────────────────────────────────────────────

def _log(texto: str, tipo: str = "info"):
    with _install_cond:
        _install_log.append({"texto": texto, "tipo": tipo})
        _install_cond.notify_all()


def _run(cmd: list, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=str(BASE_DIR),
        capture_output=True, text=True,
        env=env or os.environ.copy(),
    )


def _generar_env(cfg: dict) -> str:
    dominio = cfg["dominio"]
    www = cfg.get("www", False)
    allowed = f"{dominio},www.{dominio}" if www else dominio
    origen = f"https://{dominio}"

    if cfg["bd_tipo"] == "sqlite":
        ruta = cfg.get("sqlite_path") or str(BASE_DIR / "db.sqlite3")
        bd_block = f"DB_ENGINE=sqlite\nDB_NAME={ruta}"
    else:
        bd_block = (
            f"DB_ENGINE=postgresql\n"
            f"DB_NAME={cfg['pg_nombre']}\n"
            f"DB_USER={cfg['pg_usuario']}\n"
            f"DB_PASSWORD={cfg['pg_password']}\n"
            f"DB_HOST={cfg.get('pg_host','localhost')}\n"
            f"DB_PORT={cfg.get('pg_puerto','5432')}"
        )

    if cfg.get("skip_email"):
        email_block = (
            "EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend\n"
            f"EMAIL_HOST=localhost\nEMAIL_PORT=587\nEMAIL_USE_TLS=True\n"
            f"EMAIL_HOST_USER=\nEMAIL_HOST_PASSWORD=\n"
            f"DEFAULT_FROM_EMAIL=no-reply@{dominio}"
        )
    else:
        tls = "True" if cfg.get("email_use_tls", True) else "False"
        email_block = (
            "EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend\n"
            f"EMAIL_HOST={cfg.get('email_host','localhost')}\n"
            f"EMAIL_PORT={cfg.get('email_port',587)}\n"
            f"EMAIL_USE_TLS={tls}\n"
            f"EMAIL_HOST_USER={cfg.get('email_user','')}\n"
            f"EMAIL_HOST_PASSWORD={cfg.get('email_pass','')}\n"
            f"DEFAULT_FROM_EMAIL={cfg.get('email_from','') or 'no-reply@' + dominio}"
        )

    return f"""# Generado por el wizard de instalación — {dominio}

# --- Django ---
DJANGO_SECRET_KEY={cfg['secret_key']}
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS={allowed}
CSRF_TRUSTED_ORIGINS={origen}

# --- Base de datos ---
{bd_block}

# --- CORS ---
CORS_ALLOWED_ORIGINS={origen}

# --- Email ---
{email_block}

# --- URLs ---
FRONTEND_URL={origen}

# --- Celery / Redis (opcional) ---
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0

# --- Google Calendar (opcional) ---
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
GOOGLE_OAUTH_REDIRECT_URI={origen}/api/calendario/google/callback/
"""


def _ejecutar_instalacion(cfg: dict):
    global _install_done, _install_ok

    try:
        # 1. Escribir .env
        _log("📝 Escribiendo archivo .env…")
        env_path = BASE_DIR / ".env"
        env_path.write_text(_generar_env(cfg), encoding="utf-8")
        _log("   ✅ .env creado", "ok")

        # 2. Migraciones
        _log("🗄️  Ejecutando migraciones…")
        r = _run([sys.executable, "manage.py", "migrate", "--noinput"])
        for linea in r.stdout.splitlines():
            if linea.strip():
                _log(f"   {linea}")
        if r.returncode != 0:
            _log(f"   ❌ {r.stderr.strip()}", "error")
            raise RuntimeError("migrate falló")
        _log("   ✅ Migraciones completadas", "ok")

        # 3. Collectstatic
        _log("📦 Recopilando archivos estáticos…")
        r = _run([sys.executable, "manage.py", "collectstatic", "--noinput"])
        lineas = [l for l in r.stdout.splitlines() if l.strip()]
        if lineas:
            _log(f"   {lineas[-1]}")
        if r.returncode != 0:
            _log(f"   ❌ {r.stderr.strip()}", "error")
            raise RuntimeError("collectstatic falló")
        _log("   ✅ Estáticos recopilados", "ok")

        # 4. Crear superusuario
        _log("👤 Creando usuario administrador…")
        script_su = """
import os, sys, django
sys.path.insert(0, '.')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from django.contrib.auth import get_user_model
User = get_user_model()
u, e = os.environ['_SU_USER'], os.environ['_SU_EMAIL']
p, f, l = os.environ['_SU_PASS'], os.environ.get('_SU_FIRST',''), os.environ.get('_SU_LAST','')
if User.objects.filter(username=u).exists():
    print('YA_EXISTE')
else:
    User.objects.create_superuser(username=u, email=e, password=p, first_name=f, last_name=l)
    print('CREADO')
"""
        env_vars = os.environ.copy()
        env_vars.update({
            "_SU_USER":  cfg["admin_username"],
            "_SU_EMAIL": cfg["admin_email"],
            "_SU_PASS":  cfg["admin_pass"],
            "_SU_FIRST": cfg.get("admin_first", ""),
            "_SU_LAST":  cfg.get("admin_last", ""),
        })
        r = _run([sys.executable, "-c", script_su], env=env_vars)
        if r.returncode != 0:
            _log(f"   ❌ {r.stderr.strip()}", "error")
            raise RuntimeError("createsuperuser falló")
        if "YA_EXISTE" in r.stdout:
            _log("   ⚠️ El usuario ya existía; se ha dejado intacto.")
        else:
            _log("   ✅ Usuario administrador creado", "ok")

        # 5. Reiniciar Gunicorn (SIGHUP al proceso padre)
        _log("♻️  Recargando servidor…")
        try:
            os.kill(os.getppid(), signal.SIGHUP)
            _log("   ✅ Gunicorn recibió la señal de recarga", "ok")
        except Exception:
            _log("   ⚠️ Reinicia manualmente: sudo systemctl restart fichaje", "aviso")

        _install_ok = True
        _log("🎉 ¡Instalación completada con éxito!", "exito")

    except Exception as exc:
        _log(f"❌ {exc}", "error")
        _install_ok = False

    finally:
        with _install_cond:
            _install_done = True
            _install_cond.notify_all()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _json(data: dict) -> HttpResponse:
    return HttpResponse(
        json.dumps(data, ensure_ascii=False),
        content_type="application/json",
    )


# ─────────────────────────────────────────────────────────────────────────────
# HTML del wizard (SPA embebida)
# ─────────────────────────────────────────────────────────────────────────────

WIZARD_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>debolo — Configuración inicial</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --fondo:#0d1117;--panel:#161b27;--panel-alt:#1c2333;
  --borde:#30363d;--texto:#e6edf3;--tenue:#8b949e;
  --acento:#7c3aed;--acento2:#6328c1;--azul:#3b82f6;--teal:#06b6d4;
  --aviso:#d29922;--error:#f85149;--ok:#3fb950;
  --radio:8px;
  --grad:linear-gradient(135deg,#7c3aed,#3b82f6,#06b6d4);
}
body{background:var(--fondo);color:var(--texto);font-family:system-ui,sans-serif;
  min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:2rem 1rem}
h1{color:var(--acento);font-size:1.4rem;font-weight:700;letter-spacing:-.5px}
h2{font-size:1.1rem;font-weight:600;margin-bottom:.5rem}
p,li{color:var(--tenue);font-size:.9rem;line-height:1.6}
a{color:var(--acento)}
label{display:block;font-size:.85rem;color:var(--tenue);margin-bottom:.25rem}
input,select{width:100%;padding:.55rem .75rem;background:var(--panel-alt);
  border:1px solid var(--borde);border-radius:var(--radio);color:var(--texto);
  font-size:.9rem;outline:none;transition:border-color .2s}
input:focus,select:focus{border-color:var(--acento)}
input[type=checkbox]{width:auto}
.field{margin-bottom:1rem}
.row{display:grid;grid-template-columns:1fr 1fr;gap:1rem}
.hint{font-size:.78rem;color:var(--tenue);margin-top:.25rem}
.err{color:var(--error);font-size:.8rem;margin-top:.25rem;display:none}
.card{background:var(--panel);border:1px solid var(--borde);border-radius:12px;
  padding:2rem;width:100%;max-width:640px;margin-top:1.5rem}
.steps{display:flex;gap:.5rem;margin-bottom:2rem;flex-wrap:wrap}
.step-dot{width:28px;height:28px;border-radius:50%;display:flex;align-items:center;
  justify-content:center;font-size:.75rem;font-weight:700;border:2px solid var(--borde);
  color:var(--tenue);transition:all .3s;flex-shrink:0}
.step-dot.done{background:var(--acento);border-color:var(--acento);color:#0f1117}
.step-dot.active{border-color:var(--acento);color:var(--acento)}
.step-line{flex:1;height:2px;background:var(--borde);align-self:center;min-width:8px}
.step-line.done{background:var(--acento)}
.nav{display:flex;justify-content:space-between;margin-top:1.5rem;gap:1rem}
button{padding:.6rem 1.4rem;border-radius:var(--radio);border:none;cursor:pointer;
  font-size:.9rem;font-weight:600;transition:opacity .2s}
button:disabled{opacity:.4;cursor:not-allowed}
.btn-p{background:var(--grad);color:#fff}
.btn-p:hover:not(:disabled){opacity:.85}
.btn-s{background:var(--panel-alt);color:var(--texto);border:1px solid var(--borde)}
.btn-s:hover:not(:disabled){border-color:var(--acento)}
.btn-sm{padding:.4rem .8rem;font-size:.8rem}
.radio-opt{flex:1;border:2px solid var(--borde);border-radius:var(--radio);
  padding:.75rem 1rem;cursor:pointer;transition:border-color .2s;display:flex;
  align-items:flex-start;gap:.6rem}
.radio-opt.active{border-color:var(--acento)}
.radio-opt input{width:auto;margin-top:3px}
.opt-label{font-weight:600;font-size:.9rem}
.opt-desc{font-size:.78rem;color:var(--tenue)}
#log-box{background:#0a0c12;border:1px solid var(--borde);border-radius:var(--radio);
  padding:1rem;height:300px;overflow-y:auto;font-family:monospace;font-size:.8rem;line-height:1.6}
.log-info{color:var(--texto)}.log-ok{color:var(--ok)}.log-error{color:var(--error)}
.log-exito{color:var(--acento);font-weight:700}.log-aviso{color:var(--aviso)}
.resumen-row{display:flex;justify-content:space-between;padding:.4rem 0;
  border-bottom:1px solid var(--borde);font-size:.85rem}
.resumen-row span:first-child{color:var(--tenue)}
.resumen-row span:last-child{color:var(--texto);text-align:right;max-width:60%;word-break:break-all}
.alert{padding:.75rem 1rem;border-radius:var(--radio);font-size:.85rem;margin-bottom:1rem}
.alert-warn{background:#451a0333;border:1px solid var(--aviso);color:var(--aviso)}
.alert-ok{background:#052e1633;border:1px solid var(--ok);color:var(--ok)}
.final-steps{list-style:none;counter-reset:s}
.final-steps li{counter-increment:s;display:flex;gap:.75rem;margin-bottom:.75rem;align-items:flex-start}
.final-steps li::before{content:counter(s);background:var(--grad);color:#fff;
  border-radius:50%;width:22px;height:22px;display:flex;align-items:center;
  justify-content:center;font-weight:700;font-size:.75rem;flex-shrink:0;margin-top:.1rem}
code{background:var(--panel-alt);padding:.15rem .4rem;border-radius:4px;
  font-family:monospace;font-size:.82rem;color:var(--acento)}
.spinner{display:inline-block;width:16px;height:16px;border:2px solid var(--borde);
  border-top-color:var(--acento);border-radius:50%;animation:spin .8s linear infinite;vertical-align:middle}
@keyframes spin{to{transform:rotate(360deg)}}
#step-content>div{display:none}
#step-content>div.active{display:block}
</style>
</head>
<body>
<div style="text-align:center;margin-bottom:.75rem">
  <div style="display:inline-flex;align-items:center;gap:.7rem;margin-bottom:.4rem">
    <svg width="34" height="34" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs><linearGradient id="gW" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#7c3aed"/>
        <stop offset="50%" stop-color="#3b82f6"/>
        <stop offset="100%" stop-color="#06b6d4"/>
      </linearGradient></defs>
      <circle cx="20" cy="20" r="9" stroke="url(#gW)" stroke-width="2.5" stroke-dasharray="42 14" stroke-linecap="round"/>
      <polygon points="17,14 29,20 17,26" fill="url(#gW)"/>
      <rect x="4" y="13" width="10" height="2.5" rx="1.25" fill="#7c3aed"/>
      <circle cx="3" cy="14.25" r="1.5" fill="#7c3aed"/>
      <rect x="4" y="18.75" width="10" height="2.5" rx="1.25" fill="#3b82f6"/>
      <circle cx="3" cy="20" r="1.5" fill="#3b82f6"/>
      <rect x="4" y="24.5" width="10" height="2.5" rx="1.25" fill="#06b6d4"/>
      <circle cx="3" cy="25.75" r="1.5" fill="#06b6d4"/>
    </svg>
    <span style="font-size:1.65rem;font-weight:900;background:var(--grad);-webkit-background-clip:text;-webkit-text-fill-color:transparent">debolo</span>
  </div>
  <div><h1 style="font-size:1.1rem;font-weight:600;color:var(--texto)">Configuración inicial</h1></div>
</div>

<div class="card">
  <div class="steps" id="steps-bar"></div>

  <div id="step-content">

    <!-- 0: Bienvenida -->
    <div>
      <h2>Bienvenido</h2>
      <p style="margin:1rem 0">Este asistente configura el sistema. Al terminar habrá:</p>
      <ul style="padding-left:1.2rem;margin:.5rem 0 1rem">
        <li>Generado el archivo <code>.env</code> con tus ajustes.</li>
        <li>Ejecutado las migraciones de base de datos.</li>
        <li>Recopilado los archivos estáticos.</li>
        <li>Creado el primer usuario administrador.</li>
      </ul>
      <div class="alert alert-warn">
        ⚠️ Esta pantalla desaparecerá automáticamente una vez completada la instalación.
      </div>
    </div>

    <!-- 1: Dominio -->
    <div>
      <h2>Dominio y seguridad</h2>
      <div class="field">
        <label>Dominio principal *</label>
        <input id="dominio" type="text" placeholder="fichaje.tuempresa.com">
        <p class="hint">Sin protocolo. Ej: <code>fichaje.miempresa.com</code></p>
        <p class="err" id="err-dominio">El dominio es obligatorio.</p>
      </div>
      <div class="field">
        <label><input type="checkbox" id="www_tambien" checked style="margin-right:.4rem">
          Incluir también <code>www.dominio</code></label>
      </div>
      <div class="field">
        <label>Clave secreta de Django *</label>
        <div style="display:flex;gap:.5rem">
          <input id="secret_key" type="text" placeholder="Se generará automáticamente">
          <button class="btn-s btn-sm" onclick="generarClave()" type="button">Generar</button>
        </div>
        <p class="hint">Clave larga y aleatoria. Nunca la compartas.</p>
        <p class="err" id="err-secret">La clave es obligatoria.</p>
      </div>
    </div>

    <!-- 2: Base de datos -->
    <div>
      <h2>Base de datos</h2>
      <div style="display:flex;gap:1rem;margin-bottom:1rem">
        <label class="radio-opt active" id="opt-sqlite" onclick="selectBD('sqlite')">
          <input type="radio" name="bd_tipo" value="sqlite" checked>
          <div><div class="opt-label">SQLite</div>
          <div class="opt-desc">Sin instalar nada extra. Perfecto para 16–50 usuarios.</div></div>
        </label>
        <label class="radio-opt" id="opt-pg" onclick="selectBD('postgresql')">
          <input type="radio" name="bd_tipo" value="postgresql">
          <div><div class="opt-label">PostgreSQL</div>
          <div class="opt-desc">Recomendado para más carga.</div></div>
        </label>
      </div>
      <div id="bd-sqlite">
        <div class="field">
          <label>Ruta del archivo SQLite *</label>
          <input id="sqlite_path" type="text" placeholder="/home/USUARIO/domains/tu-dominio/private/fichaje.sqlite3">
          <p class="hint">Fuera de <code>public_html</code> para que no sea accesible.</p>
        </div>
      </div>
      <div id="bd-pg" style="display:none">
        <div class="row">
          <div class="field"><label>Nombre de la BD *</label>
            <input id="pg_nombre" type="text" placeholder="fichaje_db"></div>
          <div class="field"><label>Usuario *</label>
            <input id="pg_usuario" type="text" placeholder="fichaje_user"></div>
        </div>
        <div class="field"><label>Contraseña *</label>
          <input id="pg_password" type="password"></div>
        <div class="row">
          <div class="field"><label>Host</label>
            <input id="pg_host" type="text" value="localhost"></div>
          <div class="field"><label>Puerto</label>
            <input id="pg_puerto" type="number" value="5432"></div>
        </div>
        <button class="btn-s btn-sm" type="button" onclick="comprobarBD()" id="btn-check-bd">
          Comprobar conexión</button>
        <p id="bd-check-result" style="margin-top:.5rem;font-size:.82rem"></p>
      </div>
    </div>

    <!-- 3: Email -->
    <div>
      <h2>Correo electrónico</h2>
      <p style="margin-bottom:1rem">Para recuperación de contraseña y notificaciones.</p>
      <div class="field">
        <label><input type="checkbox" id="skip_email" onchange="toggleEmail()" style="margin-right:.4rem">
          Omitir por ahora (configuraré el correo manualmente después)</label>
      </div>
      <div id="email-fields">
        <div class="row">
          <div class="field"><label>Servidor SMTP *</label>
            <input id="email_host" type="text" placeholder="smtp.miempresa.com"></div>
          <div class="field"><label>Puerto</label>
            <input id="email_port" type="number" value="587"></div>
        </div>
        <div class="row">
          <div class="field"><label>Usuario SMTP</label>
            <input id="email_user" type="text" placeholder="no-reply@miempresa.com"></div>
          <div class="field"><label>Contraseña SMTP</label>
            <input id="email_pass" type="password"></div>
        </div>
        <div class="field"><label>Dirección de envío (FROM)</label>
          <input id="email_from" type="email" placeholder="no-reply@miempresa.com"></div>
        <div class="field">
          <label><input type="checkbox" id="email_tls" checked style="margin-right:.4rem">Usar TLS</label>
        </div>
      </div>
    </div>

    <!-- 4: Administrador -->
    <div>
      <h2>Cuenta de administrador</h2>
      <p style="margin-bottom:1rem">Primer usuario con acceso total al sistema.</p>
      <div class="row">
        <div class="field"><label>Nombre de usuario *</label>
          <input id="admin_username" type="text" placeholder="admin">
          <p class="err" id="err-username">Campo obligatorio.</p></div>
        <div class="field"><label>Correo electrónico *</label>
          <input id="admin_email" type="email" placeholder="admin@miempresa.com">
          <p class="err" id="err-aemail">Email inválido.</p></div>
      </div>
      <div class="field"><label>Nombre completo (opcional)</label>
        <input id="admin_nombre" type="text" placeholder="Ana García"></div>
      <div class="row">
        <div class="field"><label>Contraseña *</label>
          <input id="admin_pass" type="password">
          <p class="err" id="err-pass">Mínimo 8 caracteres.</p></div>
        <div class="field"><label>Confirmar contraseña *</label>
          <input id="admin_pass2" type="password">
          <p class="err" id="err-pass2">No coinciden.</p></div>
      </div>
    </div>

    <!-- 5: Resumen -->
    <div>
      <h2>Resumen</h2>
      <p style="margin-bottom:1rem">Revisa los datos antes de instalar.</p>
      <div id="resumen-content"></div>
    </div>

    <!-- 6: Instalación -->
    <div>
      <h2 id="inst-titulo">Instalando… <span class="spinner"></span></h2>
      <p id="inst-desc" style="margin-bottom:1rem;font-size:.85rem">Por favor, espera. Puede tardar un minuto.</p>
      <div id="log-box"></div>
    </div>

    <!-- 7: Completado -->
    <div>
      <h2 style="color:var(--acento)">✅ ¡Instalación completada!</h2>
      <p style="margin:1rem 0">El sistema está configurado. Próximos pasos:</p>
      <ol class="final-steps">
        <li>Si Gunicorn no se reinició automáticamente:<br>
          <code>sudo systemctl restart fichaje</code></li>
        <li>Compila el frontend (si no lo has hecho):<br>
          <code>cd frontend && npm install && npm run build</code><br>
          y sube <code>frontend/dist/</code> al <code>public_html</code> del dominio.</li>
        <li>Configura Apache en Virtualmin (ProxyPass + RewriteRule) según
          <code>DESPLIEGUE_VIRTUALMIN.md</code>.</li>
        <li>Accede a <a id="final-url" href="#" target="_blank"></a> e inicia sesión
          con el administrador que acabas de crear.</li>
      </ol>
      <div class="alert alert-warn" style="margin-top:1.5rem">
        ⚠️ Una vez reiniciado Gunicorn, esta página de configuración quedará desactivada.
      </div>
    </div>

  </div><!-- /step-content -->

  <div class="nav">
    <button class="btn-s" id="btn-prev" onclick="prev()" style="display:none">← Anterior</button>
    <div style="flex:1"></div>
    <button class="btn-p" id="btn-next" onclick="next()">Siguiente →</button>
  </div>
</div>

<script>
const PASOS = ['Inicio','Dominio','Base de datos','Email','Administrador','Resumen','Instalación','Listo'];
let paso = 0, iniciado = false;

function renderSteps() {
  const bar = document.getElementById('steps-bar');
  bar.innerHTML = '';
  PASOS.forEach((_, i) => {
    const dot = document.createElement('div');
    dot.className = 'step-dot' + (i < paso ? ' done' : i === paso ? ' active' : '');
    dot.textContent = i < paso ? '✓' : i + 1;
    dot.title = PASOS[i];
    bar.appendChild(dot);
    if (i < PASOS.length - 1) {
      const line = document.createElement('div');
      line.className = 'step-line' + (i < paso ? ' done' : '');
      line.style.cssText = 'flex:1;height:2px;align-self:center;min-width:8px;background:' + (i < paso ? 'var(--acento)' : 'var(--borde)');
      bar.appendChild(line);
    }
  });
}

function showStep(n) {
  document.querySelectorAll('#step-content>div').forEach((el, i) => el.classList.toggle('active', i === n));
  document.getElementById('btn-prev').style.display = n > 0 && n < 7 ? '' : 'none';
  const bn = document.getElementById('btn-next');
  if (n === 5) { bn.textContent = 'Instalar ✓'; bn.className = 'btn-p'; bn.style.display = ''; }
  else if (n >= 6) { bn.style.display = 'none'; }
  else { bn.textContent = 'Siguiente →'; bn.style.display = ''; }
  renderSteps();
}

function next() {
  if (!validar()) return;
  if (paso === 5) { instalar(); return; }
  if (paso === 1 && !document.getElementById('secret_key').value) generarClave();
  paso++;
  if (paso === 5) resumen();
  showStep(paso);
  window.scrollTo(0, 0);
}
function prev() { if (paso > 0 && paso < 7) { paso--; showStep(paso); window.scrollTo(0,0); } }

function validar() {
  const hide = id => document.getElementById(id).style.display = 'none';
  const show = id => document.getElementById(id).style.display = '';
  if (paso === 1) {
    let ok = true;
    if (!document.getElementById('dominio').value.trim()) { show('err-dominio'); ok = false; } else hide('err-dominio');
    if (!document.getElementById('secret_key').value.trim()) { show('err-secret'); ok = false; } else hide('err-secret');
    return ok;
  }
  if (paso === 2) {
    if (bdTipo() === 'sqlite' && !document.getElementById('sqlite_path').value.trim()) {
      alert('Introduce la ruta del archivo SQLite.'); return false;
    }
    if (bdTipo() === 'postgresql' && (!document.getElementById('pg_nombre').value.trim() || !document.getElementById('pg_usuario').value.trim())) {
      alert('Rellena al menos el nombre y usuario de PostgreSQL.'); return false;
    }
    return true;
  }
  if (paso === 4) {
    let ok = true;
    if (!document.getElementById('admin_username').value.trim()) { show('err-username'); ok = false; } else hide('err-username');
    const em = document.getElementById('admin_email').value.trim();
    if (!em || !em.includes('@')) { show('err-aemail'); ok = false; } else hide('err-aemail');
    const p1 = document.getElementById('admin_pass').value;
    if (p1.length < 8) { show('err-pass'); ok = false; } else hide('err-pass');
    if (p1 !== document.getElementById('admin_pass2').value) { show('err-pass2'); ok = false; } else hide('err-pass2');
    return ok;
  }
  return true;
}

function bdTipo() { return document.querySelector('input[name=bd_tipo]:checked').value; }
function selectBD(t) {
  document.getElementById('opt-sqlite').classList.toggle('active', t === 'sqlite');
  document.getElementById('opt-pg').classList.toggle('active', t === 'postgresql');
  document.querySelector(`input[value=${t}]`).checked = true;
  document.getElementById('bd-sqlite').style.display = t === 'sqlite' ? '' : 'none';
  document.getElementById('bd-pg').style.display = t === 'postgresql' ? '' : 'none';
}
function toggleEmail() {
  document.getElementById('email-fields').style.display = document.getElementById('skip_email').checked ? 'none' : '';
}

async function generarClave() {
  const r = await fetch('/setup/api/generar-clave/', {method: 'POST'});
  document.getElementById('secret_key').value = (await r.json()).clave;
}

async function comprobarBD() {
  const btn = document.getElementById('btn-check-bd');
  const out = document.getElementById('bd-check-result');
  btn.disabled = true; btn.textContent = 'Comprobando…'; out.textContent = '';
  const r = await fetch('/setup/api/comprobar-bd/', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      nombre: document.getElementById('pg_nombre').value,
      usuario: document.getElementById('pg_usuario').value,
      password: document.getElementById('pg_password').value,
      host: document.getElementById('pg_host').value,
      puerto: document.getElementById('pg_puerto').value,
    })
  });
  const d = await r.json();
  out.style.color = d.ok ? 'var(--ok)' : 'var(--error)';
  out.textContent = d.ok ? '✅ Conexión correcta.' : '❌ ' + d.error;
  btn.disabled = false; btn.textContent = 'Comprobar conexión';
}

function resumen() {
  const bd = bdTipo();
  const skip = document.getElementById('skip_email').checked;
  const rows = [
    ['Dominio', document.getElementById('dominio').value],
    ['Base de datos', bd === 'sqlite'
      ? 'SQLite — ' + document.getElementById('sqlite_path').value
      : 'PostgreSQL — ' + document.getElementById('pg_nombre').value + '@' + document.getElementById('pg_host').value],
    ['Email', skip ? 'Omitido' : document.getElementById('email_host').value || '—'],
    ['Admin usuario', document.getElementById('admin_username').value],
    ['Admin email', document.getElementById('admin_email').value],
  ];
  document.getElementById('resumen-content').innerHTML =
    rows.map(([k,v]) => `<div class="resumen-row"><span>${k}</span><span>${v}</span></div>`).join('');
}

function cfg() {
  const nombre = document.getElementById('admin_nombre').value.trim();
  const partes = nombre.split(' ');
  return {
    dominio: document.getElementById('dominio').value.trim(),
    www: document.getElementById('www_tambien').checked,
    secret_key: document.getElementById('secret_key').value.trim(),
    bd_tipo: bdTipo(),
    sqlite_path: document.getElementById('sqlite_path').value.trim(),
    pg_nombre: document.getElementById('pg_nombre').value.trim(),
    pg_usuario: document.getElementById('pg_usuario').value.trim(),
    pg_password: document.getElementById('pg_password').value,
    pg_host: document.getElementById('pg_host').value || 'localhost',
    pg_puerto: document.getElementById('pg_puerto').value || '5432',
    skip_email: document.getElementById('skip_email').checked,
    email_host: document.getElementById('email_host').value.trim(),
    email_port: document.getElementById('email_port').value || '587',
    email_use_tls: document.getElementById('email_tls').checked,
    email_user: document.getElementById('email_user').value.trim(),
    email_pass: document.getElementById('email_pass').value,
    email_from: document.getElementById('email_from').value.trim(),
    admin_username: document.getElementById('admin_username').value.trim(),
    admin_email: document.getElementById('admin_email').value.trim(),
    admin_first: partes[0] || '',
    admin_last: partes.slice(1).join(' ') || '',
    admin_pass: document.getElementById('admin_pass').value,
  };
}

async function instalar() {
  if (iniciado) return;
  iniciado = true;
  const config = cfg();
  paso++; showStep(paso); window.scrollTo(0, 0);
  await fetch('/setup/api/instalar/', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(config)
  });
  const logBox = document.getElementById('log-box');
  const es = new EventSource('/setup/api/log/');
  es.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (msg.tipo === 'fin') {
      es.close();
      if (msg.ok) {
        document.getElementById('inst-titulo').innerHTML = '✅ Completado';
        document.getElementById('inst-desc').textContent = '';
        const url = 'https://' + config.dominio + '/';
        const a = document.getElementById('final-url');
        a.href = url; a.textContent = url;
        setTimeout(() => { paso++; showStep(paso); }, 1200);
      } else {
        document.getElementById('inst-titulo').innerHTML = '❌ Error en la instalación';
        document.getElementById('inst-desc').textContent = 'Revisa los errores arriba y vuelve a intentarlo.';
        const bn = document.getElementById('btn-next');
        bn.style.display = ''; bn.textContent = 'Reintentar';
        bn.onclick = () => location.reload();
      }
      return;
    }
    const div = document.createElement('div');
    div.className = 'log-' + (msg.tipo || 'info');
    div.textContent = msg.texto;
    logBox.appendChild(div);
    logBox.scrollTop = logBox.scrollHeight;
  };
  es.onerror = () => {
    const div = document.createElement('div');
    div.className = 'log-aviso';
    div.textContent = '⚠️ Conexión perdida. Si la instalación terminó correctamente, recarga la página.';
    logBox.appendChild(div);
    es.close();
  };
}

generarClave();
showStep(0);
</script>
</body>
</html>"""
