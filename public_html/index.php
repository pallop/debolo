<?php
/**
 * Instalador de infraestructura para Sistema de Fichaje
 * -----------------------------------------------------------
 * Apache sirve este archivo directamente desde public_html/
 * sin necesidad de que Gunicorn esté corriendo todavía.
 *
 * Fases automáticas:
 *  1. Crea el virtualenv e instala dependencias pip
 *  2. Arranca Gunicorn en modo demonio (127.0.0.1:8001)
 *  3. Compila el frontend React (si Node.js está disponible)
 *  4. Escribe .htaccess para que Apache proxy-pase al backend
 *  5. Redirige al wizard Django en /setup/
 */

// ── Rutas ──────────────────────────────────────────────────────────────────
define('APP_DIR',      realpath(dirname(__DIR__)));
define('VENV_DIR',     APP_DIR . '/venv');
define('PY_VENV',      VENV_DIR . '/bin/python');
define('PIP_VENV',     VENV_DIR . '/bin/pip');
define('GUNICORN',     VENV_DIR . '/bin/gunicorn');
define('PID_FILE',     APP_DIR . '/gunicorn.pid');
define('LOG_FILE',     APP_DIR . '/gunicorn.log');
define('HTACCESS',     __DIR__ . '/.htaccess');
define('ENV_FILE',     APP_DIR . '/.env');
define('REQ_FILE',     APP_DIR . '/requirements.txt');
define('MANAGE_PY',    APP_DIR . '/manage.py');
define('FRONTEND_DIR', APP_DIR . '/frontend');
define('DIST_DIR',     FRONTEND_DIR . '/dist');
define('PKG_JSON',     FRONTEND_DIR . '/package.json');

// ── Helpers ────────────────────────────────────────────────────────────────
function gunicorn_running(): bool {
    if (!file_exists(PID_FILE)) return false;
    $pid = (int)trim(file_get_contents(PID_FILE));
    if ($pid <= 0) return false;
    return file_exists("/proc/$pid");
}

function already_configured(): bool {
    return gunicorn_running() && file_exists(HTACCESS) && file_exists(ENV_FILE);
}

function detect_python(): string {
    foreach (['python3', 'python3.12', 'python3.11', 'python3.10', 'python3.9'] as $bin) {
        $path = trim(shell_exec("which $bin 2>/dev/null") ?? '');
        if ($path) return $path;
    }
    return '';
}

function detect_node(): string {
    foreach (['node', 'nodejs'] as $bin) {
        $path = trim(shell_exec("which $bin 2>/dev/null") ?? '');
        if ($path) return $path;
    }
    return '';
}

function detect_npm(): string {
    return trim(shell_exec("which npm 2>/dev/null") ?? '');
}

// ── API: comprobación ───────────────────────────────────────────────────────
if (isset($_GET['api']) && $_GET['api'] === 'check') {
    header('Content-Type: application/json');
    $python   = detect_python();
    $node     = detect_node();
    $npm      = detect_npm();
    $py_ver   = $python ? trim(shell_exec("$python --version 2>&1") ?? '') : '';
    $node_ver = $node   ? trim(shell_exec("$node --version 2>&1") ?? '') : '';

    echo json_encode([
        'python_path' => $python,
        'python_ver'  => $py_ver,
        'node_path'   => $node,
        'node_ver'    => $node_ver,
        'npm_path'    => $npm,
        'manage_ok'   => file_exists(MANAGE_PY),
        'req_ok'      => file_exists(REQ_FILE),
        'frontend_ok' => file_exists(PKG_JSON),
        'venv_ok'     => file_exists(PY_VENV),
        'dist_ok'     => is_dir(DIST_DIR) && file_exists(DIST_DIR . '/index.html'),
        'running'     => gunicorn_running(),
        'env_ok'      => file_exists(ENV_FILE),
        'app_dir'     => APP_DIR,
    ], JSON_UNESCAPED_SLASHES);
    exit;
}

