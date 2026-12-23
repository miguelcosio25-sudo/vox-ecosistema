@echo off & setlocal EnableDelayedExpansion & chcp 65001 >nul & title Ecosistema Vox - Actualizador & if defined PYTHONNOUSERSITE set "VOX_PYTHONNOUSERSITE_ORIGINAL=%PYTHONNOUSERSITE%" & set "PYTHONNOUSERSITE=" & set "PY=" & py -3.12-64 --version >nul 2>&1 && set "PY=py -3.12-64" & if not defined PY (py -3.12 --version >nul 2>&1 && set "PY=py -3.12") & if not defined PY (python --version >nul 2>&1 && set "PY=python") & if not defined PY (echo [ERROR] No se encontro Python 3.12. Instala el oficial de python.org marcando "Add python.exe to PATH" y "py launcher", luego vuelve a abrir este archivo. & pause & exit /b 1) & !PY! -x "%~f0" %* & set "RC=!ERRORLEVEL!" & echo. & if not "!RC!"=="0" echo [AVISO] Termino con codigo !RC!. Revisa el resumen y el log de arriba. & pause & exit /b !RC!
# -*- coding: utf-8 -*-
"""
Ecosistema Vox - Actualizador / reparador de dependencias faltantes.
UN SOLO ARCHIVO .bat a prueba de WinRAR: todo el codigo Python va
embebido en este mismo archivo (la primera linea es el lanzador .bat y
Python la salta con -x). No necesita ningun .py hermano, asi que
funciona aunque WinRAR solo extraiga este .bat a Temp.

Que hace:
  - Detecta la instalacion de Vox (%LOCALAPPDATA%\\VoxEcosistema y
    carpetas extraidas Vox-Ecosistema-Sin-EXE en Escritorio/Descargas/
    Documentos o junto a este archivo).
  - Revisa Python (version y 64-bit) y cada dependencia por version
    instalada + import real en subproceso, SIEMPRE con el mismo
    interprete (sys.executable) que usa pip, con el user
    site-packages (Roaming) habilitado aunque el entorno traiga
    PYTHONNOUSERSITE. Si pip dice 'already satisfied' pero el
    import falla, muestra el error real y repara con
    --force-reinstall en vez de repetir el mismo pip.
  - Instala SOLO las faltantes o fuera de rango, UNA POR UNA, con
    pip --user --only-binary=:all: (unica excepcion documentada:
    --no-binary=sacremoses, sdist puro-Python que exige
    argostranslate==1.9.6). Un fallo no bloquea las demas.
  - Incluye faster-whisper y ctranslate2 (el faltante reportado).
  - PRIMERO pkg_resources: setuptools>=81 lo elimino y esos dos
    fallan al importar aunque pip diga 'already satisfied'.
    Se fija setuptools==80.9.0 (<81), se verifica import
    pkg_resources y se fuerza su reinstalacion si falta.
  - Verifica imports al final y deja vox_actualizador_log.txt.
  - NO borra nada: ni configuracion, ni sesiones, ni glosario del
    usuario, ni modelos. No pide administrador ni desactivar seguridad.

Uso: doble clic. Opciones: --check-only (solo revisar, no instalar).
"""
import hashlib
import importlib
import os
import site
import struct
import subprocess
import sys
from datetime import datetime

# Dependencias auditadas 23 dic 2026 contra PyPI (ruedas cp312
# win_amd64 o py3-none-any verificadas). sherpa-onnx==1.12.23 no
# existe en PyPI (404): rango >=1.12.26,<1.13.
# Orden: pkg_resources PRIMERO (setuptools==80.9.0, <81; el 84.x
# ya no trae pkg_resources y faster_whisper/ctranslate2 no importan),
# luego ctranslate2 y huggingface_hub antes que faster-whisper.
DEPS = [
    ("pkg_resources", "setuptools", "setuptools==80.9.0"),
    ("numpy", "numpy", "numpy==2.1.3"),
    ("scipy", "scipy", "scipy==1.14.1"),
    ("customtkinter", "customtkinter", "customtkinter==5.2.2"),
    ("soundcard", "soundcard", "soundcard==0.4.3"),
    ("pyaudiowpatch", "PyAudioWPatch", "PyAudioWPatch==0.2.12.7"),
    ("ctranslate2", "ctranslate2", "ctranslate2==4.6.0"),
    ("huggingface_hub", "huggingface_hub", "huggingface_hub==0.26.2"),
    ("faster_whisper", "faster-whisper", "faster-whisper==1.2.1"),
    ("argostranslate", "argostranslate", "argostranslate==1.9.6"),
    ("sherpa_onnx", "sherpa-onnx", "sherpa-onnx>=1.12.26,<1.13"),
]
# Imports extra que Argos necesita en tiempo de ejecucion.
EXTRA_IMPORTS = ["sentencepiece", "sacremoses"]

