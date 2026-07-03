# pnl-kokpit

Skill do **Claude Code**, który buduje i prowadzi kokpit finansowy **P&L Twojej firmy w
Google Sheets** - takim samym workflow, jaki zwykle stawia się ręcznie miesiącami. Dla
polskich firm (JDG / sp. z o.o.): NBP, VAT, split payment, faktury KSeF.

Raz przechodzisz krótki onboarding (kilka pytań o to, co chcesz widzieć - kategorie
kosztów, marża core, wynagrodzenie właściciela, koszty prywatne). Potem co miesiąc
wrzucasz faktury i wyciąg do folderu i mówisz Claude'owi **"rozlicz czerwiec"** - reszta
dzieje się sama, z twardą kontrolą sum co do grosza.

## Co dostajesz w arkuszu

7 zakładek, budowanych z Twojej konfiguracji:
- **Dashboard** - przychody, koszty, zysk operacyjny, **wynik gotówkowy** (realna gotówka:
  opłacone przychody minus opłacone koszty), marża %, w podziale miesiąc / kwartał / rok.
  Opcjonalnie: zysk przed/po Twoim wynagrodzeniu, VAT poglądowo, **marża core** (np. "ile
  firma zarabia bez kosztów samochodu").
- **Przychody** i **Koszty** - pozycje z dropdownami (statusy, kategorie, waluty, VAT).
- **Klienci** - przychód per klient.
- **Koszty wg kategorii** - na co idzie kasa (miesiąc + rok + % udziału).
- **Salda i rekoncyliacja** - salda subkont spinane co do grosza z wyciągiem + listy braków
  (faktury do uzupełnienia, nieopłacone).
- **Listy** - słowniki dropdownów.

## Jak liczy

- Wynik **memoriałowo** (wg daty wystawienia faktury); wyciąg daje status zapłaty, wynik
  gotówkowy i kontrolę sald.
- Kurs walut: średni **NBP** z dnia. Split payment (rachunek VAT) i przewalutowania - tylko
  salda, poza wynikiem.
- **Twarde kontrole**: sumy z wyciągu i faktur muszą się zgadzać co do grosza, salda subkont
  diff 0.00 - inaczej nic nie trafia do arkusza.

## Instalacja

```bash
git clone https://github.com/Bartindigital/pnl-kokpit ~/.claude/skills/pnl-kokpit
```
Potem w Claude Code powiedz: **"załóż mi P&L firmy"**. Skill przeprowadzi Cię przez
onboarding (w tym ~10-minutowy, jednorazowy setup darmowego dostępu do Google Sheets).

Wymagania: Claude Code, Python 3.11+, konto Google.

## Prywatność

Twoje dane finansowe **zostają na Twoim komputerze**. Skill:
- nie wysyła danych do żadnego zewnętrznego serwisu - zapisuje wyłącznie do **Twojego**
  arkusza Google, przez **Twój** service account;
- trzyma wyciągi/faktury i pliki robocze lokalnie (są w `.gitignore`);
- zakłada projekt z lokalnym gitem i hookiem blokującym przypadkowy push.

Kod skilla nie zawiera żadnych danych - wszystko, co firmowe, jest w Twoim `config.yaml`.

## Ograniczenia (v1)

- Język polski; realia podatkowe PL.
- Jeden rok kalendarzowy = jeden arkusz (nowy rok = nowy arkusz).
- Pliki wrzucasz ręcznie (brak integracji z API KSeF / banków).
- Biblioteka parserów wyciągów startuje z ING; inny bank Claude obsłuży przez ekstrakcję
  z kontrolą sum i może dopisać parser.

## Współtworzenie

Parsery kolejnych banków mile widziane - dodaj `parsers/<bank>.py` wg kontraktu
(`references/bank-parsing.md`), **bez żadnych danych z wyciągu**, i wyślij PR.

## Licencja

MIT.
