#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VOX - Analisis previo y auditoria final (preflight).

Se ejecuta ANTES de abrir Vox, desde "Ecosistema Vox.bat", desde el
acceso directo y desde el instalador. Explica en espanol simple que
revisa y por que, evita los errores ya conocidos, instala/repara SOLO
lo que falta y al terminar audita imports, hashes e instancia unica.

Errores conocidos que evita:
- Abrir dentro de WinRAR/Temp: solo se extrae el .bat y faltan archivos.
- sherpa-onnx==1.12.23 no existe en PyPI: se usa rango >=1.12.26,<1.13.
- argostranslate exige sacremoses sin rueda: unica excepcion --no-binary.
- PYTHONNOUSERSITE: pip dice "already satisfied" pero el import no ve
  Roaming\\Python\\Python312\\site-packages y dice "siguen faltando".
- setuptools>=81 elimino pkg_resources: faster_whisper/ctranslate2
  fallan con "No module named 'pkg_resources'" aunque esten
  instalados. Se fija setuptools==80.9.0 (<81) PRIMERO, se verifica
  import pkg_resources y se fuerza su reinstalacion si falta.
- Python equivocado o 32-bit: se detiene con explicacion, no falla feo.
- Control Inteligente/SmartScreen: cero EXE de Vox, no pide administrador
  ni desactivar seguridad; usa Python 3.12 oficial firmado.
