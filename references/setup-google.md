# Setup Google - service account (prowadź użytkownika krok po kroku)

Cel: użytkownik ma własny darmowy service account (SA), którym skrypty czytają i piszą
do JEGO arkusza. Robisz to RAZ na projekt. Prowadź użytkownika po jednym kroku,
czekaj na potwierdzenie. Całość ~10 minut.

Dlaczego SA, a nie connector Drive / logowanie: skrypty budują formuły, dropdowny i
zakładki przez Google Sheets API - connector MCP tego nie potrafi, a tokeny OAuth
wygasają. SA jest stały i działa bez przeglądarki.

## Kroki dla użytkownika

1. **Projekt GCP.** Wejdź na https://console.cloud.google.com → u góry "Select a project"
   → "New Project" → nazwa np. `pnl-kokpit` → Create. Poczekaj, wybierz ten projekt.

2. **Włącz API.** Menu → "APIs & Services" → "Enable APIs and Services" → wyszukaj i
   ENABLE dla obu: **Google Sheets API** oraz **Google Drive API**.

3. **Utwórz service account.** "APIs & Services" → "Credentials" → "Create Credentials"
   → "Service account". Nazwa np. `pnl-bot` → Create and Continue → role pomiń (Continue)
   → Done.

4. **Klucz JSON.** Kliknij utworzony SA → zakładka "Keys" → "Add Key" → "Create new key"
   → JSON → Create. Pobierze się plik. Zapisz go jako:
   `~/.config/pnl-kokpit/gsa.json`
   (utwórz katalog jeśli trzeba), a potem w terminalu: `chmod 600 ~/.config/pnl-kokpit/gsa.json`.
   To jest tajny klucz - nie commitować, nie wysyłać.

5. **Utwórz pusty arkusz.** Wejdź na https://sheets.new (na SWOIM koncie Google - arkusz
   ma być Twój, na Twoim Drive). Nadaj nazwę np. "{Firma} - P&L". Skopiuj URL.

6. **Udostępnij arkusz SA.** W arkuszu: "Udostępnij" (Share) → wklej **email SA**
   (pole `client_email` z pliku gsa.json, wygląda jak `...@...iam.gserviceaccount.com`)
   → rola **Edytor** → wyślij. (Odznacz powiadomienie mailowe - SA nie ma skrzynki.)

## Co robisz Ty (Claude) po tych krokach

- Odczytaj `client_email` z pliku gsa.json i podaj go użytkownikowi w kroku 6, żeby nie
  szukał sam:
  ```bash
  python3 -c "import json; print(json.load(open('$HOME/.config/pnl-kokpit/gsa.json'))['client_email'])"
  ```
- Z URL arkusza wyciągnij `sheet_key` (regex: `/d/([A-Za-z0-9_-]+)`), wpisz do
  `config.yaml` (`arkusz.sheet_key`) i ustaw `arkusz.gsa_json`.
- Test dostępu (`gspread` jest w venv projektu - użyj `.venv/bin/python3`, nie gołego
  `python3`; musi wypisać listę zakładek albo pustą listę bez błędu):
  ```bash
  .venv/bin/python3 -c "import gspread; print(gspread.service_account(filename='$HOME/.config/pnl-kokpit/gsa.json').open_by_key('SHEET_KEY').worksheets())"
  ```

## Typowe błędy

- **403 / PermissionError**: arkusz nie udostępniony SA albo udostępniony złemu mailowi.
  Sprawdź, że w Share jest dokładnie `client_email` z gsa.json jako Edytor. Sprawdź też,
  że włączone są OBA API (Sheets + Drive).
- **FileNotFoundError na gsa.json**: zła ścieżka w `config.yaml` (`arkusz.gsa_json`).
  Użyj pełnej ścieżki albo `~/...` (skrypt robi expanduser).
- **APIError / quota**: chwilowy limit - poczekaj minutę, spróbuj ponownie.
- **404 na open_by_key**: zły `sheet_key` (sprawdź, że to część URL między `/d/` a `/edit`).
