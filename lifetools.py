"""LifeTools: kleine Offline-Alltagshelfer für Windows."""
from __future__ import annotations
import ctypes, os, sys, json, sqlite3, hashlib, shutil, threading, time, webbrowser, urllib.request, urllib.parse, subprocess, tempfile, re
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

APP = "LifeTools"
VERSION = "0.4.1"
APP_USER_MODEL_ID = "JPascalH.LifeTools"
REPO = "JPascalH/LifeTools"
MANUS_INVITATION_URL = "https://manus.im/invitation/8ZKZBGF8HRBT?utm_source=invitation&utm_medium=social&utm_campaign=copy_link"
FEEDBACK_EMAIL = "jaidenpascal@outlook.com"

try:
    from cryptography.fernet import Fernet, InvalidToken
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    import base64
except Exception:
    Fernet = None


def data_dir() -> Path:
    root = Path(os.getenv("APPDATA", Path.home() / ".config")) / APP
    root.mkdir(parents=True, exist_ok=True)
    return root


def resource_path(relative_path: str) -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return bundle_root / relative_path


def tr(lang, de, en):
    return de if lang == "Deutsch" else en


def draw_rounded_rectangle(canvas, x1, y1, x2, y2, radius, fill, outline=None, tag="rounded"):
    outline = outline or fill
    canvas.create_arc(x1, y1, x1 + 2 * radius, y1 + 2 * radius, start=90, extent=90, style="pieslice", fill=fill, outline=outline, tags=tag)
    canvas.create_arc(x2 - 2 * radius, y1, x2, y1 + 2 * radius, start=0, extent=90, style="pieslice", fill=fill, outline=outline, tags=tag)
    canvas.create_arc(x2 - 2 * radius, y2 - 2 * radius, x2, y2, start=270, extent=90, style="pieslice", fill=fill, outline=outline, tags=tag)
    canvas.create_arc(x1, y2 - 2 * radius, x1 + 2 * radius, y2, start=180, extent=90, style="pieslice", fill=fill, outline=outline, tags=tag)
    canvas.create_rectangle(x1 + radius, y1, x2 - radius, y2, fill=fill, outline=outline, tags=tag)
    canvas.create_rectangle(x1, y1 + radius, x2, y2 - radius, fill=fill, outline=outline, tags=tag)


class RoundedButton(tk.Canvas):
    """A small keyboard-accessible button drawn with visibly rounded corners."""
    def __init__(self, parent, app, text, command=None, accent=False, state="normal"):
        self.app = app
        self.label = text
        self.command = command
        self.accent = accent
        self._state = state
        self._hover = False
        self.button_font = tkfont.Font(root=parent, family="Segoe UI", size=10, weight="bold" if accent else "normal")
        self.button_width = max(94, self.button_font.measure(text) + 36)
        self.button_height = 42
        try:
            parent_style = parent.cget("style")
        except tk.TclError:
            parent_style = ""
        self.canvas_bg = app.card_bg if parent_style == "Card.TFrame" else app.app_bg
        super().__init__(parent, width=self.button_width, height=self.button_height, bg=self.canvas_bg, highlightthickness=0, borderwidth=0, takefocus=1, cursor="hand2")
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._invoke)
        self.bind("<Return>", self._invoke)
        self.bind("<space>", self._invoke)
        self._paint()

    def _palette(self):
        if self._state == "disabled":
            return ("#454545" if self.app.dark_mode else "#e2e5e9", self.app.muted_fg)
        if self.accent:
            fill = ("#8bdcff" if self._hover else self.app.accent) if self.app.dark_mode else ("#0067b8" if self._hover else self.app.accent)
            return fill, "#111111" if self.app.dark_mode else "#ffffff"
        fill = ("#484848" if self._hover else "#383838") if self.app.dark_mode else ("#dce5ef" if self._hover else "#e8edf3")
        return fill, self.app.text_fg

    def _paint(self):
        self.delete("all")
        fill, foreground = self._palette()
        draw_rounded_rectangle(self, 1, 1, self.button_width - 1, self.button_height - 1, 14, fill)
        self.create_text(self.button_width / 2, self.button_height / 2, text=self.label, fill=foreground, font=self.button_font)

    def _on_enter(self, _event=None):
        self._hover = True
        self._paint()

    def _on_leave(self, _event=None):
        self._hover = False
        self._paint()

    def _invoke(self, _event=None):
        if self._state != "disabled" and self.command:
            self.command()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
            cnf = None
        text = kwargs.pop("text", None)
        state = kwargs.pop("state", None)
        command = kwargs.pop("command", None)
        result = super().configure(cnf, **kwargs)
        if text is not None:
            self.label = text
        if state is not None:
            self._state = state
        if command is not None:
            self.command = command
        if text is not None or state is not None or command is not None:
            self._paint()
        return result

    config = configure


