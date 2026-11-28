# LifeTools

LifeTools is a small Windows desktop app for everyday tasks. The application is designed to run without administrator rights and stores its data in the current user's AppData folder. Most functions work offline; internet access is used only to check GitHub for a newer release.

The interface uses a modern, rounded Windows 11-inspired theme and follows the current Windows light/dark app preference at startup.

## First version

- Break and water reminders while the app is running
- Local expense tracker (SQLite)
- Password-derived encryption for the emergency vault (Fernet/AES; PBKDF2-HMAC-SHA256, 600,000 iterations)
- File and folder-name search
- Duplicate detection by file size and SHA-256; never deletes files
- Downloads organizer with preview and explicit confirmation before moving; never deletes files
- First-run language choice (German/English) and per-user setup
- In-app settings page with automatic/manual update checks, version comparison, and release notes
- Verified GitHub installer download and user-confirmed in-place update
- Dedicated data folder shown in Settings; program updates leave it untouched

**Limitations:** This build installs only for the current Windows user. Installing for every user normally requires administrator privileges and is intentionally not offered. Reminders only work while the app is open. The vault password cannot be reset; keep a secure backup of it. The expense database itself is local but not encrypted.

## Build on Windows

GitHub Actions builds the app and publishes only the per-user `LifeTools-Setup.exe` on each version tag. GitHub's automatic source-code ZIP remains available from the release page. The installer uses Inno Setup with `PrivilegesRequired=lowest` and installs under the current user's Local AppData. It adds a LifeTools shortcut to the current user's Windows Start Menu and offers a desktop shortcut, selected by default but still optional. To build locally, install Python 3.11+, then run:

```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --name LifeTools --collect-all cryptography --collect-all sv_ttk lifetools.py
```

## Data location

`%APPDATA%\LifeTools\` (settings, expense database, encrypted emergency-vault file). The installer is kept separately under `%LOCALAPPDATA%\Programs\LifeTools\`; updating program files does not delete the data folder.
