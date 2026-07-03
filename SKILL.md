---
name: pnl-kokpit
description: >
  Zbuduj i prowadź kokpit finansowy P&L firmy w Google Sheets. Onboarding przez
  pytania (kategorie kosztów, marża core, moduły jak wynagrodzenie właściciela czy
  koszty prywatne), potem comiesięczne rozliczanie wyciągu bankowego i faktur
  (KSeF XML / PDF) z twardymi kontrolami sum, do arkusza z dashboardem (miesiąc/
  kwartał/rok), saldami subkont i kosztami wg kategorii. Dla polskich firm (JDG /
  sp. z o.o.): NBP, VAT, split payment, KSeF. Dane zostają lokalnie u użytkownika,
  w jego arkuszu, przez jego service account. Use when: "załóż P&L", "kokpit
  finansowy", "monitoring finansów firmy", "rozlicz <miesiąc>", "zaktualizuj P&L",
  "policz wynik firmy", "company P&L in Google Sheets".
---

# pnl-kokpit

Kokpit kasowo-memoriałowy P&L w Google Sheets: onboarding + comiesięczne rozliczanie
finansów firmy. Skrypty są sterowane `config.yaml` (zero danych firmowych w kodzie);
agent wkracza tylko na brzegach (nieznany bank, ekstrakcja faktur PDF).

## Routing - co robić

1. **Brak `config.yaml` z kluczem `firma` w bieżącym projekcie** → pierwszy raz →
   przeprowadź onboarding wg `references/wizard.md` (a gdy brak klucza service account:
   `references/setup-google.md`). Najpierw jednak, jeśli nie było jeszcze brainstormingu
   o zakresie metryk - dopytaj krótko, potem wizard.
2. **Jest projekt, użytkownik mówi "rozlicz <miesiąc>" / "zaktualizuj P&L"** →
   `references/runbook.md` (pełny pipeline z kontrolami).
3. **Bank bez parsera** (`parse_statement.py` exit 2) → `references/bank-parsing.md`.
4. **Zmiana konfiguracji** (kategorie, moduły, metryki) → edytuj `config.yaml`, potem
   `python3 scripts/build_sheet.py`; sekcja "Poprawki" w `runbook.md`.
5. **Pytania o model** (memoriał vs kasa, VAT, edge case'y) → `references/model-finansowy.md`.

## Zasady twarde

- **Żadna liczba nie trafia do arkusza, jeśli kontrole nie przeszły** (`checks.py statement`,
  `checks.py invoices`, salda diff 0.00 w `reconcile.py`). Fail = zatrzymaj się, pokaż
  problem i propozycję naprawy.
- Wszystkie komendy w venv projektu (`source .venv/bin/activate`), z katalogu `scripts/`.
- Dane użytkownika (wyciągi, faktury, `data/`) zostają lokalnie; do arkusza (jego, przez
  jego service account) idą tylko wyliczone wiersze i formuły. Projekt nigdy nie idzie na
  zdalne git (hook pre-push blokuje).

## Mapa skilla

- `references/wizard.md` - onboarding krok po kroku → `config.yaml` + scaffold projektu.
- `references/setup-google.md` - service account + udostępnienie arkusza (~10 min, raz).
- `references/runbook.md` - miesięczny pipeline + kontrole must-pass.
- `references/bank-parsing.md` - protokół agent+oracle dla nieznanego banku + pisanie parsera.
- `references/model-finansowy.md` - zasady modelu, moduły, edge case'y, słowniczek.
- `templates/scripts/` - skrypty pipeline'u (config-driven), kopiowane do projektu.
- `templates/parsers/ing.py` - parser ING (pierwszy w bibliotece).
- `templates/config.example.yaml`, `CLAUDE.md.template`, `gitignore.template`, `pre-push.hook`.

## Wymagania

- Claude Code + Python 3.11+ (venv projektu z `gspread`, `pymupdf`, `pyyaml`).
- Konto Google (darmowy service account + jeden arkusz).
- Faktury jako pliki (KSeF XML zalecane; PDF działa) + wyciąg bankowy (PDF/CSV).
