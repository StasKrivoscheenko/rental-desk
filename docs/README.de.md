# RentalDesk — Verwaltung der Gerätevermietung

[Українська](../README.md) · [Русский](README.ru.md) · [English](README.en.md) · [Polski](README.pl.md) · [Čeština](README.cs.md) · **Deutsch** · [Español](README.es.md) · [Français](README.fr.md)

Eine Webanwendung für Vermietbetriebe: gemeinsames Mietregister, Gerätekatalog, Kunden, Verträge und Übergabeprotokolle. Sie läuft auf Ihrem eigenen Windows-Computer, Mitarbeiter nutzen sie im Browser über das lokale Netzwerk.

## Funktionen

- **Vermietungen** — Suche, Statusfilter, Zeitraumbalken, CSV-Export, Rücknahme einer irrtümlichen Rückgabe.
- **Geräte** — Merkmale, Wert, Tagespreis, Status. Ein Gerät kann nicht zweimal für denselben Zeitraum vermietet werden.
- **Kunden** — Auswahl aus der Liste oder Suche per Telefonnummer; Angaben werden aus früheren Verträgen übernommen.
- **Dokumente** — Mietvertrag und Übergabeprotokoll zum Drucken oder als PDF. Leere Felder werden als Linie gedruckt.
- **Benutzer** — Administratoren und Mitarbeiter, Passwörter ändern und zurücksetzen.
- **8 Oberflächensprachen** — Umschalter auf jeder Seite.

## Schnellstart

1. Installieren Sie [Python 3.11 oder neuer](https://www.python.org/downloads/).
2. Doppelklicken Sie auf `RentalDesk-panel.cmd`. Der erste Start dauert etwa eine Minute und benötigt Internet.
3. Klicken Sie auf **Starten** und dann auf **Seite öffnen**.
4. Legen Sie das Administratorkonto an.

## Server-Panel

Das Panel steuert den Server ohne Befehle. Sie können es schließen: Der Server läuft weiter.

- Start, Stopp, Neustart und Serverstatus;
- Zugriff von anderen Computern im Netzwerk, Adresse und Port;
- Sicherungen erstellen und wiederherstellen;
- Programmaktualisierung von GitHub mit einem Klick oder aus einem ZIP-Archiv. Zuerst wird die Datenbank gesichert; startet die neue Version nicht, kommt die vorherige zurück;
- neues Passwort für Benutzer, die es vergessen haben;
- Serverprotokoll.

## Dauerhafter Server

Damit der Server mit Windows startet und täglich sichert, öffnen Sie PowerShell als Administrator im Programmordner und führen Sie den Befehl unten aus. Danach nutzen Sie die Verknüpfung **RentalDesk - сервер** auf dem Desktop. Die Datenbank liegt dann in `C:\ProgramData\RentalDesk`, getrennt von der im Programmordner.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Installierte Version aktualisieren

Klicken Sie im Panel auf **Nach Updates suchen**: Gibt es auf GitHub eine neuere Version, lädt das Panel sie herunter und installiert sie. Ohne Internet klicken Sie auf **Aus Datei aktualisieren…** und wählen die ZIP-Datei. Verglichen wird die Nummer in `rentaldesk/version.py`; erhöhen Sie sie daher mit jeder Veröffentlichung. Ist die installierte Version älter als 2.0, führen Sie einmalig `update_server.ps1` aus dem Ordner der neuen Version als Administrator aus. Das Archiv erstellt `package_server.ps1`.

## Sprachen

Jeder Benutzer wählt die Sprache im eigenen Browser, die Standardsprache legt das Server-Panel fest. Vertrag und Protokoll sind immer auf Ukrainisch, da es Rechtstexte sind. Für eine neue Sprache legen Sie `rentaldesk/locales/<Code>.json` nach dem Muster der vorhandenen Dateien an und ergänzen eine Zeile in `LANGUAGES` in `rentaldesk/i18n.py`.

## Sicherheit

Das Programm ist für das lokale Netzwerk gedacht und nutzt HTTP. Geben Sie den Port nicht im Internet frei. Die Datenbank enthält personenbezogene Daten: `rentals.sqlite3`, `backups` und `config.json` gehören nicht ins Repository.

## Für Entwickler

`demo_data.py` fügt Beispieldaten hinzu, `demo_data.py --remove` entfernt sie. Die Tests verwenden temporäre Datenbanken:

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Aufbau

| | |
| --- | --- |
| `rentaldesk/` | Logik der Seite und Übersetzungen |
| `templates/`, `static/` | Seiten, Stile, Skripte |
| `server_manager.py`, `server_admin.py` | Server-Panel und seine Logik |
| `contract_template.md` | Text von Vertrag und Protokoll |
| `*.ps1`, `backup_db.py`, `restore_db.py` | Installation, Aktualisierung, Sicherungen |
