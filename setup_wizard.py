#!/usr/bin/env python3
"""
setup_wizard.py — Wizard de instalación del Sistema de Fichaje
================================================================
Levanta un servidor web temporal (sin dependencias extra) para
configurar la aplicación de forma visual desde el navegador.

Uso:
    python setup_wizard.py                # puerto 8080 por defecto
    python setup_wizard.py --puerto 9000  # puerto personalizado
    python setup_wizard.py --forzar       # re-ejecutar aunque ya exista .env

El script imprime en pantalla la URL con el token de acceso único.
Ábrela en el navegador desde la misma red que el servidor.
"""

import argparse
import json
import os
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# ── Directorio raíz del proyecto (donde está manage.py) ──────────────────────
BASE_DIR = Path(__file__).parent.resolve()

# ── Estado global de la instalación ──────────────────────────────────────────
_install_log: list = []          # todos los mensajes emitidos
_install_done = False            # True cuando el proceso acaba
_install_ok   = False            # True si acabó sin errores
_install_lock = threading.Lock()
_install_cond = threading.Condition(_install_lock)

# ── Token de acceso único (se imprime en la terminal) ─────────────────────────
ACCESS_TOKEN = secrets.token_urlsafe(20)


# ─────────────────────────────────────────────────────────────────────────────
# HTML del wizard (SPA completa, embebida en el script)
# ─────────────────────────────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wizard de Instalación — Sistema de Fichaje</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
:root{
  --fondo:#0f1117;--panel:#1a1d27;--panel-alt:#222535;
  --borde:#2e3348;--texto:#e2e8f0;--tenue:#8892a4;
  --acento:#2dd4a7;--aviso:#f59e0b;--error:#ef4444;--ok:#22c55e;
  --radio:8px;
}
body{background:var(--fondo);color:var(--texto);font-family:system-ui,sans-serif;
  min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:2rem 1rem}
h1{color:var(--acento);font-size:1.4rem;font-weight:700;letter-spacing:-.5px}
h2{font-size:1.1rem;font-weight:600;margin-bottom:.5rem}
p,li{color:var(--tenue);font-size:.9rem;line-height:1.6}
a{color:var(--acento);text-decoration:none}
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
  color:var(--tenue);transition:all .3s}
