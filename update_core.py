"""Validation shared by the GUI updater and release tests. No network or UI."""
from dataclasses import dataclass, replace
import hashlib
from pathlib import Path
import re

from version import APP_VERSION, REPOSITORY

LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"
MANIFEST_URL = f"{RELEASES_URL}/latest/download/update.json"
MAX_INSTALLER_BYTES = 512 * 1024 * 1024
VERSION_PATTERN = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")


def version_tuple(value):
    if not isinstance(value, str) or not VERSION_PATTERN.fullmatch(value):
        raise ValueError("Ungültige Versionsnummer; erwartet wird z. B. 1.3.0.")
    return tuple(map(int, value.split(".")))


@dataclass(frozen=True)
class Release:
    version: str
    installer_name: str
    installer_url: str
    installer_size: int
    checksums_url: str
    sha256: str | None = None


def parse_release(data, current=APP_VERSION):
    """Only published stable releases, exact repository URLs and known assets."""
    if not isinstance(data, dict):
        raise ValueError("Ungültige Antwort von GitHub.")
    if data.get("draft") is not False or data.get("prerelease") is not False:
        return None
    tag = data.get("tag_name", "")
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise ValueError("Release hat keinen gültigen Versionstag.")
    version = tag[1:]
    if version_tuple(version) <= version_tuple(current):
        return None
    base = f"https://github.com/{REPOSITORY}/releases/download/{tag}/"
    name = f"PDF-Werk-Setup-{version}.exe"
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Release enthält keine gültigen Downloads.")
    def asset(filename):
        matches = [a for a in assets if isinstance(a, dict) and a.get("name") == filename]
        if len(matches) != 1 or matches[0].get("browser_download_url") != base + filename:
            raise ValueError(f"Der verifizierbare Download {filename} fehlt im Release.")
        size = matches[0].get("size")
        if type(size) is not int or size <= 0:
            raise ValueError("Ungültige Downloadgröße.")
        return matches[0]
    installer = asset(name)
    checksums = asset("SHA256SUMS.txt")
    if installer["size"] > MAX_INSTALLER_BYTES or checksums["size"] > 65536:
        raise ValueError("Download überschreitet die zulässige Größe.")
    return Release(version, name, base + name, installer["size"], checksums["browser_download_url"])


def parse_manifest(data, current=APP_VERSION):
    """The release-owned feed avoids requiring the api.github.com hostname."""
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1:
        raise ValueError('Ungültiger Updatekatalog.')
    version = data.get('version')
    if version_tuple(version) <= version_tuple(current):
        return None
    base = f'https://github.com/{REPOSITORY}/releases/download/v{version}/'
    if data.get('checksums_url') != base + 'SHA256SUMS.txt':
        raise ValueError('Ungültige Adresse der Update-Prüfsummen.')
    installer = data.get('installer')
    if not isinstance(installer, dict):
        raise ValueError('Im Updatekatalog fehlt der Installer.')
    checksum = installer.get('sha256')
    if not isinstance(checksum, str) or not re.fullmatch('[0-9a-fA-F]{64}', checksum):
        raise ValueError('Im Updatekatalog fehlt eine gültige SHA-256-Prüfsumme.')
    release = parse_release({
        'tag_name': f'v{version}', 'draft': False, 'prerelease': False,
        'assets': [dict(installer, browser_download_url=installer.get('url')),
                   {'name': 'SHA256SUMS.txt', 'browser_download_url': data['checksums_url'], 'size': 1}]
    }, current)
    return replace(release, sha256=checksum.lower())


def parse_checksum(text, filename):
    matches = []
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?([^\r\n]+)", line)
        if match and match[2] == filename:
            matches.append(match[1].lower())
    if len(matches) != 1:
        raise ValueError("Die SHA-256-Prüfsumme des Installers fehlt oder ist mehrdeutig.")
    return matches[0]


def verify_download(path, expected_size, expected_hash):
    path = Path(path)
    if path.stat().st_size != expected_size:
        raise ValueError("Der Download ist unvollständig. Bitte erneut versuchen.")
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected_hash:
        raise ValueError("Die SHA-256-Prüfung ist fehlgeschlagen. Das Update wird nicht gestartet.")


def resource_path(name):
    return Path(__file__).resolve().parent / name