LOG = []


def clean_env():
    """Entorno sin PYTHONNOUSERSITE para pip e imports.

    Causa del bug 'pip dice already satisfied en Roaming pero siguen
    faltando': pip --user instala en el user site-packages
    (AppData\\Roaming\\Python\\Python312\\site-packages) aunque
    PYTHONNOUSERSITE este activo, pero un Python lanzado con esa
    variable (o con -s) NO busca ahi y el import falla.
    """
    env = dict(os.environ)
    env.pop("PYTHONNOUSERSITE", None)
    return env


def enable_user_site():
    """Agrega el user site-packages a sys.path de ESTE proceso."""
    try:
        user_site = site.getusersitepackages()
    except Exception:
        return None
    if user_site and os.path.isdir(user_site):
        try:
            site.addsitedir(user_site)
        except Exception:
            if user_site not in sys.path:
                sys.path.append(user_site)
    importlib.invalidate_caches()
    return user_site


USER_SITE = enable_user_site()


def say(msg=""):
    print(msg)
    LOG.append(str(msg))


def _ver_tuple(text):
    parts = []
    for chunk in str(text).split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def dist_info(dist):
    """(version, carpeta) de la distribucion, o (None, None)."""
    enable_user_site()
    try:
        from importlib.metadata import distribution
        dist_obj = distribution(dist)
        return dist_obj.version, str(dist_obj.locate_file(""))
    except Exception:
        return None, None


def spec_ok(dist, spec):
    """(cumple, version_instalada) para ==X o >=X,<Y del spec."""
    installed, _loc = dist_info(dist)
    if not installed:
        return False, None
    body = spec[len(dist):] if spec.lower().startswith(dist.lower()) else spec
    cur = _ver_tuple(installed)
    for rule in body.split(","):
        rule = rule.strip()
        if rule.startswith("=="):
            if cur != _ver_tuple(rule[2:]):
                return False, installed
        elif rule.startswith(">="):
            if cur < _ver_tuple(rule[2:]):
                return False, installed
        elif rule.startswith("<"):
            if cur >= _ver_tuple(rule[1:]):
                return False, installed
    return True, installed


def import_check(module):
    """Importa con el MISMO interprete que pip (sys.executable),
    con el user site-packages habilitado y sin PYTHONNOUSERSITE.
    Devuelve (ok, error_resumido) para no esconder la causa."""
    code = ("import site, importlib; "
            "u = site.getusersitepackages(); "
            "site.addsitedir(u) if u else None; "
            "importlib.invalidate_caches(); "
            "import " + module)
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code], env=clean_env(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=120)
    except Exception as exc:
        return False, str(exc)
    if proc.returncode == 0:
        return True, ""
    lines = (proc.stderr or proc.stdout or "").strip().splitlines()
    return False, " | ".join(lines[-3:])[:500]


def import_ok(module):
    return import_check(module)[0]


def detect_installations():
    found = []
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    cand = [os.path.join(local, "VoxEcosistema")]
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__)) \
        if "__file__" in globals() else os.getcwd()
    for base in (here, home, os.path.join(home, "Desktop"),
                 os.path.join(home, "Downloads"),
                 os.path.join(home, "Documents"),
                 os.path.join(home, "Escritorio"),
                 os.path.join(home, "Descargas"),
                 os.path.join(home, "Documentos")):
        cand.append(os.path.join(base, "Vox-Ecosistema-Sin-EXE"))
        cand.append(base)
    seen = set()
    for path in cand:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        markers = ("instalar_vox_ecosistema.py", "requirements.txt",
                   os.path.join("app", "launcher_ecosistema.py"))
        if os.path.isdir(path) and any(
                os.path.exists(os.path.join(path, m)) for m in markers):
            found.append(path)
    return found


