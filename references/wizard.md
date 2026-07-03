# Wizard onboardingu (prowadzisz rozmowę i budujesz projekt)

Uruchamiasz to, gdy użytkownik chce założyć kokpit ("załóż P&L", "kokpit finansowy")
i w bieżącym katalogu NIE ma jeszcze `config.yaml` z kluczem `firma`.

Zasada: pytaj krokami (używaj AskUserQuestion tam, gdzie wybór), każde pytanie z sensownym
domyślnym wariantem. Odpowiedzi zbierasz do `config.yaml` (baza: `templates/config.example.yaml`
z tego skilla). Nie zaczynaj pracy wykonawczej - to onboarding.

## Krok 0 - środowisko

- Zapytaj o nazwę katalogu projektu (domyślnie `Finanse <Firma>` w bieżącym miejscu).
- Utwórz projekt i venv:
  ```bash
  python3 -m venv .venv && .venv/bin/pip install gspread pymupdf pyyaml certifi
  ```
  (`certifi` zapewnia CA bundle - bez niego świeży Python z python.org na macOS
  wywala `SSL: CERTIFICATE_VERIFY_FAILED` przy pobieraniu kursów NBP.)
- Sprawdź, czy jest już klucz SA (`~/.config/pnl-kokpit/gsa.json`). Jeśli nie - przejdź
  przez `setup-google.md` (możesz to zrobić w kroku 8, ale zapowiedz to teraz).

## Krok 1 - firma
- `firma.nazwa`, `firma.forma` (jdg / spzoo), `firma.nip`, `firma.wlasciciel` (imię i nazwisko),
  `start` (pierwszy miesiąc kokpitu, format YYYY-MM). Arkusz obejmie cały rok ze `start`.

## Krok 2 - konta
- `bank.nazwa`: który bank (decyduje o parserze; jeśli jest `parsers/<bank>.py` - super,
  jeśli nie - użyjesz protokołu agentowego z `bank-parsing.md`, to OK).
- `waluty`: lista walut kont/faktur (np. [PLN, EUR]).
- `bank.subkonta`: mapa końcówka-rachunku → nazwa subkonta. Poproś użytkownika o końcówki
  (ostatnie 4 cyfry) numerów jego rachunków z wyciągu.
- `bank.vat_split`: czy ma osobny rachunek VAT (split payment)? (typowo tak dla VAT-owca).

## Krok 3 - wynagrodzenie właściciela
- Czy wypłacasz sobie wynagrodzenie/zaliczki z firmy? Jeśli tak → `moduly.wynagrodzenie_wlasciciela.enabled: true`
  i `frazy` (fragmenty tytułów przelewów, domyślnie ["wynagrodzenie"]). Dashboard pokaże
  zysk PRZED i PO wynagrodzeniu.

## Krok 4 - wydatki prywatne przez firmę
- Czy zdarza się płacić firmowym kontem rzeczy prywatne? Jeśli tak → `moduly.charakter: true`
  (kolumna Firmowy/Prywatny/Mieszany + metryka kosztów prywatnych) oraz
  `moduly.kategorie_prywatne` (kategorie domyślnie oznaczane jako prywatne, np. Zdrowie).

## Krok 5 - kategorie kosztów
- Pokaż startową listę kategorii z `templates/config.example.yaml` (~16 pozycji). Zapytaj,
  co dodać/usunąć. Zapisz do `kategorie`. (Frazy `frazy_kategorii` możesz zostawić domyślne
  i dopytać o 2-3 specyficzne dla użytkownika, np. stały dostawca oprogramowania.)
- Pilnuj: każda kategoria z `frazy_kategorii` i `marza_core.wyklucz_kategorie` MUSI być na
  liście `kategorie` (config_loader to waliduje).

## Krok 6 - marża core (metryka niestandardowa)
- Czy chcesz osobną marżę z wyłączeniem wybranych kategorii (np. "ile zarabia firma bez
  kosztów auta")? Jeśli tak → `marza_core.enabled: true`, `nazwa`, `wyklucz_kategorie`
  (np. ["Leasing i samochód", "Paliwo"]). Koszty prywatne wyłączą się automatycznie, jeśli
  moduł charakter jest włączony.

## Krok 7 - klienci i VAT
- `moduly.klienci`: zakładka z przychodami per klient? (domyślnie tak).
- `moduly.vat_poglad`: wiersze VAT należny/naliczony/saldo na dashboardzie (pogląd)? (domyślnie tak).
- Bankomat: `moduly.pozyczka_bankomat` (wypłaty gotówki = pożyczka właściciela, poza kosztami) -
  włącz, jeśli użytkownik wybiera gotówkę z bankomatu firmową kartą.

## Krok 8 - Google
- Przeprowadź `setup-google.md`. Efekt: `arkusz.sheet_key` i `arkusz.gsa_json` w config.yaml,
  udany test dostępu.

## Krok 9 - scaffold
Zbuduj projekt (nie ręcznie - skopiuj z tego skilla):
```bash
SKILL=~/.claude/skills/pnl-kokpit           # katalog tego skilla
cp -r "$SKILL/templates/scripts" ./scripts
mkdir -p parsers && [ -f "$SKILL/templates/parsers/<bank>.py" ] && cp "$SKILL/templates/parsers/<bank>.py" parsers/
cp "$SKILL/templates/gitignore.template" .gitignore
git init && cp "$SKILL/templates/pre-push.hook" .git/hooks/pre-push && chmod +x .git/hooks/pre-push
```
- Wygeneruj `config.yaml` z zebranych odpowiedzi (bazuj na `templates/config.example.yaml`).
- Wygeneruj `CLAUDE.md` z `templates/CLAUDE.md.template` (podmień `{{FIRMA}}`, `{{SHEET_URL}}`,
  `{{BANK}}`, `{{START}}`).
- Zbuduj arkusz: `source .venv/bin/activate && cd scripts && python3 build_sheet.py`.
- Pierwszy commit lokalny (`git add -A && git commit -m "kokpit start"`).
- Podaj użytkownikowi link do arkusza i powiedz co dalej: "utwórz folder `YYYY-MM/`,
  wrzuć wyciąg bankowy bezpośrednio do niego, a faktury do podfolderów
  `YYYY-MM/koszty/` (kosztowe) i `YYYY-MM/przychody/` (przychodowe), potem powiedz:
  rozlicz <miesiąc>".
