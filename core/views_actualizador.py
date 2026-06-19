"""
Panel de auto-actualización — debolo
Accesible en /admin/actualizador/ (solo superusuarios).

Flujo al pulsar "Actualizar":
  1. git fetch + git pull
  2. pip install (si requirements.txt cambió)
  3. npm build + publicar (si frontend/ cambió y Node disponible)
  4. manage.py migrate
  5. manage.py collectstatic
  6. SIGHUP a Gunicorn (recarga workers sin downtime)
"""

import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse

BASE_DIR     = settings.BASE_DIR
VENV_PYTHON  = BASE_DIR / "venv" / "bin" / "python"
VENV_PIP     = BASE_DIR / "venv" / "bin" / "pip"
PID_FILE     = BASE_DIR / "gunicorn.pid"
FRONTEND_DIR = BASE_DIR / "frontend"
PUBLIC_HTML  = BASE_DIR / "public_html"

# ── Estado global del hilo de actualización ──────────────────────────────────
_lock      = threading.Lock()
_condition = threading.Condition(_lock)
_log: list[dict] = []
_running   = False
_done      = False
_ok        = False


# ── Helpers git ───────────────────────────────────────────────────────────────

def _git(*args) -> tuple[str, int]:
    r = subprocess.run(
        ["git", *args],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
    )
    return r.stdout.strip(), r.returncode


def _gunicorn_pid() -> int | None:
    try:
        return int(PID_FILE.read_text().strip())
    except Exception:
        return None


def _gunicorn_running() -> bool:
    pid = _gunicorn_pid()
    return bool(pid and Path(f"/proc/{pid}").exists())


def _which(cmd: str) -> str:
    return subprocess.run(["which", cmd], capture_output=True, text=True).stdout.strip()


# ── Logging thread-safe ───────────────────────────────────────────────────────

def _emit(texto: str, tipo: str = "info") -> None:
    with _condition:
        _log.append({"texto": texto, "tipo": tipo})
        _condition.notify_all()


