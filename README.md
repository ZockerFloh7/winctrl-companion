# WinCtrl Companion

Windows-Tray-Anwendung als Companion für den ioBroker-Adapter `winctrl`.

WinCtrl stellt einen HTTP-Kommandoserver bereit und führt konfigurierbare
Windows-Aktionen aus. Aktionen werden in einer lokalen Weboberfläche mit
Blockly zusammengestellt.

## Funktionen

- Tray-Menü zum Öffnen der Konfiguration und Beenden der Anwendung
- Lokale Weboberfläche mit Blockly-Editor
- HTTP-Kommandoserver mit Token-Authentifizierung
- Optionale IP-Whitelist
- Programme starten (auf Wunsch unsichtbar ohne Konsolenfenster, z. B. für Skripte) und Webseiten öffnen
- Tastatur-, Maus-, Fenster- und Medienaktionen
- Screenshots ohne externes Programm, Abruf des letzten Bildes per HTTP
- Bilderkennung: Referenzbild auf dem Bildschirm suchen, anklicken oder darauf warten
- Texterkennung (OCR) mit Tesseract: Text lesen, auf Text warten, auf Text klicken
- Bildschirm ein- und ausschalten (alle Monitore zusammen). Das Einschalten per Block klappt nicht bei jedem Monitor; Maus oder Tastatur weckt den Bildschirm zuverlässig.
- Zwischenablage füllen und Benachrichtigungen senden: Windows intern (Toast) oder als Popup-Fenster mit Dauer, Größe, Position und Stil
- Text einfügen auch mit Wertblock: Der Text kommt aus einem verbundenen Block, z. B. Parameter, Variable, Text oder Zwischenablage
- Blöcke mit Wert-Eingang: Fenstertitel, Prozessname, Suchtext, Programm, App, Adresse, Tasten, Klickposition, Dateipfad, Bildpfad, Screenshot-Pfad und -Bereich, Benachrichtigungstitel und -text sowie Zahlen wie Wartezeit, Scrollen und Lautstärke können aus einem verbundenen Wertblock kommen. Diese Blöcke ersetzen die bisherigen Felder-Blöcke in der Toolbox. Ohne verbundenen Wertblock enthalten sie einen Standard-Textblock mit Vorgabewert
- Fehlerbehandlung: Fehler abfangen, Abläufe wiederholen, letzte Fehlermeldung lesen
- Fenster verschieben, Größe ändern und Position sowie Größe lesen
- Bildschirm-Auswahl im Vollbild: Rechteck aufziehen oder Punkt klicken, mit Zoom-Lupe und Cursor für OCR-Bereiche, Screenshots, Bilderkennung und Klickpositionen
- Aktionen testen, Logs anzeigen und Rückgabewerte senden
- Aktionszeitlimit und manueller Abbruch des Aktions-Workers
- Optionaler Autostart bei der Windows-Anmeldung

## Installationsprogramm verwenden

`WinCtrl-Setup-<Version>.exe` starten. Das Setup fragt zuerst:

- **Für alle Benutzer installieren** (Adminrechte): Installation nach
  `C:\Program Files\WinCtrl`. Auf Wunsch wird eine Freigabe in der
  Windows-Firewall für private, Domänen- und öffentliche Netzwerke
  angelegt, damit ioBroker den PC erreicht.
- **Nur für mich installieren** (ohne Adminrechte): Installation nach
  `%LOCALAPPDATA%\Programs\WinCtrl`. Die Firewall-Freigabe bestätigt man
  beim ersten Start im Windows-Dialog.

Optional legt das Setup Autostart und eine Desktop-Verknüpfung an.
Einstellungen, Aktionen und Logs liegen in beiden Fällen pro Benutzer unter
`%LOCALAPPDATA%\WinCtrl` und bleiben bei einem Update erhalten. Beim
Deinstallieren fragt das Programm, ob diese Daten mit entfernt werden sollen.

Die Firewall-Freigabe gilt auch, wenn Windows das Netzwerk als „Öffentlich“
einstuft. Das hilft, wenn Windows das Heimnetz fälschlich als öffentlich
einstuft. In fremden Netzen (z. B. WLAN im Café) ist die Freigabe ein Risiko:
Dort im Setup das Häkchen „Firewall“ entfernen oder die Regel danach löschen.