class LifeTools(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"LifeTools {VERSION}")
        self.geometry("1100x700")
        self.minsize(900, 600)
        self.base = data_dir()
        self.icon_png_path, self.icon_ico_path = self.prepare_user_icons()
        self.tray_icon = None
        self.tray_base_image = None
        self.tray_flash_image = None
        self.tray_flash_remaining = 0
        self.toast_api = None
        self.toaster = None
        self._is_exiting = False
        self.config_path = self.base / "settings.json"
        self.settings = self.load_settings()
        self.lang = self.settings.get("language", "Deutsch")
        self.emergency = None
        self.latest_release = None
        self.update_check_in_progress = False
        self.protocol("WM_DELETE_WINDOW", self.on_window_close)
        try:
            self.iconbitmap(default=str(self.icon_ico_path))
        except (tk.TclError, OSError):
            try:
                self._icon_photo = tk.PhotoImage(file=str(self.icon_png_path)).subsample(8, 8)
                self.iconphoto(True, self._icon_photo)
            except (tk.TclError, OSError):
                pass
        self.configure_style()
        if not self.settings.get("setup_complete"):
            if not self.first_run_setup():
                self.destroy(); return
        self.build_ui()
        self.init_db()
        self.initialize_windows_notifications()
        if sys.platform == "win32" and self.settings.get("background_in_tray", True):
            self.after(700, self.start_tray_icon)
        self.after(1200, self.reminder_tick)
        self.after(2500, self.check_updates)

    def load_settings(self):
        try: return json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception: return {}

    def save_settings(self):
        self.config_path.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")

    def prepare_user_icons(self):
        targets = []
        for filename in ("lifetools.png", "lifetools.ico"):
            source = resource_path(f"assets/{filename}")
            target = self.base / filename
            try:
                if source.is_file() and (not target.is_file() or source.stat().st_size != target.stat().st_size):
                    shutil.copy2(source, target)
            except OSError:
                pass
            targets.append(target)
        return targets[0], targets[1]

    def initialize_windows_notifications(self):
        if sys.platform != "win32":
            return
        try:
            from windows_toasts import InteractableWindowsToaster, Toast, ToastDuration
            from windows_toasts.register_hkey_aumid import register_hkey
            register_hkey(APP_USER_MODEL_ID, APP, iconPath=self.icon_ico_path)
            self.toast_api = (Toast, ToastDuration)
            self.toaster = InteractableWindowsToaster(APP, notifierAUMID=APP_USER_MODEL_ID)
        except Exception as exc:
            self.toast_api = None
            self.toaster = None
            self.notification_error = str(exc)

    def start_tray_icon(self):
        if sys.platform != "win32" or self.tray_icon is not None:
            return
        try:
            import pystray
            from PIL import Image, ImageDraw
            self.tray_base_image = Image.open(self.icon_png_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            self.tray_flash_image = self.tray_base_image.copy()
            draw = ImageDraw.Draw(self.tray_flash_image)
            draw.ellipse((43, 2, 62, 21), fill="#72f0bd", outline="#ffffff", width=2)
            menu = pystray.Menu(
                pystray.MenuItem(tr(self.lang, "LifeTools öffnen", "Open LifeTools"), self.tray_open, default=True),
                pystray.MenuItem(tr(self.lang, "Beenden", "Exit"), self.tray_exit),
            )
            self.tray_icon = pystray.Icon("LifeTools", self.tray_base_image, APP, menu=menu)
            self.tray_icon.run_detached()
            if hasattr(self, "background_status"):
                self.background_status.configure(text=tr(self.lang, "Aktiv: Beim Schließen bleibt LifeTools im Infobereich geöffnet.", "On: closing the window keeps LifeTools running in the system tray."))
        except Exception as exc:
            self.tray_icon = None
            if hasattr(self, "background_status"):
                self.background_status.configure(text=tr(self.lang, f"Infobereich nicht verfügbar: {exc}", f"System tray unavailable: {exc}"))

    def stop_tray_icon(self):
        icon, self.tray_icon = self.tray_icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass

    def post_to_ui(self, callback, *args, **kwargs):
        if self._is_exiting:
            return False
        try:
            self.after(0, lambda: callback(*args, **kwargs))
            return True
        except (tk.TclError, RuntimeError):
            return False

    def tray_open(self, _icon=None, _item=None):
        self.post_to_ui(self.restore_window)

    def tray_exit(self, _icon=None, _item=None):
        self.post_to_ui(self.quit_app)

    def restore_window(self):
        try:
            self.deiconify()
            self.state("normal")
            self.lift()
            self.focus_force()
            self.stop_flashing()
        except tk.TclError:
            pass

    def on_window_close(self):
        if self.settings.get("background_in_tray", True) and sys.platform == "win32":
            if self.tray_icon is None:
                self.start_tray_icon()
            if self.tray_icon is None:
                self.iconify()
                return
            self.withdraw()
            if hasattr(self, "status"):
                self.status.configure(text=tr(self.lang, "● Läuft im Hintergrund · Infobereich zum Öffnen oder Beenden", "● Running in background · use the tray icon to open or exit"))
            return
        self.quit_app()

    def quit_app(self):
        if self._is_exiting:
            return
        self._is_exiting = True
        self.stop_flashing()
        self.stop_tray_icon()
        if hasattr(self, "db"):
            try:
                self.db.close()
            except sqlite3.Error:
                pass
        try:
            self.destroy()
        except tk.TclError:
            pass

    def stop_flashing(self):
        if sys.platform != "win32":
            return
        try:
            class FlashInfo(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint), ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
            info = FlashInfo(ctypes.sizeof(FlashInfo), self.winfo_id(), 0, 0, 0)
            ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
        except Exception:
            pass

    def flash_app_icon(self):
        if sys.platform == "win32":
            try:
                class FlashInfo(ctypes.Structure):
                    _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint), ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
                info = FlashInfo(ctypes.sizeof(FlashInfo), self.winfo_id(), 0x0F, 0, 0)
                ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
            except Exception:
                pass
        if self.tray_icon is not None and self.tray_flash_image is not None:
            self.tray_flash_remaining = 8
            self.toggle_tray_flash()

    def toggle_tray_flash(self):
        if self.tray_icon is None or self.tray_flash_remaining <= 0:
            if self.tray_icon is not None and self.tray_base_image is not None:
                try:
                    self.tray_icon.icon = self.tray_base_image
                except Exception:
                    pass
            return
        try:
            self.tray_icon.icon = self.tray_flash_image if self.tray_flash_remaining % 2 else self.tray_base_image
            self.tray_flash_remaining -= 1
            self.after(380, self.toggle_tray_flash)
        except (tk.TclError, Exception):
            self.tray_flash_remaining = 0

    def notify_reminder(self, title, message):
        shown = False
        if self.toaster is not None and self.toast_api is not None:
            try:
                Toast, ToastDuration = self.toast_api
                self.toaster.show_toast(Toast(text_fields=[title, message], duration=ToastDuration.Long))
                shown = True
            except Exception:
                self.toaster = None
        if not shown and self.tray_icon is not None:
            try:
                self.tray_icon.notify(message, title)
                shown = True
            except Exception:
                pass
        if not shown:
            self.show_in_app_toast(title, message)
        self.flash_app_icon()

    def show_in_app_toast(self, title, message):
        try:
            popup = tk.Toplevel(self)
            popup.overrideredirect(True)
            popup.attributes("-topmost", True)
            popup.configure(bg=self.card_bg)
            frame = tk.Frame(popup, bg=self.card_bg, padx=16, pady=12, highlightbackground=self.accent, highlightthickness=2)
            frame.pack(fill="both", expand=True)
            try:
                self.toast_icon_photo = tk.PhotoImage(file=str(self.icon_png_path)).subsample(16, 16)
                ttk.Label(frame, image=self.toast_icon_photo).pack(side="left", padx=(0, 12), anchor="n")
            except tk.TclError:
                pass
            text_frame = ttk.Frame(frame, style="Card.TFrame")
            text_frame.pack(side="left", fill="both", expand=True)
            ttk.Label(text_frame, text=title, style="CardTitle.TLabel").pack(anchor="w")
            ttk.Label(text_frame, text=message, style="CardSub.TLabel", wraplength=270, justify="left").pack(anchor="w", pady=(5, 0))
            self.update_idletasks()
            x = max(12, self.winfo_screenwidth() - 370)
            y = max(12, self.winfo_screenheight() - 150)
            popup.geometry(f"340x100+{x}+{y}")
            popup.after(6500, popup.destroy)
        except tk.TclError:
            pass

    def configure_style(self):
        style = ttk.Style(self)
        self.dark_mode = False
        if sys.platform == "win32":
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
                self.dark_mode = winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
                winreg.CloseKey(key)
            except (OSError, ImportError):
                pass
        self.app_bg = "#202020" if self.dark_mode else "#f3f5f8"
        self.card_bg = "#2b2b2b" if self.dark_mode else "#ffffff"
        self.text_fg = "#f3f3f3" if self.dark_mode else "#172033"
        self.muted_fg = "#b2b2b2" if self.dark_mode else "#5f6b7a"
        self.title_fg = "#ffffff" if self.dark_mode else "#101828"
        self.accent = "#60cdff" if self.dark_mode else "#0078d4"
        try:
            import sv_ttk
            sv_ttk.set_theme("dark" if self.dark_mode else "light")
        except ImportError:
            try: style.theme_use("vista" if sys.platform == "win32" and "vista" in style.theme_names() else "clam")
            except tk.TclError: pass
        self.configure(bg=self.app_bg)
        style.configure("TFrame", background=self.app_bg)
        style.configure("Card.TFrame", background=self.card_bg, relief="flat", borderwidth=0)
        style.configure("Sidebar.TFrame", background=self.card_bg, relief="flat", borderwidth=0)
        style.configure("TLabel", background=self.app_bg, foreground=self.text_fg, font=("Segoe UI", 10))
        style.configure("Title.TLabel", background=self.app_bg, font=("Segoe UI", 24, "bold"), foreground=self.title_fg)
        style.configure("Sub.TLabel", background=self.app_bg, foreground=self.muted_fg, font=("Segoe UI", 10))
        style.configure("Status.TLabel", background=self.app_bg, foreground=self.accent, font=("Segoe UI", 9, "bold"))
        style.configure("CardTitle.TLabel", background=self.card_bg, foreground=self.title_fg, font=("Segoe UI", 12, "bold"))
        style.configure("CardSub.TLabel", background=self.card_bg, foreground=self.muted_fg, font=("Segoe UI", 10))
        style.configure("Link.CardSub.TLabel", background=self.card_bg, foreground=self.accent, font=("Segoe UI", 10, "underline"))
        style.configure("TButton", padding=(14, 9), font=("Segoe UI", 10))
        style.configure("Accent.TButton", background=self.accent, foreground="#111111" if self.dark_mode else "#ffffff", padding=(16, 10), font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton", background=[("active", "#83d8ff" if self.dark_mode else "#106ebe")])
        style.configure("SidebarHead.TLabel", background=self.card_bg, foreground=self.muted_fg, font=("Segoe UI", 8, "bold"))
        style.configure("SidebarFoot.TLabel", background=self.card_bg, foreground=self.muted_fg, font=("Segoe UI", 9))
        style.configure("Nav.TButton", anchor="w", padding=(12, 8), background=self.card_bg, foreground=self.text_fg, font=("Segoe UI", 10))
        style.map("Nav.TButton", background=[("active", "#3b3b3b" if self.dark_mode else "#e8eef5")], foreground=[("active", self.text_fg)])
        style.configure("NavActive.TButton", anchor="w", padding=(12, 8), background=self.card_bg, foreground=self.accent, font=("Segoe UI", 10, "bold"))
        style.map("NavActive.TButton", background=[("active", "#3b3b3b" if self.dark_mode else "#e8eef5")], foreground=[("active", self.accent)])
        style.configure("TCheckbutton", background=self.app_bg, foreground=self.text_fg, font=("Segoe UI", 10))
        style.configure("Card.TCheckbutton", background=self.card_bg, foreground=self.text_fg, font=("Segoe UI", 10))
        style.configure("TEntry", padding=(8, 7), font=("Segoe UI", 10))
        style.configure("Treeview", rowheight=32, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=self.app_bg, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 9), font=("Segoe UI", 10))

    def first_run_setup(self):
        win = tk.Toplevel(self); win.title("LifeTools – Einrichtung"); win.geometry("480x390"); win.resizable(False, False)
        win.transient(self); win.grab_set(); win.configure(bg=self.app_bg)
        ttk.Label(win, text="Willkommen bei LifeTools", style="Title.TLabel").pack(pady=(28, 8))
        ttk.Label(win, text="Wähle deine Sprache und den Installationsumfang.", style="Sub.TLabel").pack(pady=(0, 20))
        lang = tk.StringVar(value="Deutsch")
        row = ttk.Frame(win); row.pack(fill="x", padx=38, pady=6)
        ttk.Label(row, text="Sprache / Language").pack(anchor="w")
        ttk.Combobox(row, textvariable=lang, values=["Deutsch", "English"], state="readonly").pack(fill="x", pady=6)
        ttk.Label(win, text="Installationsumfang", font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=38, pady=(18, 3))
        ttk.Label(win, text="● Nur für diesen Nutzer (ohne Administratorrechte)", wraplength=400).pack(anchor="w", padx=38, pady=5)
        ttk.Label(win, text="Eine Installation für alle Windows-Nutzer benötigt Administratorrechte und ist daher nicht Teil dieser Version.", wraplength=400, style="Sub.TLabel").pack(anchor="w", padx=38, pady=5)
        result = {"ok": False}
        def done():
            self.lang = lang.get(); self.settings.update({"language": self.lang, "setup_complete": True, "install_scope": "current_user"}); self.save_settings()
            result["ok"] = True; win.destroy()
        self.round_button(win, text="Starten / Continue", command=done, style="Accent.TButton").pack(pady=23)
        win.protocol("WM_DELETE_WINDOW", lambda: (win.destroy()))
        self.wait_window(win)
        return result["ok"]

    def build_ui(self):
        shell = ttk.Frame(self)
        shell.pack(fill="both", expand=True)
        header = ttk.Frame(shell, padding=(24, 18, 24, 12))
        header.pack(fill="x")
        brand = ttk.Frame(header)
        brand.pack(side="left", fill="x", expand=True)
        try:
            self.header_icon = tk.PhotoImage(file=str(self.icon_png_path)).subsample(12, 12)
            ttk.Label(brand, image=self.header_icon).pack(side="left", padx=(0, 12))
        except tk.TclError:
            pass
        brand_text = ttk.Frame(brand)
        brand_text.pack(side="left", fill="x")
        ttk.Label(brand_text, text="LifeTools", style="Title.TLabel").pack(anchor="w")
        ttk.Label(brand_text, text=tr(self.lang, "Dein Alltag. Einfacher.", "Everyday life, made easier."), style="Sub.TLabel").pack(anchor="w")
        self.status = ttk.Label(header, text=tr(self.lang, "● Offline nutzbar · Updates optional", "● Works offline · updates optional"), style="Status.TLabel", wraplength=260, justify="right")
        self.status.pack(side="right", anchor="e", padx=(12, 0))

        main = ttk.Frame(shell)
        main.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        sidebar = ttk.Frame(main, style="Sidebar.TFrame", padding=12, width=205)
        sidebar.pack(side="left", fill="y", padx=(0, 14))
        sidebar.pack_propagate(False)
        ttk.Label(sidebar, text=tr(self.lang, "ARBEITSBEREICH", "WORKSPACE"), style="SidebarHead.TLabel").pack(anchor="w", padx=8, pady=(6, 8))
        content = ttk.Frame(main)
        content.pack(side="left", fill="both", expand=True)

        pages = [
            ("home", "Übersicht", "Home", "home_tab"),
            ("reminders", "Erinnerungen", "Reminders", "rem_tab"),
            ("expenses", "Ausgaben", "Expenses", "exp_tab"),
            ("vault", "Notfallordner", "Emergency vault", "safe_tab"),
            ("files", "Dateiwerkzeuge", "File tools", "file_tab"),
            ("feedback", "Feedback & Manus", "Feedback & Manus", "feedback_tab"),
            ("settings", "Einstellungen", "Settings", "settings_tab"),
        ]
        self.nav_buttons = {}
        self.page_frames = {}
        self.page_scrolls = {}
        for key, de_title, en_title, attr in pages:
            title = tr(self.lang, de_title, en_title)
            button = ttk.Button(sidebar, text=title, style="Nav.TButton", command=lambda page=key: self.show_page(page))
            button.pack(fill="x", pady=2)
            self.nav_buttons[key] = button
            page = ttk.Frame(content)
            page.grid(row=0, column=0, sticky="nsew")
            page.grid_rowconfigure(0, weight=1); page.grid_columnconfigure(0, weight=1)
            body, canvas = self.create_scrollable_content(page)
            self.page_frames[key] = page
            self.page_scrolls[key] = canvas
            setattr(self, attr, body)

        content.grid_rowconfigure(0, weight=1); content.grid_columnconfigure(0, weight=1)
        ttk.Separator(sidebar).pack(fill="x", padx=8, pady=(8, 6), side="bottom")
        ttk.Label(sidebar, text=tr(self.lang, f"Version {VERSION}\nDeine Daten bleiben lokal.", f"Version {VERSION}\nYour data stays on this PC."), style="SidebarFoot.TLabel", justify="left").pack(side="bottom", anchor="w", padx=8, pady=(0, 4))

        self.build_home(); self.build_reminders(); self.build_expenses(); self.build_vault(); self.build_files(); self.build_feedback(); self.build_settings()
        self.show_page("home")
        self.bind_all("<MouseWheel>", self.scroll_active_page, add="+")
        self.bind_all("<Button-4>", self.scroll_active_page, add="+")
        self.bind_all("<Button-5>", self.scroll_active_page, add="+")

    def create_scrollable_content(self, parent):
        viewport = ttk.Frame(parent)
        viewport.grid(row=0, column=0, sticky="nsew")
        viewport.grid_rowconfigure(0, weight=1); viewport.grid_columnconfigure(0, weight=1)
        canvas = tk.Canvas(viewport, background=self.app_bg, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew"); scrollbar.grid(row=0, column=1, sticky="ns")
        body = ttk.Frame(canvas)
        window = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window, width=event.width))
        return body, canvas

    def scroll_active_page(self, event):
        widget = event.widget
        if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview)):
            return
        canvas = self.page_scrolls.get(getattr(self, "active_page", ""))
        if canvas is None:
            return
        if getattr(event, "num", None) == 4:
            amount = -1
        elif getattr(event, "num", None) == 5:
            amount = 1
        else:
            amount = -int(getattr(event, "delta", 0) / 120)
        if amount:
            canvas.yview_scroll(amount, "units")
            return "break"

    def show_page(self, page):
        if page not in self.page_frames:
            return
        self.active_page = page
        self.page_frames[page].tkraise()
        for key, button in self.nav_buttons.items():
            button.configure(style="NavActive.TButton" if key == page else "Nav.TButton")

    def save_background_setting(self):
        enabled = bool(self.background_mode_var.get())
        self.settings["background_in_tray"] = enabled
        self.save_settings()
        if enabled and sys.platform == "win32":
            self.start_tray_icon()
            text = tr(self.lang, "LifeTools bleibt beim Schließen im Infobereich aktiv.", "LifeTools stays active in the system tray when closed.")
            if self.tray_icon is None:
                text = tr(self.lang, "Infobereich konnte nicht gestartet werden. Das Fenster wird beim Schließen minimiert.", "System tray could not start. Closing the window will minimize the app.")
        elif enabled:
            text = tr(self.lang, "Der Hintergrundbetrieb ist im Windows-Build verfügbar.", "Background mode is available in the Windows build.")
        else:
            self.stop_tray_icon()
            text = tr(self.lang, "Beim Schließen wird LifeTools vollständig beendet.", "Closing the window exits LifeTools completely.")
        if hasattr(self, "background_status"):
            self.background_status.configure(text=text)

    def card(self, parent, title, detail):
        panel = self.rounded_panel(parent, padding=16, pady=6)
        ttk.Label(panel, text=title, style="CardTitle.TLabel").pack(anchor="w")
        detail_label = ttk.Label(panel, text=detail, style="CardSub.TLabel", wraplength=720, justify="left")
        detail_label.pack(anchor="w", fill="x", pady=(6, 0))
        panel.bind("<Configure>", lambda event: detail_label.configure(wraplength=max(180, event.width - 36)))

    def round_button(self, parent, text, command=None, accent=False, state="normal", style=""):
        return RoundedButton(parent, self, text, command=command, accent=accent or style == "Accent.TButton", state=state)

    def rounded_panel(self, parent, padding=18, pady=8):
        canvas = tk.Canvas(parent, height=110, bg=self.app_bg, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="x", padx=4, pady=pady)
        panel = ttk.Frame(canvas, style="Card.TFrame", padding=padding)
        window = canvas.create_window(16, 12, window=panel, anchor="nw")
        def resize(_event=None):
            width = max(40, canvas.winfo_width())
            canvas.itemconfigure(window, width=max(20, width - 32))
            canvas.update_idletasks()
            content_height = max(70, panel.winfo_reqheight())
            height = content_height + 24
            if abs(canvas.winfo_height() - height) > 2:
                canvas.configure(height=height)
            canvas.delete("panel_shape")
            draw_rounded_rectangle(canvas, 2, 2, width - 2, height - 2, 18, self.card_bg, outline="#3d3d3d" if self.dark_mode else "#e5eaf0", tag="panel_shape")
            canvas.coords(window, 16, 12)
            canvas.itemconfigure(window, width=max(20, width - 32), height=content_height)
            canvas.tag_lower("panel_shape")
        canvas.bind("<Configure>", lambda event: canvas.after_idle(resize))
        canvas.after_idle(resize)
        return panel

    def responsive_wrap(self, parent, label, margin=36):
        parent.bind("<Configure>", lambda event: label.configure(wraplength=max(160, event.width - margin)), add="+")
        return label

    def build_home(self):
        self.greeting_label = ttk.Label(self.home_tab, text="", style="Title.TLabel")
        self.greeting_label.pack(anchor="w", padx=16, pady=(18, 8))
        self.refresh_greeting()
        self.card(self.home_tab, tr(self.lang, "Pausen & Trinken", "Breaks & hydration"), tr(self.lang, "Erhalte Erinnerungen nach deinem Zeitplan – auch wenn das Fenster im Infobereich verborgen ist.", "Get reminders on your schedule, even when the window is hidden in the system tray."))
        self.card(self.home_tab, tr(self.lang, "Ausgaben im Blick", "Track expenses"), tr(self.lang, "Trage Ausgaben lokal ein und behalte die Monatssumme im Blick.", "Log expenses locally and keep an eye on the monthly total."))
        self.card(self.home_tab, tr(self.lang, "Privater Notfallordner", "Private emergency vault"), tr(self.lang, "Notfallinformationen werden passwortbasiert verschlüsselt auf diesem Gerät gespeichert.", "Emergency information is password-encrypted and stored on this device."))
        self.card(self.home_tab, tr(self.lang, "Dateien sicher verwalten", "Manage files safely"), tr(self.lang, "Suche Dateien, finde Duplikate und prüfe Downloads vor dem Verschieben. Es wird nichts automatisch gelöscht.", "Search files, find duplicates, and preview downloads before moving. Nothing is deleted automatically."))
        home_note = ttk.Label(self.home_tab, text=tr(self.lang, "Deine Daten bleiben auf diesem PC. Internet wird nur für die optionale Update-Prüfung verwendet.", "Your data stays on this PC. Internet is used only for the optional update check."), style="Sub.TLabel", wraplength=780)
        home_note.pack(anchor="w", padx=16, pady=16)
        self.responsive_wrap(self.home_tab, home_note, margin=48)

    def refresh_greeting(self):
        hour = datetime.now().hour
        if 5 <= hour < 12:
            phrase = tr(self.lang, "Guten Morgen", "Good morning")
        elif 12 <= hour < 18:
            phrase = tr(self.lang, "Guten Tag", "Good afternoon")
        elif 18 <= hour < 22:
            phrase = tr(self.lang, "Guten Abend", "Good evening")
        else:
            phrase = tr(self.lang, "Gute Nacht", "Good night")
        name = str(self.settings.get("display_name", "")).strip()
        greeting = f"{phrase}, {name}!" if name else f"{phrase}!"
        try:
            self.greeting_label.configure(text=greeting)
            if not self._is_exiting and getattr(self, "_greeting_after_id", None) is None:
                self._greeting_after_id = self.after(60000, self.greeting_timer_tick)
        except (AttributeError, tk.TclError):
            pass

    def greeting_timer_tick(self):
        self._greeting_after_id = None
        self.refresh_greeting()

    def build_reminders(self):
        f = ttk.Frame(self.rem_tab, padding=20); f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr(self.lang, "Pausen- und Trink-Erinnerung", "Break and water reminders"), style="Title.TLabel").pack(anchor="w", pady=(0, 12))
        reminder_intro = ttk.Label(f, text=tr(self.lang, "Lege fest, wie oft LifeTools dich erinnern soll.", "Choose how often LifeTools should remind you."), style="Sub.TLabel", wraplength=760)
        reminder_intro.pack(anchor="w", pady=(0, 12)); self.responsive_wrap(f, reminder_intro, margin=40)
        panel = self.rounded_panel(f, padding=18, pady=(0, 10))
        self.break_on = tk.BooleanVar(value=self.settings.get("break_on", False))
        self.water_on = tk.BooleanVar(value=self.settings.get("water_on", False))
        self.break_min = tk.StringVar(value=str(self.settings.get("break_minutes", 60)))
        self.water_min = tk.StringVar(value=str(self.settings.get("water_minutes", 45)))
        ttk.Checkbutton(panel, text=tr(self.lang, "Pausenerinnerung aktivieren", "Enable break reminders"), variable=self.break_on).grid(row=0, column=0, sticky="w", pady=(2, 4))
        ttk.Label(panel, text=tr(self.lang, "Intervall (Minuten)", "Interval (minutes)"), style="CardSub.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Entry(panel, textvariable=self.break_min, width=12).grid(row=2, column=0, sticky="w", pady=(4, 14))
        ttk.Checkbutton(panel, text=tr(self.lang, "Trink-Erinnerung aktivieren", "Enable water reminders"), variable=self.water_on).grid(row=3, column=0, sticky="w", pady=(2, 4))
        ttk.Label(panel, text=tr(self.lang, "Intervall (Minuten)", "Interval (minutes)"), style="CardSub.TLabel").grid(row=4, column=0, sticky="w")
        ttk.Entry(panel, textvariable=self.water_min, width=12).grid(row=5, column=0, sticky="w", pady=(4, 0))
        self.round_button(f, text=tr(self.lang, "Erinnerungen speichern", "Save reminders"), command=self.save_reminders, style="Accent.TButton").pack(anchor="w", pady=(4, 4))
        self.reminder_status = ttk.Label(f, text=tr(self.lang, "Windows-Benachrichtigungen erscheinen unten rechts.", "Windows notifications appear at the bottom right."), style="Sub.TLabel", wraplength=760)
        self.reminder_status.pack(anchor="w", pady=(8, 0)); self.responsive_wrap(f, self.reminder_status, margin=40)

    def save_reminders(self):
        try:
            b, w = int(self.break_min.get()), int(self.water_min.get())
            if not (1 <= b <= 1440 and 1 <= w <= 1440):
                raise ValueError
        except ValueError:
            self.reminder_status.configure(text=tr(self.lang, "Bitte Intervalle zwischen 1 und 1440 Minuten eingeben.", "Enter intervals from 1 to 1440 minutes."))
            return
        now = time.time()
        self.settings.update({"break_on": self.break_on.get(), "water_on": self.water_on.get(), "break_minutes": b, "water_minutes": w, "break_last": now, "water_last": now})
        self.save_settings()
        self.reminder_status.configure(text=tr(self.lang, "Erinnerungen gespeichert. Benachrichtigungen erscheinen unten rechts.", "Reminders saved. Notifications appear at the bottom right."))

    def reminder_tick(self):
        if self._is_exiting:
            return
        now = time.time(); changed = False; due = []
        reminders = [
            ("break_on", "break_minutes", "break_last", tr(self.lang, "Zeit für eine Pause", "Break time"), tr(self.lang, "Mach eine kurze Pause und bewege dich etwas.", "Take a short break and move around.")),
            ("water_on", "water_minutes", "water_last", tr(self.lang, "Trink-Erinnerung", "Water reminder"), tr(self.lang, "Zeit für ein Glas Wasser.", "Time for a glass of water.")),
        ]
        for enabled_key, mins_key, last_key, title, message in reminders:
            if not self.settings.get(enabled_key, False):
                continue
            try:
                interval = min(1440, max(1, int(self.settings.get(mins_key, 60))))
                last = float(self.settings.get(last_key, now))
            except (TypeError, ValueError):
                interval, last = 60, now
                self.settings[mins_key] = interval
                self.settings[last_key] = now
                changed = True
            if now - last >= interval * 60:
                self.settings[last_key] = now
                due.append(f"{title}: {message}")
                changed = True
        if changed:
            self.save_settings()
        if due:
            self.notify_reminder(tr(self.lang, "LifeTools-Erinnerung", "LifeTools reminder"), "\n".join(due))
        try:
            if not self._is_exiting:
                self.after(60000, self.reminder_tick)
        except tk.TclError:
            pass

    def init_db(self):
        self.db=sqlite3.connect(self.base/"expenses.sqlite3")
        self.db.execute("CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, date TEXT NOT NULL, amount REAL NOT NULL, category TEXT, note TEXT)"); self.db.commit(); self.refresh_expenses()

    def build_expenses(self):
        f = ttk.Frame(self.exp_tab, padding=18); f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr(self.lang, "Ausgaben-Tracker", "Expense tracker"), style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        form = ttk.Frame(f); form.pack(fill="x", pady=4)
        form.grid_columnconfigure(0, weight=1, uniform="expense-fields"); form.grid_columnconfigure(1, weight=1, uniform="expense-fields")
        self.amount = tk.StringVar(); self.category = tk.StringVar(value=tr(self.lang, "Lebensmittel", "Groceries")); self.note = tk.StringVar(); self.expdate = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        labels = [
            (tr(self.lang, "Betrag (€)", "Amount (€)"), self.amount, 0, 0),
            (tr(self.lang, "Datum (JJJJ-MM-TT)", "Date (YYYY-MM-DD)"), self.expdate, 0, 1),
            (tr(self.lang, "Kategorie", "Category"), self.category, 1, 0),
            (tr(self.lang, "Notiz", "Note"), self.note, 1, 1),
        ]
        for label, variable, row, column in labels:
            box = ttk.Frame(form); box.grid(row=row, column=column, padx=4, pady=4, sticky="ew")
            ttk.Label(box, text=label).pack(anchor="w")
            ttk.Entry(box, textvariable=variable).pack(fill="x", pady=(3, 0))
        self.round_button(form, text=tr(self.lang, "Hinzufügen", "Add"), command=self.add_expense, style="Accent.TButton").grid(row=2, column=1, padx=4, pady=(8, 4), sticky="e")
        table = ttk.Frame(f); table.pack(fill="both", expand=True, pady=10)
        table.grid_rowconfigure(0, weight=1); table.grid_columnconfigure(0, weight=1)
        self.exp_tree = ttk.Treeview(table, columns=("date", "amount", "category", "note"), show="headings", height=12)
        columns = [("date", tr(self.lang, "Datum", "Date"), 100), ("amount", tr(self.lang, "Betrag", "Amount"), 90), ("category", tr(self.lang, "Kategorie", "Category"), 130), ("note", tr(self.lang, "Notiz", "Note"), 230)]
        for col, text, width in columns:
            self.exp_tree.heading(col, text=text); self.exp_tree.column(col, width=width, minwidth=65, stretch=True)
        vertical = ttk.Scrollbar(table, orient="vertical", command=self.exp_tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.exp_tree.xview)
        self.exp_tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.exp_tree.grid(row=0, column=0, sticky="nsew"); vertical.grid(row=0, column=1, sticky="ns"); horizontal.grid(row=1, column=0, sticky="ew")
        self.total_lbl = ttk.Label(f, text="", font=("Segoe UI", 11, "bold")); self.total_lbl.pack(anchor="e")
        self.round_button(f, text=tr(self.lang, "Ausgewählten Eintrag löschen", "Delete selected entry"), command=self.delete_expense).pack(anchor="e", pady=6)

    def add_expense(self):
        try:
            amount=float(self.amount.get().replace(",",".")); datetime.strptime(self.expdate.get(),"%Y-%m-%d")
            if amount<=0: raise ValueError
        except Exception:
            messagebox.showerror(APP,tr(self.lang,"Bitte Betrag > 0 und ein gültiges Datum angeben.","Enter an amount > 0 and a valid date."));return
        self.db.execute("INSERT INTO expenses(date,amount,category,note) VALUES(?,?,?,?)",(self.expdate.get(),amount,self.category.get(),self.note.get()));self.db.commit();self.amount.set("");self.note.set("");self.refresh_expenses()

    def refresh_expenses(self):
        if not hasattr(self,"exp_tree"):return
        for item in self.exp_tree.get_children():self.exp_tree.delete(item)
        rows=self.db.execute("SELECT id,date,amount,category,note FROM expenses ORDER BY date DESC,id DESC").fetchall()
        for row in rows:self.exp_tree.insert("","end",iid=str(row[0]),values=(row[1],f"{row[2]:.2f} €",row[3],row[4]))
        month=datetime.now().strftime("%Y-%m")
        total=self.db.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE date LIKE ?",(month+"%",)).fetchone()[0]
        self.total_lbl.config(text=tr(self.lang,"Summe diesen Monat: ","This month: ")+f"{total:.2f} €")

    def delete_expense(self):
        sel=self.exp_tree.selection()
        if not sel:return
        if messagebox.askyesno(APP,tr(self.lang,"Eintrag wirklich löschen?","Delete this entry?")):
            self.db.execute("DELETE FROM expenses WHERE id=?",(sel[0],));self.db.commit();self.refresh_expenses()

    def build_vault(self):
        f=ttk.Frame(self.safe_tab,padding=18);f.pack(fill="both",expand=True)
        ttk.Label(f,text=tr(self.lang,"Passwortgeschützter Notfallordner","Password-protected emergency vault"),style="Title.TLabel").pack(anchor="w",pady=(0,10))
        vault_intro=ttk.Label(f,text=tr(self.lang,"Die Angaben werden lokal verschlüsselt. Das Passwort kann nicht zurückgesetzt werden; ohne Passwort sind die Daten nicht wiederherstellbar.","Information is encrypted locally. The password cannot be reset; without it, the data cannot be recovered."),style="Sub.TLabel",wraplength=780)
        vault_intro.pack(anchor="w",pady=(0,12));self.responsive_wrap(f,vault_intro,margin=40)
        self.round_button(f,text=tr(self.lang,"Notfallordner öffnen / entsperren","Open / unlock vault"),command=self.open_vault,style="Accent.TButton").pack(anchor="w",pady=4)
        editor = ttk.Frame(f); editor.pack(fill="both", expand=True, pady=12)
        self.vault_text=tk.Text(editor,height=15,wrap="word",font=("Segoe UI",10),state="disabled",relief="solid",bd=1,undo=True)
        vault_scroll = ttk.Scrollbar(editor, orient="vertical", command=self.vault_text.yview)
        self.vault_text.configure(yscrollcommand=vault_scroll.set)
        self.vault_text.pack(side="left",fill="both",expand=True); vault_scroll.pack(side="right",fill="y")
        self.round_button(f,text=tr(self.lang,"Verschlüsselt speichern","Save encrypted"),command=self.save_vault).pack(anchor="e")

    def derive_key(self,password,salt):
        kdf=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=600000)
        return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))

    def open_vault(self):
        if Fernet is None:
            messagebox.showerror(APP,"Kryptografie-Modul fehlt.");return
        path=self.base/"emergency.enc"
        password=simpledialog.askstring(APP,tr(self.lang,"Passwort eingeben:","Enter password:"),show="*")
        if password is None:return
        text=""
        if path.exists():
            try:
                blob=json.loads(path.read_text(encoding="utf-8"));salt=bytes.fromhex(blob["salt"]);token=blob["data"].encode()
                text=Fernet(self.derive_key(password,salt)).decrypt(token).decode("utf-8")
            except Exception:
                messagebox.showerror(APP,tr(self.lang,"Falsches Passwort oder beschädigte Datei.","Wrong password or damaged file."));return
        else:
            confirm=simpledialog.askstring(APP,tr(self.lang,"Passwort wiederholen:","Confirm password:"),show="*")
            if not password or password!=confirm:messagebox.showerror(APP,tr(self.lang,"Passwörter stimmen nicht überein.","Passwords do not match."));return
            self.vault_salt=os.urandom(16); self.vault_password=password
        if path.exists():self.vault_salt=salt;self.vault_password=password
        self.emergency=True;self.vault_text.config(state="normal");self.vault_text.delete("1.0","end");self.vault_text.insert("1.0",text)

    def save_vault(self):
        if not self.emergency:
            messagebox.showwarning(APP,tr(self.lang,"Bitte zuerst den Notfallordner entsperren.","Unlock the vault first."));return
        text=self.vault_text.get("1.0","end-1c")
        token=Fernet(self.derive_key(self.vault_password,self.vault_salt)).encrypt(text.encode("utf-8"))
        (self.base/"emergency.enc").write_text(json.dumps({"salt":self.vault_salt.hex(),"data":token.decode()}),encoding="utf-8")
        messagebox.showinfo(APP,tr(self.lang,"Verschlüsselt gespeichert.","Saved encrypted."))

    def build_files(self):
        f=ttk.Frame(self.file_tab,padding=18);f.pack(fill="both",expand=True)
        ttk.Label(f,text=tr(self.lang,"Dateiwerkzeuge","File tools"),style="Title.TLabel").pack(anchor="w",pady=(0,8))
        nb=ttk.Notebook(f);nb.pack(fill="both",expand=True)
        self.search_page=ttk.Frame(nb,padding=12);self.dup_page=ttk.Frame(nb,padding=12);self.clean_page=ttk.Frame(nb,padding=12)
        nb.add(self.search_page,text=tr(self.lang,"Suche","Search"));nb.add(self.dup_page,text=tr(self.lang,"Duplikate","Duplicates"));nb.add(self.clean_page,text=tr(self.lang,"Downloads sortieren","Organize downloads"))
        self.build_search(self.search_page);self.build_duplicates(self.dup_page);self.build_downloads(self.clean_page)

    def build_search(self,f):
        ttk.Label(f,text=tr(self.lang,"Dateiname enthält","Filename contains")).grid(row=0,column=0,sticky="w")
        self.search_term=tk.StringVar();ttk.Entry(f,textvariable=self.search_term,width=28).grid(row=0,column=1,padx=6,sticky="ew")
        self.search_button=self.round_button(f,text=tr(self.lang,"Ordner wählen & suchen","Choose folder & search"),command=self.search_files)
        self.search_button.grid(row=0,column=2,padx=4)
        results = ttk.Frame(f); results.grid(row=1,column=0,columnspan=3,sticky="nsew",pady=10)
        results.grid_rowconfigure(0,weight=1);results.grid_columnconfigure(0,weight=1)
        self.search_results=tk.Listbox(results,activestyle="dotbox",borderwidth=0,highlightthickness=1)
        search_scroll=ttk.Scrollbar(results,orient="vertical",command=self.search_results.yview)
        self.search_results.configure(yscrollcommand=search_scroll.set)
        self.search_results.grid(row=0,column=0,sticky="nsew");search_scroll.grid(row=0,column=1,sticky="ns")
        self.search_status=ttk.Label(f,text="",style="Sub.TLabel")
        self.search_status.grid(row=2,column=0,columnspan=3,sticky="w",pady=(0,4))
        f.rowconfigure(1,weight=1);f.columnconfigure(1,weight=1)
        self.search_results.bind("<Double-1>",lambda e:self.open_selected_search())

    def search_files(self):
        root=filedialog.askdirectory(title=tr(self.lang,"Suchordner wählen","Choose search folder"))
        if not root:return
        term=self.search_term.get().strip().casefold()
        if not term:
            self.search_status.configure(text=tr(self.lang,"Bitte einen Dateinamen oder Teil davon eingeben.","Enter a filename or part of one."));return
        if getattr(self,"search_in_progress",False):return
        self.search_in_progress=True;self.search_button.configure(state="disabled");self.search_status.configure(text=tr(self.lang,"Suche läuft …","Searching …"));self.search_results.delete(0,"end")
        def worker():
            matches=[]
            try:
                for base,dirs,files in os.walk(root):
                    dirs[:]=[d for d in dirs if d not in {"$RECYCLE.BIN","System Volume Information"}]
                    for name in files:
                        if term in name.casefold():matches.append(str(Path(base)/name))
                        if len(matches)>=2000:break
                    if len(matches)>=2000:break
                error=None
            except Exception as exc:
                error=str(exc)
            def finish():
                self.search_in_progress=False;self.search_button.configure(state="normal")
                if error:
                    self.search_status.configure(text=tr(self.lang,f"Suche fehlgeschlagen: {error}",f"Search failed: {error}"));return
                for path in matches:self.search_results.insert("end",path)
                self.search_results.insert("end",tr(self.lang,f"— {len(matches)} Treffer (max. 2.000) —",f"— {len(matches)} results (max 2,000) —"))
                self.search_status.configure(text=tr(self.lang,"Suche abgeschlossen.","Search complete."))
            self.post_to_ui(finish)
        threading.Thread(target=worker,daemon=True,name="LifeToolsFileSearch").start()

    def open_selected_search(self):
        sel=self.search_results.curselection()
        if not sel:return
        path=self.search_results.get(sel[0])
        if Path(path).exists():os.startfile(path) if sys.platform=="win32" else webbrowser.open(Path(path).as_uri())

    def build_duplicates(self,f):
        duplicate_intro=ttk.Label(f,text=tr(self.lang,"Finde Dateien mit identischem Inhalt. Es wird nichts gelöscht.","Find files with identical contents. Nothing is deleted."),style="Sub.TLabel",wraplength=760)
        duplicate_intro.pack(anchor="w");self.responsive_wrap(f,duplicate_intro,margin=32)
        self.duplicate_button=self.round_button(f,text=tr(self.lang,"Ordner durchsuchen","Scan folder"),command=self.find_duplicates)
        self.duplicate_button.pack(anchor="w",pady=8)
        self.duplicate_status=ttk.Label(f,text="",style="Sub.TLabel");self.duplicate_status.pack(anchor="w",pady=(0,4))
        results=ttk.Frame(f);results.pack(fill="both",expand=True,pady=4)
        self.dup_results=tk.Listbox(results,activestyle="dotbox",borderwidth=0,highlightthickness=1)
        duplicate_scroll=ttk.Scrollbar(results,orient="vertical",command=self.dup_results.yview)
        self.dup_results.configure(yscrollcommand=duplicate_scroll.set)
        self.dup_results.pack(side="left",fill="both",expand=True);duplicate_scroll.pack(side="right",fill="y")

    def find_duplicates(self):
        root=filedialog.askdirectory(title=tr(self.lang,"Zu prüfenden Ordner wählen","Choose folder to scan"))
        if not root:return
        if getattr(self,"duplicates_in_progress",False):return
        self.duplicates_in_progress=True;self.duplicate_button.configure(state="disabled");self.duplicate_status.configure(text=tr(self.lang,"Ordner wird geprüft. Große Ordner können etwas dauern …","Scanning folder. Large folders may take a while …"));self.dup_results.delete(0,"end")
        def worker():
            sizes={};groups={};scanned=0;error=None
            try:
                for base,dirs,files in os.walk(root):
                    dirs[:]=[d for d in dirs if d not in {"$RECYCLE.BIN","System Volume Information"}]
                    for name in files:
                        path=Path(base)/name
                        try:sizes.setdefault(path.stat().st_size,[]).append(path)
                        except OSError:pass
                for size,paths in sizes.items():
                    if len(paths)<2:continue
                    for path in paths:
                        try:
                            digest=hashlib.sha256()
                            with path.open("rb") as stream:
                                for chunk in iter(lambda:stream.read(1024*1024),b""):digest.update(chunk)
                            groups.setdefault((size,digest.hexdigest()),[]).append(path);scanned+=1
                        except OSError:pass
                lines=[];duplicates=0
                for (size,_digest),paths in groups.items():
                    if len(paths)>1:
                        lines.append(tr(self.lang,f"{len(paths)} × {paths[0].name} ({size:,} Bytes)",f"{len(paths)} × {paths[0].name} ({size:,} bytes)"))
                        lines.extend(f"    {path}" for path in paths);duplicates+=len(paths)-1
                lines.append(tr(self.lang,f"— {duplicates} mögliche Duplikate · geprüft: {scanned} —",f"— {duplicates} possible duplicates · checked: {scanned} —"))
            except Exception as exc:
                error=str(exc);lines=[]
            def finish():
                self.duplicates_in_progress=False;self.duplicate_button.configure(state="normal")
                if error:self.duplicate_status.configure(text=tr(self.lang,f"Prüfung fehlgeschlagen: {error}",f"Scan failed: {error}"));return
                for line in lines:self.dup_results.insert("end",line)
                self.duplicate_status.configure(text=tr(self.lang,"Prüfung abgeschlossen.","Scan complete."))
            self.post_to_ui(finish)
        threading.Thread(target=worker,daemon=True,name="LifeToolsDuplicateScan").start()

    def build_downloads(self,f):
        download_intro=ttk.Label(f,text=tr(self.lang,"Vorschau der Downloads. Dateien werden nur nach deiner Bestätigung verschoben.","Preview Downloads. Files move only after your confirmation."),style="Sub.TLabel",wraplength=760)
        download_intro.pack(anchor="w");self.responsive_wrap(f,download_intro,margin=32)
        bar=ttk.Frame(f);bar.pack(fill="x",pady=8)
        self.dl_dir=tk.StringVar(value=str(Path.home()/"Downloads"));ttk.Entry(bar,textvariable=self.dl_dir).pack(side="left",fill="x",expand=True)
        self.round_button(bar,text=tr(self.lang,"Ordner wählen","Choose folder"),command=self.choose_download_folder).pack(side="left",padx=4)
        self.round_button(bar,text=tr(self.lang,"Vorschau erstellen","Create preview"),command=self.preview_downloads).pack(side="left")
        table=ttk.Frame(f);table.pack(fill="both",expand=True,pady=8);table.grid_rowconfigure(0,weight=1);table.grid_columnconfigure(0,weight=1)
        self.dl_list=ttk.Treeview(table,columns=("source","target"),show="headings",height=11);self.dl_list.heading("source",text=tr(self.lang,"Datei","File"));self.dl_list.heading("target",text=tr(self.lang,"Zielordner","Destination"));self.dl_list.column("source",width=360,minwidth=100,stretch=True);self.dl_list.column("target",width=170,minwidth=90,stretch=True)
        dl_vscroll=ttk.Scrollbar(table,orient="vertical",command=self.dl_list.yview);dl_hscroll=ttk.Scrollbar(table,orient="horizontal",command=self.dl_list.xview);self.dl_list.configure(yscrollcommand=dl_vscroll.set,xscrollcommand=dl_hscroll.set)
        self.dl_list.grid(row=0,column=0,sticky="nsew");dl_vscroll.grid(row=0,column=1,sticky="ns");dl_hscroll.grid(row=1,column=0,sticky="ew")
        self.round_button(f,text=tr(self.lang,"Alle angezeigten Dateien verschieben","Move all listed files"),command=self.move_downloads,style="Accent.TButton").pack(anchor="e")

    def choose_download_folder(self):
        d=filedialog.askdirectory(initialdir=self.dl_dir.get());
        if d:self.dl_dir.set(d)

    def preview_downloads(self):
        for x in self.dl_list.get_children():self.dl_list.delete(x)
        root=Path(self.dl_dir.get());self.move_map={}
        if not root.is_dir():messagebox.showerror(APP,tr(self.lang,"Downloads-Ordner nicht gefunden.","Downloads folder not found."));return
        mapping={"Bilder":{".jpg",".jpeg",".png",".gif",".webp",".bmp",".svg"},"Dokumente":{".pdf",".doc",".docx",".txt",".rtf",".odt",".xls",".xlsx",".pptx",".csv"},"Videos":{".mp4",".mkv",".mov",".avi",".webm"},"Musik":{".mp3",".wav",".flac",".m4a",".ogg"},"Archive":{".zip",".7z",".rar",".tar",".gz"},"Programme":{".exe",".msi",".msix"}}
        for p in root.iterdir():
            if p.is_file():
                category=next((cat for cat,exts in mapping.items() if p.suffix.lower() in exts),"Sonstiges")
                self.dl_list.insert("","end",values=(p.name,category));self.move_map[p.name]=category

    def move_downloads(self):
        rows=self.dl_list.get_children()
        if not rows:return
        if not messagebox.askyesno(APP,tr(self.lang,"Alle angezeigten Dateien in passende Unterordner verschieben?","Move all listed files into matching subfolders?")):return
        root=Path(self.dl_dir.get());moved=0;errors=[]
        for item in rows:
            name,category=self.dl_list.item(item,"values");src=root/name;destdir=root/category
            try:
                destdir.mkdir(exist_ok=True);dest=destdir/src.name
                if dest.exists():errors.append(f"{src.name}: Ziel existiert bereits");continue
                shutil.move(str(src),str(dest));moved+=1
            except Exception as exc:errors.append(f"{src.name}: {exc}")
        self.preview_downloads();messagebox.showinfo(APP,tr(self.lang,f"{moved} Datei(en) verschoben.",f"Moved {moved} file(s).")+("\n"+"\n".join(errors[:10]) if errors else ""))

    def build_feedback(self):
        page = ttk.Frame(self.feedback_tab, padding=20); page.pack(fill="both", expand=True)
        ttk.Label(page, text=tr(self.lang, "Feedback & Manus", "Feedback & Manus"), style="Title.TLabel").pack(anchor="w", pady=(0, 12))

        invitation = self.rounded_panel(page, padding=18, pady=(0, 12))
        ttk.Label(invitation, text=tr(self.lang, "Manus-Einladung", "Manus invitation"), style="CardTitle.TLabel").pack(anchor="w")
        invitation_intro = ttk.Label(invitation, text=tr(self.lang, "Öffne oder kopiere deinen persönlichen Manus-Einladungslink. Prüfe die aktuellen Teilnahmebedingungen und die Verfügbarkeit zusätzlicher Credits bei Manus.", "Open or copy your personal Manus invitation link. Check eligibility and the availability of additional credits with Manus."), style="CardSub.TLabel", wraplength=820)
        invitation_intro.pack(anchor="w", pady=(5, 8)); self.responsive_wrap(invitation, invitation_intro)
        self.manus_invitation_label = ttk.Label(invitation, text=MANUS_INVITATION_URL, style="Link.CardSub.TLabel", wraplength=820, cursor="hand2")
        self.manus_invitation_label.pack(anchor="w", fill="x", pady=(0, 10))
        self.manus_invitation_label.bind("<Button-1>", lambda _event: self.open_manus_invitation())
        self.responsive_wrap(invitation, self.manus_invitation_label)
        invitation_actions = ttk.Frame(invitation, style="Card.TFrame"); invitation_actions.pack(anchor="w", fill="x")
        self.round_button(invitation_actions, text=tr(self.lang, "Einladung öffnen", "Open invitation"), command=self.open_manus_invitation, style="Accent.TButton").pack(side="left", padx=(0, 8))
        self.round_button(invitation_actions, text=tr(self.lang, "Link kopieren", "Copy link"), command=self.copy_manus_invitation).pack(side="left")
        self.manus_link_status = ttk.Label(invitation, text="", style="CardSub.TLabel", wraplength=820)
        self.manus_link_status.pack(anchor="w", pady=(8, 0)); self.responsive_wrap(invitation, self.manus_link_status)

        feedback = self.rounded_panel(page, padding=18, pady=0)
        ttk.Label(feedback, text=tr(self.lang, "Fehler melden oder Idee teilen", "Report a problem or share an idea"), style="CardTitle.TLabel").pack(anchor="w")
        feedback_intro = ttk.Label(feedback, text=tr(self.lang, "Wähle einen Typ und beschreibe deine Rückmeldung (max. 2.000 Zeichen). LifeTools öffnet einen E-Mail-Entwurf an jaidenpascal@outlook.com; du kannst ihn vor dem Senden prüfen und ändern. Es wird nichts automatisch verschickt.", "Choose a category and describe your feedback (max. 2,000 characters). LifeTools opens an email draft to jaidenpascal@outlook.com; review or edit it before sending. Nothing is sent automatically."), style="CardSub.TLabel", wraplength=820)
        feedback_intro.pack(anchor="w", pady=(5, 10)); self.responsive_wrap(feedback, feedback_intro)
        category_row = ttk.Frame(feedback, style="Card.TFrame"); category_row.pack(fill="x", pady=(0, 8))
        ttk.Label(category_row, text=tr(self.lang, "Art der Rückmeldung", "Feedback type"), style="CardSub.TLabel").pack(side="left", padx=(0, 10))
        categories = (tr(self.lang, "Fehlerbericht", "Bug report"), tr(self.lang, "Idee oder Verbesserung", "Idea or improvement"), tr(self.lang, "Sonstiges", "Other"))
        self.feedback_category_var = tk.StringVar(value=categories[0])
        ttk.Combobox(category_row, textvariable=self.feedback_category_var, values=categories, state="readonly", width=28).pack(side="left")
        ttk.Label(feedback, text=tr(self.lang, "Beschreibung", "Description"), style="CardSub.TLabel").pack(anchor="w", pady=(0, 4))
        editor = ttk.Frame(feedback, style="Card.TFrame"); editor.pack(fill="both", expand=True)
        self.feedback_text = tk.Text(editor, height=8, wrap="word", font=("Segoe UI", 10), background=self.card_bg, foreground=self.text_fg, insertbackground=self.text_fg, selectbackground=self.accent, relief="solid", bd=1, padx=8, pady=7)
        editor_scroll = ttk.Scrollbar(editor, orient="vertical", command=self.feedback_text.yview)
        self.feedback_text.configure(yscrollcommand=editor_scroll.set)
        self.feedback_text.pack(side="left", fill="both", expand=True); editor_scroll.pack(side="right", fill="y")
        self.round_button(feedback, text=tr(self.lang, "E-Mail-Entwurf öffnen", "Open email draft"), command=self.open_feedback_email, style="Accent.TButton").pack(anchor="w", pady=(10, 4))
        self.feedback_status = ttk.Label(feedback, text="", style="CardSub.TLabel", wraplength=820)
        self.feedback_status.pack(anchor="w", pady=(2, 0)); self.responsive_wrap(feedback, self.feedback_status)

    def open_manus_invitation(self):
        try:
            if not webbrowser.open(MANUS_INVITATION_URL):
                raise RuntimeError(tr(self.lang, "Der Browser konnte den Link nicht öffnen.", "The browser could not open the link."))
            self.manus_link_status.configure(text=tr(self.lang, "Einladungslink geöffnet. Verfügbarkeit und Bedingungen für Credits legt Manus fest.", "Invitation opened. Manus determines credit availability and terms."))
        except Exception as exc:
            self.manus_link_status.configure(text=tr(self.lang, f"Link konnte nicht geöffnet werden: {exc}", f"Could not open link: {exc}"))

    def copy_manus_invitation(self):
        try:
            self.clipboard_clear(); self.clipboard_append(MANUS_INVITATION_URL)
            self.manus_link_status.configure(text=tr(self.lang, "Einladungslink in die Zwischenablage kopiert.", "Invitation link copied to the clipboard."))
        except tk.TclError as exc:
            self.manus_link_status.configure(text=tr(self.lang, f"Link konnte nicht kopiert werden: {exc}", f"Could not copy link: {exc}"))

    def open_feedback_email(self):
        description = self.feedback_text.get("1.0", "end-1c").strip()
        if not description:
            messagebox.showwarning(APP, tr(self.lang, "Bitte beschreibe kurz dein Feedback.", "Please enter a short description."))
            return
        if len(description) > 2000:
            messagebox.showwarning(APP, tr(self.lang, "Feedback darf höchstens 2.000 Zeichen lang sein.", "Feedback must be 2,000 characters or fewer."))
            return
        category = self.feedback_category_var.get().strip()
        subject = f"[LifeTools {VERSION}] {category}"
        body = tr(self.lang, "Art der Rückmeldung: ", "Feedback type: ") + category + "\n"
        body += tr(self.lang, "LifeTools-Version: ", "LifeTools version: ") + VERSION + "\n\n"
        body += tr(self.lang, "Beschreibung:", "Description:") + "\n" + description
        mailto = f"mailto:{FEEDBACK_EMAIL}?{urllib.parse.urlencode({'subject': subject, 'body': body})}"
        try:
            if sys.platform == "win32":
                os.startfile(mailto)
            elif not webbrowser.open(mailto):
                raise RuntimeError(tr(self.lang, "Kein E-Mail-Programm zum Öffnen des Entwurfs verfügbar.", "No email application is available to open the draft."))
            self.feedback_status.configure(text=tr(self.lang, "E-Mail-Entwurf geöffnet. Prüfe ihn und sende selbst, wenn alles passt.", "Email draft opened. Review it and send it yourself when ready."))
        except Exception as exc:
            self.feedback_status.configure(text=tr(self.lang, f"E-Mail-Entwurf konnte nicht geöffnet werden: {exc}", f"Could not open the email draft: {exc}"))

    def build_settings(self):
        page = ttk.Frame(self.settings_tab, padding=20); page.pack(fill="both", expand=True)
        ttk.Label(page, text=tr(self.lang, "Einstellungen", "Settings"), style="Title.TLabel").pack(anchor="w", pady=(0, 12))

        profile = self.rounded_panel(page, padding=18, pady=(0, 12))
        ttk.Label(profile, text=tr(self.lang, "Persönliche Begrüßung", "Personal greeting"), style="CardTitle.TLabel").pack(anchor="w")
        profile_intro = ttk.Label(profile, text=tr(self.lang, "LifeTools begrüßt dich auf der Startseite passend zur Tageszeit.", "LifeTools greets you on the home page based on the time of day."), style="CardSub.TLabel", wraplength=820)
        profile_intro.pack(anchor="w", pady=(5, 8)); self.responsive_wrap(profile, profile_intro)
        name_row = ttk.Frame(profile, style="Card.TFrame"); name_row.pack(fill="x")
        self.display_name_var = tk.StringVar(value=self.settings.get("display_name", ""))
        self.display_name_entry = ttk.Entry(name_row, textvariable=self.display_name_var, width=34)
        self.display_name_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.display_name_entry.bind("<Return>", lambda _event: self.save_display_name())
        self.round_button(name_row, text=tr(self.lang, "Namen speichern", "Save name"), command=self.save_display_name, style="Accent.TButton").pack(side="left")
        self.name_status = ttk.Label(profile, text=tr(self.lang, "Der Name bleibt nur in deinen lokalen Einstellungen.", "Your name is stored only in your local settings."), style="CardSub.TLabel")
        self.name_status.pack(anchor="w", pady=(8, 0))

        background = self.rounded_panel(page, padding=18, pady=(0, 12))
        ttk.Label(background, text=tr(self.lang, "Hintergrundbetrieb", "Background mode"), style="CardTitle.TLabel").pack(anchor="w")
        self.background_mode_var = tk.BooleanVar(value=self.settings.get("background_in_tray", True))
        ttk.Checkbutton(background, text=tr(self.lang, "Beim Schließen im Windows-Infobereich weiterlaufen", "Keep running in the Windows system tray when the window closes"), variable=self.background_mode_var, command=self.save_background_setting, style="Card.TCheckbutton").pack(anchor="w", pady=(8, 5))
        background_description = tr(self.lang, "Erinnerungen laufen weiter, solange LifeTools im Infobereich aktiv ist. Über das Tray-Menü kannst du LifeTools wieder öffnen oder vollständig beenden. Nach „Beenden“ oder einer Windows-Abmeldung laufen keine Erinnerungen.", "Reminders continue while LifeTools is active in the system tray. Use its tray menu to reopen LifeTools or exit completely. Reminders stop after Exit or Windows sign-out.")
        background_description_label = ttk.Label(background, text=background_description, style="CardSub.TLabel", wraplength=820, justify="left")
        background_description_label.pack(anchor="w", pady=(0, 6)); self.responsive_wrap(background, background_description_label)
        initial_background_status = tr(self.lang, "Hintergrundbetrieb ist aktiviert.", "Background mode is enabled.") if self.background_mode_var.get() else tr(self.lang, "Hintergrundbetrieb ist deaktiviert.", "Background mode is disabled.")
        if sys.platform != "win32":
            initial_background_status = tr(self.lang, "Der Infobereich ist nur im Windows-Build verfügbar.", "The system tray is available only in the Windows build.")
        self.background_status = ttk.Label(background, text=initial_background_status, style="CardSub.TLabel", wraplength=820)
        self.background_status.pack(anchor="w", pady=(4, 0)); self.responsive_wrap(background, self.background_status)

        updates = self.rounded_panel(page, padding=18, pady=(0, 12))
        ttk.Label(updates, text=tr(self.lang, "Updates", "Updates"), style="CardTitle.TLabel").pack(anchor="w")
        self.current_version_label = ttk.Label(updates, text=tr(self.lang, f"Installierte Version: {VERSION}", f"Installed version: {VERSION}"), style="CardSub.TLabel")
        self.current_version_label.pack(anchor="w", pady=(6, 2))
        self.update_status = ttk.Label(updates, text=tr(self.lang, "Suche beim Start automatisch nach neuen Versionen.", "LifeTools checks for new versions at startup."), style="CardSub.TLabel", wraplength=800)
        self.update_status.pack(anchor="w", pady=(4, 10)); self.responsive_wrap(updates, self.update_status)
        actions = ttk.Frame(updates, style="Card.TFrame"); actions.pack(fill="x", pady=(0, 6))
        action_row = ttk.Frame(actions, style="Card.TFrame"); action_row.pack(anchor="w", fill="x")
        self.check_update_button = self.round_button(action_row, text=tr(self.lang, "Jetzt nach Updates suchen", "Check for updates now"), command=lambda: self.check_updates(automatic=False))
        self.check_update_button.pack(side="left", padx=(0, 8))
        self.round_button(action_row, text=tr(self.lang, "Release-Seite öffnen", "Open release page"), command=self.open_release_page).pack(side="left")
        self.install_update_button = self.round_button(actions, text=tr(self.lang, "Update herunterladen und installieren", "Download and install update"), command=self.download_update, state="disabled", style="Accent.TButton")
        self.install_update_button.pack(anchor="w", pady=(8, 0))
        self.auto_update_var = tk.BooleanVar(value=self.settings.get("auto_update", True))
        ttk.Checkbutton(updates, text=tr(self.lang, "Beim Start automatisch nach Updates suchen", "Automatically check for updates at startup"), variable=self.auto_update_var, command=self.save_update_settings).pack(anchor="w", pady=(4, 8))
        update_description = ttk.Label(updates, text=tr(self.lang, "LifeTools lädt ein Update nur nach deiner Bestätigung. Die Setup-Datei aktualisiert die Programmdateien; persönliche Daten bleiben im separaten Datenordner.", "LifeTools downloads an update only after you confirm. Setup updates program files; personal data stays in its separate data folder."), style="CardSub.TLabel", wraplength=820)
        update_description.pack(anchor="w"); self.responsive_wrap(updates, update_description)
        ttk.Label(updates, text=tr(self.lang, "Änderungen in der neuesten Version", "What's new in the latest version"), style="CardTitle.TLabel").pack(anchor="w", pady=(14, 6))
        notes_frame = ttk.Frame(updates, style="Card.TFrame"); notes_frame.pack(fill="x")
        self.release_notes = tk.Text(notes_frame, height=6, wrap="word", relief="flat", bd=0, padx=10, pady=8, font=("Segoe UI", 10), background=self.card_bg, foreground=self.text_fg, insertbackground=self.text_fg, selectbackground=self.accent)
        notes_scroll = ttk.Scrollbar(notes_frame, orient="vertical", command=self.release_notes.yview)
        self.release_notes.configure(yscrollcommand=notes_scroll.set)
        self.release_notes.pack(side="left", fill="both", expand=True); notes_scroll.pack(side="right", fill="y")
        self.set_release_notes(tr(self.lang, "Die Versionshinweise werden nach der Update-Prüfung hier angezeigt.", "Release notes will appear here after checking for updates."))

        storage = self.rounded_panel(page, padding=18, pady=0)
        ttk.Label(storage, text=tr(self.lang, "Datenspeicherort", "Data storage"), style="CardTitle.TLabel").pack(anchor="w")
        storage_description = ttk.Label(storage, text=tr(self.lang, "Ausgaben, Einstellungen und der verschlüsselte Notfallordner bleiben in diesem Ordner auf deinem PC:", "Expenses, settings, and the encrypted emergency vault stay in this folder on your PC:"), style="CardSub.TLabel", wraplength=820)
        storage_description.pack(anchor="w", pady=(6, 4)); self.responsive_wrap(storage, storage_description)
        storage_path = ttk.Label(storage, text=str(self.base), style="CardTitle.TLabel", wraplength=820)
        storage_path.pack(anchor="w", pady=(2, 10)); self.responsive_wrap(storage, storage_path)
        row = ttk.Frame(storage, style="Card.TFrame"); row.pack(fill="x")
        self.round_button(row, text=tr(self.lang, "Datenordner öffnen", "Open data folder"), command=self.open_data_folder).pack(side="left")
        row_description=ttk.Label(storage, text=tr(self.lang, "Programm-Updates löschen oder verschieben diesen Ordner nicht.", "Program updates do not delete or move this folder."), style="CardSub.TLabel", wraplength=600)
        row_description.pack(anchor="w", fill="x", pady=(8, 0)); self.responsive_wrap(storage, row_description)

    def save_display_name(self):
        name = "".join(char for char in self.display_name_var.get() if char.isprintable()).strip()[:40]
        self.display_name_var.set(name)
        self.settings["display_name"] = name
        self.save_settings()
        self.refresh_greeting()
        if hasattr(self, "name_status"):
            self.name_status.configure(text=tr(self.lang, "Name gespeichert – die Begrüßung ist aktualisiert.", "Name saved — your greeting has been updated."))

    def set_release_notes(self, text):
        if not hasattr(self, "release_notes"):
            return
        self.release_notes.configure(state="normal")
        self.release_notes.delete("1.0", "end")
        self.release_notes.insert("1.0", text)
        self.release_notes.configure(state="disabled")

    def save_update_settings(self):
        self.settings["auto_update"] = bool(self.auto_update_var.get())
        self.save_settings()

    def open_data_folder(self):
        try:
            self.base.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(self.base))
            else:
                webbrowser.open(self.base.as_uri())
        except Exception as exc:
            messagebox.showerror(APP, tr(self.lang, f"Datenordner konnte nicht geöffnet werden: {exc}", f"Could not open the data folder: {exc}"))

    @staticmethod
    def version_tuple(version):
        parts = re.findall(r"\d+", str(version))[:4]
        return tuple(int(part) for part in parts)

    def check_updates(self, automatic=True):
        if automatic and not self.settings.get("auto_update", True):
            return
        if self.update_check_in_progress:
            return
        self.update_check_in_progress = True
        if hasattr(self, "update_status"):
            self.update_status.configure(text=tr(self.lang, "Suche nach Updates auf GitHub …", "Checking GitHub for updates …"))

        def worker():
            try:
                req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest", headers={"User-Agent": f"LifeTools/{VERSION}", "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=15) as response:
                    release = json.loads(response.read().decode("utf-8"))
                latest = release.get("tag_name", "").lstrip("vV")
                if not latest or not self.version_tuple(latest):
                    raise ValueError("GitHub hat keine gültige Versionsnummer geliefert.")
                if self.version_tuple(latest) > self.version_tuple(VERSION):
                    self.post_to_ui(self.show_update_available, release)
                else:
                    self.post_to_ui(self.show_up_to_date, release)
            except Exception as exc:
                self.post_to_ui(self.show_update_error, str(exc))
            finally:
                self.update_check_in_progress = False

        threading.Thread(target=worker, daemon=True).start()

    def show_update_available(self, release):
        self.latest_release = release
        version = release.get("tag_name", "").lstrip("vV")
        self.update_status.configure(text=tr(self.lang, f"Neue Version {version} ist verfügbar (installiert: {VERSION}). Lies die Änderungen unten.", f"Version {version} is available (installed: {VERSION}). Review the changes below."))
        notes = (release.get("body") or "").strip()
        if not notes:
            notes = tr(self.lang, "Für diese Version wurden noch keine Änderungshinweise veröffentlicht. Öffne die Release-Seite für weitere Informationen.", "No release notes have been published for this version yet. Open the release page for details.")
        self.set_release_notes(notes)
        self.install_update_button.configure(state="normal")
        self.status.configure(text=tr(self.lang, f"● Update {version} verfügbar · Einstellungen öffnen", f"● Update {version} available · open Settings"))

    def show_up_to_date(self, release):
        self.latest_release = release
        latest = release.get("tag_name", "").lstrip("vV")
        self.update_status.configure(text=tr(self.lang, f"Du verwendest LifeTools {VERSION}; die neueste Version ist {latest}.", f"You're using LifeTools {VERSION}; the latest version is {latest}."))
        notes = (release.get("body") or "").strip() or tr(self.lang, "Keine Änderungshinweise verfügbar.", "No release notes available.")
        self.set_release_notes(notes)
        self.install_update_button.configure(state="disabled")
        self.status.configure(text=tr(self.lang, "● LifeTools ist aktuell", "● LifeTools is up to date"))

    def show_update_error(self, error):
        self.update_status.configure(text=tr(self.lang, "Update-Prüfung nicht möglich. Prüfe deine Internetverbindung und versuche es erneut.", "Couldn't check for updates. Check your internet connection and try again."))
        self.set_release_notes(tr(self.lang, f"Fehlerdetails: {error}", f"Error details: {error}"))
        self.status.configure(text=tr(self.lang, "● Offline nutzbar · Update-Prüfung fehlgeschlagen", "● Works offline · update check failed"))

    def open_release_page(self):
        url = (self.latest_release or {}).get("html_url", f"https://github.com/{REPO}/releases")
        webbrowser.open(url)

    def download_update(self):
        release = self.latest_release
        if not release:
            return
        asset = next((item for item in release.get("assets", []) if item.get("name") == "LifeTools-Setup.exe"), None)
        if not asset:
            messagebox.showerror(APP, tr(self.lang, "Der Release enthält keinen LifeTools-Installer.", "This release does not contain the LifeTools installer."))
            return
        url = asset.get("browser_download_url", "")
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "github.com":
            messagebox.showerror(APP, tr(self.lang, "Der Download-Link ist ungültig.", "The download link is not valid."))
            return
        self.install_update_button.configure(state="disabled")
        self.update_status.configure(text=tr(self.lang, "Lade Installer sicher von GitHub herunter …", "Downloading the installer securely from GitHub …"))

        def worker():
            temp_path = None
            try:
                digest = asset.get("digest", "")
                if not digest.startswith("sha256:") or len(digest.split(":", 1)[1]) != 64:
                    raise ValueError("GitHub hat keine SHA-256-Prüfsumme für den Installer geliefert.")
                local_root = Path(os.getenv("LOCALAPPDATA", tempfile.gettempdir())) / APP / "Updates"
                local_root.mkdir(parents=True, exist_ok=True)
                safe_version = re.sub(r"[^0-9A-Za-z.-]", "_", release.get("tag_name", "latest"))
                target = local_root / f"LifeTools-Setup-{safe_version}.exe"
                temp_path = target.with_suffix(".download")
                hasher = hashlib.sha256()
                request = urllib.request.Request(url, headers={"User-Agent": f"LifeTools/{VERSION}"})
                with urllib.request.urlopen(request, timeout=60) as response, temp_path.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        hasher.update(chunk)
                expected = digest.split(":", 1)[1].lower()
                if hasher.hexdigest().lower() != expected:
                    raise ValueError("Die SHA-256-Prüfung ist fehlgeschlagen; der Installer wurde nicht gestartet.")
                os.replace(temp_path, target)
                self.post_to_ui(self.update_download_ready, target)
            except Exception as exc:
                if temp_path and temp_path.exists():
                    try: temp_path.unlink()
                    except OSError: pass
                self.post_to_ui(self.update_download_failed, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def update_download_failed(self, error):
        self.install_update_button.configure(state="normal")
        self.update_status.configure(text=tr(self.lang, "Der Update-Download ist fehlgeschlagen.", "The update download failed."))
        messagebox.showerror(APP, tr(self.lang, f"Das Update konnte nicht sicher heruntergeladen werden: {error}", f"The update could not be downloaded safely: {error}"))

    def update_download_ready(self, installer):
        version = (self.latest_release or {}).get("tag_name", "").lstrip("vV")
        confirmed = messagebox.askyesno(APP, tr(self.lang, f"Version {version} wurde heruntergeladen und geprüft. LifeTools wird geschlossen und aktualisiert. Deine Daten im Ordner {self.base} bleiben erhalten. Jetzt installieren?", f"Version {version} was downloaded and verified. LifeTools will close and update. Your data in {self.base} will be kept. Install now?"))
        if not confirmed:
            self.install_update_button.configure(state="normal")
            self.update_status.configure(text=tr(self.lang, "Update heruntergeladen. Du kannst die Installation später erneut starten.", "Update downloaded. You can start installation later."))
            return
        try:
            subprocess.Popen([str(installer)], close_fds=True)
            self.quit_app()
        except Exception as exc:
            self.install_update_button.configure(state="normal")
            messagebox.showerror(APP, tr(self.lang, f"Der Installer konnte nicht gestartet werden: {exc}", f"The installer could not be started: {exc}"))


if __name__ == "__main__":
    app=LifeTools()
    if app.winfo_exists():app.mainloop()