.step-dot.done{background:var(--acento);border-color:var(--acento);color:#0f1117}
.step-dot.active{border-color:var(--acento);color:var(--acento)}
.step-line{flex:1;height:2px;background:var(--borde);align-self:center;min-width:8px}
.step-line.done{background:var(--acento)}
.nav{display:flex;justify-content:space-between;margin-top:1.5rem;gap:1rem}
button{padding:.6rem 1.4rem;border-radius:var(--radio);border:none;cursor:pointer;
  font-size:.9rem;font-weight:600;transition:opacity .2s}
button:disabled{opacity:.4;cursor:not-allowed}
.btn-primary{background:var(--acento);color:#0f1117}
.btn-primary:hover:not(:disabled){opacity:.85}
.btn-sec{background:var(--panel-alt);color:var(--texto);border:1px solid var(--borde)}
.btn-sec:hover:not(:disabled){border-color:var(--acento)}
.btn-sm{padding:.4rem .8rem;font-size:.8rem}
.radio-group{display:flex;gap:1rem;margin-bottom:1rem}
.radio-opt{flex:1;border:2px solid var(--borde);border-radius:var(--radio);
  padding:.75rem 1rem;cursor:pointer;transition:border-color .2s;display:flex;
  align-items:flex-start;gap:.6rem}
.radio-opt.active{border-color:var(--acento)}
.radio-opt input{width:auto;margin-top:3px}
.radio-opt .opt-label{font-weight:600;font-size:.9rem}
.radio-opt .opt-desc{font-size:.78rem;color:var(--tenue)}
#log-box{background:#0a0c12;border:1px solid var(--borde);border-radius:var(--radio);
  padding:1rem;height:320px;overflow-y:auto;font-family:monospace;font-size:.8rem;
  line-height:1.6}
.log-info{color:var(--texto)}
.log-ok{color:var(--ok)}
.log-error{color:var(--error)}
.log-exito{color:var(--acento);font-weight:700}
.tag{display:inline-block;padding:.2rem .6rem;border-radius:4px;font-size:.75rem;
  font-weight:600;margin:.1rem}
.tag-ok{background:#052e16;color:var(--ok)}
.tag-warn{background:#451a03;color:var(--aviso)}
.resumen-grid{display:grid;gap:.5rem}
.resumen-row{display:flex;justify-content:space-between;padding:.4rem 0;
  border-bottom:1px solid var(--borde);font-size:.85rem}
.resumen-row span:first-child{color:var(--tenue)}
.resumen-row span:last-child{color:var(--texto);text-align:right;max-width:60%;word-break:break-all}
.alert{padding:.75rem 1rem;border-radius:var(--radio);font-size:.85rem;margin-bottom:1rem}
.alert-warn{background:#451a0333;border:1px solid var(--aviso);color:var(--aviso)}
.alert-ok{background:#052e1633;border:1px solid var(--ok);color:var(--ok)}
.final-steps{list-style:none;counter-reset:steps}
.final-steps li{counter-increment:steps;display:flex;gap:.75rem;margin-bottom:.75rem;align-items:flex-start}
.final-steps li::before{content:counter(steps);background:var(--acento);color:#0f1117;
  border-radius:50%;width:22px;height:22px;display:flex;align-items:center;
  justify-content:center;font-weight:700;font-size:.75rem;flex-shrink:0;margin-top:.1rem}
code{background:var(--panel-alt);padding:.15rem .4rem;border-radius:4px;
  font-family:monospace;font-size:.82rem;color:var(--acento)}
.spinner{display:inline-block;width:18px;height:18px;border:2px solid var(--borde);
  border-top-color:var(--acento);border-radius:50%;animation:spin .8s linear infinite;vertical-align:middle}
@keyframes spin{to{transform:rotate(360deg)}}
#step-content > div{display:none}
#step-content > div.active{display:block}
</style>
</head>
<body>
<div style="text-align:center;margin-bottom:.5rem">
  <h1>⚙️ Wizard de Instalación</h1>
  <p style="margin-top:.25rem">Sistema de Fichaje</p>
</div>

<div class="card">
  <!-- Indicador de pasos -->
  <div class="steps" id="steps-bar"></div>

  <div id="step-content">

    <!-- PASO 0: Bienvenida -->
    <div>
      <h2>¡Bienvenido!</h2>
      <p style="margin:1rem 0">Este asistente te guiará por la configuración inicial del sistema.
      Al terminar habrá:</p>
      <ul style="padding-left:1.2rem;margin:.5rem 0 1rem">
        <li>Generado el archivo <code>.env</code> con tus ajustes.</li>
        <li>Ejecutado las migraciones de base de datos.</li>
        <li>Recopilado los archivos estáticos.</li>
        <li>Creado el primer usuario administrador.</li>
      </ul>
      <div class="alert alert-warn">
        ⚠️ Este wizard solo debe ejecutarse una vez, en el servidor de producción.
        Asegúrate de que el entorno virtual está activado antes de lanzarlo.
      </div>
    </div>

    <!-- PASO 1: Dominio y seguridad -->
    <div>
      <h2>Dominio y seguridad</h2>
      <div class="field">
        <label>Dominio principal *</label>
        <input id="dominio" type="text" placeholder="fichaje.tuempresa.com" required>
        <p class="hint">Sin protocolo ni barras. Ej: <code>fichaje.miempresa.com</code></p>
        <p class="err" id="err-dominio">El dominio es obligatorio.</p>
      </div>
      <div class="field">
        <label><input type="checkbox" id="www_tambien" checked style="margin-right:.4rem">
          Incluir también <code>www.dominio</code></label>
      </div>
      <div class="field">
        <label>Clave secreta de Django *</label>
        <div style="display:flex;gap:.5rem">
          <input id="secret_key" type="text" placeholder="Se generará automáticamente" required>
          <button class="btn-sec btn-sm" onclick="generarClave()" type="button">Generar</button>
        </div>
        <p class="hint">Clave larga y aleatoria. Nunca la compartas.</p>
        <p class="err" id="err-secret">La clave es obligatoria.</p>
      </div>
    </div>

    <!-- PASO 2: Base de datos -->
    <div>
      <h2>Base de datos</h2>
      <div class="radio-group">
        <label class="radio-opt active" id="opt-sqlite" onclick="selectBD('sqlite')">
          <input type="radio" name="bd_tipo" value="sqlite" checked>
          <div>
            <div class="opt-label">SQLite</div>
            <div class="opt-desc">Sencillo, sin instalar nada extra. Perfecto para 16–50 usuarios.</div>
          </div>
        </label>
        <label class="radio-opt" id="opt-pg" onclick="selectBD('postgresql')">
          <input type="radio" name="bd_tipo" value="postgresql">
          <div>
            <div class="opt-label">PostgreSQL</div>
            <div class="opt-desc">Recomendado para más carga o funciones avanzadas.</div>
          </div>
        </label>
      </div>

      <div id="bd-sqlite">
        <div class="field">
          <label>Ruta del archivo SQLite *</label>
          <input id="sqlite_path" type="text" placeholder="/home/USUARIO/domains/tu-dominio/private/fichaje.sqlite3">
          <p class="hint">Usa una ruta fuera de <code>public_html</code> para evitar que sea accesible desde la web.</p>
        </div>
      </div>

      <div id="bd-pg" style="display:none">
        <div class="row">
          <div class="field">
            <label>Nombre de la BD *</label>
            <input id="pg_nombre" type="text" placeholder="fichaje_db">
          </div>
          <div class="field">
            <label>Usuario *</label>
            <input id="pg_usuario" type="text" placeholder="fichaje_user">
          </div>
        </div>
        <div class="field">
          <label>Contraseña *</label>
          <input id="pg_password" type="password" placeholder="Contraseña de la BD">
        </div>
        <div class="row">
          <div class="field">
            <label>Host</label>
            <input id="pg_host" type="text" value="localhost">
          </div>
          <div class="field">
            <label>Puerto</label>
            <input id="pg_puerto" type="number" value="5432">
          </div>
        </div>
        <button class="btn-sec btn-sm" type="button" onclick="comprobarBD()" id="btn-check-bd">
          Comprobar conexión
        </button>
        <p id="bd-check-result" style="margin-top:.5rem;font-size:.82rem"></p>
      </div>
    </div>

    <!-- PASO 3: Email -->
    <div>
      <h2>Correo electrónico</h2>
      <p style="margin-bottom:1rem">Necesario para recuperación de contraseña.</p>
      <div class="field">
        <label><input type="checkbox" id="skip_email" onchange="toggleEmail()" style="margin-right:.4rem">
          Omitir por ahora (configuraré el correo manualmente después)</label>
      </div>
      <div id="email-fields">
        <div class="row">
          <div class="field">
            <label>Servidor SMTP *</label>
            <input id="email_host" type="text" placeholder="smtp.miempresa.com o localhost">
          </div>
          <div class="field">
            <label>Puerto SMTP</label>
            <input id="email_port" type="number" value="587">
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Usuario SMTP</label>
            <input id="email_user" type="text" placeholder="no-reply@miempresa.com">
          </div>
          <div class="field">
            <label>Contraseña SMTP</label>
            <input id="email_pass" type="password" placeholder="Contraseña SMTP">
          </div>
        </div>
        <div class="field">
          <label>Dirección de envío (FROM)</label>
          <input id="email_from" type="email" placeholder="no-reply@miempresa.com">
        </div>
        <div class="field">
          <label><input type="checkbox" id="email_tls" checked style="margin-right:.4rem">
            Usar TLS</label>
        </div>
      </div>
    </div>

    <!-- PASO 4: Administrador -->
    <div>
      <h2>Cuenta de administrador</h2>
      <p style="margin-bottom:1rem">Se creará el primer usuario con acceso total al sistema.</p>
      <div class="row">
        <div class="field">
          <label>Nombre de usuario *</label>
          <input id="admin_username" type="text" placeholder="admin" required>
          <p class="err" id="err-username">Campo obligatorio.</p>
        </div>
        <div class="field">
          <label>Correo electrónico *</label>
          <input id="admin_email" type="email" placeholder="admin@miempresa.com" required>
          <p class="err" id="err-aemail">Introduce un email válido.</p>
        </div>
      </div>
      <div class="field">
        <label>Nombre completo (opcional)</label>
        <input id="admin_nombre" type="text" placeholder="Ana García">
      </div>
      <div class="row">
        <div class="field">
          <label>Contraseña *</label>
          <input id="admin_pass" type="password" required>
          <p class="err" id="err-pass">Mínimo 8 caracteres.</p>
        </div>
        <div class="field">
          <label>Confirmar contraseña *</label>
          <input id="admin_pass2" type="password" required>
          <p class="err" id="err-pass2">Las contraseñas no coinciden.</p>
        </div>
      </div>
    </div>

    <!-- PASO 5: Resumen -->
    <div>
      <h2>Resumen de la configuración</h2>
      <p style="margin-bottom:1rem">Revisa los datos antes de continuar. El proceso escribirá el <code>.env</code> y no se puede deshacer fácilmente.</p>
      <div class="resumen-grid" id="resumen-content"></div>
    </div>

    <!-- PASO 6: Instalación -->
    <div>
      <h2 id="inst-titulo">Instalando… <span class="spinner"></span></h2>
      <p style="margin-bottom:1rem" id="inst-desc">Por favor, espera. Esto puede tardar un minuto.</p>
      <div id="log-box"></div>
    </div>

    <!-- PASO 7: Completado -->
    <div>
      <h2 style="color:var(--acento)">✅ ¡Instalación completada!</h2>
      <p style="margin:1rem 0">El sistema está listo. Ahora debes:</p>
      <ol class="final-steps" id="final-steps-list">
        <li>Arranca el servicio Gunicorn:<br>
          <code>sudo systemctl start fichaje</code></li>
        <li>Si el frontend no estaba compilado, compílalo en tu ordenador con
          <code>npm run build</code> y sube el contenido de <code>frontend/dist/</code>
          al <code>public_html</code> del dominio.</li>
        <li>Configura Apache en Virtualmin (ProxyPass + RewriteRule) según
          <code>DESPLIEGUE_VIRTUALMIN.md</code>.</li>
        <li>Accede a <span id="final-url" style="color:var(--acento)"></span> y entra
          con el usuario administrador que acabas de crear.</li>
      </ol>
      <div class="alert alert-warn" style="margin-top:1.5rem">
        ⚠️ Elimina o mueve <code>setup_wizard.py</code> del servidor una vez terminada
        la instalación para evitar accesos no deseados.
      </div>
    </div>

  </div><!-- /step-content -->

  <div class="nav">
    <button class="btn-sec" id="btn-prev" onclick="prev()" style="display:none">← Anterior</button>
    <div style="flex:1"></div>
    <button class="btn-primary" id="btn-next" onclick="next()">Siguiente →</button>
  </div>
</div>

<script>
const PASOS = ['Bienvenida','Dominio','Base de datos','Email','Administrador','Resumen','Instalación','Completado'];
let paso = 0;
let instalacionIniciada = false;

// ── Barra de progreso ───────────────────────────────────────────────────────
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
      bar.appendChild(line);
    }
  });
}

function showStep(n) {
  document.querySelectorAll('#step-content > div').forEach((el, i) => {
    el.classList.toggle('active', i === n);
  });
  document.getElementById('btn-prev').style.display = n > 0 && n < 7 ? '' : 'none';
  const btnNext = document.getElementById('btn-next');
  if (n === 5) { btnNext.textContent = 'Instalar ✓'; btnNext.className = 'btn-primary'; }
  else if (n >= 6) { btnNext.style.display = 'none'; }
  else { btnNext.textContent = 'Siguiente →'; btnNext.style.display = ''; }
  renderSteps();
}

// ── Navegación ──────────────────────────────────────────────────────────────
function next() {
  if (!validarPaso()) return;
  if (paso === 5) { iniciarInstalacion(); return; }
  if (paso === 1 && !document.getElementById('secret_key').value) generarClave();
  paso++;
  if (paso === 5) construirResumen();
  showStep(paso);
  window.scrollTo(0,0);
}
function prev() {
  if (paso > 0 && paso < 7) { paso--; showStep(paso); window.scrollTo(0,0); }
}

// ── Validación por paso ──────────────────────────────────────────────────────
function validarPaso() {
  const hide = id => { document.getElementById(id).style.display='none'; };
  const show = id => { document.getElementById(id).style.display=''; };

  if (paso === 1) {
    let ok = true;
    if (!document.getElementById('dominio').value.trim()) { show('err-dominio'); ok=false; } else hide('err-dominio');
    if (!document.getElementById('secret_key').value.trim()) { show('err-secret'); ok=false; } else hide('err-secret');
    return ok;
  }
  if (paso === 2) {
    const bd = bdTipo();
    if (bd === 'sqlite') {
      if (!document.getElementById('sqlite_path').value.trim()) {
        alert('Introduce la ruta del archivo SQLite.'); return false;
      }
    } else {
      if (!document.getElementById('pg_nombre').value.trim() ||
          !document.getElementById('pg_usuario').value.trim()) {
        alert('Rellena al menos el nombre y usuario de la base de datos PostgreSQL.'); return false;
      }
    }
    return true;
  }
  if (paso === 4) {
    let ok = true;
    if (!document.getElementById('admin_username').value.trim()) { show('err-username'); ok=false; } else hide('err-username');
    const email = document.getElementById('admin_email').value.trim();
    if (!email || !email.includes('@')) { show('err-aemail'); ok=false; } else hide('err-aemail');
    const p1 = document.getElementById('admin_pass').value;
    const p2 = document.getElementById('admin_pass2').value;
    if (p1.length < 8) { show('err-pass'); ok=false; } else hide('err-pass');
    if (p1 !== p2) { show('err-pass2'); ok=false; } else hide('err-pass2');
    return ok;
  }
  return true;
}

// ── Helpers de formulario ───────────────────────────────────────────────────
function bdTipo() {
  return document.querySelector('input[name=bd_tipo]:checked').value;
}
function selectBD(tipo) {
  document.getElementById('opt-sqlite').classList.toggle('active', tipo==='sqlite');
  document.getElementById('opt-pg').classList.toggle('active', tipo==='postgresql');
  document.querySelector(`input[value=${tipo}]`).checked = true;
  document.getElementById('bd-sqlite').style.display = tipo==='sqlite' ? '' : 'none';
  document.getElementById('bd-pg').style.display = tipo==='postgresql' ? '' : 'none';
}
function toggleEmail() {
  const skip = document.getElementById('skip_email').checked;
  document.getElementById('email-fields').style.display = skip ? 'none' : '';
}

// ── Generar clave secreta ───────────────────────────────────────────────────
async function generarClave() {
  const res = await fetch('/api/generar-clave', {method:'POST'});
  const data = await res.json();
  document.getElementById('secret_key').value = data.clave;
}

// ── Comprobar conexión PostgreSQL ────────────────────────────────────────────
async function comprobarBD() {
  const btn = document.getElementById('btn-check-bd');
  const result = document.getElementById('bd-check-result');
  btn.disabled = true; btn.textContent = 'Comprobando…';
  result.textContent = '';
  try {
    const res = await fetch('/api/comprobar-bd', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({
        nombre: document.getElementById('pg_nombre').value,
        usuario: document.getElementById('pg_usuario').value,
        password: document.getElementById('pg_password').value,
        host: document.getElementById('pg_host').value,
        puerto: document.getElementById('pg_puerto').value,
      })
    });
    const data = await res.json();
    result.style.color = data.ok ? 'var(--ok)' : 'var(--error)';
    result.textContent = data.ok ? '✅ Conexión correcta.' : '❌ ' + data.error;
  } catch(e) { result.style.color='var(--error)'; result.textContent='Error de red.'; }
  btn.disabled=false; btn.textContent='Comprobar conexión';
}

