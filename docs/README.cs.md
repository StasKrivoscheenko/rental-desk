# RentalDesk — evidence pronájmu techniky

[Українська](../README.md) · [Русский](README.ru.md) · [English](README.en.md) · [Polski](README.pl.md) · **Čeština** · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md)

Webová aplikace pro půjčovny: společný registr pronájmů, katalog techniky, klienti, smlouvy a předávací protokoly. Běží na vašem počítači s Windows a zaměstnanci ji používají v prohlížeči v místní síti.

## Funkce

- **Pronájmy** — hledání, filtry podle stavu, ukazatel období, export CSV, zrušení omylem zadaného vrácení.
- **Technika** — parametry, hodnota, cena za den, stav. Stejnou techniku nelze půjčit dvakrát na stejné dny.
- **Klienti** — výběr ze seznamu nebo hledání podle telefonu; údaje se doplní z předchozích smluv.
- **Dokumenty** — nájemní smlouva a protokol k tisku nebo do PDF. Prázdná pole se tisknou jako linka.
- **Uživatelé** — správci a zaměstnanci, změna a obnovení hesel.
- **8 jazyků rozhraní** — přepínač na každé stránce.

## Rychlý start

1. Nainstalujte [Python 3.11 nebo novější](https://www.python.org/downloads/).
2. Dvakrát klikněte na `RentalDesk-panel.cmd`. První spuštění trvá asi minutu a vyžaduje internet.
3. Stiskněte **Spustit** a potom **Otevřít web**.
4. Vytvořte účet správce.

## Panel serveru

Panel ovládá server bez příkazů. Můžete ho zavřít, server poběží dál.

- spuštění, zastavení, restart a stav serveru;
- přístup z jiných počítačů v síti, adresa a port;
- zálohy: vytvoření a obnova;
- aktualizace programu z GitHubu jedním tlačítkem nebo z archivu ZIP. Nejprve se zálohuje databáze, a pokud se nová verze nespustí, vrátí se předchozí;
- nové heslo pro uživatele, který ho zapomněl;
- protokol serveru.

## Trvalý server

Aby se server spouštěl s Windows a denně zálohoval, otevřete ve složce programu PowerShell jako správce a spusťte příkaz níže. Potom používejte zástupce **RentalDesk - сервер** na ploše. Databáze bude v `C:\ProgramData\RentalDesk`, odděleně od databáze ve složce programu.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Aktualizace nainstalované verze

V panelu stiskněte **Zkontrolovat aktualizace**: je-li na GitHubu novější verze, panel ji sám stáhne a nainstaluje. Bez internetu stiskněte **Aktualizovat ze souboru…** a vyberte ZIP. Verze se porovnávají podle čísla v `rentaldesk/version.py`, proto je s každým vydáním zvyšte. Je-li nainstalovaná verze starší než 2.0, spusťte jednou jako správce `update_server.ps1` ze složky nové verze. Archiv vytvoří `package_server.ps1`.

## Jazyky

Každý uživatel si volí jazyk ve svém prohlížeči, výchozí nastavuje panel serveru. Smlouva a protokol jsou vždy v ukrajinštině, protože jde o právní texty. Chcete-li přidat jazyk, vytvořte `rentaldesk/locales/<kód>.json` podle stávajících souborů a přidejte řádek do `LANGUAGES` v `rentaldesk/i18n.py`.

## Bezpečnost

Program je určen pro místní síť a používá HTTP. Nezpřístupňujte jeho port na internetu. Databáze obsahuje osobní údaje: nevkládejte `rentals.sqlite3`, `backups` ani `config.json` do repozitáře.

## Pro vývojáře

`demo_data.py` přidá ukázková data, `demo_data.py --remove` je odstraní. Testy používají dočasné databáze:

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Struktura

| | |
| --- | --- |
| `rentaldesk/` | logika webu a překlady |
| `templates/`, `static/` | stránky, styly, skripty |
| `server_manager.py`, `server_admin.py` | panel serveru a jeho logika |
| `contract_template.md` | text smlouvy a protokolu |
| `*.ps1`, `backup_db.py`, `restore_db.py` | instalace, aktualizace, zálohy |
