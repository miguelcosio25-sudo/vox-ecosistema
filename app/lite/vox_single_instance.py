"""Instancia única del ecosistema Vox: solo una app Vox abierta por ocasión.

Windows: mutex con nombre + lockfile JSON (app, pid, título).
Otros: lockfile + comprobación de PID vivo; si el proceso murió, limpieza.
"""
import atexit, json, os, sys, tempfile, threading, time
_hb_lock = threading.Lock()
_stop_hb = threading.Event()

_MUTEX_NAME = "VoxEcosistemaSingleInstance"
_TITLES = ["Vox Lite EN ↔ ES", "Vox Populi Lite EN ↔ ES", "Vox Populi EN ↔ ES", "Vox Populus EN ↔ ES",
           "Vox Interfectrix EN ↔ ES", "Vox Killerpil EN ↔ ES", "Vox Vita EN ↔ ES", "Vox EN ↔ ES"]
_handle = None
_lock_path = None
_my_app = None
_log_counts = {}

def _log(key, msg):
    """Log acotado (max 5 por clave) junto al lock; nunca lanza."""
    try:
        n = _log_counts.get(key, 0)
        if n >= 5:
            return
        _log_counts[key] = n + 1
        base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
        folder = os.path.join(base, "VoxEcosistema")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "vox_single_instance.log"), "a", encoding="utf-8") as f:
            f.write("%s [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), key, str(msg)[:500]))
    except Exception:
        pass


def lock_path():
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    folder = os.path.join(base, "VoxEcosistema")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception as _e:
        _log("lock_path", _e)
        folder = tempfile.gettempdir()
    return os.path.join(folder, "vox_ecosystem.lock")


def _pid_alive(pid):
    if not pid or int(pid) == os.getpid():
        return False
    try:
        if os.name == "nt":
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
            if not h:
                return False
            code = ctypes.c_ulong(0)
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return code.value == 259  # STILL_ACTIVE
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def read_lock(path=None):
    try:
        with open(path or lock_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def current_open_app(path=None):
    """Nombre de la app Vox abierta, o None. Limpia lock de proceso muerto."""
    p = path or lock_path()
    data = read_lock(p)
    if not data:
        return None
    if _pid_alive(data.get("pid")):
        return data.get("app") or "una app Vox"
    try:
        os.remove(p)  # proceso murió: limpieza
    except Exception as _e:
        _log("lock_muerto", _e)
    return None


def bring_to_front(title=None):
    if os.name != "nt":
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        for t in ([title] if title else []) + _TITLES:
            if not t:
                continue
            hwnd = user32.FindWindowW(None, t)
            if hwnd:
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return True
        # Titulo parcial: ventana renombrada o minimizada a bandeja
        found = []
        def _enum(hwnd, _lp):
            try:
                buf = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(hwnd, buf, 256)
                if buf.value.startswith("Vox") and "EN" in buf.value:
                    found.append(hwnd)
            except Exception:
                pass
            return True
        try:
            user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(_enum), 0)
        except Exception:
            pass
        for hwnd in found:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
            return True
    except Exception:
        pass
    return False


def _write_lock_atomic(path, data):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f); f.flush(); os.fsync(f.fileno())
    for _ in range(10):
        try:
            os.replace(tmp, path); return True
        except OSError:
            time.sleep(0.02)
    try: os.remove(tmp)
    except Exception as _e: _log("write_lock_tmp", _e)
    return False

def _release():
    global _handle
    _stop_hb.set()
    try:
        with _hb_lock:
            data = read_lock(_lock_path) if _lock_path else None
            if data and data.get("pid") == os.getpid():
                os.remove(_lock_path)
    except Exception as _e:
        _log("release_lock", _e)
    try:
        if _handle:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(_handle)
    except Exception as _e:
        _log("release_mutex", _e)
    _handle = None


