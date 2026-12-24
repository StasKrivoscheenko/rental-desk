# RentalDesk — ewidencja najmu sprzętu

[Українська](../README.md) · [Русский](README.ru.md) · [English](README.en.md) · **Polski** · [Čeština](README.cs.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md)

Aplikacja internetowa dla wypożyczalni: wspólny rejestr najmów, katalog sprzętu, klienci, umowy i protokoły. Działa na Twoim komputerze z Windows, a pracownicy korzystają z niej w przeglądarce w sieci lokalnej.

## Możliwości

- **Najmy** — wyszukiwanie, filtry stanu, pasek okresu, eksport CSV, cofanie omyłkowego zwrotu.
- **Sprzęt** — parametry, wartość, cena za dobę, stan. Tego samego sprzętu nie da się wydać dwa razy w tych samych dniach.
- **Klienci** — wybór z listy lub wyszukiwanie po telefonie; dane uzupełniają się z wcześniejszych umów.
- **Dokumenty** — umowa najmu i protokół do druku lub PDF. Puste pola drukują się jako linia.
- **Użytkownicy** — administratorzy i pracownicy, zmiana i resetowanie haseł.
- **8 języków interfejsu** — przełącznik na każdej stronie.

## Szybki start

1. Zainstaluj [Python 3.11 lub nowszy](https://www.python.org/downloads/).
2. Kliknij dwukrotnie `RentalDesk-panel.cmd`. Pierwsze uruchomienie trwa około minuty i wymaga internetu.
3. Naciśnij **Uruchom**, a potem **Otwórz stronę**.
4. Utwórz konto administratora.

## Panel serwera

Panel steruje serwerem bez poleceń. Można go zamknąć: serwer będzie działać dalej.

- uruchamianie, zatrzymywanie, restart i stan serwera;
- dostęp z innych komputerów w sieci, adres i port;
- kopie zapasowe: tworzenie i przywracanie;
- aktualizacja programu z GitHuba jednym przyciskiem lub z archiwum ZIP. Najpierw powstaje kopia bazy, a jeśli nowa wersja się nie uruchomi, wraca poprzednia;
- nowe hasło dla użytkownika, który je zapomniał;
- dziennik serwera.

## Stały serwer

Aby serwer uruchamiał się z Windows i codziennie tworzył kopię, otwórz PowerShell jako administrator w folderze programu i wykonaj poniższe polecenie. Potem używaj skrótu **RentalDesk - сервер** na pulpicie. Baza będzie w `C:\ProgramData\RentalDesk`, oddzielnie od bazy w folderze programu.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_server.ps1
```

### Aktualizacja zainstalowanej wersji

W panelu naciśnij **Sprawdź aktualizacje**: jeśli na GitHubie jest nowsza wersja, panel sam ją pobierze i zainstaluje. Bez internetu naciśnij **Aktualizuj z pliku…** i wybierz ZIP. Wersje są porównywane według numeru w `rentaldesk/version.py`, więc zwiększaj go przy każdym wydaniu. Jeśli zainstalowana wersja jest starsza niż 2.0, uruchom raz `update_server.ps1` z folderu nowej wersji jako administrator. Archiwum tworzy `package_server.ps1`.

## Języki

Każdy użytkownik wybiera język w swojej przeglądarce, a domyślny ustawia panel serwera. Umowa i protokół są zawsze po ukraińsku, bo to teksty prawne. Aby dodać język, utwórz `rentaldesk/locales/<kod>.json` na wzór istniejących i dodaj wiersz do `LANGUAGES` w `rentaldesk/i18n.py`.

## Bezpieczeństwo

Program jest przeznaczony do sieci lokalnej i działa przez HTTP. Nie udostępniaj jego portu w internecie. Baza zawiera dane osobowe: nie dodawaj `rentals.sqlite3`, `backups` ani `config.json` do repozytorium.

## Dla programistów

`demo_data.py` dodaje dane przykładowe, a `demo_data.py --remove` je usuwa. Testy używają tymczasowych baz:

```powershell
.venv\Scripts\python -m unittest discover tests
```

### Struktura

| | |
| --- | --- |
| `rentaldesk/` | logika strony i tłumaczenia |
| `templates/`, `static/` | strony, style, skrypty |
| `server_manager.py`, `server_admin.py` | panel serwera i jego logika |
| `contract_template.md` | tekst umowy i protokołu |
| `*.ps1`, `backup_db.py`, `restore_db.py` | instalacja, aktualizacja, kopie |
