"""LifeTools: kleine Offline-Alltagshelfer für Windows."""
from __future__ import annotations
import os, sys, json, sqlite3, hashlib, shutil, threading, time, webbrowser, urllib.request
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

APP = "LifeTools"
VERSION = "0.2.1"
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
        ttk.Button(win, text="Starten / Continue", command=done, style="Accent.TButton").pack(pady=23)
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
        self.home_tab = ttk.Frame(self.tabs); self.rem_tab = ttk.Frame(self.tabs); self.exp_tab = ttk.Frame(self.tabs); self.safe_tab = ttk.Frame(self.tabs); self.file_tab = ttk.Frame(self.tabs)
        for frame, title in [(self.home_tab, tr(self.lang,"Übersicht","Home")), (self.rem_tab,tr(self.lang,"Erinnerungen","Reminders")), (self.exp_tab,tr(self.lang,"Ausgaben","Expenses")), (self.safe_tab,tr(self.lang,"Notfallordner","Emergency vault")), (self.file_tab,tr(self.lang,"Dateiwerkzeuge","File tools"))]: self.tabs.add(frame,text=title)
        self.build_home(); self.build_reminders(); self.build_expenses(); self.build_vault(); self.build_files()

    def card(self, parent, title, detail):
        f=ttk.Frame(parent, style="Card.TFrame", padding=16); f.pack(fill="x", padx=8, pady=7)
        ttk.Label(f,text=title,style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(f,text=detail,style="CardSub.TLabel",wraplength=840).pack(anchor="w",pady=(7,0))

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
        ttk.Button(f,text=tr(self.lang,"Einstellungen speichern","Save settings"),command=self.save_reminders,style="Accent.TButton").pack(anchor="w")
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
        ttk.Button(form,text=tr(self.lang,"Hinzufügen","Add"),command=self.add_expense,style="Accent.TButton").grid(row=0,column=4,padx=6,pady=15)
        self.exp_tree=ttk.Treeview(f,columns=("date","amount","category","note"),show="headings",height=14)
        for col,text,w in [("date","Datum",100),("amount","Betrag",100),("category","Kategorie",150),("note","Notiz",380)]: self.exp_tree.heading(col,text=text);self.exp_tree.column(col,width=w)
        self.exp_tree.pack(fill="both",expand=True,pady=10)
        self.total_lbl=ttk.Label(f,text="",font=("Segoe UI",11,"bold"));self.total_lbl.pack(anchor="e")
        ttk.Button(f,text=tr(self.lang,"Ausgewählten Eintrag löschen","Delete selected entry"),command=self.delete_expense).pack(anchor="e",pady=6)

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
        ttk.Button(f,text=tr(self.lang,"Notfallordner öffnen / entsperren","Open / unlock vault"),command=self.open_vault,style="Accent.TButton").pack(anchor="w",pady=4)
        self.vault_text=tk.Text(f,height=17,wrap="word",font=("Segoe UI",10),state="disabled",relief="solid",bd=1)
        self.vault_text.pack(fill="both",expand=True,pady=12)
        ttk.Button(f,text=tr(self.lang,"Verschlüsselt speichern","Save encrypted"),command=self.save_vault).pack(anchor="e")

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
        ttk.Button(f,text=tr(self.lang,"Ordner wählen & suchen","Choose folder & search"),command=self.search_files).grid(row=0,column=2,padx=4)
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
        ttk.Button(f,text=tr(self.lang,"Ordner durchsuchen","Scan folder"),command=self.find_duplicates).pack(anchor="w",pady=8)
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
        ttk.Button(bar,text=tr(self.lang,"Ordner wählen","Choose folder"),command=self.choose_download_folder).pack(side="left",padx=4)
        ttk.Button(bar,text=tr(self.lang,"Vorschau erstellen","Create preview"),command=self.preview_downloads).pack(side="left")
        self.dl_list=ttk.Treeview(f,columns=("source","target"),show="headings",height=13);self.dl_list.heading("source",text=tr(self.lang,"Datei","File"));self.dl_list.heading("target",text=tr(self.lang,"Zielordner","Destination"));self.dl_list.column("source",width=450);self.dl_list.column("target",width=220);self.dl_list.pack(fill="both",expand=True,pady=8)
        ttk.Button(f,text=tr(self.lang,"Alle angezeigten Dateien verschieben","Move all listed files"),command=self.move_downloads,style="Accent.TButton").pack(anchor="e")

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

    def check_updates(self):
        def worker():
            try:
                req=urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",headers={"User-Agent":"LifeTools-Updater"})
                with urllib.request.urlopen(req,timeout=3) as response:data=json.loads(response.read().decode())
                latest=data.get("tag_name","").lstrip("v")
                if latest and latest!=VERSION:
                    self.after(0,lambda:self.offer_update(latest,data.get("html_url","https://github.com/"+REPO+"/releases")))
            except Exception:pass
        threading.Thread(target=worker,daemon=True).start()

    def offer_update(self,version,url):
        if messagebox.askyesno(APP,tr(self.lang,f"Version {version} ist verfügbar. Release-Seite öffnen?","Version {version} is available. Open release page?")):webbrowser.open(url)


if __name__ == "__main__":
    app=LifeTools()
    if app.winfo_exists():app.mainloop()