- Copias compartidas con drift entre Populus/Lite/Vita.
- Dos apps Vox abiertas a la vez: instancia unica.
No borra configuracion, sesiones, glosario personal ni modelos.
"""
import argparse
import hashlib
import os
import platform
import shutil
import site
import subprocess
import sys
import time

# pip --user instala en Roaming; si el entorno trae PYTHONNOUSERSITE el
# import no lo ve. Limpiar y habilitar user site en este proceso y en
# cada subproceso de verificacion/instalacion.
ORIGINAL_NOUSERSITE = os.environ.pop("PYTHONNOUSERSITE", None)
try:
    site.addsitedir(site.getusersitepackages())
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
# En el paquete vive junto al instalador (app/ al lado); ya instalado
# vive dentro de %LOCALAPPDATA%\\VoxEcosistema (populus/ lite/ vita/).
APP_DIR = os.path.join(HERE, "app") if os.path.isdir(os.path.join(HERE, "app")) else HERE
PYTHON_URL = "https://www.python.org/downloads/release/python-3128/"
LOG_NAME = "vox_preflight_log.txt"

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

LINES = []


def say(text=""):
    print(text)
    LINES.append(text)


def ok(text):
    say("[OK]    " + text)


def warn(text):
    say("[AVISO] " + text)


def fail(text):
    say("[FALLO] " + text)


def clean_env():
    return {k: v for k, v in os.environ.items() if k != "PYTHONNOUSERSITE"}


def dest_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "VoxEcosistema")


def ram_gb():
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            ms = MS()
            ms.dwLength = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return ms.ullTotalPhys / 1024 ** 3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except Exception:
        return 0.0


def probe_import(module):
    """Import real con el MISMO interprete y user site habilitado."""
    code = ("import site; site.addsitedir(site.getusersitepackages());"
            "import " + module)
    proc = subprocess.run([sys.executable, "-c", code], env=clean_env(),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, timeout=120)
    tail = (proc.stdout or "").strip().splitlines()
    return proc.returncode == 0, (tail[-1][:200] if tail else "")


def missing_deps():
    missing = []
    for module, spec in PINNED_DEPS:
        good, err = probe_import(module)
        if not good:
            missing.append((module, spec, err))
    return missing


def analyze():
    """Analisis previo: explica que pasa antes de empezar."""
    say("=" * 62)
    say("VOX - ANALISIS ANTES DE EMPEZAR")
    say("Reviso tu PC para evitar errores conocidos. No borro nada,")
    say("no pido administrador y no desactivo seguridad.")
    say("=" * 62)
    problems = []

    # Ruta: WinRAR/Temp/OneDrive/apostrofo
    low = HERE.lower()
    if "rar$" in low or "appdata\\local\\temp" in low or "/tmp/" in low.replace("\\", "/"):
        fail("Estas dentro del ZIP/WinRAR o en carpeta temporal.")
        say("       Clic derecho al ZIP -> Extraer todo, y abre")
        say("       'Ecosistema Vox.bat' ya extraido. Asi no faltan archivos.")
        problems.append("temp")
    else:
        ok("Carpeta real, no dentro del ZIP: " + HERE)
    if "onedrive" in low:
        warn("La carpeta esta en OneDrive: puede tardar o bloquear archivos.")
    if "'" in HERE:
        warn("La ruta tiene apostrofo; Vox lo tolera, pero Escritorio es mas seguro.")

    # Python
    bits = 64 if sys.maxsize > 2 ** 32 else 32
    if sys.version_info[:2] == (3, 12) and bits == 64:
        ok("Python 3.12 de 64-bit: " + sys.executable)
    else:
        fail("Python %s de %d-bit. Vox necesita Python 3.12 de 64-bit."
             % (sys.version.split()[0], bits))
        say("       Descarga el oficial firmado: " + PYTHON_URL)
        say("       Marca 'Add python.exe to PATH' y 'py launcher'.")
        problems.append("python")
    if ORIGINAL_NOUSERSITE is not None:
        warn("Tu entorno traia PYTHONNOUSERSITE: lo ignore para que pip")
        say("       y Vox vean las mismas librerias (error 'siguen faltando').")

    # Windows / CPU / RAM / disco
    say("[INFO]  Sistema: %s %s | CPU: %s | hilos: %s | RAM: %.0f GB"
        % (platform.system(), platform.release(),
           os.environ.get("PROCESSOR_IDENTIFIER", platform.machine()),
           os.cpu_count() or "?", ram_gb()))
    threads = os.cpu_count() or 0
    if (ram_gb() and ram_gb() <= 8) or (threads and threads <= 4):
        say("[INFO]  Recomendacion automatica segun tu PC: Vox Populi Lite.")
    else:
        say("[INFO]  Recomendacion automatica segun tu PC: Vox Populus.")
    dest = dest_dir()
    try:
        free = shutil.disk_usage(os.path.dirname(dest) or dest).free / 1024 ** 3
        if free < 2:
            warn("Poco espacio libre: %.1f GB. Modelos y librerias necesitan ~2 GB." % free)
            problems.append("disco")
        else:
            ok("Espacio libre: %.0f GB" % free)
    except Exception:
        warn("No pude medir espacio libre en disco.")

    # Permisos de escritura en destino (sin administrador)
    try:
        os.makedirs(dest, exist_ok=True)
        probe = os.path.join(dest, ".vox_write_probe")
        with open(probe, "w") as fh:
            fh.write("ok")
        os.remove(probe)
        ok("Permiso de escritura en " + dest)
    except Exception as exc:
        fail("Sin permiso de escritura en %s (%s)" % (dest, exc))
        problems.append("permisos")

    # Audio: endpoints visibles para Windows (WASAPI/loopback)
    audio = []
    try:
        import soundcard as sc
        audio.append("%d altavoz(es), %d microfono(s)"
                     % (len(sc.all_speakers()), len(sc.all_microphones())))
    except Exception as exc:
        audio.append("soundcard aun no disponible (%s)" % type(exc).__name__)
    try:
        import pyaudiowpatch as pyaudio
        pa = pyaudio.PyAudio()
        try:
            wasapi = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
            loop = sum(1 for i in range(pa.get_device_count())
                       if pa.get_device_info_by_index(i).get("isLoopbackDevice"))
            audio.append("WASAPI presente, %d loopback de llamada" % loop)
        finally:
            pa.terminate()
    except Exception as exc:
        audio.append("WASAPI/loopback aun no visible (%s)" % type(exc).__name__)
    say("[INFO]  Audio: " + "; ".join(audio))
    say("       Si usas Logitech/G Hub y no aparece, Windows no lo expone;")
    say("       Vox tampoco lo vera. Revisa el dispositivo en Windows.")

    # Modelos ya descargados (no se borran ni se re-descargan)
    model_dirs = [os.path.join(dest, "modelos"), os.path.join(dest, "models"),
                  os.path.expanduser(os.path.join("~", ".cache", "huggingface")),
                  os.path.expanduser(os.path.join("~", ".local", "share", "argos-translate"))]
    found = [d for d in model_dirs if os.path.isdir(d) and os.listdir(d)]
    if found:
        ok("Modelos ya descargados, se conservan: " + "; ".join(found))
    else:
        say("[INFO]  Modelos: aun no descargados; cada app baja el suyo")
        say("       la primera vez (necesita internet solo esa vez).")

    # Dependencias por import real
    missing = missing_deps()
    if missing:
        warn("Faltan librerias: " + ", ".join(m for m, _s, _e in missing))
        for module, _spec, err in missing:
            if err:
                say("       %s: %s" % (module, err))
    else:
        ok("Las %d librerias importan bien." % len(PINNED_DEPS))
    return problems, missing


def _pip_install(spec, force=False):
    cmd = [sys.executable, "-m", "pip", "install", "--user",
           "--only-binary=:all:", "--timeout", "60", "--retries", "5",
           "--no-warn-script-location"]
    if spec.startswith("argostranslate"):
        cmd.append("--no-binary=sacremoses")  # unica excepcion, ver arriba
    if force:
        cmd.append("--force-reinstall")
    cmd.append(spec)
    say(" - " + spec + (" (forzado)" if force else ""))
    return subprocess.run(cmd, env=clean_env()).returncode == 0


def repair(missing):
    """Instala/repara SOLO lo que falta, una libreria por vez.

    pkg_resources (setuptools==80.9.0) va primero: sin el,
    faster_whisper/ctranslate2 no importan aunque esten instalados.
    Tras repararlo se re-verifica cada modulo antes de instalarlo,
    para no reinstalar lo que ya importaba bien. Al final, si alguna
    dependencia volvio a subir setuptools y pkg_resources se perdio,
    se fuerza setuptools==80.9.0 una vez mas.
    """
    # pkg_resources siempre primero, aunque la lista venga de otro lado
    missing = sorted(missing, key=lambda m: m[0] != "pkg_resources")
    if not missing:
        # Aun sin faltantes reportados, pkg_resources se audita igual
        good, err = probe_import("pkg_resources")
        if good:
            ok("Nada que reparar; pkg_resources importa bien.")
            return True
        missing = [("pkg_resources", "setuptools==80.9.0", err)]
    say("Instalando solo lo que falta (puede tardar, necesita internet):")
    subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"],
                   check=False, env=clean_env())
    failed = []
    for module, spec, _err in missing:
        if module != "pkg_resources":
            good, _e = probe_import(module)
            if good:
                ok(module + " ya importa tras reparar pkg_resources; "
                   "no se reinstala.")
                continue
        # setuptools se fuerza: baja 84.x -> 80.9.0 y repara parciales
        if not _pip_install(spec, force=spec.startswith("setuptools")):
            failed.append(spec)
            fail("pip fallo en " + spec + " (revisa internet/antivirus)")
    if failed:
        return False
    good, err = probe_import("pkg_resources")
    if not good:
        warn("pkg_resources se perdio tras instalar dependencias "
             "(setuptools actualizado); forzando setuptools==80.9.0.")
        if not _pip_install("setuptools==80.9.0", force=True):
            fail("pip fallo en setuptools==80.9.0")
            return False
    still = missing_deps()
    if still:
        fail("Siguen faltando: " + ", ".join(m for m, _s, _e in still))
        for module, _spec, err in still:
            if err:
                say("       %s: %s" % (module, err))
        say("       Si el error menciona DLL, instala Visual C++")
        say("       Redistributable 2015-2022 x64 de Microsoft y reintenta.")
        return False
    ok("Librerias reparadas y verificadas por import real.")
    return True


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_final():
    """Auditoria al terminar: imports, hashes, instancia, archivos."""
    say("-" * 62)
    say("AUDITORIA FINAL")
    good = True

    missing = missing_deps()
    if missing:
        fail("Imports: faltan " + ", ".join(m for m, _s, _e in missing))
        good = False
    else:
        ok("Imports: las %d librerias cargan (incl. pkg_resources)."
           % len(PINNED_DEPS))
    good_pkg, err_pkg = probe_import("pkg_resources")
    if good_pkg:
        ok("pkg_resources: importa bien (setuptools<81).")
    else:
        fail("pkg_resources: no importa (%s). Repara con "
             "setuptools==80.9.0 forzado." % err_pkg)
        good = False

    groups = {
        "vox_single_instance.py": ["", "lite", "populus", "vita"],
        "vox_superior.py": ["lite", "populus", "vita"],
        "vox_preflight.py": ["", ".."],  # paquete e instalado; ver abajo
    }
    for name, folders in groups.items():
        hashes = {}
        for folder in folders:
            path = os.path.normpath(os.path.join(APP_DIR, folder, name))
            if os.path.isfile(path):
                hashes[path] = _sha256(path)
        if name == "vox_preflight.py":
            hashes = {p: h for p, h in hashes.items()}
            if len(hashes) < 1:
                warn("Hashes: vox_preflight.py no encontrado junto a la app.")
                continue
        elif len(hashes) != len(folders):
            fail("Hashes: falta copia de %s (%d/%d)" % (name, len(hashes), len(folders)))
            good = False
            continue
        if len(set(hashes.values())) != 1:
            fail("Hashes: copias distintas (drift) de " + name)
            good = False
        else:
            ok("Hashes: %s identico en %d copia(s)." % (name, len(hashes)))

    for rel in ["launcher_ecosistema.py", "populus/vox_populus.py",
                "lite/vox_populi_lite.py", "lite/vox_auto_lite.py",
                "vita/vox_vita.py"]:
        path = os.path.join(APP_DIR, *rel.split("/"))
        if not os.path.isfile(path):
            fail("Falta archivo de app: " + rel)
            good = False
    if good:
        ok("Archivos: launcher, Populus, Lite, auto-Lite y Vita presentes.")

    # Compilacion de sintaxis sin ejecutar las apps
    import py_compile
    bad = []
    for root, _dirs, files in os.walk(APP_DIR):
        if "Herramientas" in root:
            continue
        for name in files:
            if name.endswith(".py"):
                try:
                    py_compile.compile(os.path.join(root, name), doraise=True)
                except Exception as exc:
                    bad.append("%s (%s)" % (name, exc))
    if bad:
        fail("Sintaxis: " + "; ".join(bad))
        good = False
    else:
        ok("Sintaxis: todos los .py de la app compilan.")

    # Instancia unica: solo una app Vox a la vez
    try:
        sys.path.insert(0, APP_DIR)
        from vox_single_instance import current_open_app
        open_app = current_open_app()
        if open_app:
            warn("Instancia: ya esta abierta %s; solo una app Vox por ocasion."
                 % open_app)
        else:
            ok("Instancia: ninguna app Vox abierta; puedes abrir una.")
    except Exception as exc:
        warn("Instancia: no pude verificar (%s)." % type(exc).__name__)

    say("RESULTADO: " + ("TODO OK, Vox esta listo." if good else
                         "hay fallos arriba; manda " + LOG_NAME + " al grupo TUTORIAL."))
    return good


def write_log():
    for folder in [dest_dir(), HERE]:
        try:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, LOG_NAME), "w", encoding="utf-8") as fh:
                fh.write("Vox preflight %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                fh.write("\n".join(LINES) + "\n")
            return os.path.join(folder, LOG_NAME)
        except Exception:
            continue
    return None


def open_launcher():
    launcher = os.path.join(dest_dir(), "launcher_ecosistema.py")
    if not os.path.isfile(launcher):
        launcher = os.path.join(APP_DIR, "launcher_ecosistema.py")
    if not os.path.isfile(launcher):
        fail("No encontre el launcher. Corre primero el instalador.")
        return False
    exe = sys.executable
    if os.name == "nt":
        cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(cand):
            exe = cand
    subprocess.Popen([exe, launcher], cwd=os.path.dirname(launcher),
                     env=clean_env())
    say("Abriendo launcher: elige Populus, Populi Lite o Vita (solo una).")
    say("Ancla el acceso directo 'Vox Ecosistema' a la barra de tareas:")
    say("clic derecho -> Anclar a la barra de tareas.")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description="Vox analisis previo y auditoria")
    parser.add_argument("--reparar", action="store_true",
                        help="instala/repara solo librerias faltantes")
    parser.add_argument("--abrir", action="store_true",
                        help="al terminar bien, abre el launcher")
    parser.add_argument("--solo-analisis", action="store_true",
                        help="no instala nada; solo analiza y audita")
    args = parser.parse_args(argv)

    problems, missing = analyze()
    if "temp" in problems or "python" in problems:
        write_log()
        return 2
    repaired = True
    if missing and args.reparar and not args.solo_analisis:
        repaired = repair(missing)
    elif missing:
        warn("No repare porque no se pidio --reparar.")
    good = audit_final() and repaired
    log = write_log()
    if log:
        say("Reporte guardado en: " + log)
    if good and args.abrir:
        return 0 if open_launcher() else 3
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
