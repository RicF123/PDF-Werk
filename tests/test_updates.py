import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from update_core import (LATEST_URL, RELEASES_URL, MAX_INSTALLER_BYTES,
                         parse_release, parse_checksum, verify_download, version_tuple)


def release_data(version="1.4.0", payload=b"MZinstaller"):
    base = f"https://github.com/RicF123/PDF-Werk/releases/download/v{version}/"
    name = f"PDF-Werk-Setup-{version}.exe"
    return {"tag_name": f"v{version}", "draft": False, "prerelease": False,
            "assets": [{"name": name, "browser_download_url": base + name, "size": len(payload)},
                       {"name": "SHA256SUMS.txt", "browser_download_url": base + "SHA256SUMS.txt", "size": 200}]}


class ReleaseTests(unittest.TestCase):
    def test_numeric_version_order_and_no_downgrades(self):
        self.assertGreater(version_tuple("1.10.0"), version_tuple("1.9.9"))
        for value in ("1.3.0", "1.2.9"):
            self.assertIsNone(parse_release(release_data(value), "1.3.0"))
        self.assertEqual(parse_release(release_data(), "1.3.0").version, "1.4.0")

    def test_rejects_nonstable_or_malformed_versions(self):
        for key in ("draft", "prerelease"):
            data = release_data(); data[key] = True
            self.assertIsNone(parse_release(data))
        for value in ("v1.3.0", "01.3.0", "1.3", "1.3.0-rc1", "1.3.0\n", "../../1", None):
            with self.assertRaises(ValueError):
                version_tuple(value)

    def test_only_exact_repository_assets(self):
        for url in ("https://evil.example/installer.exe", "http://github.com/RicF123/PDF-Werk/releases/download/v1.4.0/PDF-Werk-Setup-1.4.0.exe",
                    "https://github.com/Other/Repo/releases/download/v1.4.0/PDF-Werk-Setup-1.4.0.exe"):
            data = release_data(); data["assets"][0]["browser_download_url"] = url
            with self.assertRaises(ValueError): parse_release(data)
        data = release_data(); data["assets"].pop()
        with self.assertRaises(ValueError): parse_release(data)
        data = release_data(); data["assets"].append(data["assets"][0])
        with self.assertRaises(ValueError): parse_release(data)

    def test_size_limits(self):
        for value in (-1, 0, MAX_INSTALLER_BYTES + 1, True, "123"):
            data = release_data(); data["assets"][0]["size"] = value
            with self.assertRaises(ValueError): parse_release(data)

    def test_checksum_exact_filename_and_uniqueness(self):
        name = "PDF-Werk-Setup-1.4.0.exe"; sha = "a" * 64
        self.assertEqual(parse_checksum(f"{sha}  archive.zip\n{sha.upper()} *{name}\n", name), sha)
        for text in (f"{sha}  other.exe", f"{sha}  {name}\n{sha}  {name}", f"wrong  {name}"):
            with self.assertRaises(ValueError): parse_checksum(text, name)

    def test_integrity_rejects_truncated_and_modified_downloads(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "installer.exe"; path.write_bytes(b"valid")
            sha = hashlib.sha256(b"valid").hexdigest()
            verify_download(path, 5, sha)
            with self.assertRaises(ValueError): verify_download(path, 6, sha)
            path.write_bytes(b"other")
            with self.assertRaises(ValueError): verify_download(path, 5, sha)


# Real Qt signals with deterministic HTTP responses; no external network or installs.
from PySide6.QtCore import QByteArray, QObject, QTimer, Signal
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox
import updater


class Reply(QObject):
    readyRead = Signal()
    finished = Signal()
    def __init__(self, data, status):
        super().__init__(); self.data = data; self.status = status; self.aborted = False
    def readAll(self):
        data, self.data = self.data, b""
        return QByteArray(data)
    def attribute(self, _): return self.status
    def error(self): return QNetworkReply.OperationCanceledError if self.aborted else QNetworkReply.NoError
    def errorString(self): return "test HTTP response"
    def abort(self):
        if not self.aborted:
            self.aborted = True
            QTimer.singleShot(0, self.finished.emit)


class Network:
    def __init__(self, responses): self.responses = responses; self.urls = []; self.replies = []
    def get(self, request):
        self.urls.append(request.url().toString())
        data, status = self.responses.pop(0)
        reply = Reply(data, status); self.replies.append(reply)
        def finish():
            if not reply.aborted:
                reply.readyRead.emit()
                if not reply.aborted: reply.finished.emit()
        QTimer.singleShot(0, finish)
        return reply


class TestWindow(QMainWindow):
    def __init__(self): super().__init__(); self.confirm_count = 0; self.confirmed = True; self.closed = False
    def confirm(self): self.confirm_count += 1; return self.confirmed
    def closeEvent(self, event): self.closed = True; event.accept()


class UpdaterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = QApplication.instance() or QApplication([])
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.window = TestWindow(); self.update = updater.Updater(self.window)
        self.patches = [patch.object(QMessageBox, "exec", return_value=QMessageBox.Yes),
                        patch.object(QMessageBox, "question", return_value=QMessageBox.Yes),
                        patch.object(QMessageBox, "information"), patch.object(QMessageBox, "warning"),
                        patch.object(updater.QStandardPaths, "writableLocation", return_value=self.folder.name),
                        patch.object(updater.sys, "frozen", True, create=True),
                        patch.object(updater.subprocess, "Popen")]
        self.mocks = [p.start() for p in self.patches]
    def tearDown(self):
        self.update.cancel()
        self.app.processEvents()
        for p in reversed(self.patches): p.stop()
        self.window.deleteLater(); self.folder.cleanup()
    def pump(self):
        for _ in range(25): self.app.processEvents()
    def prepare(self, payload=b"MZinstaller", expected=None):
        data = release_data(payload=payload)
        digest = hashlib.sha256(payload if expected is None else expected).hexdigest()
        sums = f"{digest}  {data['assets'][0]['name']}\n".encode()
        self.update.network = Network([(json.dumps(data).encode(), 200), (sums, 200), (payload, 200)])
    def test_verified_download_launches_helper_after_save_confirmation(self):
        self.prepare(); self.update.check(); self.pump()
        self.assertEqual(len(self.update.network.urls), 3)
        self.assertEqual(self.window.confirm_count, 1)
        self.assertTrue(self.window.closed)
        command = self.mocks[-1].call_args.args[0]
        self.assertIn("-File", command); self.assertIn("-ExpectedSha256", command)
        helper = Path(command[command.index("-File") + 1]); self.assertTrue(helper.exists())
        self.assertEqual(helper.read_bytes(), updater.resource_path("apply_update.ps1").read_bytes())
    def test_corrupted_download_never_launches_or_closes(self):
        self.prepare(expected=b"expected"); self.update.check(); self.pump()
        self.mocks[-1].assert_not_called(); self.assertFalse(self.window.closed)
        self.mocks[3].assert_called_once(); self.assertFalse(any(Path(self.folder.name).rglob("*.part")))
    def test_unsaved_document_cancel_prevents_install(self):
        self.prepare(); self.window.confirmed = False; self.update.check(); self.pump()
        self.mocks[-1].assert_not_called(); self.assertFalse(self.window.closed)
        self.assertFalse(any(Path(self.folder.name).rglob("*.exe")))
    def test_cancelled_check_and_automatic_failures_are_quiet(self):
        self.update.network = Network([(b"", 500)])
        self.update.check(False); self.pump(); self.mocks[3].assert_not_called()
        self.update.network = Network([(b"", 200)])
        self.update.check(); self.update.cancel(); self.pump(); self.mocks[-1].assert_not_called()
    def test_cancelled_download_cleans_partial_file(self):
        payload = b'MZinstaller'; self.update.release = parse_release(release_data(payload=payload))
        self.update.network = Network([(payload, 200)])
        checksum = f"{hashlib.sha256(payload).hexdigest()}  {self.update.release.installer_name}\n".encode()
        self.update.checksum_ready(checksum); self.update.cancel(); self.pump()
        self.mocks[-1].assert_not_called(); self.assertFalse(self.window.closed)
        self.assertFalse(any(Path(self.folder.name).rglob('*.part')))
    def test_no_releases_and_busy_requests(self):
        self.update.network = Network([(b"{}", 404)])
        self.update.check(); self.update.check(); self.pump()
        self.assertEqual(len(self.update.network.urls), 1)
        self.mocks[2].assert_called_once(); self.mocks[-1].assert_not_called()


if __name__ == "__main__": unittest.main()
