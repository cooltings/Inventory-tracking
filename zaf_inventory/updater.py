"""Updates from GitHub Releases.

Help > Check for Updates asks GitHub for the newest release. On Windows, when the app was
installed with ZafInventory-Windows-Setup.exe, the new installer is downloaded and run
silently: it closes the app, swaps the program files and starts the new version. Your data
lives in %APPDATA%\\ZafInventory, so it is never touched. Elsewhere (zip / portable copies,
macOS, Linux, Android) the release page is opened so the right file can be downloaded.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from . import APP_ID, APP_NAME, __version__
from .paths import app_dir, is_android, is_portable

REPO = "cooltings/Inventory-tracking"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases/latest"
SETUP_ASSET = "ZafInventory-Windows-Setup.exe"
HEADERS = {"User-Agent": f"{APP_ID}/{__version__}", "Accept": "application/vnd.github+json"}


def parse_version(text) -> tuple:
    nums = re.findall(r"\d+", str(text or ""))[:3]
    return tuple(int(n) for n in nums) + (0,) * (3 - len(nums))


def is_newer(tag, current=__version__) -> bool:
    return parse_version(tag) > parse_version(current)


def installed_windows() -> bool:
    """True when running from a copy put there by the Windows installer (it leaves an
    uninstaller beside the exe); zip and portable copies are updated by hand."""
    return (sys.platform == "win32" and getattr(sys, "frozen", False) and not is_portable()
            and any(app_dir().glob("unins*.exe")))


def fetch_latest(timeout=15) -> dict:
    req = urllib.request.Request(API_URL, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    assets = {a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []}
    return {"tag": data.get("tag_name") or "", "url": data.get("html_url") or RELEASES_URL,
            "notes": data.get("body") or "", "assets": assets}


def download(url, dest, progress=None, cancelled=lambda: False, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled():
                raise InterruptedError("cancelled")
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    return dest


class Updater(QObject):
    """Checks in a background thread so the window never freezes."""
    _checked = Signal(object, object, bool)       # release, error, quiet
    _progress = Signal(int, int)
    _downloaded = Signal(object, object)          # path, error

    def __init__(self, db, window):
        super().__init__(window)
        self.db, self.window = db, window
        self.busy = False
        self._cancel = False
        self._dialog = None
        self._checked.connect(self._on_checked)
        self._progress.connect(self._on_progress)
        self._downloaded.connect(self._on_downloaded)

    # ------------------------------------------------------------------ checking
    def auto_check_enabled(self) -> bool:
        return self.db.setting("update_check", "1") == "1"

    def set_auto_check(self, on):
        self.db.set_setting("update_check", "1" if on else "0")

    def start_auto(self, delay_ms=6000):
        # only real installs check by themselves (not tests or running from source)
        if self.auto_check_enabled() and (getattr(sys, "frozen", False) or is_android()) \
                and not os.environ.get("ZAF_NO_UPDATE_CHECK"):
            QTimer.singleShot(delay_ms, lambda: self.check(quiet=True))

    def check(self, quiet=False):
        if self.busy:
            return
        self.busy = True
        if not quiet:
            self.window.statusBar().showMessage("Checking GitHub for updates...")

        def run():
            try:
                self._checked.emit(fetch_latest(), None, quiet)
            except Exception as exc:   # offline, GitHub down, rate limited...
                self._checked.emit(None, exc, quiet)
        threading.Thread(target=run, daemon=True).start()

    def _on_checked(self, rel, error, quiet):
        self.busy = False
        win = self.window
        if error is not None or not rel:
            if not quiet:
                win.statusBar().clearMessage()
                QMessageBox.warning(win, "Check for Updates",
                                    f"Couldn't reach GitHub to check for updates.\n\n{error}")
            return
        tag = rel["tag"]
        if not is_newer(tag):
            if not quiet:
                win.statusBar().showMessage(f"{APP_NAME} {__version__} is the latest version.", 6000)
                QMessageBox.information(win, "Check for Updates",
                                        f"You have the latest version ({__version__}).")
            return
        if quiet and self.db.setting("update_skipped") == tag:
            win.statusBar().showMessage(f"Update {tag} available: Help > Check for Updates", 15000)
            return
        self.offer(rel)

    def offer(self, rel):
        tag, win = rel["tag"], self.window
        setup = rel["assets"].get(SETUP_ASSET)
        auto = installed_windows() and setup
        box = QMessageBox(win)
        box.setWindowTitle("Update Available")
        box.setIcon(QMessageBox.Information)
        box.setText(f"<b>{APP_NAME} {tag.lstrip('v')}</b> is available "
                    f"(you have {__version__}).")
        box.setInformativeText(
            "Update now? It downloads from GitHub, installs over this version and reopens. "
            "Your data is kept." if auto else
            "Open the download page? Your data is kept when you install the new version.")
        notes = rel.get("notes") or ""
        if notes:
            box.setDetailedText(notes[:6000])
        yes = box.addButton("Update Now" if auto else "Open Download Page", QMessageBox.AcceptRole)
        skip = box.addButton("Skip This Version", QMessageBox.RejectRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is skip:
            self.db.set_setting("update_skipped", tag)
        elif clicked is yes:
            if auto:
                self.install(setup, tag)
            else:
                QDesktopServices.openUrl(QUrl(rel.get("url") or RELEASES_URL))

    # ------------------------------------------------------------------ installing (Windows)
    def install(self, url, tag):
        self._cancel = False
        dest = Path(tempfile.gettempdir()) / f"ZafInventory-Setup-{tag}.exe"
        dlg = QProgressDialog(f"Downloading {APP_NAME} {tag}...", "Cancel", 0, 100, self.window)
        dlg.setWindowTitle("Updating")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.canceled.connect(self._set_cancel)
        dlg.show()
        self._dialog = dlg

        def run():
            try:
                download(url, dest, lambda d, t: self._progress.emit(d, t), lambda: self._cancel)
                self._downloaded.emit(dest, None)
            except Exception as exc:
                self._downloaded.emit(None, exc)
        threading.Thread(target=run, daemon=True).start()

    def _set_cancel(self):
        self._cancel = True

    def _on_progress(self, done, total):
        if self._dialog is not None:
            if total:
                self._dialog.setValue(min(99, int(done * 100 / total)))
            self._dialog.setLabelText(f"Downloading... {done / 1048576:.1f} MB"
                                      + (f" of {total / 1048576:.1f} MB" if total else ""))

    def _on_downloaded(self, path, error):
        if self._dialog is not None:
            self._dialog.close()
            self._dialog = None
        if error is not None:
            if not isinstance(error, InterruptedError):
                QMessageBox.warning(self.window, "Update", f"The download failed.\n\n{error}\n\n"
                                    f"You can download it from {RELEASES_URL}")
            return
        win = self.window
        win.close()            # saves the window and backs up on exit first
        if win.isVisible():    # closing was cancelled
            return
        try:
            # /SILENT shows only a progress bar; the installer replaces the program files
            # and starts the new version
            subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                              "/CLOSEAPPLICATIONS", "/NOCANCEL"], close_fds=True)
        except OSError as exc:
            QMessageBox.warning(None, "Update", f"Couldn't start the installer.\n\n{exc}\n\n"
                                f"Download it from {RELEASES_URL}")
        QApplication.instance().quit()