// ── API: instalación (SSE) ──────────────────────────────────────────────────
if (isset($_GET['api']) && $_GET['api'] === 'instalar') {
    header('Content-Type: text/event-stream');
    header('Cache-Control: no-cache');
    header('X-Accel-Buffering: no');
    @ob_end_clean();

    function sse(string $texto, string $tipo = 'info'): void {
        $data = json_encode(['texto' => $texto, 'tipo' => $tipo], JSON_UNESCAPED_UNICODE);
        echo "data: $data\n\n";
        @ob_flush(); @flush();
    }

    function run_stream(string $cmd): int {
        $proc = proc_open($cmd, [['pipe','r'], ['pipe','w'], ['pipe','w']], $pipes);
        if (!is_resource($proc)) return 1;
        while (!feof($pipes[1])) {
            $line = rtrim(fgets($pipes[1]));
            if ($line !== '') sse("   $line");
        }
        return proc_close($proc);
    }

    // 0. Validaciones previas
    $python = detect_python();
    $node   = detect_node();
    $npm    = detect_npm();

    if (!$python) {
        sse('❌ Python 3 no encontrado en el servidor.', 'error');
        echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
        flush(); exit;
    }
    if (!file_exists(MANAGE_PY)) {
        sse('❌ manage.py no encontrado en ' . APP_DIR . '. ¿Subiste todos los archivos del proyecto?', 'error');
        echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
        flush(); exit;
    }
    if (!file_exists(REQ_FILE)) {
        sse('❌ requirements.txt no encontrado.', 'error');
        echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
        flush(); exit;
    }

    sse("📁 Directorio: " . APP_DIR);
    sse("🐍 Python: $python");
    if ($node) sse("🟩 Node.js: $node");

    // ── 1. Virtualenv ─────────────────────────────────────────────────────────
    if (file_exists(PY_VENV)) {
        sse("✅ Virtualenv ya existe, omitiendo.");
    } else {
        sse("🔧 Creando entorno virtual Python...");
        exec("$python -m venv " . escapeshellarg(VENV_DIR) . " 2>&1", $out, $ret);
        if ($ret !== 0) {
            sse("❌ Error creando venv: " . implode(' ', $out), 'error');
            echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
            flush(); exit;
        }
        sse("   ✅ Virtualenv creado", 'ok');
    }

    // ── 2. pip install ────────────────────────────────────────────────────────
    sse("📦 Instalando dependencias Python (puede tardar 1-3 min)...");
    $pip_cmd = escapeshellarg(PIP_VENV) . " install -r " . escapeshellarg(REQ_FILE) . " --quiet 2>&1";
    $proc    = proc_open($pip_cmd, [['pipe','r'], ['pipe','w'], ['pipe','w']], $pipes);
    while (!feof($pipes[1])) {
        $line = rtrim(fgets($pipes[1]));
        if ($line && preg_match('/^(Collecting|Installing|Successfully|ERROR|error)/i', $line)) {
            sse("   $line");
        }
    }
    $ret = proc_close($proc);
    if ($ret !== 0) {
        sse("❌ Error instalando dependencias Python.", 'error');
        echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
        flush(); exit;
    }
    sse("   ✅ Dependencias Python instaladas", 'ok');

    // ── 3. Arrancar Gunicorn ──────────────────────────────────────────────────
    if (gunicorn_running()) {
        sse("✅ Gunicorn ya estaba corriendo (pid " . trim(file_get_contents(PID_FILE)) . ")", 'ok');
    } else {
        sse("🚀 Arrancando servidor Gunicorn...");
        $g_cmd = "cd " . escapeshellarg(APP_DIR) . " && " .
                 escapeshellarg(GUNICORN) . " config.wsgi:application " .
                 "--bind 127.0.0.1:8001 --workers 3 --daemon " .
                 "--pid " . escapeshellarg(PID_FILE) . " " .
                 "--log-file " . escapeshellarg(LOG_FILE) . " 2>&1";
        exec($g_cmd, $gout, $gret);
        sleep(3);
        if (!gunicorn_running()) {
            sse("❌ Gunicorn no arrancó: " . implode(' | ', $gout), 'error');
            if (file_exists(LOG_FILE)) {
                $tail = trim(shell_exec("tail -5 " . escapeshellarg(LOG_FILE)) ?? '');
                if ($tail) sse("   $tail", 'error');
            }
            echo "data: " . json_encode(['tipo' => 'fin', 'ok' => false]) . "\n\n";
            flush(); exit;
        }
        sse("   ✅ Gunicorn corriendo en 127.0.0.1:8001 (pid " . trim(file_get_contents(PID_FILE)) . ")", 'ok');
    }

    // ── 4. Cron @reboot ───────────────────────────────────────────────────────
    sse("⏰ Configurando inicio automático...");
    $cron_line = "@reboot cd " . APP_DIR . " && " . GUNICORN .
                 " config.wsgi:application --bind 127.0.0.1:8001 --workers 3 --daemon" .
                 " --pid " . PID_FILE . " --log-file " . LOG_FILE . " >> " . LOG_FILE . " 2>&1";
    $cur_cron = shell_exec("crontab -l 2>/dev/null") ?? '';
    if (strpos($cur_cron, 'gunicorn') === false) {
        $new_cron = rtrim($cur_cron) . "\n" . $cron_line . "\n";
        $tmp = tempnam(sys_get_temp_dir(), 'cron_');
        file_put_contents($tmp, $new_cron);
        exec("crontab " . escapeshellarg($tmp), $co, $cr);
        unlink($tmp);
        sse($cr === 0 ? "   ✅ Cron @reboot configurado" : "   ⚠️ No se pudo configurar cron", $cr === 0 ? 'ok' : 'aviso');
    } else {
        sse("   ✅ Cron @reboot ya existía", 'ok');
    }

    // ── 5. Compilar frontend React ────────────────────────────────────────────
    $frontend_ok = false;
    if (!$node || !$npm) {
        sse("⚠️ Node.js no encontrado — frontend no compilado (ver instrucciones al final)", 'aviso');
    } elseif (!file_exists(PKG_JSON)) {
        sse("⚠️ frontend/package.json no encontrado — omitiendo compilación", 'aviso');
    } else {
        sse("🏗️  Compilando frontend React...");

        // npm install
        sse("   Instalando dependencias Node...");
        $ni_proc = proc_open(
            "cd " . escapeshellarg(FRONTEND_DIR) . " && " . escapeshellarg($npm) . " install 2>&1",
            [['pipe','r'], ['pipe','w'], ['pipe','w']], $ni_pipes
        );
        while (!feof($ni_pipes[1])) {
            $line = rtrim(fgets($ni_pipes[1]));
            if ($line && preg_match('/^(added|changed|audited|npm warn ERR|npm error)/i', $line)) {
                sse("   $line");
            }
        }
        $ni_ret = proc_close($ni_proc);

        if ($ni_ret !== 0) {
            sse("   ⚠️ npm install falló — frontend deberá compilarse manualmente.", 'aviso');
        } else {
            // npm run build
            sse("   Compilando (npm run build)...");
            $nb_proc = proc_open(
                "cd " . escapeshellarg(FRONTEND_DIR) . " && " . escapeshellarg($npm) . " run build 2>&1",
                [['pipe','r'], ['pipe','w'], ['pipe','w']], $nb_pipes
            );
            while (!feof($nb_pipes[1])) {
                $line = rtrim(fgets($nb_pipes[1]));
                // Mostrar solo líneas relevantes del build de Vite
                if ($line && preg_match('/^(vite|✓|dist\/|ERROR|error|warn)/i', $line)) {
                    sse("   $line");
                }
            }
            $nb_ret = proc_close($nb_proc);

            if ($nb_ret !== 0) {
                sse("   ⚠️ npm run build falló — frontend deberá compilarse manualmente.", 'aviso');
            } elseif (!is_dir(DIST_DIR)) {
                sse("   ⚠️ No se encontró dist/ tras el build.", 'aviso');
            } else {
                // Copiar dist/ a public_html/
                exec("cp -r " . escapeshellarg(DIST_DIR) . "/. " . escapeshellarg(__DIR__) . "/ 2>&1", $cpout, $cpret);
                if ($cpret === 0) {
                    sse("   ✅ Frontend compilado y copiado a public_html/", 'ok');
                    $frontend_ok = true;
                } else {
                    sse("   ⚠️ Build listo pero no se pudo copiar: " . implode(' ', $cpout), 'aviso');
                }
            }
        }
    }

    // ── 6. .htaccess ──────────────────────────────────────────────────────────
    sse("📄 Configurando Apache (.htaccess)...");
    $htaccess = <<<'HTA'
Options +FollowSymLinks
RewriteEngine On
RewriteBase /

# Rutas del backend Django → Gunicorn
RewriteRule ^(api|admin|static|media|setup)(/.*)?$ http://127.0.0.1:8001/$1$2 [P,QSA,L]

# SPA React: index.html para rutas del cliente
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule . /index.html [L]
HTA;
    if (file_put_contents(HTACCESS, $htaccess) !== false) {
        sse("   ✅ .htaccess creado", 'ok');
    } else {
        sse("   ⚠️ No se pudo escribir .htaccess (permisos)", 'aviso');
    }

    sse("");
    sse("✨ ¡Todo listo! Cargando asistente de configuración...", 'exito');
    echo "data: " . json_encode(['tipo' => 'fin', 'ok' => true, 'frontend' => $frontend_ok]) . "\n\n";
    flush();
    exit;
}