def acquire_single_instance(app_name, title=None, path=None, show_message=True):
    """True si esta instancia puede abrir; False si ya hay otra app Vox."""
    global _handle, _lock_path, _my_app
    _lock_path = path or lock_path()
    _my_app = app_name
    # Mutex atomico del SO primero: cierra la ventana TOCTOU entre
    # leer el lockfile y crear el mutex (auditoria 23 dic 2026).
    mutex_exists = False
    if os.name == "nt":
        try:
            import ctypes
            _handle = ctypes.windll.kernel32.CreateMutexW(None, False, _MUTEX_NAME)
            mutex_exists = ctypes.windll.kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
            if not _handle:
                _log("mutex", "CreateMutexW devolvio handle nulo")
        except Exception as _e:
            _log("mutex", _e)
            _handle = None
    existing = current_open_app(_lock_path)
    if mutex_exists and not existing:
        # Mutex vivo sin lockfile (huerfano o arranque en curso):
        # conservar handle, nunca cerrar/recrear en caliente.
        _log("mutex_huerfano", "mutex existe sin lockfile vivo; se trata como otra instancia")
    if existing or mutex_exists:
        other = existing or "otra app Vox"
        _front = bring_to_front((read_lock(_lock_path) or {}).get("title") or title)
        _lock_data = read_lock(_lock_path) or {}
        _hb_age = time.time() - float(_lock_data.get("heartbeat") or _lock_data.get("started") or time.time())
        if not _front and _hb_age > 45:
            # Proceso vivo sin ventana y sin latido: trabado, nunca silencio.
            if show_message:
                msg = (f"{other} parece trabada: el proceso sigue vivo pero "
                       "no tiene ventana visible.\n\nCierrala desde el "
                       "Administrador de tareas (pythonw.exe) o reinicia tu "
                       "PC, y vuelve a abrir Vox. No se abrio una segunda "
                       "copia para no competir por el audio.")
                try:
                    from tkinter import messagebox as _mb
                    import tkinter as _tk2
                    _r = _tk2.Tk(); _r.withdraw()
                    _mb.showwarning("Vox parece trabada", msg, parent=_r)
                    _r.destroy()
                except Exception:
                    print(msg, file=sys.stderr)
            if _handle:
                try:
                    import ctypes as _ct3
                    _ct3.windll.kernel32.CloseHandle(_handle)
                except Exception:
                    pass
                _handle = None
            return False
        if show_message:
            msg = (f"Ya está abierta {other}.\n\n"
                   "Solo se permite una app Vox por ocasión para no saturar tu PC "
                   "ni competir por el audio. Cierra esa app y vuelve a intentarlo.")
            try:
                from tkinter import messagebox
                import tkinter as _tk3
                _r = _tk3.Tk(); _r.withdraw()
                messagebox.showwarning("Vox Ecosistema — instancia única", msg, parent=_r)
                _r.destroy()
            except Exception:
                print(msg, file=sys.stderr)
        if _handle:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(_handle)
            except Exception:
                pass
            _handle = None
        return False
    _stop_hb.clear()
    try:
        _write_lock_atomic(_lock_path, {"app": app_name, "pid": os.getpid(),
            "title": title or app_name, "started": time.time(),
            "heartbeat": time.time()})
    except Exception as _e:
        _log("write_lock", _e)
    atexit.register(_release)
    def _heartbeat():
        while not _stop_hb.wait(10):
            try:
                with _hb_lock:
                    data = read_lock(_lock_path) or {}
                    if data.get("pid") != os.getpid():
                        return
                    data["heartbeat"] = time.time()
                    _write_lock_atomic(_lock_path, data)
            except Exception as _e:
                _log("heartbeat", _e)
                return
    try:
        import threading as _th_hb
        _th_hb.Thread(target=_heartbeat, daemon=True, name="VoxHeartbeat").start()
    except Exception as _e:
        _log("heartbeat_thread", _e)
    return True
