#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vox Populi Lite automatico segun PC (23 dic 2026).

Detecta CPU/RAM/Windows/disco, mide un micro-benchmark corto y escoge
solo hilos, modelo, preset y dispositivo de audio. Sin nube, sin
telemetria: todo local y el perfil queda en vox_auto_profile.json.

Tambien: bloqueo de arranque desde Temp/WinRAR, watchdog de etapas de
carga, reparacion de entorno (pip fijado) y paquete de soporte 1 clic
sin datos de clientes (logs + perfil + hashes, rutas redactadas).
Solo biblioteca estandar: debe importar aunque falte todo lo demas.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
import zipfile

PROFILE_FILE = "vox_auto_profile.json"
# Dependencias fijadas: las mismas que instala setup_lite.c.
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

_TEMP_MARKERS = ("\\rar$", "/rar$", "\\7z", "/7z", "\\wz", "appdata\\local\\temp",
                 "appdata/local/temp", "\\temp\\", "/tmp/", "\\tmp\\")


def is_temp_launch_path(path):
    """True si Vox se esta abriendo desde Temp/WinRAR/7-Zip (efimero)."""
    p = (path or "").replace("/", "\\").lower()
    if "rar$" in p or "\\7z" in p or "\\wz" in p:
        return True
    if "appdata\\local\\temp\\" in p:
        return True
    return p.startswith("\\temp\\") or ":\\temp\\" in p


TEMP_MESSAGE = (
    "Vox se esta abriendo desde una carpeta temporal (WinRAR/7-Zip).\n\n"
    "Asi Windows lo bloquea o lo borra al cerrar.\n\n"
    "Haz esto:\n"
    "1. Cierra esta ventana.\n"
    "2. Clic derecho al ZIP -> Extraer todo.\n"
    "3. Abre la carpeta extraida y ahi doble clic al Setup\n"
    "   (o al acceso directo de Vox Populi Lite).")


def _ram_gb():
    if sys.platform == "win32":
        try:
            import ctypes

            class _MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = _MS()
            ms.dwLength = ctypes.sizeof(_MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                return round(ms.ullTotalPhys / 1073741824.0, 1), round(
                    ms.ullAvailPhys / 1073741824.0, 1)
        except Exception:
            pass
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
        return round(pages * size / 1073741824.0, 1), None
    except Exception:
        return None, None


def _cpu_model():
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            winreg.CloseKey(key)
            if name:
                return str(name).strip()
        except Exception:
            pass
    return (os.environ.get("PROCESSOR_IDENTIFIER")
            or platform.processor() or "").strip()


def _windows_info():
    if sys.platform != "win32":
        return {"os": platform.system(), "release": platform.release()}
    info = {"os": "Windows", "release": platform.release(),
            "version": platform.version()}
    try:
        v = sys.getwindowsversion()
        info["build"] = v.build
        info["release"] = "11" if v.build >= 22000 else "10"
    except Exception:
        pass
    return info


def micro_benchmark(seconds=0.12):
    """Micro-benchmark CPU corto y determinista-ish: operaciones/seg.

    Hash + aritmetica en un solo hilo. Sirve para distinguir una i3
    viejita de una i5/i7 moderna sin esperar 15 s ni calentar la PC.
    """
    end = time.perf_counter() + max(0.03, seconds)
    n = 0
    x = 0
    data = b"vox-populi-lite-benchmark" * 16
    while time.perf_counter() < end:
        for _ in range(200):
            x = (x * 1103515245 + 12345) & 0x7FFFFFFF
            hashlib.sha256(data + x.to_bytes(4, "little")).digest()
        n += 200
    elapsed = max(1e-6, seconds)
    return int(n / elapsed)


def detect_pc(bench=True):
    ram, ram_free = _ram_gb()
    try:
        import shutil
        disk_free_gb = round(shutil.disk_usage(
            os.path.dirname(os.path.abspath(__file__))).free / 1073741824.0, 1)
    except Exception:
        disk_free_gb = None
    pc = {
        "cpu_model": _cpu_model(),
        "cpu_cores": os.cpu_count() or 2,
        "ram_gb": ram,
        "ram_free_gb": ram_free,
        "disk_free_gb": disk_free_gb,
        "python": sys.version.split()[0],
        "bench_ops_sec": micro_benchmark() if bench else None,
    }
    pc.update(_windows_info())
    return pc


def choose_profile(pc):
    """Escoge nivel/hilos/modelo/preset solo segun la PC detectada.

    eco:       i3 / <=4 hilos logicos / <=8 GB / benchmark lento
               -> 1 hilo, Kroko, preset fast, parciales 300 ms.
    balanceado: i5 tipica -> 2 hilos, Kroko, balanced, 200 ms.
    plus:      >=8 hilos, >=16 GB y benchmark rapido -> 2 hilos (Lite
               nunca pasa de 2), Whisper small int8, accurate.
    Kroko sigue siendo el modelo de menor RAM/latencia; small solo
    entra si la PC lo aguanta sin castigar la llamada.
    """
    model_l = (pc.get("cpu_model") or "").lower()
    cores = int(pc.get("cpu_cores") or 2)
    ram = pc.get("ram_gb") or 8
    bench = pc.get("bench_ops_sec") or 0
    is_i3 = bool(re.search(r"\bi3[-\s]", model_l)) or "celeron" in model_l \
        or "pentium" in model_l
    if is_i3 or cores <= 4 or ram <= 8 or (bench and bench < 150000):
        tier, threads, model, preset, partial = "eco", 1, "kroko", "fast", 300
    elif cores >= 8 and ram >= 16 and bench >= 500000:
        tier, threads, model, preset, partial = \
            "plus", 2, "small", "accurate", 200
    else:
        tier, threads, model, preset, partial = \
            "balanceado", 2, "kroko", "balanced", 200
    return {
        "tier": tier,
        "cpu_threads": threads,
        "model_size": model,
        "speed_preset": preset,
        "partial_ms": partial,
        "translator": "argos",
        "compute_type": "int8",
        "draft_live": True,
        "env": {k: str(threads) for k in
                ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                 "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
                 "VECLIB_MAXIMUM_THREADS")},
        "why": "auto segun PC: %s, %s hilos logicos, %s GB RAM, bench %s"
               % (pc.get("cpu_model") or "CPU", cores, ram, bench or "?"),
    }