Das Setup ist nicht signiert. Windows SmartScreen kann deshalb beim ersten
Start warnen („Weitere Informationen“ → „Trotzdem ausführen“).

## Windows-EXE verwenden

Eine EXE gibt es im Bereich Releases oder als Artefakt eines Actions-Laufs:

1. `WinCtrl.exe` aus dem Bereich Releases herunterladen.
2. Die EXE an einem dauerhaften Speicherort ablegen.
3. Die Anwendung starten.
4. Die Konfiguration über das Tray-Menü öffnen.

Die EXE enthält die Python-Laufzeit. Eine separate Python-Installation ist
für den vorgesehenen EXE-Betrieb nicht erforderlich.

Die Verwaltung läuft lokal unter:

http://127.0.0.1:5050/

Der Blockly-Editor ist in der EXE enthalten und braucht kein Internet.

## Verbindung mit ioBroker

Adapter-Repository:

https://github.com/ZockerFloh7/ioBroker.winctrl

In den Einstellungen des Companions werden Bind-Adresse, Port, Token und
optional die IP-Whitelist konfiguriert.

Der Standardport des Kommandoservers ist `8085`.
Im ioBroker-Adapter können PCs gesucht oder manuell eingetragen werden.
Bei der manuellen Eingabe braucht der Adapter die Windows-IP-Adresse, den
konfigurierten Port und denselben Token.

### PCs im Netzwerk suchen

Der Companion antwortet auf eine UDP-Suche auf Port `8085`, solange die
Bind-Adresse des Kommandoservers `0.0.0.0` ist. Die Antwort enthält nur
den Computernamen, den Kommandoserver-Port und die Companion-Version.
Der Token wird nie gesendet.

Im ioBroker-Adapter im Tab „Geräte“ auf **PCs suchen** klicken. Danach den
gefundenen PC auswählen und den Token eingeben.

Voraussetzungen:

- Der PC ist im Netzwerk des ioBroker-Hosts, oder der Adapter kennt das
  Netzwerk für die direkte Suche.
- Die Windows-Firewall erlaubt eingehend UDP auf Port `8085`.
  Das Setup legt diese Regel für alle Netzwerkprofile an.
- Läuft ioBroker in einem Docker-Container, im Suchdialog das LAN-Netz
  angeben, z. B. `192.168.2`. Die direkte Suche klappt dann auch im
  Bridge-Netzwerk ohne Host-Netzwerk.

Bei einer Bind-Adresse `127.0.0.1` ist der Kommandoserver nur lokal
erreichbar. Dann ist keine Suche möglich; der PC wird manuell eingetragen.

Beispiel einer authentifizierten Verbindungsprüfung in PowerShell:

```powershell
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8085/ping" `
  -Headers @{ Authorization = "Bearer DEIN_TOKEN" }
