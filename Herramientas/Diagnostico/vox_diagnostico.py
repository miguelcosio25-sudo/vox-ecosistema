#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vox Ecosistema - instalador DIAGNOSTICO sin EXE propio.
Para el usuario atorado en WinRAR/Temp o con error de instalacion:
1) Si se ejecuta desde Temp/WinRAR y el payload viene completo, se copia
   solo a una carpeta persistente y se relanza desde ahi.
2) Revisa Python 3.12 64-bit, permisos, disco, SAC/antivirus (solo lee),
   internet e imports reales; repara SOLO dependencias faltantes.
3) Instala en %LOCALAPPDATA%\\VoxEcosistema sin borrar config/sesiones/
   modelos, crea acceso directo al pythonw oficial firmado y abre Vox.
4) Deja vox_diagnostico.txt claro para mandar al grupo si algo falla.
No pide desactivar Control Inteligente ni administrador.
"""
import hashlib
import os
import platform
import shutil
import socket
import struct
import subprocess
import sys
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
def _find_root():
    # Suelto junto a app/ o dentro de Herramientas/Diagnostico del ZIP
    # completo: buscar hacia arriba la carpeta con app/ + requirements.
    cur = HERE
    for _ in range(4):
        if (os.path.isfile(os.path.join(cur, "app", "launcher_ecosistema.py"))
                and os.path.isfile(os.path.join(cur, "requirements.txt"))):
            return cur
        cur = os.path.dirname(cur)
    return HERE
ROOT = _find_root()
APP_SRC = os.path.join(ROOT, "app")
PYTHON_URL = "https://www.python.org/downloads/release/python-3128/"
LOG_LINES = []

PINNED_DEPS = [
    # PRIMERO pkg_resources: setuptools>=81 ya no lo trae y
    # faster_whisper/ctranslate2 fallan al importar con
    # "No module named 'pkg_resources'" aunque pip diga
    # "already satisfied" (visto con setuptools 84.2.1).
    # 80.9.0 (<81) si trae pkg_resources y es py3-none-any.
    ("pkg_resources", "setuptools==80.9.0"),
    ("numpy", "numpy==2.1.3"), ("scipy", "scipy==1.14.1"),
    ("customtkinter", "customtkinter==5.2.2"),
    ("soundcard", "soundcard==0.4.3"),
    ("pyaudiowpatch", "PyAudioWPatch==0.2.12.7"),
    ("faster_whisper", "faster-whisper==1.2.1"),
    ("argostranslate", "argostranslate==1.9.6"),
    ("ctranslate2", "ctranslate2==4.6.0"),
    ("huggingface_hub", "huggingface_hub==0.26.2"),
    ("sherpa_onnx", "sherpa-onnx>=1.12.26,<1.13"),
]
# Archivos/datos del usuario que NUNCA se pisan al copiar la app.
PRESERVE = {"interprete_config.json", "sesion_respaldo.json",
            "vox_auto_profile.json", "glosario_usuario.json"}
PRESERVE_DIRS = {"modelos", "models", "__pycache__"}


def log(msg=""):
    print(msg)
    LOG_LINES.append(str(msg))


def dest_dir():
    if os.environ.get("VOX_DEST"):
        return os.environ["VOX_DEST"]
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "VoxEcosistema")


def staging_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "VoxEcosistema-Instalador")


def is_temp_path(path):
    p = path.replace("/", "\\").lower()
    temp = os.environ.get("TEMP", "").replace("/", "\\").lower()
    return ("rar$" in p or "\\appdata\\local\\temp" in p
            or (temp and p.startswith(temp)) or "\\temp\\" in p)


def payload_complete(folder):
    return (os.path.isfile(os.path.join(folder, "app", "launcher_ecosistema.py"))
            and os.path.isfile(os.path.join(folder, "requirements.txt")))


def maybe_self_extract():
    """Desde WinRAR/Temp: copiarse a carpeta persistente y relanzar.
    Devuelve codigo de salida si relanzo, o None para seguir aqui."""
    if os.environ.get("VOX_RELAUNCHED") or not is_temp_path(HERE):
        return None
    log("[!] Estas ejecutando desde WinRAR/Temp: " + HERE)
    if not payload_complete(ROOT):
        log("[X] WinRAR solo extrajo parte del paquete (falta app/).")
        log("    Solucion: cierra esto, clic derecho al ZIP ->")
        log("    'Extraer todo', abre la carpeta extraida y da doble")
        log("    clic a Instalar-Vox-Diagnostico.bat. No lo abras")
        log("    desde adentro de WinRAR.")
        return 2
    stage = staging_dir()
    log("[>] Copiandome a carpeta persistente: " + stage)
    try:
        shutil.copytree(ROOT, stage, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__",
                                                      "vox_diagnostico.txt"))
    except Exception as exc:
        log("[X] No pude copiarme: %r" % exc)
        log("    Extrae el ZIP a mano (clic derecho -> Extraer todo).")
        return 2
    env = dict(os.environ, VOX_RELAUNCHED="1")
    log("[>] Relanzando desde la carpeta persistente...")
    return subprocess.run(
        [sys.executable, os.path.join(stage, "Herramientas", "Diagnostico", "vox_diagnostico.py")] if os.path.isfile(os.path.join(stage, "Herramientas", "Diagnostico", "vox_diagnostico.py")) else [sys.executable, os.path.join(stage, "vox_diagnostico.py")],
        env=env).returncode


def check_python():
    bits = struct.calcsize("P") * 8
    log("Python: %s (%d-bit) en %s"
        % (sys.version.split()[0], bits, sys.executable))
    ok = sys.version_info[:2] == (3, 12) and bits == 64
    if not ok:
        log("[X] Vox necesita Python 3.12 de 64 bits (oficial firmado).")
        log("    Descargalo aqui: " + PYTHON_URL)
        log("    'Windows installer (64-bit)', marca 'Add python.exe")
        log("    to PATH' y 'py launcher'. Luego reabre este instalador.")
        try:
            webbrowser.open(PYTHON_URL)
        except Exception:
            pass
    return ok


def check_sac_antivirus():
    """Solo lectura: SAC y Defender. Nunca se desactivan desde aqui."""
    if os.name != "nt":
        log("SAC/antivirus: no es Windows, se omite.")
        return
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\CI\Policy")
        state, _ = winreg.QueryValueEx(
            key, "VerifiedAndReputablePolicyState")
        names = {0: "apagado", 1: "ACTIVO (bloquea EXE sin firma)",
                 2: "evaluacion"}
        log("Control Inteligente (SAC): %s" % names.get(state, state))
        if state == 1:
            log("    Por eso el Setup .exe no abria. Este paquete sin")
            log("    EXE usa pythonw oficial firmado: no lo desactives.")
    except Exception:
        log("Control Inteligente (SAC): no se pudo leer (Windows 10 o")
        log("    sin permiso de lectura). No bloquea este paquete.")
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command",
             "(Get-MpComputerStatus).AntivirusEnabled"],
            capture_output=True, text=True, timeout=15)
        log("Antivirus Defender activo: " + (out.stdout.strip() or "?"))
    except Exception:
        log("Antivirus: no se pudo consultar; si pip falla, revisa que")
        log("    tu antivirus no este bloqueando Python/pip.")


def check_write_and_disk(dest):
    try:
        os.makedirs(dest, exist_ok=True)
        probe = os.path.join(dest, ".vox_write_test")
        with open(probe, "w") as fh:
            fh.write("ok")
        os.remove(probe)
        log("Permisos de escritura en destino: OK (%s)" % dest)
    except Exception as exc:
        log("[X] Sin permiso de escritura en %s: %r" % (dest, exc))
        log("    Revisa antivirus/carpeta protegida; no uses admin.")
        return False
    try:
        free_gb = shutil.disk_usage(dest).free / 1e9
        log("Disco libre: %.1f GB" % free_gb)
        if free_gb < 2:
            log("[!] Poco disco: modelos+librerias piden ~2 GB libres.")
    except Exception:
        pass
    return True


def check_internet():
    try:
        socket.create_connection(("pypi.org", 443), timeout=8).close()
        log("Internet a PyPI: OK")
        return True
    except Exception:
        log("[!] Sin internet a PyPI: si faltan librerias no podran")
        log("    descargarse. Conectate y reabre este instalador.")
        return False


def missing_modules():
    missing = []
    for module, spec in PINNED_DEPS:
        code = subprocess.run(
            [sys.executable, "-c", "import " + module],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        log("  import %-18s %s" % (module, "OK" if code == 0 else "FALTA"))
        if code != 0:
            missing.append((module, spec))
    return missing


def repair_deps():
    if os.environ.get("VOX_DIAG_SKIP_DEPS"):
        log("Dependencias: omitidas por VOX_DIAG_SKIP_DEPS (prueba).")
        return True
    log("Revisando librerias por import real:")
    missing = missing_modules()
    if not missing:
        log("Librerias completas. Nada que reparar. OK")
        return True
    log("Reparando solo lo faltante (una por vez):")
    subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    failed = []
    for _m, spec in missing:
        cmd = [sys.executable, "-m", "pip", "install", "--user",
               "--only-binary=:all:", "--timeout", "60", "--retries", "5",
               "--no-warn-script-location"]
        if spec.startswith("argostranslate"):
            cmd.append("--no-binary=sacremoses")  # unica excepcion sdist
        if spec.startswith("setuptools"):
            cmd.append("--force-reinstall")  # 84.x -> 80.9.0 con pkg_resources
        cmd.append(spec)
        log("  pip install " + spec + " ...")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            failed.append(spec)
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-6:]
            log("  [X] FALLO " + spec)
            for line in tail:
                log("      " + line)
    # Si una dependencia volvio a subir setuptools>=81, pkg_resources
    # se pierde y faster_whisper/ctranslate2 dejan de importar: forzar.
    if not failed and "pkg_resources" in [m for m, _ in missing_modules()]:
        log("  pkg_resources se perdio; forzando setuptools==80.9.0 ...")
        cmd = [sys.executable, "-m", "pip", "install", "--user",
               "--only-binary=:all:", "--timeout", "60", "--retries", "5",
               "--no-warn-script-location", "--force-reinstall",
               "setuptools==80.9.0"]
        if subprocess.run(cmd, capture_output=True, text=True).returncode != 0:
            failed.append("setuptools==80.9.0")
    still = [m for m, _ in missing_modules()] if not failed else failed
    if still:
        log("[X] Siguen faltando: " + ", ".join(still))
        log("    Causas tipicas: sin internet, antivirus, o Python")
        log("    que no es 3.12 64-bit. Manda vox_diagnostico.txt.")
        return False
    log("Librerias reparadas y verificadas. OK")
    return True


def copy_app_preserving(dest):
    copied = skipped = 0
    for root, dirs, files in os.walk(APP_SRC):
        rel = os.path.relpath(root, APP_SRC)
        dirs[:] = [d for d in dirs if d not in PRESERVE_DIRS]
        target_root = dest if rel == "." else os.path.join(dest, rel)
        os.makedirs(target_root, exist_ok=True)
        for name in files:
            src = os.path.join(root, name)
            dst = os.path.join(target_root, name)
            if name in PRESERVE and os.path.exists(dst):
                skipped += 1
                continue
            if os.path.exists(dst) and _sha256(src) == _sha256(dst):
                skipped += 1
                continue
            shutil.copy2(src, dst)
            copied += 1
    log("App instalada en %s (%d archivos, %d conservados/sin cambio)"
        % (dest, copied, skipped))
    log("No se borraron configuracion, sesiones ni modelos.")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_shortcut(dest):
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable
    launcher = os.path.join(dest, "launcher_ecosistema.py")
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.expanduser("~")
    lnk = os.path.join(desktop, "Vox Ecosistema.lnk")
    if os.name == "nt":
        q = lambda p: "'" + p.replace("'", "''") + "'"
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
              "$s.TargetPath=%s;$s.Arguments='\"%s\"';"
              "$s.WorkingDirectory=%s;$s.IconLocation=%s;"
              "$s.Description='Vox Ecosistema - gratis, local';$s.Save()"
              % (q(lnk), q(pythonw), launcher.replace("'", "''"),
                 q(dest), q(os.path.join(dest, "vox_logo.ico"))))
        code = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", ps], stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL).returncode
        if code == 0 and os.path.exists(lnk):
            log("Acceso directo en Escritorio: Vox Ecosistema. OK")
            return lnk
    bat = os.path.join(desktop, "Abrir-Vox-Ecosistema.bat")
    with open(bat, "w", encoding="utf-8") as fh:
        fh.write('@echo off\r\nstart "" "%s" "%s"\r\n' % (pythonw, launcher))
    log("Acceso directo .lnk no se pudo; deje Abrir-Vox-Ecosistema.bat")
    return bat


def write_log(dest):
    header = ["VOX DIAGNOSTICO - %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
              "Sistema: %s %s" % (platform.system(), platform.release()),
              "Instalador en: " + HERE, ""]
    text = "\n".join(header + LOG_LINES) + "\n"
    paths = [os.path.join(HERE, "vox_diagnostico.txt")]
    if dest and os.path.isdir(dest):
        paths.append(os.path.join(dest, "vox_diagnostico.txt"))
    for path in paths:
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except Exception:
            pass
    print("\nLog guardado: vox_diagnostico.txt (mandalo al grupo si falla)")


def main():
    log("=" * 60)
    log("VOX ECOSISTEMA - INSTALADOR DIAGNOSTICO SIN EXE")
    log("Gratis, local, beta controlada. Sin desactivar SAC ni admin.")
    log("=" * 60)
    relaunch = maybe_self_extract()
    if relaunch is not None:
        write_log(None)
        return relaunch
    dest = dest_dir()
    ok = True
    if not payload_complete(ROOT):
        log("[X] Paquete incompleto: falta app/ o requirements.txt.")
        log("    Descarga el ZIP de nuevo y extraelo completo.")
        write_log(None)
        return 4
    ok = check_python() and ok
    check_sac_antivirus()
    ok = check_write_and_disk(dest) and ok
    check_internet()
    if not ok:
        log("\nNo se instalo todavia: corrige lo marcado [X] y reabre")
        log("este instalador. Nada se borro.")
        write_log(dest)
        return 3
    copy_app_preserving(dest)
    if not repair_deps():
        write_log(dest)
        return 5
    create_shortcut(dest)
    if not os.environ.get("VOX_DIAG_NO_LAUNCH"):
        pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pythonw):
            pythonw = sys.executable
        subprocess.Popen([pythonw,
                          os.path.join(dest, "launcher_ecosistema.py")],
                         cwd=dest)
        log("Abriendo Vox Ecosistema (automatico segun tu PC)...")
    log("\nListo. Elige Populus, Lite o Vita en el launcher.")
    log("Si tu PC es baja/media, Lite te asiste igual, mas ligero.")
    write_log(dest)
    return 0


if __name__ == "__main__":
    code = main()
    if os.name == "nt" and not os.environ.get("VOX_DIAG_NO_PAUSE"):
        try:
            input("\nPulsa Enter para cerrar...")
        except EOFError:
            pass
    raise SystemExit(code)
