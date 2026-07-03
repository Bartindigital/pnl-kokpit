"""Średni kurs NBP (tabela A) dla (waluta, data). PLN=1.0.
Dzień wolny/brak publikacji (HTTP 404) -> cofamy do ostatniego dnia publikacji (max 8 dni).
Błąd przejściowy (timeout/sieć/uszkodzona odpowiedź) NIE jest mylony z dniem wolnym -
propagujemy go, żeby nie zapisać do cache złego kursu z sąsiedniego dnia.
Cache w <root>/data/fx_cache.json.
"""
import datetime as dt
import json
import urllib.error
import urllib.request

import config_loader

_cache = None
_cache_path = None


class RateNotPublished(Exception):
    """NBP nie ma kursu dla tej daty (dzień wolny) - należy cofnąć się o dzień."""


def reset_cache():
    """Do testów: wymusza ponowne wczytanie cache przy następnym mid()."""
    global _cache, _cache_path
    _cache, _cache_path = None, None


def _ensure_cache():
    global _cache, _cache_path
    if _cache is None:
        cfg = config_loader.load()
        cfg.data_dir.mkdir(exist_ok=True)
        _cache_path = cfg.data_dir / "fx_cache.json"
        _cache = json.loads(_cache_path.read_text()) if _cache_path.exists() else {}


def _ssl_context():
    """Kontekst SSL z bundle certifi, jeśli dostępny (macOS python.org bywa bez CA)."""
    try:
        import ssl
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


def _default_fetch(url):
    """Zwraca JSON; HTTP 404 -> RateNotPublished; błąd przejściowy -> 2 ponowienia, potem propaguj."""
    ctx = _ssl_context()
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=15, context=ctx) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise RateNotPublished(url)
            last = e
        except Exception as e:  # timeout, URLError, uszkodzony JSON
            last = e
    raise last if last else RuntimeError(f"Nieudane pobranie kursu: {url}")


def mid(currency: str, date: str, fetch=None) -> float:
    currency = currency.upper()
    if currency == "PLN":
        return 1.0
    _ensure_cache()
    fetch = fetch or _default_fetch
    key = f"{currency}:{date}"
    if key in _cache:
        return _cache[key]
    d = dt.date.fromisoformat(date)
    for _ in range(8):
        url = (f"https://api.nbp.pl/api/exchangerates/rates/A/"
               f"{currency}/{d.isoformat()}/?format=json")
        try:
            rate = fetch(url)["rates"][0]["mid"]
        except RateNotPublished:
            d -= dt.timedelta(days=1)         # dzień wolny -> cofnij o dzień
            continue
        _cache[key] = rate                     # cache pod ORYGINALNĄ datą zapytania
        _cache_path.write_text(json.dumps(_cache, indent=2))
        return rate
    raise RuntimeError(f"Brak kursu NBP dla {currency} {date} - sprawdź walutę/datę")


if __name__ == "__main__":
    import sys
    cur, date = sys.argv[1], sys.argv[2]
    print(f"{cur} {date}: {mid(cur, date)}")