// ── Redirigir si ya está todo operativo ────────────────────────────────────
if (already_configured()) {
    header('Location: /');
    exit;
}
?><!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>debolo — Instalación</title>
<style>
  :root {
    --bg:      #0d1117;
    --surface: #161b27;
    --border:  #30363d;
    --accent:  #7c3aed;
    --accent2: #6328c1;
    --blue:    #3b82f6;
    --teal:    #06b6d4;
    --text:    #e6edf3;
    --muted:   #8b949e;
    --error:   #f85149;
    --warn:    #d29922;
    --ok:      #3fb950;
    --grad: linear-gradient(135deg,#7c3aed,#3b82f6,#06b6d4);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg); color: var(--text);
    font-family: 'Segoe UI', system-ui, sans-serif;
    min-height: 100vh; display: flex;
    align-items: center; justify-content: center;
    padding: 2rem 1rem;
  }
  .card {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 16px; padding: 2.5rem 2rem;
    width: 100%; max-width: 700px;
  }
  .logo { font-size: 2rem; margin-bottom: .5rem; }
  h1 { font-size: 1.5rem; font-weight: 700; margin-bottom: .25rem; }
  .subtitle { color: var(--muted); font-size: .95rem; margin-bottom: 2rem; }

  .phases { display: flex; gap: .4rem; margin-bottom: 1.5rem; }
  .phase {
    flex: 1; padding: .45rem .25rem; text-align: center; border-radius: 8px;
    font-size: .7rem; font-weight: 600; text-transform: uppercase; letter-spacing: .04em;
    background: var(--bg); border: 1px solid var(--border); color: var(--muted);
  }
  .phase.active { background: #0d2d24; border-color: var(--accent); color: var(--accent); }
  .phase.done   { background: #0d2d24; border-color: var(--accent2); color: var(--accent2); }

  .checks { display: grid; gap: .5rem; margin-bottom: 1.75rem; }
  .check-row {
    display: flex; align-items: center; gap: .75rem;
    padding: .55rem .9rem;
    background: var(--bg); border: 1px solid var(--border);
    border-radius: 8px; font-size: .875rem;
  }
  .check-row .ico   { font-size: 1rem; min-width: 1.4rem; text-align: center; }
  .check-row .label { flex: 1; color: var(--muted); }
  .check-row .val   { font-family: monospace; font-size: .78rem; max-width: 280px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .check-row.ok   { border-color: #1a3d31; }
  .check-row.err  { border-color: #3d1a1a; }
  .check-row.warn { border-color: #3d3310; }

  .badge {
    font-size: .65rem; font-weight: 700; padding: .15em .5em;
    border-radius: 20px; background: #0d2d24; color: var(--accent);
    border: 1px solid var(--accent2); white-space: nowrap;
  }

  .btn {
    display: inline-flex; align-items: center; gap: .5rem;
    background: var(--grad); color: #fff;
    border: none; border-radius: 10px;
    padding: .85rem 2rem; font-size: 1rem; font-weight: 700;
    cursor: pointer; width: 100%; justify-content: center;
    transition: background .2s, transform .1s;
  }
  .btn:hover  { opacity: .9; }
  .btn:active { transform: scale(.98); }
  .btn:disabled { background: var(--border); color: var(--muted); cursor: not-allowed; transform: none; }

  #log-box {
    display: none;
    background: #070a0f; border: 1px solid var(--border);
    border-radius: 10px; padding: 1rem;
    height: 300px; overflow-y: auto;
    font-family: 'Cascadia Code','Fira Code',monospace;
    font-size: .78rem; margin-top: 1.25rem; scroll-behavior: smooth;
  }
  .log-line           { line-height: 1.65; color: #6b7a99; }
  .log-line.ok        { color: var(--ok); }
  .log-line.error     { color: var(--error); }
  .log-line.exito     { color: var(--accent); font-weight: 700; }
  .log-line.aviso     { color: var(--warn); }

  .spinner {
    display: inline-block; width: 18px; height: 18px;
    border: 2px solid rgba(15,17,23,.4); border-top-color: #0f1117;
    border-radius: 50%; animation: spin .7s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  #status-final {
    display: none; text-align: center; padding: 1.75rem 0 .75rem;
  }
  #status-final .big-icon { font-size: 3rem; margin-bottom: .75rem; }
  #status-final h2 { font-size: 1.2rem; margin-bottom: .5rem; }
  #status-final p  { color: var(--muted); font-size: .9rem; margin-bottom: 1.25rem; line-height: 1.6; }
  .link-btn {
    display: inline-block;
    background: var(--grad); color: #fff;
    text-decoration: none; border-radius: 10px;
    padding: .75rem 2rem; font-weight: 700; font-size: .95rem;
  }
  .manual-note {
    display: none;
    margin-top: 1.25rem; padding: .9rem 1rem;
    background: #1a160a; border: 1px solid #5a4200;
    border-radius: 8px; font-size: .83rem; color: var(--warn); line-height: 1.65;
  }
  .manual-note code {
    background: rgba(255,255,255,.07); padding: .1em .35em;
    border-radius: 4px; font-family: monospace; font-size: .9em;
  }
  .alert-proxy {
    display: none; margin-top: 1rem; padding: .85rem 1rem;
    background: #0f1a14; border: 1px solid #1a4a30;
    border-radius: 8px; font-size: .83rem; color: #6ee7b7; line-height: 1.6;
  }
  .alert-proxy code {
    background: rgba(255,255,255,.07); padding: .1em .35em;
    border-radius: 4px; font-family: monospace;
  }
</style>
</head>
<body>
<div class="card">
  <!-- Logo debolo -->
  <div style="display:flex;align-items:center;gap:.75rem;margin-bottom:1rem">
    <svg width="36" height="36" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="gL" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#7c3aed"/>
          <stop offset="50%" stop-color="#3b82f6"/>
          <stop offset="100%" stop-color="#06b6d4"/>
        </linearGradient>
      </defs>
      <circle cx="20" cy="20" r="9" stroke="url(#gL)" stroke-width="2.5" stroke-dasharray="42 14" stroke-linecap="round"/>
      <polygon points="17,14 29,20 17,26" fill="url(#gL)"/>
      <rect x="4" y="13" width="10" height="2.5" rx="1.25" fill="#7c3aed"/>
      <circle cx="3" cy="14.25" r="1.5" fill="#7c3aed"/>
      <rect x="4" y="18.75" width="10" height="2.5" rx="1.25" fill="#3b82f6"/>
      <circle cx="3" cy="20" r="1.5" fill="#3b82f6"/>
      <rect x="4" y="24.5" width="10" height="2.5" rx="1.25" fill="#06b6d4"/>
      <circle cx="3" cy="25.75" r="1.5" fill="#06b6d4"/>
    </svg>
    <span style="font-size:1.6rem;font-weight:900;background:var(--grad);-webkit-background-clip:text;-webkit-text-fill-color:transparent">debolo</span>
  </div>
  <h1 style="font-size:1.25rem;margin-bottom:.2rem">Instalación inicial</h1>
  <p class="subtitle">Configura el servidor automáticamente. Solo pulsa el botón.</p>

  <div class="phases">
    <div class="phase active" id="phase-1">1. Comprobando</div>
    <div class="phase" id="phase-2">2. Python + pip</div>
    <div class="phase" id="phase-3">3. Frontend React</div>
    <div class="phase" id="phase-4">4. Configurando</div>
  </div>

  <div class="checks" id="checks-box">
    <div class="check-row" id="ck-python">
      <span class="ico">⏳</span>
      <span class="label">Python 3</span>
      <span class="val">comprobando...</span>
    </div>
    <div class="check-row" id="ck-node">
      <span class="ico">⏳</span>
      <span class="label">Node.js <span class="badge">frontend auto</span></span>
      <span class="val">comprobando...</span>
    </div>
    <div class="check-row" id="ck-manage">
      <span class="ico">⏳</span>
      <span class="label">Archivos del proyecto</span>
      <span class="val">comprobando...</span>
    </div>
    <div class="check-row" id="ck-req">
      <span class="ico">⏳</span>
      <span class="label">requirements.txt</span>
      <span class="val">comprobando...</span>
    </div>
    <div class="check-row" id="ck-frontend">
      <span class="ico">⏳</span>
      <span class="label">frontend/package.json</span>
      <span class="val">comprobando...</span>
    </div>
    <div class="check-row" id="ck-dir">
      <span class="ico">⏳</span>
      <span class="label">Directorio de la app</span>
      <span class="val">comprobando...</span>
    </div>
  </div>

  <button class="btn" id="btn-instalar" disabled>
    <span class="spinner" id="btn-spinner" style="display:none"></span>
    <span id="btn-texto">Comprobando sistema...</span>
  </button>

  <div id="log-box"></div>

  <!-- Estado final -->
  <div id="status-final">
    <div class="big-icon" id="final-icon">🎉</div>
    <h2 id="final-titulo">¡Casi listo!</h2>
    <p id="final-desc">El servidor está listo. Ahora configura la base de datos<br>y el usuario administrador para completar la instalación.</p>
    <a href="/setup/" class="link-btn">Abrir asistente de configuración →</a>
  </div>

  <!-- Aviso si Node.js no estaba disponible -->
  <div class="manual-note" id="note-frontend">
    ⚠️ <strong>Frontend no compilado:</strong> Node.js no estaba disponible en el servidor.<br>
    Compila el frontend en tu máquina local y sube el contenido de <code>frontend/dist/</code>
    a <code>public_html/</code>:<br><br>
    <code>cd frontend && npm install && npm run build</code><br>
    Luego sube todo lo de <code>dist/</code> a <code>public_html/</code> por FTP.
  </div>

  <!-- Aviso mod_proxy -->
  <div class="alert-proxy" id="alert-proxy">
    ℹ️ Si la web no carga tras el asistente, asegúrate de que Apache tiene
    <code>mod_proxy</code> y <code>mod_proxy_http</code> activos,
    y que el vhost tiene <code>AllowOverride All</code>.<br>
    En Virtualmin: <em>Server Configuration → Apache Directives</em>.
  </div>
</div>

<script>
(async () => {
  const $ = id => document.getElementById(id);
  const btnInstalar = $('btn-instalar');
  const btnTexto    = $('btn-texto');
  const btnSpinner  = $('btn-spinner');
  const logBox      = $('log-box');

  function setPhase(n) {
    [1,2,3,4].forEach(i => {
      $(`phase-${i}`).className = 'phase' + (i < n ? ' done' : i === n ? ' active' : '');
    });
  }

  function updateCheck(id, state, val) {
    // state: true=ok, false=error, null=warn
    const row = $(id);
    row.querySelector('.ico').textContent = state === true ? '✅' : state === false ? '❌' : '⚠️';
    row.querySelector('.val').textContent = val;
    row.className = 'check-row ' + (state === true ? 'ok' : state === false ? 'err' : 'warn');
  }

  function addLog(texto, tipo = 'info') {
    const d = document.createElement('div');
    d.className = `log-line ${tipo}`;
    d.textContent = texto;
    logBox.appendChild(d);
    logBox.scrollTop = logBox.scrollHeight;
  }

  // ── Comprobar requisitos ──────────────────────────────────────────────────
  let info = {};
  try {
    info = await fetch('?api=check').then(r => r.json());
  } catch {
    updateCheck('ck-python', false, 'Error de conexión con el servidor');
    return;
  }

  updateCheck('ck-python',
    !!info.python_path,
    info.python_ver || (info.python_path ? info.python_path : 'NO ENCONTRADO — instala Python 3'));

  updateCheck('ck-node',
    info.node_path ? true : null,
    info.node_ver
      ? `${info.node_ver} (npm disponible)`
      : 'No disponible — frontend se compilará manualmente');

  updateCheck('ck-manage',
    info.manage_ok,
    info.manage_ok ? 'encontrado' : '❌ NO encontrado — sube todos los archivos del proyecto');

  updateCheck('ck-req',
    info.req_ok,
    info.req_ok ? 'encontrado' : '❌ NO encontrado');

  updateCheck('ck-frontend',
    info.frontend_ok ? true : null,
    info.frontend_ok
      ? (info.node_path ? 'listo para compilar automáticamente ✨' : 'encontrado (Node no disponible)')
      : 'No encontrado');

  updateCheck('ck-dir', true, info.app_dir);

  const puedeInstalar = info.python_path && info.manage_ok && info.req_ok;
  if (!puedeInstalar) {
    btnTexto.textContent = 'Faltan requisitos (ver arriba)';
    return;
  }

  if (info.running && info.env_ok) {
    window.location.href = '/';
    return;
  }

  btnTexto.textContent = info.node_path && info.frontend_ok
    ? '▶️ Instalar servidor y compilar frontend'
    : '▶️ Instalar servidor';
  btnInstalar.disabled = false;
  setPhase(1);

  // ── Instalación vía SSE ───────────────────────────────────────────────────
  btnInstalar.addEventListener('click', () => {
    btnInstalar.disabled = true;
    btnSpinner.style.display = 'inline-block';
    btnTexto.textContent = 'Instalando...';
    logBox.style.display = 'block';
    logBox.innerHTML = '';
    setPhase(2);

    const es = new EventSource('?api=instalar');

    es.onmessage = e => {
      let msg;
      try { msg = JSON.parse(e.data); } catch { return; }

      if (msg.tipo === 'fin') {
        es.close();
        btnSpinner.style.display = 'none';

        if (msg.ok) {
          setPhase(4);
          $('checks-box').style.display  = 'none';
          btnInstalar.style.display      = 'none';
          $('status-final').style.display = 'block';
          $('alert-proxy').style.display  = 'block';

          if (!msg.frontend) {
            // Node no disponible: mostrar instrucciones manuales
            $('note-frontend').style.display = 'block';
            $('final-icon').textContent  = '🚀';
            $('final-titulo').textContent = '¡Backend listo!';
            $('final-desc').innerHTML    = 'El servidor Django está corriendo. Configura la base de datos,<br>luego sube el frontend compilado a <code>public_html/</code>.';
          } else {
            $('final-icon').textContent  = '🎉';
            $('final-titulo').textContent = '¡Todo instalado!';
            $('final-desc').innerHTML    = 'Backend y frontend listos. Configura la base de datos<br>y el usuario administrador para empezar a usar la app.';
          }
        } else {
          btnTexto.textContent = '⚠️ Reintentar';
          btnInstalar.disabled = false;
        }
        return;
      }

      // Actualizar fase visual según el log
      const t = msg.texto || '';
      if (t.includes('Node') || t.includes('React') || t.includes('npm') || t.includes('compiland')) {
        setPhase(3);
      }

      addLog(t, msg.tipo || 'info');
    };

    es.onerror = () => {
      es.close();
      addLog('❌ Conexión interrumpida.', 'error');
      btnTexto.textContent = '⚠️ Reintentar';
      btnInstalar.disabled = false;
      btnSpinner.style.display = 'none';
    };
  });
})();
</script>
</body>
</html>