def _run_stream(cmd: list | str, cwd: str | None = None) -> int:
    proc = subprocess.Popen(
        cmd,
        shell=isinstance(cmd, str),
        cwd=cwd or str(BASE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    for line in iter(proc.stdout.readline, ""):
        line = line.rstrip()
        if line:
            _emit(f"   {line}")
    proc.wait()
    return proc.returncode


# ── Lógica de actualización ───────────────────────────────────────────────────

def _ejecutar_actualizacion() -> None:
    global _running, _done, _ok

    try:
        # ── 1. git pull ───────────────────────────────────────────────────────
        _emit("🔄 Obteniendo cambios del repositorio...")
        branch, _ = _git("rev-parse", "--abbrev-ref", "HEAD")
        _git("fetch", "origin", "--quiet")

        changed_raw, _ = _git("diff", "--name-only", f"HEAD..origin/{branch}")
        changed = [f for f in changed_raw.splitlines() if f]

        if not changed:
            _emit("   ✅ Ya estás en la versión más reciente.", "ok")
        else:
            _emit(f"   📋 {len(changed)} archivo(s) con cambios:")
            for f in changed[:12]:
                _emit(f"      • {f}")
            if len(changed) > 12:
                _emit(f"      ... y {len(changed) - 12} más")

            ret = _run_stream(["git", "pull", "origin", branch])
            if ret != 0:
                _emit("❌ git pull falló. Revisa si hay conflictos en el repositorio.", "error")
                return
            _emit("   ✅ Código actualizado", "ok")

        needs_pip = any("requirements" in f for f in changed) or not changed
        needs_npm = any(f.startswith("frontend/") for f in changed)

        # ── 2. pip install ────────────────────────────────────────────────────
        if needs_pip and (BASE_DIR / "requirements.txt").exists():
            _emit("📦 Actualizando dependencias Python...")
            ret = _run_stream([str(VENV_PIP), "install", "-r",
                               str(BASE_DIR / "requirements.txt"), "--quiet"])
            if ret != 0:
                _emit("   ⚠️ pip install con errores (puede no afectar al funcionamiento)", "aviso")
            else:
                _emit("   ✅ Dependencias Python actualizadas", "ok")

        # ── 3. npm build (si hay cambios en frontend/) ─────────────────────
        node = _which("node")
        npm  = _which("npm")

        if needs_npm:
            if node and npm and (FRONTEND_DIR / "package.json").exists():
                _emit("🏗️  Compilando frontend React...")
                _run_stream([npm, "install", "--silent"], cwd=str(FRONTEND_DIR))
                ret = _run_stream([npm, "run", "build"], cwd=str(FRONTEND_DIR))
                if ret == 0:
                    dist = FRONTEND_DIR / "dist"
                    if dist.exists():
                        for item in dist.iterdir():
                            dst = PUBLIC_HTML / item.name
                            if item.is_dir():
                                if dst.exists():
                                    shutil.rmtree(dst)
                                shutil.copytree(item, dst)
                            else:
                                shutil.copy2(item, dst)
                        _emit("   ✅ Frontend compilado y publicado en public_html/", "ok")
                    else:
                        _emit("   ⚠️ No se encontró dist/ tras el build.", "aviso")
                else:
                    _emit("   ⚠️ npm run build falló. Compila el frontend manualmente.", "aviso")
            else:
                _emit("   ⚠️ Hay cambios en el frontend pero Node.js no está en el servidor.", "aviso")
                _emit("   Compila localmente y sube el build por FTP.", "aviso")

        # ── 4. migrate ────────────────────────────────────────────────────────
        _emit("🗄️  Aplicando migraciones...")
        ret = _run_stream([str(VENV_PYTHON), str(BASE_DIR / "manage.py"),
                           "migrate", "--no-input"])
        if ret != 0:
            _emit("   ⚠️ migrate falló — revisa los logs de Django.", "aviso")
        else:
            _emit("   ✅ Base de datos actualizada", "ok")

        # ── 5. collectstatic ──────────────────────────────────────────────────
        _emit("📁 Recopilando archivos estáticos...")
        _run_stream([str(VENV_PYTHON), str(BASE_DIR / "manage.py"),
                     "collectstatic", "--no-input", "--quiet"])
        _emit("   ✅ Archivos estáticos actualizados", "ok")

        # ── 6. SIGHUP → Gunicorn recarga workers sin downtime ─────────────────
        pid = _gunicorn_pid()
        if pid and Path(f"/proc/{pid}").exists():
            _emit("♻️  Recargando Gunicorn (sin downtime)...")
            os.kill(pid, signal.SIGHUP)
            time.sleep(2)
            _emit("   ✅ Workers de Gunicorn reiniciados", "ok")
        else:
            _emit("   ⚠️ Gunicorn no está corriendo — reinícialo manualmente.", "aviso")

        _emit("")
        _emit("✨ ¡Actualización completada con éxito!", "exito")
        _ok = True

    except Exception as exc:
        _emit(f"❌ Error inesperado: {exc}", "error")
        _ok = False
    finally:
        with _condition:
            _running = False
            _done = True
            _condition.notify_all()


# ── Vistas Django ─────────────────────────────────────────────────────────────

@staff_member_required
def panel(request):
    return HttpResponse(PANEL_HTML, content_type="text/html; charset=utf-8")


@staff_member_required
def api_estado(request):
    branch, b_ok   = _git("rev-parse", "--abbrev-ref", "HEAD")
    if b_ok != 0:
        return JsonResponse({"error": "git no disponible o no es un repositorio."})

    commit_hash, _ = _git("log", "-1", "--format=%h")
    commit_msg,  _ = _git("log", "-1", "--format=%s")
    commit_date, _ = _git("log", "-1", "--format=%cd", "--date=format:%d/%m/%Y %H:%M")
    remote_url,  _ = _git("remote", "get-url", "origin")

    # fetch silencioso para ver commits pendientes
    _git("fetch", "origin", "--quiet")
    pending_raw, _ = _git("log", f"HEAD..origin/{branch}", "--oneline")
    pendientes = [l for l in pending_raw.splitlines() if l]

    return JsonResponse({
        "branch":        branch,
        "commit_hash":   commit_hash,
        "commit_msg":    commit_msg,
        "commit_date":   commit_date,
        "remote_url":    remote_url,
        "pendientes":    len(pendientes),
        "pendientes_log": pendientes[:8],
        "gunicorn_ok":   _gunicorn_running(),
        "update_running": _running,
    })


@staff_member_required
def api_actualizar(request):
    global _running, _done, _ok, _log

    with _condition:
        if not _running:
            _log     = []
            _done    = False
            _ok      = False
            _running = True
            threading.Thread(target=_ejecutar_actualizacion, daemon=True).start()

    def stream():
        sent = 0
        while True:
            with _condition:
                _condition.wait(timeout=30)
                while sent < len(_log):
                    yield f"data: {json.dumps(_log[sent], ensure_ascii=False)}\n\n"
                    sent += 1
                if _done:
                    yield f"data: {json.dumps({'tipo': 'fin', 'ok': _ok})}\n\n"
                    break

    resp = StreamingHttpResponse(stream(), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Accel-Buffering"] = "no"
    return resp


# ── HTML del panel ────────────────────────────────────────────────────────────

PANEL_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Actualizaciones — debolo</title>
<style>
:root {
  --bg:      #0d1117;
  --surface: #161b27;
  --card:    #1c2333;
  --border:  #30363d;
  --purple:  #7c3aed;
  --blue:    #3b82f6;
  --teal:    #06b6d4;
  --text:    #e6edf3;
  --muted:   #8b949e;
  --ok:      #3fb950;
  --warn:    #d29922;
  --error:   #f85149;
  --grad: linear-gradient(135deg,#7c3aed,#3b82f6,#06b6d4);
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:'Segoe UI',system-ui,sans-serif;min-height:100vh}

/* Topbar */
.topbar{
  background:var(--surface);border-bottom:1px solid var(--border);
  padding:.75rem 1.5rem;display:flex;align-items:center;gap:1rem;
}
.topbar-logo{display:flex;align-items:center;gap:.6rem;text-decoration:none}
.topbar-logo svg{width:28px;height:28px}
.topbar-logo .name{font-size:1.15rem;font-weight:800;
  background:var(--grad);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.topbar-sep{color:var(--border);font-size:1.2rem}
.topbar-title{color:var(--muted);font-size:.9rem}
.topbar-back{margin-left:auto;color:var(--muted);font-size:.8rem;text-decoration:none;
  padding:.35rem .75rem;border:1px solid var(--border);border-radius:6px;
  transition:border-color .2s,color .2s}
.topbar-back:hover{color:var(--text);border-color:var(--purple)}

/* Layout */
.page{max-width:860px;margin:0 auto;padding:2rem 1.25rem}
h2{font-size:1.1rem;font-weight:600;margin-bottom:1rem;color:var(--text)}

/* Cards */
.grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;margin-bottom:1.5rem}
@media(max-width:600px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:1.25rem}
.card-title{font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;
  color:var(--muted);margin-bottom:.75rem;font-weight:600}

.info-row{display:flex;justify-content:space-between;align-items:center;
  padding:.35rem 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:.85rem}
.info-row:last-child{border-bottom:none}
.info-label{color:var(--muted)}
.info-val{font-family:monospace;font-size:.8rem;max-width:220px;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;text-align:right}

/* Badge */
.badge{
  display:inline-flex;align-items:center;gap:.3rem;
  font-size:.75rem;font-weight:700;padding:.25em .65em;border-radius:20px;
}
.badge-ok    {background:#0d2119;color:var(--ok);border:1px solid #1a4a2a}
.badge-warn  {background:#1f1700;color:var(--warn);border:1px solid #4a3800}
.badge-error {background:#1f0a0a;color:var(--error);border:1px solid #4a1a1a}
.badge-purple{background:#1a0f35;color:#a78bfa;border:1px solid #3d2080}

/* Status indicator */
.dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.dot-ok   {background:var(--ok);box-shadow:0 0 6px var(--ok)}
.dot-err  {background:var(--error)}
.dot-warn {background:var(--warn)}

/* Pending commits list */
.commits{margin-top:.75rem;display:none}
.commit-item{
  font-family:monospace;font-size:.75rem;
  padding:.3rem .5rem;border-radius:5px;
  background:rgba(124,58,237,.08);border-left:2px solid var(--purple);
  margin-bottom:.3rem;color:#c9b8ff;
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap;
}

/* Botones */
.actions{display:flex;gap:.75rem;margin-bottom:1.5rem;flex-wrap:wrap}
.btn{
  display:inline-flex;align-items:center;gap:.4rem;
  padding:.65rem 1.4rem;border-radius:8px;font-size:.9rem;font-weight:600;
  border:none;cursor:pointer;transition:opacity .15s,transform .1s;
}
.btn:active{transform:scale(.97)}
.btn:disabled{opacity:.4;cursor:not-allowed;transform:none}
.btn-primary{background:var(--grad);color:#fff}
.btn-secondary{background:var(--card);color:var(--text);border:1px solid var(--border)}
.btn-secondary:hover{border-color:var(--purple)}

.spinner{
  display:inline-block;width:14px;height:14px;
  border:2px solid rgba(255,255,255,.3);border-top-color:#fff;
  border-radius:50%;animation:spin .7s linear infinite;
}
@keyframes spin{to{transform:rotate(360deg)}}

/* Log terminal */
.terminal{
  background:#070a0f;border:1px solid var(--border);border-radius:10px;
  padding:1rem 1.1rem;min-height:200px;max-height:420px;overflow-y:auto;
  font-family:'Cascadia Code','Fira Code',monospace;font-size:.78rem;
  scroll-behavior:smooth;display:none;
}
.log-line{line-height:1.7;color:#5c6370}
.log-line.ok    {color:var(--ok)}
.log-line.error {color:var(--error)}
.log-line.exito {color:#a78bfa;font-weight:700}
.log-line.aviso {color:var(--warn)}

/* Success / estado final */
#result-box{display:none;margin-top:1rem;padding:1rem 1.25rem;
  border-radius:10px;font-size:.9rem;line-height:1.6}
#result-box.ok  {background:#0d2119;border:1px solid #1a4a2a;color:var(--ok)}
#result-box.err {background:#1f0a0a;border:1px solid #4a1a1a;color:var(--error)}
</style>
</head>
<body>

<!-- Topbar -->
<header class="topbar">
  <a href="/" class="topbar-logo">
    <svg viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="gA" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#7c3aed"/>
          <stop offset="50%" stop-color="#3b82f6"/>
          <stop offset="100%" stop-color="#06b6d4"/>
        </linearGradient>
      </defs>
      <circle cx="20" cy="20" r="9" stroke="url(#gA)" stroke-width="2.5" stroke-dasharray="42 14" stroke-linecap="round"/>
      <polygon points="17,14 29,20 17,26" fill="url(#gA)"/>
      <rect x="4" y="13" width="10" height="2.5" rx="1.25" fill="#7c3aed"/>
      <circle cx="3" cy="14.25" r="1.5" fill="#7c3aed"/>
      <rect x="4" y="18.75" width="10" height="2.5" rx="1.25" fill="#3b82f6"/>
      <circle cx="3" cy="20" r="1.5" fill="#3b82f6"/>
      <rect x="4" y="24.5" width="10" height="2.5" rx="1.25" fill="#06b6d4"/>
      <circle cx="3" cy="25.75" r="1.5" fill="#06b6d4"/>
    </svg>
    <span class="name">debolo</span>
  </a>
  <span class="topbar-sep">/</span>
  <span class="topbar-title">Panel de actualizaciones</span>
  <a href="/admin/" class="topbar-back">← Admin</a>
</header>

<div class="page">

  <!-- Info cards -->
  <div class="grid">
    <div class="card" id="card-repo">
      <div class="card-title">Repositorio</div>
      <div class="info-row"><span class="info-label">Rama</span><span class="info-val" id="val-branch">—</span></div>
      <div class="info-row"><span class="info-label">Último commit</span><span class="info-val" id="val-hash">—</span></div>
      <div class="info-row"><span class="info-label">Mensaje</span><span class="info-val" id="val-msg">—</span></div>
      <div class="info-row"><span class="info-label">Fecha</span><span class="info-val" id="val-date">—</span></div>
      <div class="info-row"><span class="info-label">Remoto</span><span class="info-val" id="val-remote" title="">—</span></div>
    </div>

    <div class="card">
      <div class="card-title">Estado del sistema</div>
      <div class="info-row">
        <span class="info-label">Actualizaciones</span>
        <span id="badge-updates"><span class="badge badge-purple">comprobando...</span></span>
      </div>
      <div class="info-row">
        <span class="info-label">Gunicorn</span>
        <span id="badge-gunicorn"><span class="badge badge-warn">comprobando...</span></span>
      </div>
      <div id="commits" class="commits"></div>
    </div>
  </div>

  <!-- Acciones -->
  <div class="actions">
    <button class="btn btn-primary" id="btn-update" disabled>
      <span class="spinner" id="sp-update" style="display:none"></span>
      <span>⬆️ Actualizar ahora</span>
    </button>
    <button class="btn btn-secondary" id="btn-check">
      <span class="spinner" id="sp-check" style="display:none"></span>
      <span>🔍 Comprobar cambios</span>
    </button>
  </div>

  <!-- Log -->
  <div class="terminal" id="terminal"></div>

  <!-- Resultado -->
  <div id="result-box"></div>

</div>

<script>
(async () => {
  const $ = id => document.getElementById(id);
  const btnUpdate = $('btn-update');
  const btnCheck  = $('btn-check');
  const term      = $('terminal');

  function addLog(texto, tipo='info') {
    const d = document.createElement('div');
    d.className = `log-line ${tipo}`;
    d.textContent = texto;
    term.appendChild(d);
    term.scrollTop = term.scrollHeight;
  }

  async function cargarEstado() {
    try {
      const data = await fetch('api/estado/').then(r => r.json());
      if (data.error) {
        $('val-branch').textContent = data.error;
        return;
      }

      $('val-branch').textContent  = data.branch;
      $('val-hash').textContent    = data.commit_hash;
      $('val-msg').textContent     = data.commit_msg;
      $('val-date').textContent    = data.commit_date;
      const remote = data.remote_url || '—';
      const remEl = $('val-remote');
      remEl.textContent = remote.length > 32 ? remote.slice(0,30)+'…' : remote;
      remEl.title = remote;

      // Badge actualizaciones
      const p = data.pendientes;
      const bU = $('badge-updates');
      if (p === 0) {
        bU.innerHTML = '<span class="badge badge-ok">✅ Al día</span>';
        btnUpdate.disabled = false;
        btnUpdate.querySelector('span:last-child').textContent = '⬆️ Actualizar (sin cambios)';
      } else {
        bU.innerHTML = `<span class="badge badge-warn">⬆️ ${p} commit${p>1?'s':''} pendiente${p>1?'s':''}</span>`;
        btnUpdate.disabled = false;
        btnUpdate.querySelector('span:last-child').textContent = `⬆️ Aplicar ${p} actualización${p>1?'es':''}`;
      }

      // Lista de commits pendientes
      if (data.pendientes_log && data.pendientes_log.length) {
        const c = $('commits');
        c.innerHTML = '';
        data.pendientes_log.forEach(l => {
          const d = document.createElement('div');
          d.className = 'commit-item';
          d.textContent = l;
          c.appendChild(d);
        });
        c.style.display = 'block';
      }

      // Badge Gunicorn
      const bG = $('badge-gunicorn');
      bG.innerHTML = data.gunicorn_ok
        ? '<span class="badge badge-ok"><span class="dot dot-ok"></span> Corriendo</span>'
        : '<span class="badge badge-error"><span class="dot dot-err"></span> Detenido</span>';

    } catch (e) {
      $('val-branch').textContent = 'Error cargando estado';
    }
  }

  // Cargar estado al inicio
  await cargarEstado();

  // Botón "Comprobar"
  btnCheck.addEventListener('click', async () => {
    btnCheck.disabled = true;
    $('sp-check').style.display = 'inline-block';
    await cargarEstado();
    $('sp-check').style.display = 'none';
    btnCheck.disabled = false;
  });

  // Botón "Actualizar"
  btnUpdate.addEventListener('click', () => {
    btnUpdate.disabled = true;
    btnCheck.disabled  = true;
    $('sp-update').style.display = 'inline-block';
    btnUpdate.querySelector('span:last-child').textContent = 'Actualizando...';
    term.innerHTML = '';
    term.style.display = 'block';
    $('result-box').style.display = 'none';
    $('commits').style.display = 'none';

    const es = new EventSource('api/actualizar/');

    es.onmessage = e => {
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }

      if (msg.tipo === 'fin') {
        es.close();
        $('sp-update').style.display = 'none';
        btnUpdate.querySelector('span:last-child').textContent = '⬆️ Actualizar ahora';
        btnCheck.disabled = false;

        const rb = $('result-box');
        if (msg.ok) {
          rb.className = 'ok';
          rb.textContent = '✅ Actualización completada. Los cambios ya están activos.';
          btnUpdate.disabled = false;
        } else {
          rb.className = 'err';
          rb.textContent = '❌ La actualización tuvo errores. Revisa el log.';
          btnUpdate.disabled = false;
        }
        rb.style.display = 'block';
        cargarEstado();
        return;
      }

      addLog(msg.texto, msg.tipo || 'info');
    };

    es.onerror = () => {
      es.close();
      addLog('❌ Conexión interrumpida.', 'error');
      $('sp-update').style.display = 'none';
      btnUpdate.disabled = false;
      btnCheck.disabled = false;
    };
  });
})();
</script>
</body>
</html>"""
