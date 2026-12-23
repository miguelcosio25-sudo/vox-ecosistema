#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Instalador legible de Vox Ecosistema SIN EXE propio.
Pensado para Windows 11 con Control Inteligente de Aplicaciones (SAC):
no hay ningun .exe de Vox; se usa pythonw.exe oficial de Python 3.12,
firmado por Python Software Foundation, para abrir launcher_ecosistema.py.
No pide desactivar SAC ni ejecutar como administrador.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import time
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vox_preflight

HERE = os.path.dirname(os.path.abspath(__file__))
APP_SRC = os.path.join(HERE, "app")
PYTHON_URL = "https://www.python.org/downloads/release/python-3128/"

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


def pause(msg="Pulsa Enter para cerrar..."):
    try:
        input("\n" + msg)
    except EOFError:
        pass


def dest_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "VoxEcosistema")


def check_python():
    if sys.version_info[:2] != (3, 12):
        print("Este instalador necesita Python 3.12 exacto.")
        print("Tu Python es:", sys.version.split()[0], sys.executable)
        print("Descarga el oficial firmado aqui:", PYTHON_URL)
        print("Al instalar marca: 'Add python.exe to PATH' y 'py launcher'.")
        try:
            webbrowser.open(PYTHON_URL)
        except Exception:
            pass
        return False
    return True


def missing_modules():
    # pip --user instala en Roaming\Python\Python312\site-packages.
    # Si el entorno trae PYTHONNOUSERSITE, un import pelado no lo ve y
    # dice "siguen faltando" aunque pip diga "already satisfied".
    # Verificar con el mismo interprete y user site habilitado.
    env = {k: v for k, v in os.environ.items() if k != "PYTHONNOUSERSITE"}
    missing = []
    for module, _spec in PINNED_DEPS:
        probe = ("import site; site.addsitedir(site.getusersitepackages());"
                 "import " + module)
        code = subprocess.run(
            [sys.executable, "-c", probe], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        if code != 0:
            missing.append((module, _spec))
    return missing


def install_deps():
    missing = missing_modules()
    if not missing:
        print("Librerias ya instaladas. OK")
        return True
    print("Instalando librerias fijadas (puede tardar, necesita internet):")
    for _m, spec in missing:
        print(" -", spec)
    subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"],
                   check=False, env={k: v for k, v in os.environ.items() if k != "PYTHONNOUSERSITE"})
    # Un paquete por vez: si uno falla (rueda inexistente, red), los demas
    # igual se instalan y el error queda identificado por nombre.
    failed = []
    for _m, spec in missing:
        cmd = [sys.executable, "-m", "pip", "install", "--user",
               "--only-binary=:all:", "--timeout", "60", "--retries", "5",
               "--no-warn-script-location"]
        if spec.startswith("argostranslate"):
            # sacremoses==0.0.53 (dependencia de argos 1.9.6) no tiene
            # rueda en PyPI, solo sdist puro-Python: unica excepcion.
            cmd.append("--no-binary=sacremoses")
        if spec.startswith("setuptools"):
            # Baja setuptools>=81 (sin pkg_resources) a 80.9.0.
            cmd.append("--force-reinstall")
        cmd.append(spec)
        print("Instalando", spec, "...")
        if subprocess.run(cmd, env={k: v for k, v in os.environ.items() if k != "PYTHONNOUSERSITE"}).returncode != 0:
            failed.append(spec)
            print("  FALLO:", spec)
    if failed:
        print("\nFallo pip en:", ", ".join(failed))
        print("Revisa internet/antivirus y vuelve a abrir este")
        print("instalador: repara solo lo que falta, no borra datos.")
        return False
    still = missing_modules()
    if still:
        print("\nSiguen faltando:", ", ".join(m for m, _ in still))
        return False
    print("Librerias verificadas por import real. OK")
    return True


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_copies():
    """Anti-drift: las copias de modulos compartidos deben ser identicas."""
    groups = {
        "vox_single_instance.py": ["app", "app/lite", "app/populus", "app/vita"],
        "vox_superior.py": ["app/lite", "app/populus", "app/vita"],
        "vox_preflight.py": [".", "app"],
    }
    for name, folders in groups.items():
        hashes = {}
        for folder in folders:
            path = os.path.join(HERE, *folder.split("/"), name)
            if not os.path.isfile(path):
                print("Falta", path)
                return False
            hashes[path] = _sha256(path)
        if len(set(hashes.values())) != 1:
            print("Copias distintas (drift) de", name)
            for path, digest in hashes.items():
                print(" ", digest[:12], path)
            print("Descarga de nuevo el paquete oficial; no se instalo nada.")
            return False
    print("Copias compartidas verificadas sin drift. OK")
    return True


