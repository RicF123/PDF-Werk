"""Publish the exact built installer through a GitHub-hosted update feed."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from version import APP_VERSION, REPOSITORY
from update_core import parse_manifest, parse_checksum


def write_manifest(folder):
    name = f'PDF-Werk-Setup-{APP_VERSION}.exe'
    installer = folder / name
    with installer.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    recorded = parse_checksum((folder / 'SHA256SUMS.txt').read_text(encoding='utf-8'), name)
    if digest != recorded:
        raise ValueError('Installer and release checksums differ')
    base = f'https://github.com/{REPOSITORY}/releases/download/v{APP_VERSION}/'
    manifest = {'schema_version': 1, 'version': APP_VERSION,
                'installer': {'name': name, 'url': base + name,
                              'size': installer.stat().st_size, 'sha256': digest},
                'checksums_url': base + 'SHA256SUMS.txt'}
    parse_manifest(manifest, current='0.0.0')
    (folder / 'update.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    write_manifest(ROOT / 'release')