def apply_auto_config(cfg, profile):
    """Aplica el perfil automatico salvo que el usuario lo apague.

    cfg['auto_pc'] = False respeta la eleccion manual. Nunca toca
    glosario, notas, geometria ni dispositivo guardado.
    """
    if cfg.get("auto_pc", True) is False:
        return cfg
    for key in ("cpu_threads", "model_size", "speed_preset",
                "translator", "compute_type", "draft_live"):
        if key in profile:
            cfg[key] = profile[key]
    cfg["auto_profile"] = {k: profile[k] for k in
                           ("tier", "cpu_threads", "model_size",
                            "speed_preset", "partial_ms", "why")
                           if k in profile}
    return cfg


def choose_device(devices, saved_label=""):
    """Dispositivo automatico: guardado si sigue, si no loopback
    predeterminado (la llamada), si no otro loopback, si no micro.

    Devuelve (device, aviso). Aviso Logitech/G Hub si aplica: ese
    endpoint a veces se esconde de WASAPI; Vox cae a otro solo.
    """
    devices = list(devices or [])
    if not devices:
        return None, "Sin dispositivos de audio: revisa audifonos/Windows."
    chosen = None
    for d in devices:
        if saved_label and d.get("label") == saved_label:
            chosen = d
            break
    if chosen is None:
        for pred in (lambda d: d.get("is_default") and not d.get("is_mic"),
                     lambda d: not d.get("is_mic"),
                     lambda d: d.get("is_default"),
                     lambda d: True):
            for d in devices:
                if pred(d):
                    chosen = d
                    break
            if chosen is not None:
                break
    aviso = ""
    label_l = (chosen.get("label") or "").lower()
    if "logitech" in label_l or "g hub" in label_l or "g733" in label_l \
            or "g pro" in label_l:
        aviso = ("Logitech/G Hub detectado: si no llega audio, pon la "
                 "salida en modo compartido o desactiva efectos en "
                 "G Hub; Vox cae solo a otro dispositivo si falla.")
    return chosen, aviso


class LoadWatchdog:
    """Watchdog de etapas de carga: avisa, no mata en silencio."""

    def __init__(self, warn_sec=15.0, on_warn=None, clock=time.monotonic):
        self.warn_sec = warn_sec
        self.on_warn = on_warn
        self.clock = clock
        self.stage = ""
        self.since = None
        self.warned = False
        self.history = []

    def begin(self, stage):
        if self.stage and self.since is not None:
            self.history.append((self.stage, self.clock() - self.since))
        self.stage = stage
        self.since = self.clock()
        self.warned = False

    def check(self):
        if self.since is None or self.warned:
            return False
        waited = self.clock() - self.since
        if waited >= self.warn_sec:
            self.warned = True
            if self.on_warn:
                self.on_warn(self.stage, waited)
            return True
        return False

    def finish(self):
        if self.stage and self.since is not None:
            self.history.append((self.stage, self.clock() - self.since))
        self.stage, self.since = "", None
        return list(self.history)