```

## Parameter beim Aufruf

Eine Aktion kann Parameter aus der Adresse lesen, zum Beispiel:

```
http://WINDOWS-IP:8085/netflix?title=Haus&mode=1
```

Im Editor gibt es dazu die Kategorie „Parameter“ mit dem Block
„Parameter NAME Standard“. Der Block liefert den Wert aus dem Aufruf.
Fehlt der Parameter, liefert er den Standardwert. Die Farbe ist bewusst
anders als bei Variablen (gelb-orange statt magenta).

Im Editor können Testwerte im Feld „Parameter“ neben „Zeitlimit“ eingetragen
werden, z. B. `title=Haus&mode=1`. Im Testlauf gelten dann diese Werte.

## Backup und Wiederherstellen

In den Einstellungen lädt „Backup herunterladen“ alle Aktionen und
Einstellungen als JSON-Datei herunter. „Backup wiederherstellen“ ersetzt
Aktionen und Einstellungen durch den Inhalt der Datei. Die Datei enthält
auch das Token und muss deshalb sicher aufbewahrt werden. Eine ungültige
Datei wird abgelehnt und ändert nichts.

## Update-Prüfung

Die Einstellungen prüfen auf Wunsch die neueste GitHub-Release-Version
und zeigen an, ob eine neuere Version verfügbar ist. Die Prüfung braucht
Internet. Ohne Internet erscheint nur ein Hinweis.

## Screenshots

Der Block „Screenshot speichern“ (Kategorie „Bildschirm“) fotografiert den
Bildschirm ohne externes Programm, also auch ohne Konsolenfenster.

- Bildschirm: „Alle Monitore“, „Hauptmonitor“ oder „Zweiter Monitor“.
  Der zweite Monitor ist der neben dem Hauptmonitor; bei mehr als zwei
  Monitoren der linke der übrigen. Ist keiner angeschlossen, meldet die
  Aktion einen Fehler.
- Bereich (optional): `links,oben,rechts,unten`. Leer = ganze Bildschirm-Auswahl.
  Ist ein Bereich gesetzt, gilt die Bildschirm-Auswahl nicht. Im Editor:
  Block auswählen, dann „Bereich aufziehen“ und im Vollbild das Rechteck aufziehen.
- Format nach Dateiendung: `.png`, `.jpg` oder `.bmp`
- Umgebungsvariablen wie `%USERPROFILE%` werden ersetzt.
- `{zeit}` im Dateinamen wird zu einem Zeitstempel, z. B.
  `screenshot_{zeit}.png` → `screenshot_20261129-120000.png`.
  Ohne `{zeit}` wird die Datei jedes Mal überschrieben.
- Die Datei wird erst unter einem temporären Namen geschrieben und dann
  umbenannt. Wer sie abholt, sieht nie ein halb geschriebenes Bild.
- „Pfad des letzten Screenshots“ liefert den Dateipfad, z. B. für
  „Rückgabewert senden“.

Das zuletzt gespeicherte Bild liefert der Kommandoserver direkt aus,
mit demselben Token und derselben IP-Whitelist wie alle anderen Aufrufe:

```text
GET http://PC-IP:8085/screenshot/last
Authorization: Bearer DEIN_TOKEN
```

Alternativ mit `?token=DEIN_TOKEN` in der Adresse, z. B. für ein Bild-Widget.
Die Antwort ist das Bild selbst (`image/png`, `image/jpeg` oder
`image/bmp`); der Header `X-WinCtrl-Screenshot-Time` enthält den
Aufnahmezeitpunkt. Solange es noch keinen Screenshot gibt, kommt `404`.
Ausgeliefert wird nur die Datei, die der Screenshot-Block zuletzt
gespeichert hat. `/screenshot/last` kann deshalb nicht als Trigger einer
Aktion verwendet werden.

Typischer Ablauf aus ioBroker: zuerst die Screenshot-Aktion auslösen
(z. B. `/screenshot`), danach `/screenshot/last` abrufen.

Hat eine Aktion einen neuen Screenshot gespeichert, enthält ihre
Erfolgsantwort zusätzlich:

```json
"screenshot": {"url": "/screenshot/last", "time": "2026-11-29T12:00:00+01:00", "width": 3200, "height": 2000}
```

Der ioBroker-Adapter `winctrl` holt das Bild dann automatisch ab und legt es
im ioBroker-Dateispeicher unter `winctrl.0/screenshot.png` ab.

Hinweis: Bei gesperrtem PC oder ohne aktive Windows-Sitzung schlägt der
Screenshot fehl, die Aktion meldet dann einen Fehler.

## Bilderkennung

Die Kategorie „Bilderkennung“ enthält vier Blöcke:

- „Bild gefunden“: liefert wahr oder falsch.
- „Position von Bild (X,Y)“: liefert die Mitte des gefundenen Bildes als `X,Y`.
- „Warten bis Bild erscheint“: wartet bis das Bild auf dem Bildschirm ist, sonst Fehler nach Ablauf der Wartezeit.
- „Auf Bild klicken“: sucht das Bild und klickt auf seine Mitte (links, rechts, Doppelklick, Mitte).

Referenzbild aufnehmen: Im Editor einen Bildblock anklicken. In der
Assistentenleiste „Referenzbild aufnehmen“ wählen. Der Bildschirm wird
abgedunkelt. Mit gedrückter linker Maustaste ein Rechteck um das Motiv
aufziehen. Eine runde Zoom-Lupe folgt der Maus, Esc oder Rechtsklick bricht
ab. Das Bild wird als PNG unter `%LOCALAPPDATA%\WinCtrl\data\images`
gespeichert (im Quellbetrieb unter `data\images`). Der Pfad wird automatisch
in den Block eingetragen. Die Konfidenz ist pro Block einstellbar (0,1 bis 1,
Standard 0,9). Über „Gespeicherte Vorlage wählen“ lassen sich vorhandene
Vorlagen ansehen, verwenden und löschen. Die Bildschirmaufnahme braucht
dieselbe Windows-Skalierung wie beim Aufnehmen.

Die Bilderkennung nutzt OpenCV (`opencv-python-headless`). Das vergrößert die
EXE.

## Texterkennung (OCR)

Die Kategorie „OCR“ enthält drei Blöcke:

- „Text lesen“: liefert den erkannten Text aus einem Bildschirmbereich.
- „Warten bis Text erscheint“: wartet bis der Text auf dem Bildschirm ist, sonst Fehler nach Ablauf der Wartezeit.
- „Auf Text klicken“: sucht den Text und klickt auf seine Mitte.

Bereichsfeld: leer = ganzer Bildschirm. Sonst `links,oben,rechts,unten`.
Im Editor erscheint bei einem OCR-Block in der Assistentenleiste die Option
„Bereich aufziehen (Vollbild)“: Der Bildschirm wird abgedunkelt. Mit
gedrückter linker Maustaste ein Rechteck aufziehen. Eine runde Zoom-Lupe
folgt der Maus, Esc oder Rechtsklick bricht ab. Sprache: Deutsch + Englisch,
Deutsch oder Englisch.

OCR braucht Tesseract. Das Setup hat dafür die Option „Tesseract OCR
nachladen“ (nutzt winget, braucht Internet und Adminrechte). Alternativ
tesseract selbst installieren oder `WINCTRL_TESSERACT` auf den Pfad von
`tesseract.exe` setzen. Für die Sprache Deutsch muss das Sprachpaket `deu`
in Tesseract vorhanden sein.

## Benachrichtigungen

Der Block „Benachrichtigung“ sendet wahlweise eine Windows-Benachrichtigung
(Toast) oder zeigt ein eigenes Popup-Fenster.

- **Windows intern**: normale Windows-Benachrichtigung. Dauer, Größe, Position
  und Stil gelten hier nicht.
- **Popup-Fenster**: erscheint über allen Fenstern. Einstellungen:
  - Dauer in Sekunden (1 bis 600), danach schließt das Popup automatisch.
  - Größe als `Breite,Höhe` in Pixeln (Standard `380,120`).
  - Position: oben rechts, oben links, unten rechts, unten links oder Mitte
    (bezogen auf den Hauptbildschirm, oberhalb der Taskleiste).
  - Stil: Dunkel, Hell oder Blau.
  - Balken am linken Rand: An oder Aus.
  - Text zentrieren: An oder Aus. Gilt nur für den Text, nicht für den Titel.
  - Vollbild: An oder Aus. Im Vollbild deckt das Popup den ganzen
    Hauptbildschirm ab (auch die Taskleiste) und ignoriert Größe und Position.

Das Popup schließt auch per Klick auf × oder mit der Esc-Taste. Der Block
wartet, bis das Popup geschlossen ist, und läuft danach weiter.

## Mausposition wählen

Bei den Blöcken „Maus bewegen zu X,Y“, „Mit linker Taste ziehen zu X,Y“ und
„Maus bewegen zu X,Y und klicken“ zeigt die Assistentenleiste
„Position mit Maus wählen“. Der Bildschirm wird abgedunkelt. Eine runde
Zoom-Lupe mit Fadenkreuz folgt der Maus. Ein Linksklick übernimmt die
Position, Esc oder Rechtsklick bricht ab.

## Datenspeicherung

Die EXE speichert ihre Daten benutzerbezogen:

- Einstellungen und Aktionen: `%LOCALAPPDATA%\WinCtrl\data`
- Anwendungslogs: `%LOCALAPPDATA%\WinCtrl\logs`
- Startfehler: `%LOCALAPPDATA%\WinCtrl\logs\startup-error.log`

Im Python-Quellbetrieb werden `data` und `logs` im Projektordner verwendet.

Persönliche Einstellungen und Aktionen werden nicht in die EXE eingebaut.
Beim Wechsel vom Quellbetrieb zur EXE werden sie nicht automatisch übernommen.

## Autostart

Autostart lässt sich in den WinCtrl-Einstellungen aktivieren und deaktivieren.

Dabei wird eine Verknüpfung namens `WinCtrl.lnk` im Autostart-Ordner des
aktuellen Windows-Benutzers erstellt oder entfernt.

- Die EXE vor dem Aktivieren an ihrem dauerhaften Speicherort ablegen.
- Nach einem Umzug der EXE Autostart deaktivieren und erneut aktivieren.
- Beim Wechsel vom Python-Betrieb zur EXE die Verknüpfung ebenfalls erneuern.

Der Start erfolgt bei der Benutzeranmeldung, nicht als Windows-Dienst.

## Aus dem Quellcode starten

Eine geeignete Python-3-Installation wird benötigt.
Die tatsächlich unterstützten Python-Versionen sind noch nicht als
Versionsmatrix dokumentiert.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Nicht gleichzeitig eine Python-Instanz und die EXE mit denselben Ports starten.

## Windows-EXE bauen

Auf Windows mit installiertem Python:

```powershell
powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
```

Das Skript erstellt eine separate `.build-venv`, installiert die festgelegten
Pakete aus `requirements-build-lock.txt` und erzeugt:

```text
dist\WinCtrl.exe
```

Der aktuelle Build verwendet `--onefile` und `--windowed`.
Der Launcher unterstützt einen separaten internen Worker-Modus.
Worker-Meldungen werden über temporäre Dateien übertragen.

Die Build-Abhängigkeiten sind in `requirements-build-lock.txt` auf exakte
Versionen festgelegt.

## Installationsprogramm bauen

Zusätzlich wird Inno Setup 6 benötigt:

```powershell
winget install JRSoftware.InnoSetup
```

Die Versionsnummer steht nur in `version.py`. Sie wird oben links in der
Weboberfläche angezeigt und für den Namen des Setups verwendet. Für ein
neues Release zuerst dort die Version erhöhen.

Danach baut ein Aufruf zuerst die EXE und dann das Setup:

```powershell
powershell -ExecutionPolicy Bypass -File .\build-installer.ps1
```

Ergebnis:

```text
dist\WinCtrl-Setup-1.0.0.exe
```

Mit `-SkipExeBuild` wird eine bereits vorhandene `dist\WinCtrl.exe`
verwendet. Das Installer-Skript liegt unter `installer\WinCtrl.iss`.
Liegt beim Bauen ein Ordner `release-sources` vor (z. B. mit den
pystray-Quellen), wird er unter `sources` mit installiert.

## Tests

Die Python-Testdateien befinden sich unter `tests`.

Die automatisierten Executor-Tests ersetzen Desktop- und Systemaktionen
teilweise durch Mocks. Sie ersetzen keine manuellen Tests der Windows-EXE,
der ioBroker-Verbindung oder des Autostarts.

Alle Tests ausführen:

```powershell
python -m unittest discover -s tests
```

Der Release-Workflow führt die Tests vor dem Build aus.

## Sicherheit und Einschränkungen

- WinCtrl kann Eingaben simulieren und Programme im Kontext des angemeldeten
  Benutzers ausführen.
- Den Kommandoserver nicht ungeschützt ins Internet veröffentlichen.
- Einen eigenen starken Token verwenden und nicht weitergeben.
- Die IP-Whitelist bei Bedarf auf die berechtigten Clients begrenzen.
- Der Kommandoserver verwendet in dieser Version HTTP, nicht HTTPS.
- Herunterfahren muss gesondert in den Einstellungen freigegeben werden.
- Ein manueller Abbruch beendet den Aktions-Worker. Bereits ausgeführte
  Aktionen werden nicht rückgängig gemacht.
- Persönliche Konfiguration, Tokens und Logs gehören nicht ins Repository.

## Projektstatus

Der aktuelle Release ist 0.1.5.
Ein erfolgreicher lokaler Funktionstest ist keine vollständige
Kompatibilitätsprüfung für alle Windows-Systeme.

## Lizenz

Der eigene Projektcode steht unter der MIT-Lizenz. Siehe `LICENSE`.

Verwendete Drittanbieter-Komponenten und Ressourcen unterliegen ihren
jeweiligen Lizenzen.
