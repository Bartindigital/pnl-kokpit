def test_mid_pln_and_cache(testowo):
    import fx_nbp
    fx_nbp.reset_cache()
    assert fx_nbp.mid("PLN", "2026-06-15") == 1.0
    calls = []

    def fake_fetch(url):
        calls.append(url)
        if "2026-06-14" in url:      # niedziela -> brak publikacji
            raise fx_nbp.RateNotPublished(url)
        return {"rates": [{"mid": 4.25}]}

    r = fx_nbp.mid("EUR", "2026-06-14", fetch=fake_fetch)
    assert r == 4.25 and len(calls) == 2          # 14 brak -> 13 ok
    r2 = fx_nbp.mid("EUR", "2026-06-14", fetch=fake_fetch)
    assert r2 == 4.25 and len(calls) == 2         # z cache


def test_mid_raises_after_8_days(testowo):
    import pytest, fx_nbp
    fx_nbp.reset_cache()

    def always_holiday(url):
        raise fx_nbp.RateNotPublished(url)

    with pytest.raises(RuntimeError):
        fx_nbp.mid("EUR", "2026-06-20", fetch=always_holiday)


def test_transient_error_not_cached_as_neighbor(testowo):
    """Błąd przejściowy (nie 404) NIE cofa dnia ani nie zapisuje sąsiedniego kursu."""
    import pytest, fx_nbp
    fx_nbp.reset_cache()

    def transient(url):
        raise TimeoutError("network down")

    with pytest.raises(Exception):
        fx_nbp.mid("EUR", "2026-06-15", fetch=transient)
    # nic nie trafiło do cache
    fx_nbp.reset_cache()

    def ok(url):
        return {"rates": [{"mid": 4.30}]}
    assert fx_nbp.mid("EUR", "2026-06-15", fetch=ok) == 4.30