def copy_app(dest):
    """Instala/actualiza app/ sobre dest sin borrar datos del usuario.

    Auditoria 23 dic 2026 punto 2: abrir un ZIP nuevo actualiza la
    instalacion de %LOCALAPPDATA%\\VoxEcosistema antes del launcher.
    Solo se copian archivos del paquete; configuracion, sesiones,
    glosario personal, modelos y cualquier archivo extra en dest se
    conservan. Cada archivo reemplazado con hash distinto se respalda
    en _respaldo_actualizacion_FECHA y la copia es atomica por archivo.
    """
    os.makedirs(dest, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_root = os.path.join(dest, "_respaldo_actualizacion_" + stamp)
    copied = backed = unchanged = 0
    for root_dir, _dirs, files in os.walk(APP_SRC):
        for name in files:
            src = os.path.join(root_dir, name)
            rel = os.path.relpath(src, APP_SRC)
            dst = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.isfile(dst) and _sha256(src) == _sha256(dst):
                unchanged += 1
                continue
            if os.path.isfile(dst):
                bak = os.path.join(backup_root, rel)
                os.makedirs(os.path.dirname(bak), exist_ok=True)
                shutil.copy2(dst, bak)
                backed += 1
            tmp = dst + ".vox_tmp_%d" % os.getpid()
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
            copied += 1
    # vox_preflight.py tambien vive en la raiz de la instalacion
    # (acceso directo y Ecosistema Vox.bat lo ejecutan desde ahi).
    src_pf = os.path.join(HERE, "vox_preflight.py")
    dst_pf = os.path.join(dest, "vox_preflight.py")
    if os.path.isfile(src_pf) and not (
            os.path.isfile(dst_pf) and _sha256(src_pf) == _sha256(dst_pf)):
        if os.path.isfile(dst_pf):
            os.makedirs(backup_root, exist_ok=True)
            shutil.copy2(dst_pf, os.path.join(backup_root, "vox_preflight.py"))
            backed += 1
        tmp = dst_pf + ".vox_tmp_%d" % os.getpid()
        shutil.copy2(src_pf, tmp)
        os.replace(tmp, dst_pf)
        copied += 1
    print("Vox instalado/actualizado en:", dest)
    print("Archivos copiados: %d; sin cambio: %d; respaldados: %d"
          % (copied, unchanged, backed))
    if backed:
        print("Respaldo de la version anterior:", backup_root)
    print("No se borraron configuracion, sesiones, glosario ni modelos.")
    return {"copied": copied, "unchanged": unchanged, "backed": backed,
            "backup": backup_root if backed else None}


def _ps_quote(path):
    return "'" + path.replace("'", "''") + "'"


def create_shortcut(dest):
    """Acceso directo .lnk -> pythonw.exe oficial + launcher_ecosistema.py."""
    # Acceso directo -> analisis previo visible (consola) que repara
    # solo faltantes, audita y luego abre el launcher. Sin EXE de Vox.
    pythonw = sys.executable
    launcher = os.path.join(dest, "vox_preflight.py")
    icon = os.path.join(dest, "vox_logo.ico")
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desktop):
        desktop = os.path.expanduser("~")
    lnk = os.path.join(desktop, "Vox Ecosistema.lnk")
    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
        "$s.TargetPath=%s;$s.Arguments='\"%s\" --reparar --abrir';"
        "$s.WorkingDirectory=%s;$s.IconLocation=%s;"
        "$s.Description='Vox Ecosistema - gratis, local';$s.Save()"
        % (_ps_quote(lnk), _ps_quote(pythonw),
           launcher.replace("'", "''"), _ps_quote(dest), _ps_quote(icon)))
    code = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-Command", ps]).returncode
    if code == 0 and os.path.exists(lnk):
        print("Acceso directo en Escritorio: Vox Ecosistema")
        return lnk
    # Respaldo legible si COM falla: .bat que llama al pythonw firmado.
    bat = os.path.join(desktop, "Abrir-Vox-Populi-Lite.bat")
    with open(bat, "w", encoding="utf-8") as fh:
        fh.write('@echo off\r\n"%s" "%s" --reparar --abrir\r\n' % (pythonw, launcher))
    print("Acceso directo .lnk fallo; deje Abrir-Vox-Populi-Lite.bat")
    return bat


def launch(dest):
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable
    subprocess.Popen([pythonw, os.path.join(dest, "launcher_ecosistema.py")],
                     cwd=dest)
    print("Abriendo Vox Ecosistema (automatico segun tu PC)...")


def main():
    print("=" * 58)
    print("VOX ECOSISTEMA - SIN EXE (Windows 11 / Control Inteligente)")
    print("Gratis, local, beta controlada. Sin desactivar SAC.")
    print("=" * 58)
    if "rar$" in HERE.lower() or "appdata\\local\\temp" in HERE.lower():
        print("Estas dentro del ZIP/WinRAR. Primero: clic derecho al")
        print("ZIP -> Extraer todo, y abre el instalador ya extraido.")
        pause()
        return 2
    if not check_python():
        pause()
        return 3
    if not os.path.isdir(APP_SRC):
        print("Falta la carpeta app junto a este instalador.")
        pause()
        return 4
    if not verify_copies():
        pause()
        return 6
    problems, missing = vox_preflight.analyze()
    if "temp" in problems or "python" in problems or "permisos" in problems:
        vox_preflight.write_log()
        pause()
        return 2
    dest = dest_dir()
    copy_app(dest)  # copia recursiva abajo, conserva datos/modelos
    if not vox_preflight.repair(missing):
        vox_preflight.audit_final()
        vox_preflight.write_log()
        pause()
        return 5
    if not vox_preflight.audit_final():
        vox_preflight.write_log()
        pause()
        return 7
    vox_preflight.write_log()
    create_shortcut(dest)
    launch(dest)
    print("\nListo. Elige Populus, Lite o Vita en el launcher.")
    print("Ancla el acceso directo Vox Ecosistema a la barra de tareas:")
    print("clic derecho al acceso directo -> Anclar a la barra de tareas.")
    print("Ya no necesitas abrir el instalador para usar Vox.")
    print("La primera vez cada app descarga su modelo ligero y Argos.")
    pause()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
