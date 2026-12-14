"""
TÁC GIẢ : PHẠM HỮU TIẾN
"""
import importlib.util
import subprocess
import sys
import threading
import os
from pathlib import Path

REQUIRED = {
    "PySide6": "PySide6>=6.6.0",
    "PySide6.QtWebEngineWidgets": "PySide6-Addons>=6.6.0",
    "httpx": "httpx>=0.27.0",
    "keyring": "keyring>=24.0.0",
    "markdown": "markdown>=3.6",
    "pygments": "Pygments>=2.17.0",
    "packaging": "packaging>=24.0",
    "speech_recognition": "SpeechRecognition>=3.10",
}

_DLL_HANDLES = []


def configure_external_runtime():
    """Expose third-party packages and native Qt/Shiboken DLLs to a frozen thin EXE."""
    if not getattr(sys, "frozen", False):
        return
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return
    site_packages = Path(local) / "NexusAI" / "Runtime" / "site-packages"
    if not site_packages.is_dir():
        return
    if str(site_packages) not in sys.path:
        sys.path.insert(0, str(site_packages))
    dll_dirs = [site_packages / "PySide6", site_packages / "shiboken6"]
    existing = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join([str(path) for path in dll_dirs if path.is_dir()] + [existing])
    if hasattr(os, "add_dll_directory"):
        for path in dll_dirs:
            if path.is_dir():
                try:
                    _DLL_HANDLES.append(os.add_dll_directory(str(path)))
                except OSError:
                    pass
    pyside = site_packages / "PySide6"
    plugins = pyside / "plugins"
    qml = pyside / "qml"
    if plugins.is_dir():
        os.environ.setdefault("QT_PLUGIN_PATH", str(plugins))
    if qml.is_dir():
        os.environ.setdefault("QML2_IMPORT_PATH", str(qml))


configure_external_runtime()

