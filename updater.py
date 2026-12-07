"""Non-blocking GitHub updater. Downloads are installed only after confirmation."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply, QNetworkProxyFactory
from PySide6.QtWidgets import QMessageBox, QProgressDialog

from version import APP_VERSION
from update_core import LATEST_URL, MANIFEST_URL, RELEASES_URL, parse_release, parse_manifest, parse_checksum, resource_path


class Updater(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.settings = QSettings()
        QNetworkProxyFactory.setUseSystemConfiguration(True)
        self.network = QNetworkAccessManager(self)
        self.reply = None
        self.progress = None
        self.output = None
        self.folder = None
        self.manual = False
        self.cancelled = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)

    def automatic_enabled(self):
        return self.settings.value("updates/automatic", True, type=bool)

    def set_automatic(self, enabled):
        self.settings.setValue("updates/automatic", enabled)

    def automatic_check(self):
        if not self.automatic_enabled():
            return
        try:
            last = int(self.settings.value("updates/last_success", 0))
        except (ValueError, TypeError):
            last = 0
        if time.time() - last >= 86400:
            self.check(False)

    def check(self, manual=True):
        if self.reply is not None:
            if manual:
                self.window.statusBar().showMessage("Eine Updateprüfung oder ein Download läuft bereits.", 6000)
            return
        self.manual = manual
        self.cancelled = False
        if manual:
            self.window.statusBar().showMessage("Suche nach Updates …")
        self.metadata_errors = []
        self.request(MANIFEST_URL, 65536, self.manifest_ready)

    def request(self, url, limit, callback, download=False):
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"PDF-Werk/{APP_VERSION}".encode())
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(15000)
        self.buffer = bytearray()
        self.limit = limit
        self.received = 0
        self.problem = None
        self.downloading = download
        self.callback = callback
        self.request_url = url
        self.reply = self.network.get(request)
        self.reply.readyRead.connect(self.read_data)
        self.reply.finished.connect(self.finished)
        self.timer.start(600000 if download else 20000)

    def timeout(self):
        if self.reply is not None:
            self.problem = "GitHub antwortet zu langsam. Bitte später erneut versuchen."
            self.reply.abort()

    def read_data(self):
        if self.reply is None:
            return
        chunk = bytes(self.reply.readAll())
        self.received += len(chunk)
        if self.received > self.limit:
            self.problem = "Der Download ist größer als im Release angegeben."
            self.reply.abort()
            return
        try:
            if self.downloading:
                self.output.write(chunk)
                self.digest.update(chunk)
                if self.progress:
                    self.progress.setValue(min(99, int(self.received * 100 / self.limit)))
            else:
                self.buffer.extend(chunk)
        except OSError as exc:
            self.problem = f"Download konnte nicht gespeichert werden: {exc}"
            self.reply.abort()

    def finished(self):
        reply = self.reply
        if reply is None:
            return
        self.read_data()
        self.timer.stop()
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        error = reply.error()
        error_text = reply.errorString()
        self.reply = None
        reply.deleteLater()
        if self.cancelled:
            self.cleanup()
            return
        if self.problem:
            self.request_failed(self.problem)
            return
        if status == 404 and self.callback == self.metadata_ready:
            if self.manual:
                QMessageBox.information(self.window, "Updates", "Für dieses Projekt wurde noch kein Release veröffentlicht.")
            return
        if error != QNetworkReply.NoError or status != 200:
            if error == QNetworkReply.HostNotFoundError:
                message = f"Die Adresse {QUrl(self.request_url).host()} konnte nicht aufgelöst werden. Bitte Internetverbindung, DNS oder Windows-Proxy prüfen."
            else:
                details = f' (HTTP {status})' if status else ''
                message = f"Update konnte nicht geladen werden: {error_text}{details}."
            self.request_failed(message)
            return
        try:
            self.callback(bytes(self.buffer))
        except (ValueError, OSError, UnicodeError, json.JSONDecodeError) as exc:
            self.request_failed(str(exc))

    def request_failed(self, message):
        if self.callback == self.manifest_ready:
            self.metadata_errors.append(message)
            self.request(LATEST_URL, 2 * 1024 * 1024, self.metadata_ready)
            return
        if self.callback == self.metadata_ready and self.metadata_errors:
            message = 'Beide Update-Adressen sind derzeit nicht nutzbar.\n\n' + self.metadata_errors[0] + '\n' + message
        self.failed(message)

    def manifest_ready(self, data):
        self.offer_release(parse_manifest(json.loads(data)))

    def metadata_ready(self, data):
        self.offer_release(parse_release(json.loads(data)))

    def offer_release(self, release):
        self.settings.setValue("updates/last_success", int(time.time()))
        if release is None:
            if self.manual:
                QMessageBox.information(self.window, "Updates", f"PDF-Werk {APP_VERSION} ist aktuell.")
            return
        self.release = release
        text = f"PDF-Werk {release.version} ist verfügbar (installiert: {APP_VERSION}).\n\nUpdate herunterladen? Die Installation startet erst nach deiner Bestätigung."
        box = QMessageBox(QMessageBox.Information, "Update verfügbar", text, QMessageBox.Yes | QMessageBox.No, self.window)
        box.setTextFormat(Qt.PlainText)
        if box.exec() == QMessageBox.Yes:
            self.manual = True
            self.request(release.checksums_url, 65536, self.checksum_ready)

    def checksum_ready(self, data):
        self.expected_hash = parse_checksum(data.decode("utf-8"), self.release.installer_name)
        if self.release.sha256 is not None and self.expected_hash != self.release.sha256:
            raise ValueError('Updatekatalog und Release-Prüfsumme stimmen nicht überein. Das Update wird nicht gestartet.')
        cache = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
        if not cache:
            raise OSError("Kein Download-Verzeichnis verfügbar.")
        cache = Path(cache) / "updates"
        cache.mkdir(parents=True, exist_ok=True)
        self.folder = Path(tempfile.mkdtemp(prefix=f"{self.release.version}-", dir=cache))
        self.part = self.folder / (self.release.installer_name + ".part")
        self.output = self.part.open("wb")
        self.digest = hashlib.sha256()
        self.progress = QProgressDialog(f"PDF-Werk {self.release.version} wird heruntergeladen …", "Abbrechen", 0, 100, self.window)
        self.progress.setWindowTitle("Update herunterladen")
        self.progress.setAutoClose(False)
        self.progress.setMinimumDuration(0)
        self.progress.canceled.connect(self.cancel)
        self.request(self.release.installer_url, self.release.installer_size, self.installer_ready, download=True)

    def installer_ready(self, _):
        self.output.close()
        self.output = None
        if self.received != self.release.installer_size or self.digest.hexdigest() != self.expected_hash:
            raise ValueError("Der Download ist unvollständig oder die SHA-256-Prüfung ist fehlgeschlagen. Das Update wird nicht gestartet.")
        self.installer = self.folder / self.release.installer_name
        os.replace(self.part, self.installer)
        self.close_progress()
        # A document may have changed while the download was in progress.
        if not self.window.confirm():
            self.cleanup()
            return
        answer = QMessageBox.question(self.window, "Update installieren", f"PDF-Werk {self.release.version} jetzt installieren und neu starten?\n\nDie Anwendung wird dazu geschlossen.")
        if answer != QMessageBox.Yes:
            self.cleanup()
            return
        if not getattr(sys, "frozen", False):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder)))
            QMessageBox.information(self.window, "Entwicklermodus", "Geprüfter Installer heruntergeladen. Im Quellcode-Modus wird die Anwendung nicht automatisch beendet.")
            self.folder = None
            return
        helper = self.folder / "apply_update.ps1"
        shutil.copyfile(resource_path("apply_update.ps1"), helper)
        powershell = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        command = [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(helper), "-Installer", str(self.installer), "-ExpectedSha256", self.expected_hash, "-ParentPid", str(os.getpid())]
        subprocess.Popen(command, cwd=self.folder, creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.folder = None  # The independent helper owns the verified download now.
        self.window._installing_update = True
        self.window.close()

    def close_progress(self):
        if self.progress:
            self.progress.canceled.disconnect(self.cancel)
            self.progress.close()
            self.progress.deleteLater()
            self.progress = None

    def cleanup(self):
        self.close_progress()
        if self.output:
            self.output.close()
            self.output = None
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None

    def cancel(self):
        self.cancelled = True
        if self.reply is not None:
            self.reply.abort()
        else:
            self.cleanup()

    def failed(self, message):
        self.cleanup()
        if self.manual:
            QMessageBox.warning(self.window, "Update nicht möglich", message + f'\n\nAlternativ die aktuelle Version im Browser herunterladen:\n{RELEASES_URL}/latest')
        self.window.statusBar().showMessage("Updateprüfung konnte nicht abgeschlossen werden.", 8000)
