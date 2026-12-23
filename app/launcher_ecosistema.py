"""Vox Ecosistema - lanzador. Negro, rojo y blanco.
Tres versiones: Vox Populus (recomendada, con evidencia Interfectrix
fusionada), Vox Populi Lite (PC baja/media) y Vox Vita (bloque vivo).
(C) 2026 Jorge Miguel Cosio Gonzalez. Gratis, de comunidad.
"""
import os, subprocess, sys
try:
    import tkinter as tk
except Exception:
    tk = None

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
try:
    from vox_single_instance import current_open_app, bring_to_front
except Exception:
    current_open_app = lambda: None
    bring_to_front = lambda title=None: False

BG = "#050505"; PANEL = "#111111"; PANEL_HOVER = "#1C0505"
RED = "#E10600"; RED_DARK = "#7A0300"; WHITE = "#FFFFFF"
GRAY = "#B8B8B8"; MUTED = "#6E6E6E"

APPS = [
    ("VOX POPULUS  ★ RECOMENDADA PARA EMPEZAR",
     "Verifica lo dudoso y deja evidencia (Interfectrix fusionado)",
     os.path.join(BASE, "populus", "vox_populus.py")),
    ("VOX POPULI LITE",
     "Ligera para PC de baja o media categoria: traduce en vivo",
     os.path.join(BASE, "lite", "vox_populi_lite.py")),
    ("VOX VITA",
     "Bloque vivo: el mensaje se construye mientras hablan",
     os.path.join(BASE, "vita", "vox_vita.py")),
]

def auto_recommendation():
    """Automatico segun PC: RAM/hilos -> Lite o Populus."""
    try:
        import ctypes
        class MS(ctypes.Structure):
            _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),
            ("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),
            ("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),
            ("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
        ms=MS(); ms.dwLength=ctypes.sizeof(MS)
        ram=0
        if os.name=="nt" and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            ram=ms.ullTotalPhys/1024**3
    except Exception:
        ram=0
    threads=os.cpu_count() or 0
    if (ram and ram<=8) or (threads and threads<=4):
        return "VOX POPULI LITE", f"Automatico segun tu PC ({threads} hilos, {ram:.0f} GB RAM): empieza con Lite."
    return "VOX POPULUS", f"Automatico segun tu PC ({threads} hilos, {ram:.0f} GB RAM): empieza con Populus."
AUTO_NAME, AUTO_TEXT = auto_recommendation()
CREDITOS = ("Glosarios de la comunidad: Veronica Montero · Alejandro Salazar · "
            "Claudia Salazar · Yadira · Hely Hoyos · Logan Vega · "
            "Maryuri Ruiz · GiGi Lavisse · Santiago (Terpi)")

def launch(path):
    open_app = current_open_app()
    if open_app:
        bring_to_front()
        return f"Ya esta abierta {open_app}. Solo una app Vox por ocasion: cierrala primero."
    if not os.path.exists(path):
        return f"No instalado: {os.path.basename(path)}. Vuelve a abrir el instalador."
    exe = sys.executable
    if os.name == "nt" and os.path.basename(exe).lower() == "python.exe":
        cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(cand):
            exe = cand
        # sin pythonw: se usa python.exe (consola) antes que ruta invalida
    proc = subprocess.Popen([exe, path], cwd=BASE)
    try:
        proc.wait(timeout=2)
        return ("Vox no pudo abrir (codigo %s). Revisa vox_boot_log.txt "
                "junto a la app o vuelve a abrir el instalador para reparar."
                % proc.returncode)
    except Exception:
        pass
    return "Abriendo Vox... si no ves la ventana en unos segundos, revisa vox_boot_log.txt."

def main():
    if tk is None:
        print("VOX ECOSISTEMA")
        for i, (n, d, p) in enumerate(APPS, 1):
            print(f"{i}. {n} - {d}")
        sel = input("Numero: ").strip()
        if sel.isdigit() and 1 <= int(sel) <= len(APPS):
            print(launch(APPS[int(sel) - 1][2]))
        return
    root = tk.Tk()
    root.title("Vox Ecosistema")
    root.configure(bg=BG)
    root.geometry("520x640")
    root.minsize(480, 600)
    ico = os.path.join(BASE, "vox_logo.ico")
    if os.path.exists(ico):
        try:
            root.iconbitmap(ico)
        except Exception:
            pass
    logo_path = os.path.join(BASE, "vox_logo_256.png")
    if os.path.exists(logo_path):
        try:
            img = tk.PhotoImage(file=logo_path).subsample(4, 4)  # 64x64
            root._logo = img
            tk.Label(root, image=img, bg=BG, bd=0).pack(pady=(16, 4))
        except Exception:
            pass
    tk.Label(root, text="VOX ECOSISTEMA", bg=BG, fg=WHITE,
             font=("Segoe UI", 20, "bold")).pack()
    tk.Label(root, text="Local · sin nube · sin suscripcion · gratis",
             bg=BG, fg=RED, font=("Segoe UI", 10, "bold")).pack(pady=(2, 4))
    tk.Frame(root, bg=RED, height=2).pack(fill="x", padx=36, pady=(4, 12))
    _open = current_open_app()
    status = tk.Label(
        root,
        text=(f"Ya esta abierta {_open}: solo una app Vox por ocasion." if _open else ""),
        bg=BG, fg=RED, font=("Segoe UI", 10, "bold"), wraplength=460)
    for name, desc, path in APPS:
        installed = os.path.exists(path)
        card = tk.Frame(root, bg=PANEL, highlightbackground=RED_DARK,
                        highlightthickness=1)
        card.pack(fill="x", padx=28, pady=5)
        btn = tk.Button(
            card,
            text=name + ("" if installed else "  (no instalado)"),
            bg=PANEL, fg=WHITE if installed else MUTED,
            activebackground=RED, activeforeground=WHITE,
            relief="flat", bd=0, cursor="hand2" if installed else "arrow",
            font=("Segoe UI", 12, "bold"), anchor="w",
            state="normal" if installed else "disabled",
            command=lambda p=path: status.config(text=launch(p)))
        btn.pack(fill="x", padx=14, pady=(8, 0))
        tk.Label(card, text=desc, bg=PANEL, fg=GRAY,
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=14, pady=(0, 8))
        if installed:
            for w in (card, btn):
                w.bind("<Enter>", lambda e, b=btn, f=card: (
                    b.configure(bg=PANEL_HOVER), f.configure(bg=PANEL_HOVER)))
                w.bind("<Leave>", lambda e, b=btn, f=card: (
                    b.configure(bg=PANEL), f.configure(bg=PANEL)))
    tk.Label(root, text=AUTO_TEXT, bg=BG, fg=WHITE, font=("Segoe UI",9,"bold"), wraplength=460).pack(pady=(6,0))
    status.pack(pady=6)
    tk.Label(root, text=CREDITOS, bg=BG, fg="#4A4A4A",
             font=("Segoe UI", 7, "italic"), wraplength=460).pack(
                 side="bottom", pady=(0, 4))
    tk.Label(root, text="(C) 2026 Jorge Miguel Cosio Gonzalez · gratis, de comunidad",
             bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="bottom", pady=(2, 10))
    root.mainloop()

if __name__ == "__main__":
    main()
