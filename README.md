# LifeTools

LifeTools is a Windows desktop app for everyday tasks. It runs without administrator rights and stores its data in the current user's AppData folder. Most features work offline; internet access is used only for the optional GitHub update check and links the user opens.

The Windows-inspired interface has a left navigation, scrollable responsive pages, a personal greeting, and a smooth animated full-screen toggle (F11 or the button in the header). It follows the Windows light/dark app preference at startup.

## Features

- Break and water reminders with clickable confirmation, a single follow-up after 10 minutes without response, and a snooze option
- Water confirmations record the entered milliliters locally and show the daily total
- Optional system-tray background mode: closing the window keeps reminders running until LifeTools is exited from the tray menu or Windows signs out
- Optional first-name greeting that changes by time of day
- Feedback page with the user's Manus invitation link and feedback categories; feedback opens a user-reviewed email draft to `jaidenpascal@outlook.com` and is never sent automatically
- Local expense tracker for income and expenses, with signed amounts, monthly net balance, a cumulative balance line chart, and month selection for historical review
- Password-protected emergency vault for website/app name, URL or application path, username/email, password, emergency notes, and per-entry notes
- Vault contents are encrypted locally using Fernet/AES with PBKDF2-HMAC-SHA256 (600,000 iterations); legacy encrypted free-text notes are preserved and migrated on unlock
- Vault passwords are hidden by default, can be revealed on demand, and the vault locks when the app is minimized to the tray or exits
- File and folder-name search and duplicate detection by file size and SHA-256
- Selected search and duplicate files can be opened or moved to the Recycle Bin after an explicit confirmation; no permanent deletion is performed by these actions
- Downloads organizer with preview and explicit confirmation before moving files
- First-run language choice (German/English) and per-user setup
- Settings for updates, local data folder, background mode, and personalized greeting
- Verified GitHub installer download and user-confirmed in-place update that leaves personal data untouched

## Limitations and safety

This build installs only for the current Windows user. Installing for every user normally requires administrator privileges and is intentionally not offered. Background reminders require LifeTools to remain running; they stop after choosing **Exit** from the tray menu, shutting down, or signing out of Windows. Windows notifications and their sounds follow the user's Windows notification and volume settings. LifeTools does not change system volume or bypass mute.

This release is Windows-only. Android APK and macOS/iOS versions are not included yet and require separate platform builds from a cross-platform port. An APK is for Android; iPhone requires a separate iOS app.

The vault password cannot be reset; without it, the encrypted vault cannot be recovered. Keep a secure backup of the master password and the encrypted data file. The vault does not automatically fill credentials into websites or apps; opening a saved link or application is an explicit user action. The expense database and ordinary settings are stored locally but are not encrypted. Sending files to the Recycle Bin is reversible when supported by Windows, but still requires the user's confirmation.

## Build on Windows

GitHub Actions builds the app and publishes only the per-user `LifeTools-Setup.exe` on each version tag. GitHub's automatic source-code ZIP and TAR archives remain available from the release page. The installer uses Inno Setup with `PrivilegesRequired=lowest` and installs under the current user's Local AppData. It adds a LifeTools shortcut to the current user's Windows Start Menu and offers a desktop shortcut, selected by default but still optional.

To build locally on Windows, install Python 3.11+, then run:

```powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --name LifeTools --icon assets/lifetools.ico --add-data "assets;assets" --collect-all cryptography --collect-all sv_ttk --collect-all windows_toasts --collect-all pystray --collect-all PIL --collect-all send2trash lifetools.py
```

## Data location

`%APPDATA%\LifeTools\` contains settings, the local SQLite database for expenses and water-intake records, and the encrypted emergency-vault file. The installer is kept separately under `%LOCALAPPDATA%\Programs\LifeTools\`; updating program files does not delete or move the data folder.