def check_environment():
    """Import real de dependencias; devuelve lista de faltantes."""
    import importlib
    missing = []
    for mod, _pin in PINNED_DEPS:
        try:
            importlib.import_module(mod)
        except Exception as exc:
            missing.append({"module": mod, "error": "%s: %s"
                            % (type(exc).__name__, exc)})
    return missing


def repair_environment(run=True, timeout=1200):
    """Repara solo lo faltante con pip fijado, en este Python exacto."""
    missing = check_environment()
    pins = [pin for mod, pin in PINNED_DEPS
            if any(m["module"] == mod for m in missing)]
    report = {"missing_before": missing, "pins": pins, "ran": False,
              "ok": not missing, "returncode": None}
    if not pins or not run:
        return report
    report["ran"] = True
    try:
        cmd = [sys.executable, "-m", "pip", "install", "--user",
               "--only-binary=:all:", "--timeout", "60", "--retries", "5"]
        if any(pin.startswith("argostranslate") for pin in pins):
            # Auditoria 23 dic 2026 punto 5: sacremoses==0.0.53
            # (dependencia de argostranslate 1.9.6) no tiene rueda en
            # PyPI, solo sdist puro-Python: unica excepcion, igual que
            # instalador/preflight. Sin esto la reparacion de Argos
            # siempre fallaba en PC limpia.
            cmd.append("--no-binary=sacremoses")
        if any(pin.startswith("setuptools") for pin in pins):
            cmd.append("--force-reinstall")
        proc = subprocess.run(
            cmd + pins,
            capture_output=True, text=True, timeout=timeout)
        report["returncode"] = proc.returncode
        report["tail"] = (proc.stdout or "")[-2000:] + (proc.stderr or "")[-2000:]
    except Exception as exc:
        report["error"] = "%s: %s" % (type(exc).__name__, exc)
        return report
    report["missing_after"] = check_environment()
    report["ok"] = not report["missing_after"]
    return report


def _redact(text):
    home = os.path.expanduser("~")
    if home and home != "~":
        text = text.replace(home, "<usuario>")
    text = re.sub(r"[A-Za-z]:\\Users\\[^\\\s]+", r"<usuario>", text)
    return text


def support_bundle(base_dir, profile=None, pc=None, out_path=None):
    """Paquete de soporte 1 clic: logs + perfil + hashes. Sin sesion,
    sin glosario, sin config con notas, sin datos de clientes."""
    base_dir = os.path.abspath(base_dir)
    if out_path is None:
        out_path = os.path.join(
            base_dir, "vox_soporte_%s.zip" % time.strftime("%Y%m%d_%H%M%S"))
    wanted = ["vox_boot_log.txt", "interprete_log.txt",
              "vox_install_log.txt", ".vox_install_journal.json",
              PROFILE_FILE]
    hashes = {}
    for rel in ("launcher_lite.py", "vox_auto_lite.py", "vox_superior.py",
                "vox_single_instance.py", os.path.join("lite", "vox_populi_lite.py")):
        path = os.path.join(base_dir, rel)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                hashes[rel] = hashlib.sha256(fh.read()).hexdigest()
    meta = {"pc": pc or detect_pc(bench=False), "profile": profile,
            "hashes": hashes, "contains_client_data": False,
            "python": sys.version.split()[0], "platform": sys.platform}
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("vox_soporte.json",
                    _redact(json.dumps(meta, ensure_ascii=False, indent=2)))
        for name in wanted:
            path = os.path.join(base_dir, name)
            if os.path.exists(path):
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        zf.writestr(name, _redact(fh.read()[-200000:]))
                except Exception:
                    pass
    return out_path


def write_profile(base_dir, pc, profile):
    path = os.path.join(base_dir, PROFILE_FILE)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"pc": pc, "profile": profile,
                       "at": time.strftime("%Y-%m-%d %H:%M:%S")},
                      fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return path


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    base = os.path.dirname(os.path.abspath(__file__))
    if "--check" in argv:
        missing = check_environment()
        print(json.dumps({"ok": not missing, "missing": missing},
                         ensure_ascii=False))
        return 0 if not missing else 2
    if "--repair" in argv:
        report = repair_environment(run="--dry-run" not in argv)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 2
    pc = detect_pc()
    profile = choose_profile(pc)
    if "--support-bundle" in argv:
        print(support_bundle(base, profile, pc))
        return 0
    write_profile(base, pc, profile)
    print(json.dumps({"pc": pc, "profile": profile},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