// ── Resumen ──────────────────────────────────────────────────────────────────
function construirResumen() {
  const bd = bdTipo();
  const skip = document.getElementById('skip_email').checked;
  const rows = [
    ['Dominio', document.getElementById('dominio').value],
    ['Base de datos', bd === 'sqlite'
      ? 'SQLite — ' + document.getElementById('sqlite_path').value
      : 'PostgreSQL — ' + document.getElementById('pg_nombre').value + '@' + document.getElementById('pg_host').value],
    ['Email SMTP', skip ? 'Omitido (configura manualmente)' : document.getElementById('email_host').value || '—'],
    ['Admin usuario', document.getElementById('admin_username').value],
    ['Admin email', document.getElementById('admin_email').value],
  ];
  document.getElementById('resumen-content').innerHTML =
    rows.map(([k,v]) => `<div class="resumen-row"><span>${k}</span><span>${v}</span></div>`).join('');
}

// ── Recopilar toda la configuración ──────────────────────────────────────────
function recopilarConfig() {
  const bd = bdTipo();
  const dominio = document.getElementById('dominio').value.trim();
  const www = document.getElementById('www_tambien').checked;
  const skip = document.getElementById('skip_email').checked;
  const nombre_completo = document.getElementById('admin_nombre').value.trim();
  const partes = nombre_completo.split(' ');
  return {
    dominio, www,
    secret_key: document.getElementById('secret_key').value.trim(),
    bd_tipo: bd,
    sqlite_path: document.getElementById('sqlite_path').value.trim(),
    pg_nombre: document.getElementById('pg_nombre').value.trim(),
    pg_usuario: document.getElementById('pg_usuario').value.trim(),
    pg_password: document.getElementById('pg_password').value,
    pg_host: document.getElementById('pg_host').value.trim() || 'localhost',
    pg_puerto: document.getElementById('pg_puerto').value || '5432',
    skip_email: skip,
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

// ── Iniciar instalación (SSE) ────────────────────────────────────────────────
async function iniciarInstalacion() {
  if (instalacionIniciada) return;
  instalacionIniciada = true;
  paso++;
  showStep(paso);
  window.scrollTo(0,0);

  const config = recopilarConfig();

  // Enviar configuración al servidor
  await fetch('/api/instalar', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(config)
  });

  // Escuchar log en tiempo real via SSE
  const logBox = document.getElementById('log-box');
  const evtSource = new EventSource('/api/log');
  evtSource.onmessage = function(e) {
    const msg = JSON.parse(e.data);
    if (msg.tipo === 'fin') {
      evtSource.close();
      if (msg.ok) {
        document.getElementById('inst-titulo').innerHTML = '✅ Instalación completada';
        document.getElementById('inst-desc').textContent = '';
        const dominio = config.dominio;
        document.getElementById('final-url').textContent = 'https://' + dominio;
        setTimeout(() => { paso++; showStep(paso); }, 1500);
      } else {
        document.getElementById('inst-titulo').innerHTML = '❌ Error en la instalación';
        document.getElementById('inst-desc').textContent = 'Revisa los mensajes de error arriba y corrige el problema antes de volver a intentarlo.';
        document.getElementById('btn-next').style.display='';
        document.getElementById('btn-next').textContent = 'Reintentar';
        document.getElementById('btn-next').onclick = () => location.reload();
      }
      return;
    }
    const line = document.createElement('div');
    line.className = 'log-' + (msg.tipo || 'info');
    line.textContent = msg.texto;
    logBox.appendChild(line);
    logBox.scrollTop = logBox.scrollHeight;
  };
  evtSource.onerror = function() {
    const line = document.createElement('div');
    line.className = 'log-error';
    line.textContent = '⚠️ Conexión perdida con el servidor. Recarga la página para ver el estado.';
    logBox.appendChild(line);
    evtSource.close();
  };
}

// ── Inicio ───────────────────────────────────────────────────────────────────
generarClave();
showStep(0);
</script>
</body>
</html>
"""


# ─────────────────────────────────────────────────────────────────────────────
# Lógica de instalación (corre en un hilo separado)
# ─────────────────────────────────────────────────────────────────────────────

def _log(texto: str, tipo: str = "info"):
    global _install_log
    entry = {"texto": texto, "tipo": tipo}
    with _install_cond:
        _install_log.append(entry)
        _install_cond.notify_all()


def _run(cmd: list, **kwargs) -> subprocess.CompletedProcess:
    """Ejecuta un comando y devuelve el resultado."""
    return subprocess.run(
        cmd,
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        **kwargs,
    )


def _generar_env(cfg: dict) -> str:
    """Genera el contenido del archivo .env a partir de la configuración."""
    dominio = cfg["dominio"]
    www = cfg.get("www", False)
    allowed = dominio
    if www:
        allowed += f",www.{dominio}"

    cors = f"https://{dominio}"
    csrf = f"https://{dominio}"
    frontend_url = f"https://{dominio}"

    # Base de datos
    if cfg["bd_tipo"] == "sqlite":
        path = cfg.get("sqlite_path") or str(BASE_DIR / "db.sqlite3")
        bd_block = f"DB_ENGINE=sqlite\nDB_NAME={path}"
    else:
        bd_block = (
            f"DB_ENGINE=postgresql\n"
            f"DB_NAME={cfg['pg_nombre']}\n"
            f"DB_USER={cfg['pg_usuario']}\n"
            f"DB_PASSWORD={cfg['pg_password']}\n"
            f"DB_HOST={cfg.get('pg_host','localhost')}\n"
            f"DB_PORT={cfg.get('pg_puerto','5432')}"
        )

    # Email
    if cfg.get("skip_email"):
        email_block = (
            "EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend\n"
            "EMAIL_HOST=localhost\n"
            "EMAIL_PORT=587\n"
            "EMAIL_USE_TLS=True\n"
            "EMAIL_HOST_USER=\n"
            "EMAIL_HOST_PASSWORD=\n"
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

    return f"""# Generado por setup_wizard.py — {dominio}

# --- Django ---
DJANGO_SECRET_KEY={cfg['secret_key']}
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS={allowed}
CSRF_TRUSTED_ORIGINS={csrf}

# --- Base de datos ---
{bd_block}

# --- CORS ---
CORS_ALLOWED_ORIGINS={cors}

# --- Email ---
{email_block}

# --- URLs ---
FRONTEND_URL={frontend_url}

# --- Celery / Redis (opcional) ---
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0

# --- Google Calendar (opcional) ---
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
GOOGLE_OAUTH_REDIRECT_URI={frontend_url}/api/calendario/google/callback/
"""


def _ejecutar_instalacion(cfg: dict):
    global _install_done, _install_ok

    try:
        # 1. Escribir .env
        _log("📝 Escribiendo archivo .env…")
        env_path = BASE_DIR / ".env"
        env_path.write_text(_generar_env(cfg), encoding="utf-8")
        _log("   ✅ .env creado correctamente", "ok")

        # 2. Migrate
        _log("🗄️  Ejecutando migraciones de base de datos…")
        r = _run([sys.executable, "manage.py", "migrate", "--noinput"])
        for line in r.stdout.splitlines():
            if line.strip():
                _log(f"   {line}")
        if r.returncode != 0:
            _log(f"   ❌ Error: {r.stderr.strip()}", "error")
            raise RuntimeError("migrate falló")
        _log("   ✅ Migraciones completadas", "ok")

        # 3. Collectstatic
        _log("📦 Recopilando archivos estáticos…")
        r = _run([sys.executable, "manage.py", "collectstatic", "--noinput"])
        # collectstatic puede emitir muchas líneas; mostrar solo el resumen
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        if lines:
            _log(f"   {lines[-1]}")
        if r.returncode != 0:
            _log(f"   ❌ Error: {r.stderr.strip()}", "error")
            raise RuntimeError("collectstatic falló")
        _log("   ✅ Estáticos recopilados", "ok")

        # 4. Crear superusuario mediante script inline (más robusto con modelos personalizados)
        _log("👤 Creando usuario administrador…")
        create_script = """
import os, sys, django
sys.path.insert(0, '.')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from django.contrib.auth import get_user_model
User = get_user_model()
username = os.environ['_SU_USER']
email    = os.environ['_SU_EMAIL']
pwd      = os.environ['_SU_PASS']
first    = os.environ.get('_SU_FIRST', '')
last     = os.environ.get('_SU_LAST', '')
if User.objects.filter(username=username).exists():
    print('YA_EXISTE')
else:
    u = User.objects.create_superuser(username=username, email=email, password=pwd,
                                       first_name=first, last_name=last)
    print('CREADO:' + str(u.pk))
"""
        env_vars = os.environ.copy()
        env_vars["_SU_USER"]  = cfg["admin_username"]
        env_vars["_SU_EMAIL"] = cfg["admin_email"]
        env_vars["_SU_PASS"]  = cfg["admin_pass"]
        env_vars["_SU_FIRST"] = cfg.get("admin_first", "")
        env_vars["_SU_LAST"]  = cfg.get("admin_last", "")

        r = subprocess.run(
            [sys.executable, "-c", create_script],
            cwd=str(BASE_DIR),
            capture_output=True, text=True,
            env=env_vars,
        )
        out = r.stdout.strip()
        if r.returncode != 0:
            _log(f"   ❌ Error: {r.stderr.strip()}", "error")
            raise RuntimeError("createsuperuser falló")
        if out.startswith("YA_EXISTE"):
            _log("   ⚠️ El usuario ya existía; se ha dejado intacto.", "info")
        else:
            _log("   ✅ Usuario administrador creado", "ok")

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
# Servidor HTTP
# ─────────────────────────────────────────────────────────────────────────────

class ThreadingHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True


class WizardHandler(BaseHTTPRequestHandler):

    def log_message(self, *_):
        pass  # Silenciar los logs de acceso por defecto

    # ── Despacho ──────────────────────────────────────────────────────────────

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            # Validar token
            params = parse_qs(parsed.query)
            token = params.get("t", [""])[0]
            cookies = self._cookies()
            if token == ACCESS_TOKEN:
                # Guardar en cookie para no repetir el token en la URL
                self._send_html(
                    HTML,
                    extra_headers=[("Set-Cookie", f"wt={ACCESS_TOKEN}; HttpOnly; Path=/")]
                )
            elif cookies.get("wt") == ACCESS_TOKEN:
                self._send_html(HTML)
            else:
                self._send_403()
            return

        if path == "/api/log":
            if not self._check_cookie():
                self._send_403(); return
            self._stream_log()
            return

        self._send_404()

    def do_POST(self):
        if not self._check_cookie():
            self._send_403(); return

        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        if path == "/api/generar-clave":
            import secrets as _s
            self._send_json({"clave": _s.token_urlsafe(50)})

        elif path == "/api/comprobar-bd":
            self._comprobar_bd(body)

        elif path == "/api/instalar":
            threading.Thread(
                target=_ejecutar_instalacion, args=(body,), daemon=True
            ).start()
            self._send_json({"ok": True})

        else:
            self._send_404()

    # ── Comprobar conexión PostgreSQL ─────────────────────────────────────────

    def _comprobar_bd(self, cfg: dict):
        try:
            import importlib
            pg = importlib.import_module("psycopg2")
            conn = pg.connect(
                dbname=cfg.get("nombre", ""),
                user=cfg.get("usuario", ""),
                password=cfg.get("password", ""),
                host=cfg.get("host", "localhost"),
                port=int(cfg.get("puerto", 5432)),
                connect_timeout=5,
            )
            conn.close()
            self._send_json({"ok": True})
        except ImportError:
            # psycopg2 no disponible — intentar via subprocess
            try:
                script = (
                    f"import psycopg2; conn=psycopg2.connect("
                    f"dbname='{cfg.get('nombre','')}', user='{cfg.get('usuario','')}', "
                    f"password='{cfg.get('password','')}', host='{cfg.get('host','localhost')}', "
                    f"port={cfg.get('puerto',5432)}, connect_timeout=5); conn.close(); print('OK')"
                )
                r = subprocess.run([sys.executable, "-c", script],
                                   capture_output=True, text=True, timeout=10)
                if "OK" in r.stdout:
                    self._send_json({"ok": True})
                else:
                    self._send_json({"ok": False, "error": r.stderr.strip() or "Sin respuesta"})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)})
        except Exception as e:
            self._send_json({"ok": False, "error": str(e)})

    # ── SSE — streaming del log ───────────────────────────────────────────────

    def _stream_log(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")  # para Nginx
        self.end_headers()

        sent = 0
        try:
            while True:
                with _install_cond:
                    # Enviar mensajes pendientes
                    while sent < len(_install_log):
                        msg = _install_log[sent]
                        data = json.dumps(msg, ensure_ascii=False)
                        self.wfile.write(f"data: {data}\n\n".encode())
                        sent += 1
                    self.wfile.flush()

                    if _install_done and sent >= len(_install_log):
                        # Enviar evento de fin
                        fin = json.dumps({"tipo": "fin", "ok": _install_ok})
                        self.wfile.write(f"data: {fin}\n\n".encode())
                        self.wfile.flush()
                        break

                    # Esperar nuevo mensaje o timeout de heartbeat
                    _install_cond.wait(timeout=15)

                # Heartbeat para mantener la conexión
                self.wfile.write(b": heartbeat\n\n")
                self.wfile.flush()

        except (BrokenPipeError, ConnectionResetError, OSError):
            pass  # Cliente desconectado

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _read_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(length)) if length else {}
        except Exception:
            return {}

    def _cookies(self) -> dict:
        raw = self.headers.get("Cookie", "")
        result = {}
        for part in raw.split(";"):
            if "=" in part:
                k, _, v = part.strip().partition("=")
                result[k.strip()] = v.strip()
        return result

    def _check_cookie(self) -> bool:
        cookies = self._cookies()
        params = parse_qs(urlparse(self.path).query)
        token = params.get("t", [""])[0]
        return cookies.get("wt") == ACCESS_TOKEN or token == ACCESS_TOKEN

    def _send_html(self, html: str, extra_headers=None):
        body = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_403(self):
        msg = b"<h1>403 Acceso denegado</h1><p>Token inv\xc3\xa1lido o caducado.</p>"
        self.send_response(403)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)

    def _send_404(self):
        msg = b"404 Not Found"
        self.send_response(404)
        self.send_header("Content-Length", str(len(msg)))
        self.end_headers()
        self.wfile.write(msg)


# ─────────────────────────────────────────────────────────────────────────────
# Punto de entrada
# ─────────────────────────────────────────────────────────────────────────────

def _ip_local() -> str:
    """Detecta la IP local del servidor para mostrarla en la URL."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "TU_SERVIDOR_IP"


def main():
    parser = argparse.ArgumentParser(description="Wizard de instalación del Sistema de Fichaje")
    parser.add_argument("--puerto", type=int, default=8080, help="Puerto del servidor (por defecto: 8080)")
    parser.add_argument("--forzar", action="store_true", help="Ejecutar aunque ya exista un archivo .env")
    args = parser.parse_args()

    # Comprobaciones previas
    if not (BASE_DIR / "manage.py").exists():
        print("❌ Error: no se encuentra manage.py en el directorio actual.")
        print("   Ejecuta este script desde la raíz del proyecto.")
        sys.exit(1)

    env_file = BASE_DIR / ".env"
    if env_file.exists() and not args.forzar:
        print("⚠️  Ya existe un archivo .env.")
        print("   Si quieres reconfigurar, usa: python setup_wizard.py --forzar")
        sys.exit(0)

    ip = _ip_local()
    url = f"http://{ip}:{args.puerto}/?t={ACCESS_TOKEN}"

    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║       Wizard de Instalación — Sistema de Fichaje        ║")
    print("╠══════════════════════════════════════════════════════════╣")
    print(f"║  Puerto: {args.puerto}                                             ║")
    print("║                                                          ║")
    print("║  Abre esta URL en tu navegador:                          ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()
    print(f"  → {url}")
    print()
    print("Pulsa Ctrl+C para detener el wizard.")
    print()

    server = ThreadingHTTPServer(("0.0.0.0", args.puerto), WizardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\nWizard detenido.")
        server.server_close()


if __name__ == "__main__":
    main()
