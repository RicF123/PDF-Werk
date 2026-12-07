# PDF-Werk

Lokaler PDF-Reader und Editor für Windows 10/11 (x64), mit fortlaufender Seitenansicht, HiDPI-Darstellung, Textbearbeitung, Zusammenfügen und Drucken.

## Installation und Updates

Unter [Releases](https://github.com/RicF123/PDF-Werk/releases/latest) den neuesten **PDF-Werk-Setup-VERSION.exe** herunterladen. Der Installer installiert für das aktuelle Windows-Konto unter `%LOCALAPPDATA%\Programs\PDF-Werk`; Administratorrechte sind nicht erforderlich. Startmenü- und Desktop-Verknüpfungen werden angelegt.

**Mehr → Nach Updates suchen** prüft GitHub auf eine neuere stabile Version. Beim Start wird ebenfalls geprüft, höchstens einmal täglich nach einer erfolgreichen Prüfung. **Mehr → Automatisch nach Updates suchen** schaltet diese Prüfung aus oder ein. Netzfehler bei der automatischen Prüfung erzeugen keine Dialoge. Es werden ausschließlich Release-Metadaten abgerufen, keine PDF-Inhalte übertragen.

Ein Update wird nur nach Bestätigung heruntergeladen. Die Dateigröße und die SHA-256-Prüfsumme aus `SHA256SUMS.txt` werden überprüft. Vor der Installation werden ungespeicherte Änderungen abgefragt. Ein unabhängiger Helfer wartet auf das Ende der Anwendung, prüft die Datei erneut und startet den Installer; anschließend startet die neue Version. Andere noch laufende Instanzen müssen ebenfalls geschlossen werden. Eigene PDFs werden nicht gelöscht.

Das portable ZIP funktioniert weiterhin ohne Installation. Wer die Updatefunktion aus der portablen Ausgabe verwendet, wechselt zur regulären Installation; der bisherige portable Ordner bleibt erhalten. Danach die neue Startmenü-/Desktop-Verknüpfung verwenden.

**Die früheren Versionen bis 1.2 enthalten noch keinen Updater. Version 1.3.0 muss einmal von Hand installiert werden.** Weitere Updates laufen dann über die App. Die Installer sind derzeit nicht codesigniert; SHA-256 schützt die Downloadintegrität, die Vertrauensquelle bleibt dieses GitHub-Repository.

## Erreichbarkeit der Updates

Ab Version 1.3.2 lädt die App zuerst `https://github.com/RicF123/PDF-Werk/releases/latest/download/update.json`. Der Updatekatalog enthält die Version, die feste GitHub-Adresse des Installers, dessen Größe und SHA-256-Prüfsumme. Die Prüfsumme muss zusätzlich mit `SHA256SUMS.txt` übereinstimmen. `api.github.com` wird nur noch als Ausweichweg für ältere Releases oder einen nicht erreichbaren Katalog benötigt. Die Windows-Proxy-Einstellungen werden berücksichtigt.

Wenn ein Hostname nicht aufgelöst werden kann, ist noch keine HTTP-Verbindung zustande gekommen. Die App zeigt dazu einen DNS-/Verbindungshinweis und einen direkten Browser-Link an; **Mehr → Downloads im Browser öffnen** ist jederzeit verfügbar. Bei einer vollständig gesperrten Internetverbindung muss die Netzwerkfreigabe bzw. DNS-/Proxy-Konfiguration außerhalb der App geklärt werden. Version 1.3.2 einmal manuell installieren, wenn der Updater der alten Ausgabe wegen der API-Adresse scheitert.

## Neue Version veröffentlichen

1. `APP_VERSION` in `version.py` erhöhen, z. B. von `1.3.0` auf `1.3.1` (drei Zahlen, ohne `v`).
2. Änderungen in `main` übernehmen.
3. Der Workflow **Windows build and release** testet, baut und prüft die Windows-Pakete. Erst bei Erfolg veröffentlicht er ein neues Release samt Tag `v1.3.1` am exakt gebauten Commit.

Jedes Release enthält:

- `PDF-Werk-Setup-1.3.1.exe` für Installation und App-Updates
- `PDF-Werk-Portable-1.3.1-win-x64.zip`
- `SHA256SUMS.txt`
- `update.json` als API-unabhängiger Updatekatalog (ab 1.3.2)

Bestehende Releases werden nicht überschrieben. Änderungen ohne Versionssprung werden gebaut und getestet, erzeugen aber kein neues Release. Pull Requests werden ebenfalls geprüft und veröffentlichen nichts. Ein manueller Lauf über **Actions → Windows build and release → Run workflow** auf `main` ist möglich. Alternativ kann ein passender `vX.Y.Z`-Tag gepusht werden; Tag und App-Version müssen übereinstimmen. Das Repository benötigt aktivierte GitHub Actions. Der Workflow nutzt ausschließlich den automatisch bereitgestellten `GITHUB_TOKEN` mit `contents: write` im Veröffentlichungsjob; es sind keine eigenen Secrets nötig.

## Lokal entwickeln und bauen

Python 3.12 x64 und für den vollständigen Installer [Inno Setup 6](https://jrsoftware.org/isinfo.php) installieren.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:QT_QPA_PLATFORM = 'offscreen'
python -m unittest discover -s tests -v
$env:QT_QPA_PLATFORM = 'windows'
python app.py
```

`build.cmd` baut ZIP und Installer in `release/`. Alternativ in einer aktivierten Umgebung `./scripts/build.ps1` ausführen. Für einen reinen portablen Build: `./scripts/build.ps1 -SkipInstaller`. `scripts/test-package.ps1` ist für den isolierten Windows-CI-Runner vorgesehen: Es installiert testweise in dessen temporäres Verzeichnis und prüft Start und erneute Installation samt Erhalt einer eigenen Datei.

## Funktionsumfang

PDFs öffnen, kontinuierlich scrollen, suchen, zoomen, drucken, zusammenfügen, Seiten extrahieren, löschen oder drehen; Text einfügen und bereichsweise ersetzen, Notizen, Markierungen, Schwärzungen, Bilder, einfache Formularfelder sowie PNG-/Textexport. Die Darstellung berücksichtigt die Windows-Skalierung und rendert sichtbare Ausschnitte mit begrenztem Bildcache.

Keine OCR, keine automatische Absatz-Neugestaltung und keine digitalen Signaturen. Textänderungen verwenden eine PDF-Standardschrift für lateinische Zeichen. Details in `ANLEITUNG.txt`.

## Lizenz

GNU AGPL-3.0, siehe `LICENSE.txt`. Drittanbieterhinweise stehen unter `Lizenzen/`. PyMuPDF und PySide6/Qt bleiben ihren jeweiligen Lizenzen unterstellt. Der vollständige Anwendungscode einschließlich Build- und Update-Mechanismus liegt in diesem Repository.
