# RentalDesk — equipment rental management

[Українська](../README.md) · [Русский](README.ru.md) · **English** · [Polski](README.pl.md) · [Čeština](README.cs.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md)

A web app for equipment rental shops: a shared rental register, equipment catalogue, clients, contracts and handover acts. It runs on your own Windows computer, and employees use it from a browser on the local network.

## Features

- **Rentals** — search, status filters, a rental period bar, CSV export, undo for a mistaken return.
- **Equipment** — specifications, value, price per day, status. The same item cannot be rented out twice for the same dates.
- **Clients** — pick from a list or search by phone; their details are filled in from earlier contracts.
- **Documents** — a rental contract and handover act for printing or PDF. Empty fields print as a blank line.
- **Users** — administrators and employees, password change and reset.
- **8 interface languages** — a switch on every page.

## Quick start

1. Install [Python 3.11 or newer](https://www.python.org/downloads/).
2. Double-click `RentalDesk-panel.cmd`. The first run takes about a minute and needs internet access.
3. Press **Start**, then **Open the site**.
4. Create the administrator account.

## Server panel

The panel controls the server without any commands. You can close it: the server keeps running.

- start, stop, restart and server status;
- access from other computers on the network, address and port;
- backups: create and restore;
- program updates from GitHub with one button, or from a ZIP archive. The database is backed up first, and if the new version does not start, the previous one is put back;
- a new password for a user who forgot theirs;
- the server log.

## Permanent server

To start the server with Windows and back up daily, open PowerShell as administrator in the program folder and run the command below. Then use the **RentalDesk - сервер** shortcut on the desktop. Its database lives in `C:\ProgramData\RentalDesk`, separate from the one in the program folder.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Updating an installed version

In the panel, press **Check for updates**: if GitHub has a newer version, the panel downloads and installs it. Without internet, press **Update from a file…** and choose the ZIP. Versions are compared by the number in `rentaldesk/version.py`, so increase it with every release. If the installed version is older than 2.0, run `update_server.ps1` from the new version’s folder once, as administrator. `package_server.ps1` builds the update archive.

## Languages

Each user picks a language in their own browser; the server panel sets the default. The contract and handover act are always in Ukrainian because they are legal texts. To add a language, create `rentaldesk/locales/<code>.json` modelled on the existing files and add a line to `LANGUAGES` in `rentaldesk/i18n.py`.

## Security

The program is meant for a local network and uses plain HTTP. Do not expose its port to the internet. The database holds personal data: never commit `rentals.sqlite3`, `backups` or `config.json`.

## For developers

`demo_data.py` adds sample data and `demo_data.py --remove` removes it. The tests use temporary databases:

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Structure

| | |
| --- | --- |
| `rentaldesk/` | site logic and translations |
| `templates/`, `static/` | pages, styles, scripts |
| `server_manager.py`, `server_admin.py` | server panel and its logic |
| `contract_template.md` | contract and handover act text |
| `*.ps1`, `backup_db.py`, `restore_db.py` | installation, updates, backups |