def log_path(installations):
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    for path in installations:
        if os.path.isdir(path) and os.access(path, os.W_OK):
            return os.path.join(path, "vox_actualizador_log.txt")
    folder = os.path.join(local, "VoxEcosistema-Actualizador")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        folder = os.path.expanduser("~")
    return os.path.join(folder, "vox_actualizador_log.txt")


def self_sha256():
    try:
        path = os.path.abspath(__file__)
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return "(no disponible)"


def main(argv):
    check_only = "--check-only" in argv
    say("=" * 60)
    say("ECOSISTEMA VOX - ACTUALIZADOR DE DEPENDENCIAS FALTANTES")
    say("Un solo archivo, sin EXE. No borra tus datos ni modelos.")
    say("No necesitas administrador ni desactivar seguridad.")
    say("=" * 60)
    say("Fecha: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    say("SHA256 de este archivo: " + self_sha256())

    bits = struct.calcsize("P") * 8
    say("Python: %s (%d-bit) en %s" % (
        ".".join(str(v) for v in sys.version_info[:3]), bits,
        sys.executable))
    if sys.version_info[:2] != (3, 12):
        say("[AVISO] Vox esta verificado con Python 3.12. Con otra "
            "version algunas ruedas pueden no existir.")
    say("User site-packages: %s (ENABLE_USER_SITE=%s)" % (
        USER_SITE, site.ENABLE_USER_SITE))
    _orig = os.environ.get("VOX_PYTHONNOUSERSITE_ORIGINAL") or \
        os.environ.get("PYTHONNOUSERSITE")
    say("PYTHONNOUSERSITE en el entorno original: %r" % _orig)
    if _orig:
        say("[AVISO] Tu entorno desactiva el user site-packages: pip "
            "--user instala en Roaming pero Python no busca ahi. "
            "Este actualizador lo habilita para verificar e "
            "instala sin --user para que Vox tambien lo vea. "
            "Recomendado: borra esa variable de entorno.")
    say("site-packages en sys.path:")
    for _entry in sys.path:
        if "site-packages" in _entry:
            say("  - " + _entry)
    try:
        _pip = subprocess.run(
            [sys.executable, "-m", "pip", "--version"],
            env=clean_env(), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, timeout=60)
        say("pip del mismo interprete: " +
            (_pip.stdout or "").strip().splitlines()[-1])
    except Exception as exc:
        say("[AVISO] No pude consultar pip: %s" % exc)
    if bits != 64:
        say("[ERROR] Python de 32-bit: scipy/ctranslate2 no tienen "
            "rueda win32. Instala Python 3.12 de 64-bit desde "
            "python.org y vuelve a abrir este archivo.")
        return 1

    installations = detect_installations()
    if installations:
        say("Instalacion(es) de Vox detectada(s):")
        for path in installations:
            say("  - " + path)
    else:
        say("[AVISO] No encontre una instalacion de Vox en las rutas "
            "habituales. Igual reparo las dependencias de este Python; "
            "luego instala Vox con su instalador normal.")

    say("")
    say("Revisando dependencias (version + import real)...")
    missing = []
    for module, dist, spec in DEPS:
        ver_ok, installed = spec_ok(dist, spec)
        imp_ok, imp_err = import_check(module)
        ok = ver_ok and imp_ok
        if ok:
            detail = "version %s, import OK" % installed
        elif installed and ver_ok and not imp_ok:
            detail = ("instalado %s pero el import FALLA: %s"
                      % (installed, imp_err))
        elif installed:
            detail = ("version instalada %s no cumple el rango"
                      % installed)
        else:
            detail = "no instalado (import: %s)" % imp_err
        say("  [%s] %s (%s) - %s" % (
            "OK" if ok else "FALTA", dist, spec, detail))
        if not ok:
            # imp_err solo si ya estaba instalado: ahi pip diria
            # 'already satisfied' y hay que forzar reinstalacion.
            missing.append((module, dist, spec,
                            imp_err if (installed and ver_ok) else ""))

    if not missing:
        say("")
        say("Todas las dependencias estan instaladas y importan bien.")
    elif check_only:
        say("")
        say("Faltan: " + ", ".join(d for _, d, _, _ in missing))
        say("Modo --check-only: no instale nada.")
    else:
        say("")
        say("Instalando faltantes una por una (puede tardar; "
            "no cierres la ventana)...")
        subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"],
                       env=clean_env(), stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        # Destino que el verificador (y Vox) si ven: --user solo si
        # el user site esta habilitado en el entorno original.
        _orig = os.environ.get("VOX_PYTHONNOUSERSITE_ORIGINAL") or \
            os.environ.get("PYTHONNOUSERSITE")
        use_user = not _orig
        if not use_user:
            say("Instalando en el site-packages del interprete "
                "(sin --user) porque PYTHONNOUSERSITE desactiva "
                "el de Roaming.")
        failed = []
        for module, dist, spec, imp_err in missing:
            say("  Instalando %s ..." % spec)
            cmd = [sys.executable, "-m", "pip", "install",
                   "--only-binary=:all:", "--timeout", "60",
                   "--retries", "5", spec]
            if use_user:
                cmd.insert(4, "--user")
            if dist == "setuptools":
                # Forzar: baja setuptools 84.x (sin pkg_resources)
                # a 80.9.0 y repara instalaciones parciales.
                say("    Forzando setuptools==80.9.0 (trae "
                    "pkg_resources).")
                cmd.append("--force-reinstall")
            if imp_err:
                # Ya estaba 'already satisfied' pero no importa:
                # repetir pip no cambia nada, hay que reinstalar.
                say("    Ya estaba instalado pero no importaba; "
                    "forzando reinstalacion.")
                cmd.append("--force-reinstall")
            if dist == "argostranslate":
                # sacremoses==0.0.53 no tiene rueda (solo sdist
                # puro-Python): unica excepcion documentada.
                cmd.append("--no-binary=sacremoses")
            try:
                proc = subprocess.run(cmd, env=clean_env(),
                                      timeout=1800)
                code = proc.returncode
            except Exception as exc:
                code = -1
                say("    [ERROR] %s" % exc)
            imp_ok, imp_err = import_check(module)
            if code != 0 or not imp_ok:
                failed.append(dist)
                say("    [FALLO] %s sigue sin importar: %s" % (
                    dist, imp_err))
                if "DLL load failed" in imp_err or \
                        "dll" in imp_err.lower():
                    say("    [PISTA] Parece falta de DLL: instala "
                        "Microsoft Visual C++ Redistributable "
                        "2015-2022 (x64) desde microsoft.com, "
                        "reinicia y vuelve a abrir este archivo.")
                say("    Sigo con las demas; queda en el log.")
            else:
                say("    [OK] %s instalado e importa bien." % dist)
        missing = [m for m in missing if m[1] in failed]

    for module in EXTRA_IMPORTS:
        imp_ok, imp_err = import_check(module)
        if not imp_ok:
            say("[AVISO] Import extra no disponible: %s (%s). Lo "
                "usa Argos; se resuelve al instalar argostranslate."
                % (module, imp_err))
            if module not in [m[0] for m in missing]:
                missing.append((module, module, module, ""))

    say("")
    if missing:
        say("Siguen faltando: " + ", ".join(d for _, d, _, _ in missing))
        say("Manda vox_actualizador_log.txt al grupo TUTORIAL y con "
            "eso vemos exactamente que pasa en tu PC.")
        result = 1
    else:
        say("Listo: dependencias completas. Abre Vox desde tu acceso "
            "directo o launcher.")
        result = 0

    path = log_path(installations)
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(LOG) + "\n\n")
        say("Log guardado en: " + path)
    except Exception as exc:
        say("[AVISO] No pude guardar el log: %s" % exc)
    return result


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
