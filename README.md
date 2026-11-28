# LifeTools

LifeTools is a small Windows desktop app for everyday tasks. The application is designed to run without administrator rights and stores its data in the current user's AppData folder. Most functions work offline; internet access is used only to check GitHub for a newer release.

The interface uses a modern Windows-inspired theme with a left navigation, scrollable pages, responsive forms, and a personal greeting that changes with the time of day. It follows the current Windows light/dark app preference at startup.

## First version

- Break and water reminders with native Windows notifications
- Optional system-tray background mode: closing the window keeps reminders running until LifeTools is exited from the tray menu or Windows signs out
- Optional first-name greeting on the home page (morning, afternoon, evening, or night)
- Feedback page with a Manus invitation link and categories for bug reports, ideas, and other feedback
- Feedback opens a user-reviewed email draft to `jaidenpascal@outlook.com`; LifeTools never sends it automatically. Manus controls invitation eligibility and credit terms.
- Local expense tracker (SQLite)
- Password-derived encryption for the emergency vault (Fernet/AES; PBKDF2-HMAC-SHA256, 600,000 iterations)
- File and folder-name search
- Duplicate detection by file size and SHA-256; never deletes files
- Downloads organizer with preview and explicit confirmation before moving; never deletes files
- First-run language choice (German/English) and per-user setup
- In-app settings page with automatic/manual update checks, version comparison, and release notes
- Verified GitHub installer download and user-confirmed in-place update
- Dedicated data folder shown in Settings; program updates leave it untouched

**Limitations:** This build installs only for the current Windows user. Installing for every user normally requires administrator privileges and is intentionally not offered. Background reminders require LifeTools to remain running; they stop after choosing **Exit** from the tray menu, shutting down, or signing out of Windows. If background mode is disabled in Settings, closing the window exits the app. Windows notification display also follows the user's Windows notification settings. The vault password cannot be reset; keep a secure backup of it. The expense database itself is local but not encrypted.

## Build on Windows

GitHub Actions builds the app and publishes only the per-user `LifeTools-Setup.exe` on each version tag. GitHub's automatic source-code ZIP remains available from the release page. The installer uses Inno Setup with `PrivilegesRequired=lowest` and installs under the current user's Local AppData. It adds a LifeTools shortcut to the current user's Windows Start Menu and offers a desktop shortcut, selected by default but still optional. To build locally on Windows, install Python 3.11+, then run:

```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --name LifeTools --icon assets/lifetools.ico --add-data "assets;assets" --collect-all cryptography --collect-all sv_ttk --collect-all windows_toasts --collect-all pystray --collect-all PIL lifetools.py
```

## Data location

`%APPDATA%\LifeTools\` (settings, expense database, encrypted emergency-vault file). The installer is kept separately under `%LOCALAPPDATA%\Programs\LifeTools\`; updating program files does not delete the data folder.