def _has(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False

def missing_packages():
    seen, out = set(), []
    for mod, req in REQUIRED.items():
        if not _has(mod) and req not in seen:
            seen.add(req)
            out.append(req)
    return out

def ensure_dependencies() -> bool:
    if getattr(sys, "frozen", False):
        return not missing_packages()
    missing = missing_packages()
    if not missing:
        return True
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        print("Đang cài thư viện còn thiếu:", ", ".join(missing))
        return subprocess.call([sys.executable, "-m", "pip", "install", *missing]) == 0 and not missing_packages()
    return _InstallerWindow(tk, ttk, missing).run()

class _InstallerWindow:
    BG, CARD, CARD2 = "#0b0d12", "#151922", "#1b202b"
    INK, INK2, ACCENT, OK, BAD, BORDER = "#f3f5f7", "#9ca5b5", "#28c77b", "#45d690", "#ff6677", "#29313e"

    def __init__(self, tk, ttk, missing):
        self.tk, self.ttk, self.missing = tk, ttk, missing
        self.ok = False
        self.root = root = tk.Tk()
        root.title("Nexus AI - Cài đặt thư viện")
        root.configure(bg=self.BG)
        w, h = 720, 540
        root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 3}")
        root.minsize(620, 480)
        icon = Path(__file__).resolve().parent.parent / "assets" / "icon.ico"
        if icon.exists():
            try:
                root.iconbitmap(default=str(icon))
            except Exception:
                pass

        header = tk.Frame(root, bg=self.BG)
        header.pack(fill="x", padx=28, pady=(26, 16))
        brand = tk.Label(header, text="N", width=3, height=1, bg=self.ACCENT, fg="#06130d",
                         font=("Segoe UI Semibold", 16), relief="flat")
        brand.pack(side="left", padx=(0, 14))
        heading = tk.Frame(header, bg=self.BG)
        heading.pack(side="left", fill="x", expand=True)
        tk.Label(heading, text="THIẾT LẬP MÔI TRƯỜNG", bg=self.BG, fg=self.INK,
                 font=("Segoe UI Semibold", 17)).pack(anchor="w")
        tk.Label(heading, text="Nexus AI cần bổ sung một số thành phần trước khi khởi động.",
                 bg=self.BG, fg=self.INK2, font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))

        package_card = tk.Frame(root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        package_card.pack(fill="x", padx=28, pady=(0, 14))
        tk.Label(package_card, text=f"CÁC GÓI CẦN CÀI  ·  {len(missing)}", bg=self.CARD, fg=self.INK2,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=16, pady=(12, 7))
        chips = tk.Frame(package_card, bg=self.CARD)
        chips.pack(fill="x", padx=12, pady=(0, 12))
        for index, package in enumerate(missing):
            chip = tk.Label(chips, text=package, bg=self.CARD2, fg=self.INK, font=("Consolas", 9),
                            padx=10, pady=6, highlightbackground=self.BORDER, highlightthickness=1)
            chip.grid(row=index // 2, column=index % 2, sticky="ew", padx=4, pady=4)
        chips.grid_columnconfigure(0, weight=1)
        chips.grid_columnconfigure(1, weight=1)

        style = ttk.Style(root)
        style.theme_use("default")
        style.configure("nx.Horizontal.TProgressbar", troughcolor=self.CARD2, background=self.ACCENT,
                        bordercolor=self.CARD2, lightcolor=self.ACCENT, darkcolor=self.ACCENT, thickness=5)
        self.bar = ttk.Progressbar(root, style="nx.Horizontal.TProgressbar", mode="indeterminate")
        self.bar.pack(fill="x", padx=28, pady=(0, 12))

        log_frame = tk.Frame(root, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        log_frame.pack(fill="both", expand=True, padx=28)
        tk.Label(log_frame, text="NHẬT KÝ CÀI ĐẶT", bg=self.CARD, fg=self.INK2,
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=14, pady=(10, 4))
        self.log = tk.Text(log_frame, height=9, bg=self.CARD, fg="#bac2ce", insertbackground=self.INK, relief="flat",
                           font=("Cascadia Mono", 9), wrap="word", padx=14, pady=8, highlightthickness=0)
        self.log.pack(fill="both", expand=True, padx=1, pady=(0, 1))

        footer = tk.Frame(root, bg=self.BG)
        footer.pack(fill="x", padx=28, pady=18)
        self.status = tk.Label(footer, text="Đang chuẩn bị…", bg=self.BG, fg=self.INK2, font=("Segoe UI", 10))
        self.status.pack(side="left")
        self.btn = tk.Button(footer, text="HUỶ", command=self._close, bg=self.CARD, fg=self.INK, relief="flat",
                             activebackground=self.CARD2, activeforeground=self.INK, font=("Segoe UI Semibold", 9),
                             padx=20, pady=7, bd=0, cursor="hand2")
        self.btn.pack(side="right")
        root.protocol("WM_DELETE_WINDOW", self._close)
        self.proc = None

    def _append(self, line: str):
        self.log.insert("end", line)
        self.log.see("end")

    def _worker(self):
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *self.missing]
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         encoding="utf-8", errors="replace", creationflags=flags)
            for line in self.proc.stdout:
                self.root.after(0, self._append, line)
            code = self.proc.wait()
        except Exception as e:
            self.root.after(0, self._append, f"\nLỗi: {e}\n")
            code = 1
        self.root.after(0, self._finish, code == 0 and not missing_packages())

    def _finish(self, ok: bool):
        self.bar.stop()
        self.bar.configure(mode="determinate", value=100 if ok else 0)
        self.ok = ok
        if ok:
            self.status.configure(text="Đã cài xong. Đang mở ứng dụng…", fg=self.OK)
            self.btn.configure(text="MỞ ỨNG DỤNG", bg=self.ACCENT, command=self.root.destroy)
            self.root.after(1200, self.root.destroy)
        else:
            self.status.configure(text="Cài đặt thất bại. Kiểm tra Internet rồi thử lại.", fg=self.BAD)
            self.btn.configure(text="ĐÓNG", command=self._close)

    def _close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.ok = self.ok and not missing_packages()
        self.root.destroy()

    def run(self) -> bool:
        self.status.configure(text="Đang tải và cài đặt…")
        self.bar.start(12)
        threading.Thread(target=self._worker, daemon=True).start()
        self.root.mainloop()
        return self.ok
