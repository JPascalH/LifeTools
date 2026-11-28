"""LifeTools: kleine Offline-Alltagshelfer für Windows."""
from __future__ import annotations
import os, sys, json, sqlite3, hashlib, shutil, threading, time, webbrowser, urllib.request, urllib.parse, subprocess, tempfile, re
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog

APP = "LifeTools"
VERSION = "0.3.0"
REPO = "JPascalH/LifeTools"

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
        self.button_font = tkfont.Font(master=parent, family="Segoe UI", size=10, weight="bold" if accent else "normal")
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
        self.geometry("1000x720")
        self.minsize(840, 620)
        self.base = data_dir()
        self.config_path = self.base / "settings.json"
        self.settings = self.load_settings()
        self.lang = self.settings.get("language", "Deutsch")
        self.emergency = None
        self.latest_release = None
        self.update_check_in_progress = False
        self.configure_style()
        if not self.settings.get("setup_complete"):
            if not self.first_run_setup():
                self.destroy(); return
        self.build_ui()
        self.init_db()
        self.after(1200, self.reminder_tick)
        self.after(2500, self.check_updates)

    def load_settings(self):
        try: return json.loads(self.config_path.read_text(encoding="utf-8"))
        except Exception: return {}

    def save_settings(self):
        self.config_path.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")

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
        style.configure("Card.TFrame", background=self.card_bg)
        style.configure("TLabel", background=self.app_bg, foreground=self.text_fg, font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI Variable Display", 25, "bold"), foreground=self.title_fg)
        style.configure("Sub.TLabel", foreground=self.muted_fg, font=("Segoe UI", 10))
        style.configure("Status.TLabel", foreground=self.accent, font=("Segoe UI", 9, "bold"))
        style.configure("CardTitle.TLabel", background=self.card_bg, foreground=self.title_fg, font=("Segoe UI Variable Text", 12, "bold"))
        style.configure("CardSub.TLabel", background=self.card_bg, foreground=self.muted_fg, font=("Segoe UI", 10))
        style.configure("TButton", padding=(14, 9), font=("Segoe UI", 10))
        style.configure("Accent.TButton", background=self.accent, foreground="#111111" if self.dark_mode else "#ffffff", padding=(16, 10), font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton", background=[("active", "#83d8ff" if self.dark_mode else "#106ebe")])
        style.configure("Treeview", rowheight=32, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=self.app_bg, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(17, 11), font=("Segoe UI", 10))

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
        header = ttk.Frame(self); header.pack(fill="x", padx=24, pady=(20, 12))
        left = ttk.Frame(header); left.pack(side="left")
        ttk.Label(left, text="LifeTools", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left, text=tr(self.lang, "Deine kleinen Helfer für den Alltag", "Small helpers for everyday life"), style="Sub.TLabel").pack(anchor="w")
        self.status = ttk.Label(header, text=tr(self.lang, "● Offline nutzbar · Update-Prüfung beim Start", "● Works offline · checks for updates at startup"), style="Status.TLabel")
        self.status.pack(side="right", anchor="e")
        self.tabs = ttk.Notebook(self); self.tabs.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        self.home_tab = ttk.Frame(self.tabs); self.rem_tab = ttk.Frame(self.tabs); self.exp_tab = ttk.Frame(self.tabs); self.safe_tab = ttk.Frame(self.tabs); self.file_tab = ttk.Frame(self.tabs); self.settings_tab = ttk.Frame(self.tabs)
        for frame, title in [(self.home_tab, tr(self.lang,"Übersicht","Home")), (self.rem_tab,tr(self.lang,"Erinnerungen","Reminders")), (self.exp_tab,tr(self.lang,"Ausgaben","Expenses")), (self.safe_tab,tr(self.lang,"Notfallordner","Emergency vault")), (self.file_tab,tr(self.lang,"Dateiwerkzeuge","File tools")), (self.settings_tab,tr(self.lang,"Einstellungen","Settings"))]: self.tabs.add(frame,text=title)
        self.build_home(); self.build_reminders(); self.build_expenses(); self.build_vault(); self.build_files(); self.build_settings()

    def card(self, parent, title, detail):
        canvas = tk.Canvas(parent, height=104, bg=self.app_bg, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="x", padx=8, pady=6)
        f = ttk.Frame(canvas, style="Card.TFrame", padding=10)
        ttk.Label(f, text=title, style="CardTitle.TLabel").pack(anchor="w")
        detail_label = ttk.Label(f, text=detail, style="CardSub.TLabel", wraplength=840)
        detail_label.pack(anchor="w", pady=(7, 0))
        window = canvas.create_window(16, 12, window=f, anchor="nw")
        def resize(event):
            canvas.delete("card_shape")
            draw_rounded_rectangle(canvas, 2, 2, max(4, event.width - 2), max(4, event.height - 2), 17, self.card_bg, outline="#3d3d3d" if self.dark_mode else "#e5eaf0", tag="card_shape")
            canvas.coords(window, 16, 12)
            canvas.itemconfigure(window, width=max(20, event.width - 32), height=max(20, event.height - 24))
            detail_label.configure(wraplength=max(200, event.width - 72))
            canvas.tag_raise(window)
        canvas.bind("<Configure>", resize)

    def round_button(self, parent, text, command=None, accent=False, state="normal", style=""):
        return RoundedButton(parent, self, text, command=command, accent=accent or style == "Accent.TButton", state=state)

    def rounded_panel(self, parent, padding=18, pady=8):
        canvas = tk.Canvas(parent, height=110, bg=self.app_bg, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="x", pady=pady)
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

    def build_home(self):
        ttk.Label(self.home_tab,text=tr(self.lang,"Willkommen!","Welcome!"),style="Title.TLabel").pack(anchor="w",padx=16,pady=(18,8))
        self.card(self.home_tab,tr(self.lang,"Pausen & Trinken","Breaks & hydration"),tr(self.lang,"Stelle Intervalle ein und erhalte Erinnerungen, solange LifeTools geöffnet ist.","Set intervals and receive reminders while LifeTools is open."))
        self.card(self.home_tab,tr(self.lang,"Ausgaben im Blick","Track expenses"),tr(self.lang,"Trage Ausgaben lokal ein und behalte die Monatssumme im Blick.","Log expenses locally and keep an eye on the monthly total."))
        self.card(self.home_tab,tr(self.lang,"Privater Notfallordner","Private emergency vault"),tr(self.lang,"Notfallinformationen werden passwortbasiert verschlüsselt auf diesem Gerät gespeichert.","Emergency information is password-encrypted and stored on this device."))
        self.card(self.home_tab,tr(self.lang,"Dateien sicher verwalten","Manage files safely"),tr(self.lang,"Suche Dateien, finde Duplikate und prüfe Downloads vor dem Verschieben. Es wird nichts automatisch gelöscht.","Search files, find duplicates, and preview downloads before moving. Nothing is deleted automatically."))
        ttk.Label(self.home_tab,text=tr(self.lang,"Deine Daten bleiben auf diesem PC. Internet wird nur für die optionale Update-Prüfung verwendet.","Your data stays on this PC. Internet is used only for the optional update check."),style="Sub.TLabel",wraplength=780).pack(anchor="w",padx=16,pady=16)

    def build_reminders(self):
        f=ttk.Frame(self.rem_tab,padding=20); f.pack(fill="both",expand=True)
        ttk.Label(f,text=tr(self.lang,"Pausen- und Trink-Erinnerung","Break and water reminders"),style="Title.TLabel").pack(anchor="w",pady=(0,12))
        self.break_on=tk.BooleanVar(value=self.settings.get("break_on",False)); self.water_on=tk.BooleanVar(value=self.settings.get("water_on",False))
        self.break_min=tk.StringVar(value=str(self.settings.get("break_minutes",60))); self.water_min=tk.StringVar(value=str(self.settings.get("water_minutes",45)))
        ttk.Checkbutton(f,text=tr(self.lang,"Pausenerinnerung aktivieren","Enable break reminders"),variable=self.break_on).pack(anchor="w",pady=6)
        ttk.Label(f,text=tr(self.lang,"Intervall in Minuten","Interval in minutes")).pack(anchor="w"); ttk.Entry(f,textvariable=self.break_min,width=12).pack(anchor="w",pady=(3,12))
        ttk.Checkbutton(f,text=tr(self.lang,"Trink-Erinnerung aktivieren","Enable water reminders"),variable=self.water_on).pack(anchor="w",pady=6)
        ttk.Label(f,text=tr(self.lang,"Intervall in Minuten","Interval in minutes")).pack(anchor="w"); ttk.Entry(f,textvariable=self.water_min,width=12).pack(anchor="w",pady=(3,14))
        self.round_button(f,text=tr(self.lang,"Einstellungen speichern","Save settings"),command=self.save_reminders,style="Accent.TButton").pack(anchor="w")
        ttk.Label(f,text=tr(self.lang,"Hinweis: Erinnerungen erscheinen, wenn die App geöffnet ist.","Note: reminders appear while the app is open."),style="Sub.TLabel").pack(anchor="w",pady=12)

    def save_reminders(self):
        try:
            b,w=int(self.break_min.get()),int(self.water_min.get())
            if not (1<=b<=1440 and 1<=w<=1440): raise ValueError
        except ValueError:
            messagebox.showerror(APP,tr(self.lang,"Bitte Intervalle zwischen 1 und 1440 Minuten eingeben.","Enter intervals from 1 to 1440 minutes.")); return
        self.settings.update({"break_on":self.break_on.get(),"water_on":self.water_on.get(),"break_minutes":b,"water_minutes":w,"break_last":time.time(),"water_last":time.time()}); self.save_settings()
        messagebox.showinfo(APP,tr(self.lang,"Erinnerungen gespeichert.","Reminder settings saved."))

    def reminder_tick(self):
        now=time.time(); changed=False
        for kind,enabled_key,mins_key,last_key,title,msg in [
            ("break","break_on","break_minutes","break_last",tr(self.lang,"Zeit für eine Pause","Break time"),tr(self.lang,"Mach eine kurze Pause und bewege dich etwas.","Take a short break and move around.")),
            ("water","water_on","water_minutes","water_last",tr(self.lang,"Trink-Erinnerung","Water reminder"),tr(self.lang,"Zeit für ein Glas Wasser.","Time for a glass of water."))]:
            if self.settings.get(enabled_key) and now-float(self.settings.get(last_key,now))>=int(self.settings.get(mins_key,60))*60:
                self.settings[last_key]=now; changed=True; self.after(0,lambda t=title,m=msg:messagebox.showinfo(t,m))
        if changed:self.save_settings()
        if self.winfo_exists():self.after(60000,self.reminder_tick)

    def init_db(self):
        self.db=sqlite3.connect(self.base/"expenses.sqlite3")
        self.db.execute("CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, date TEXT NOT NULL, amount REAL NOT NULL, category TEXT, note TEXT)"); self.db.commit(); self.refresh_expenses()

    def build_expenses(self):
        f=ttk.Frame(self.exp_tab,padding=18); f.pack(fill="both",expand=True)
        ttk.Label(f,text=tr(self.lang,"Ausgaben-Tracker","Expense tracker"),style="Title.TLabel").pack(anchor="w",pady=(0,10))
        form=ttk.Frame(f);form.pack(fill="x",pady=4)
        self.amount=tk.StringVar();self.category=tk.StringVar(value=tr(self.lang,"Lebensmittel","Groceries"));self.note=tk.StringVar();self.expdate=tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        labels=[("Betrag (€)",self.amount,12),(tr(self.lang,"Kategorie","Category"),self.category,20),(tr(self.lang,"Notiz","Note"),self.note,32),("Datum (YYYY-MM-DD)",self.expdate,14)]
        for i,(label,var,width) in enumerate(labels):
            box=ttk.Frame(form);box.grid(row=0,column=i,padx=4,sticky="w");ttk.Label(box,text=label).pack(anchor="w");ttk.Entry(box,textvariable=var,width=width).pack()
        self.round_button(form,text=tr(self.lang,"Hinzufügen","Add"),command=self.add_expense,style="Accent.TButton").grid(row=0,column=4,padx=6,pady=15)
        self.exp_tree=ttk.Treeview(f,columns=("date","amount","category","note"),show="headings",height=14)
        for col,text,w in [("date","Datum",100),("amount","Betrag",100),("category","Kategorie",150),("note","Notiz",380)]: self.exp_tree.heading(col,text=text);self.exp_tree.column(col,width=w)
        self.exp_tree.pack(fill="both",expand=True,pady=10)
        self.total_lbl=ttk.Label(f,text="",font=("Segoe UI",11,"bold"));self.total_lbl.pack(anchor="e")
        self.round_button(f,text=tr(self.lang,"Ausgewählten Eintrag löschen","Delete selected entry"),command=self.delete_expense).pack(anchor="e",pady=6)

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
        ttk.Label(f,text=tr(self.lang,"Die Angaben werden lokal verschlüsselt. Das Passwort kann nicht zurückgesetzt werden; ohne Passwort sind die Daten nicht wiederherstellbar.","Information is encrypted locally. The password cannot be reset; without it, the data cannot be recovered."),style="Sub.TLabel",wraplength=780).pack(anchor="w",pady=(0,12))
        self.round_button(f,text=tr(self.lang,"Notfallordner öffnen / entsperren","Open / unlock vault"),command=self.open_vault,style="Accent.TButton").pack(anchor="w",pady=4)
        self.vault_text=tk.Text(f,height=17,wrap="word",font=("Segoe UI",10),state="disabled",relief="solid",bd=1)
        self.vault_text.pack(fill="both",expand=True,pady=12)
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
        self.search_term=tk.StringVar();ttk.Entry(f,textvariable=self.search_term,width=34).grid(row=0,column=1,padx=6)
        self.round_button(f,text=tr(self.lang,"Ordner wählen & suchen","Choose folder & search"),command=self.search_files).grid(row=0,column=2,padx=4)
        self.search_results=tk.Listbox(f);self.search_results.grid(row=1,column=0,columnspan=3,sticky="nsew",pady=10)
        f.rowconfigure(1,weight=1);f.columnconfigure(1,weight=1)
        self.search_results.bind("<Double-1>",lambda e:self.open_selected_search())

    def search_files(self):
        root=filedialog.askdirectory(title=tr(self.lang,"Suchordner wählen","Choose search folder"))
        if not root:return
        term=self.search_term.get().casefold();self.search_results.delete(0,"end");count=0
        for base,dirs,files in os.walk(root):
            dirs[:]=[d for d in dirs if d not in {"$RECYCLE.BIN","System Volume Information"}]
            for name in files:
                if term in name.casefold():self.search_results.insert("end",str(Path(base)/name));count+=1
                if count>=2000:break
            if count>=2000:break
        self.search_results.insert("end",tr(self.lang,f"— {count} Treffer (max. 2.000) —",f"— {count} results (max 2,000) —"))

    def open_selected_search(self):
        sel=self.search_results.curselection()
        if not sel:return
        path=self.search_results.get(sel[0])
        if Path(path).exists():os.startfile(path) if sys.platform=="win32" else webbrowser.open(Path(path).as_uri())

    def build_duplicates(self,f):
        ttk.Label(f,text=tr(self.lang,"Finde Dateien mit identischem Inhalt. Es wird nichts gelöscht.","Find files with identical contents. Nothing is deleted."),style="Sub.TLabel").pack(anchor="w")
        self.round_button(f,text=tr(self.lang,"Ordner durchsuchen","Scan folder"),command=self.find_duplicates).pack(anchor="w",pady=8)
        self.dup_results=tk.Listbox(f);self.dup_results.pack(fill="both",expand=True,pady=4)

    def find_duplicates(self):
        root=filedialog.askdirectory(title=tr(self.lang,"Zu prüfenden Ordner wählen","Choose folder to scan"))
        if not root:return
        self.dup_results.delete(0,"end");sizes={};groups={};scanned=0
        try:
            for base,dirs,files in os.walk(root):
                for name in files:
                    p=Path(base)/name
                    try:sizes.setdefault(p.stat().st_size,[]).append(p)
                    except OSError:pass
            for size,paths in sizes.items():
                if len(paths)<2:continue
                for p in paths:
                    try:
                        h=hashlib.sha256()
                        with p.open("rb") as stream:
                            for chunk in iter(lambda:stream.read(1024*1024),b""):h.update(chunk)
                        groups.setdefault((size,h.hexdigest()),[]).append(p);scanned+=1
                    except OSError:pass
            dupes=0
            for paths in groups.values():
                if len(paths)>1:
                    self.dup_results.insert("end",f"{len(paths)} × {paths[0].name} ({paths[0].stat().st_size:,} bytes)")
                    for p in paths:self.dup_results.insert("end",f"    {p}")
                    dupes+=len(paths)-1
            self.dup_results.insert("end",tr(self.lang,f"— {dupes} mögliche Duplikate · geprüft: {scanned} —",f"— {dupes} possible duplicates · checked: {scanned} —"))
        except Exception as exc:messagebox.showerror(APP,str(exc))

    def build_downloads(self,f):
        ttk.Label(f,text=tr(self.lang,"Vorschau der Downloads. Dateien werden nur nach deiner Bestätigung verschoben.","Preview Downloads. Files move only after your confirmation."),style="Sub.TLabel",wraplength=760).pack(anchor="w")
        bar=ttk.Frame(f);bar.pack(fill="x",pady=8)
        self.dl_dir=tk.StringVar(value=str(Path.home()/"Downloads"));ttk.Entry(bar,textvariable=self.dl_dir).pack(side="left",fill="x",expand=True)
        self.round_button(bar,text=tr(self.lang,"Ordner wählen","Choose folder"),command=self.choose_download_folder).pack(side="left",padx=4)
        self.round_button(bar,text=tr(self.lang,"Vorschau erstellen","Create preview"),command=self.preview_downloads).pack(side="left")
        self.dl_list=ttk.Treeview(f,columns=("source","target"),show="headings",height=13);self.dl_list.heading("source",text=tr(self.lang,"Datei","File"));self.dl_list.heading("target",text=tr(self.lang,"Zielordner","Destination"));self.dl_list.column("source",width=450);self.dl_list.column("target",width=220);self.dl_list.pack(fill="both",expand=True,pady=8)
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

    def build_settings(self):
        page = ttk.Frame(self.settings_tab, padding=20); page.pack(fill="both", expand=True)
        ttk.Label(page, text=tr(self.lang, "Einstellungen", "Settings"), style="Title.TLabel").pack(anchor="w", pady=(0, 12))

        updates = self.rounded_panel(page, padding=18, pady=(0, 12))
        ttk.Label(updates, text=tr(self.lang, "Updates", "Updates"), style="CardTitle.TLabel").pack(anchor="w")
        self.current_version_label = ttk.Label(updates, text=tr(self.lang, f"Installierte Version: {VERSION}", f"Installed version: {VERSION}"), style="CardSub.TLabel")
        self.current_version_label.pack(anchor="w", pady=(6, 2))
        self.update_status = ttk.Label(updates, text=tr(self.lang, "Suche beim Start automatisch nach neuen Versionen.", "LifeTools checks for new versions at startup."), style="Sub.TLabel", wraplength=800)
        self.update_status.pack(anchor="w", pady=(4, 10))
        actions = ttk.Frame(updates, style="Card.TFrame"); actions.pack(fill="x", pady=(0, 6))
        self.check_update_button = self.round_button(actions, text=tr(self.lang, "Jetzt nach Updates suchen", "Check for updates now"), command=lambda: self.check_updates(automatic=False))
        self.check_update_button.pack(side="left", padx=(0, 8))
        self.install_update_button = self.round_button(actions, text=tr(self.lang, "Update herunterladen und installieren", "Download and install update"), command=self.download_update, state="disabled", style="Accent.TButton")
        self.install_update_button.pack(side="left", padx=(0, 8))
        self.round_button(actions, text=tr(self.lang, "Release-Seite öffnen", "Open release page"), command=self.open_release_page).pack(side="left")
        self.auto_update_var = tk.BooleanVar(value=self.settings.get("auto_update", True))
        ttk.Checkbutton(updates, text=tr(self.lang, "Beim Start automatisch nach Updates suchen", "Automatically check for updates at startup"), variable=self.auto_update_var, command=self.save_update_settings).pack(anchor="w", pady=(4, 8))
        ttk.Label(updates, text=tr(self.lang, "LifeTools lädt ein Update nur nach deiner Bestätigung. Die Setup-Datei aktualisiert die Programmdateien; persönliche Daten bleiben im separaten Datenordner.", "LifeTools downloads an update only after you confirm. Setup updates program files; personal data stays in its separate data folder."), style="CardSub.TLabel", wraplength=820).pack(anchor="w")
        ttk.Label(updates, text=tr(self.lang, "Änderungen in der neuesten Version", "What's new in the latest version"), style="CardTitle.TLabel").pack(anchor="w", pady=(14, 6))
        notes_frame = ttk.Frame(updates, style="Card.TFrame"); notes_frame.pack(fill="x")
        self.release_notes = tk.Text(notes_frame, height=6, wrap="word", relief="flat", bd=0, padx=10, pady=8, font=("Segoe UI", 10), background=self.card_bg, foreground=self.text_fg, insertbackground=self.text_fg, selectbackground=self.accent)
        notes_scroll = ttk.Scrollbar(notes_frame, orient="vertical", command=self.release_notes.yview)
        self.release_notes.configure(yscrollcommand=notes_scroll.set)
        self.release_notes.pack(side="left", fill="both", expand=True); notes_scroll.pack(side="right", fill="y")
        self.set_release_notes(tr(self.lang, "Die Versionshinweise werden nach der Update-Prüfung hier angezeigt.", "Release notes will appear here after checking for updates."))

        storage = self.rounded_panel(page, padding=18, pady=0)
        ttk.Label(storage, text=tr(self.lang, "Datenspeicherort", "Data storage"), style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(storage, text=tr(self.lang, "Ausgaben, Einstellungen und der verschlüsselte Notfallordner bleiben in diesem Ordner auf deinem PC:", "Expenses, settings, and the encrypted emergency vault stay in this folder on your PC:"), style="CardSub.TLabel", wraplength=820).pack(anchor="w", pady=(6, 4))
        ttk.Label(storage, text=str(self.base), style="CardTitle.TLabel", wraplength=820).pack(anchor="w", pady=(2, 10))
        row = ttk.Frame(storage, style="Card.TFrame"); row.pack(fill="x")
        self.round_button(row, text=tr(self.lang, "Datenordner öffnen", "Open data folder"), command=self.open_data_folder).pack(side="left")
        ttk.Label(row, text=tr(self.lang, "Programm-Updates löschen oder verschieben diesen Ordner nicht.", "Program updates do not delete or move this folder."), style="CardSub.TLabel", wraplength=600).pack(side="left", padx=12)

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
                    self.after(0, lambda result=release: self.show_update_available(result))
                else:
                    self.after(0, lambda result=release: self.show_up_to_date(result))
            except Exception as exc:
                self.after(0, lambda error=str(exc): self.show_update_error(error))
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
                self.after(0, lambda path=target: self.update_download_ready(path))
            except Exception as exc:
                if temp_path and temp_path.exists():
                    try: temp_path.unlink()
                    except OSError: pass
                self.after(0, lambda error=str(exc): self.update_download_failed(error))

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
            if hasattr(self, "db"):
                self.db.close()
            self.destroy()
        except Exception as exc:
            self.install_update_button.configure(state="normal")
            messagebox.showerror(APP, tr(self.lang, f"Der Installer konnte nicht gestartet werden: {exc}", f"The installer could not be started: {exc}"))


if __name__ == "__main__":
    app=LifeTools()
    if app.winfo_exists():app.mainloop()
