"""Det som ska hålla sidan igång utan tillsyn. Inga nätverksanrop."""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import jobbsok  # noqa: E402


def annons(i=1, **extra):
    return {"id": str(i), "headline": "Lagerarbetare", "description": {"text": "Hej"}, "employer": {"name": "X"}, **extra}


def kor(monkeypatch, ut, platsbanken, kommunen):
    def las_kommunen(redan):
        if isinstance(kommunen, Exception):
            raise kommunen
        return kommunen
    monkeypatch.setattr(jobbsok, "hamta", lambda k: list(platsbanken))
    monkeypatch.setattr(jobbsok, "hamta_kommunen", las_kommunen)
    monkeypatch.setattr(sys, "argv", ["jobbsok.py", "--ut", str(ut), "--logg", str(ut / "data")])
    monkeypatch.setattr(sys.stdout, "reconfigure", lambda **k: None, raising=False)
    jobbsok.main()
    return jobbsok.forra_sidan(ut)


K = annons("varbi-1", _kalla="Kommunen")


def test_tomt_eller_halverat_svar_ror_inte_sidan(monkeypatch, tmp_path):
    kor(monkeypatch, tmp_path, [annons(i) for i in range(10)], [K])
    for antal in (0, 4):
        with pytest.raises(SystemExit):
            kor(monkeypatch, tmp_path, [annons(i) for i in range(antal)], [K])
    assert len(jobbsok.forra_sidan(tmp_path)["jobb"]) == 11


def test_halverat_godtas_efter_tva_dygn():
    gammal = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)).isoformat()
    forra = {"uppdaterad": gammal, "jobb": [{"kalla": "Platsbanken"}] * 10}
    assert jobbsok.rimligt(4, forra) and not jobbsok.rimligt(0, forra)


def test_kommunen_nere_behaller_annonserna_i_tre_dygn(monkeypatch, tmp_path):
    kor(monkeypatch, tmp_path, [annons()], [K])
    nere = ConnectionError("nere")
    assert len(kor(monkeypatch, tmp_path, [annons()], nere)["jobb"]) == 2
    monkeypatch.setattr(jobbsok, "alder", lambda tid: dt.timedelta(days=4))
    assert len(kor(monkeypatch, tmp_path, [annons()], nere)["jobb"]) == 1


def test_en_trasig_annons_stoppar_inte_resten(capsys):
    trasig = {"headline": "saknar id"}
    assert len(jobbsok.analysera_alla([annons(i) for i in range(5)] + [trasig])) == 5
    with pytest.raises(SystemExit):
        jobbsok.analysera_alla([trasig] * 5)


def test_tom_annonstext_kraschar_inte():
    assert jobbsok.analysera(annons(description={"text": None}))["hog"] == "passar"


def test_taggar_i_annonser_kan_inte_paverka_sidan(tmp_path):
    j = jobbsok.analysera(annons(headline="</script><!--<script>alert(1)"))
    jobbsok.skriv_sida([j], tmp_path, "Halmstad")
    assert "alert(1)" in (t := (tmp_path / "index.html").read_text(encoding="utf-8"))
    assert "<script>alert" not in t and "<!--<" not in t
    assert jobbsok.forra_sidan(tmp_path)["jobb"][0]["rubrik"].startswith("</script>")


@pytest.mark.parametrize("url, ut", [
    ("https://a.se/x", "https://a.se/x"), ("www.a.se/jobb", "https://www.a.se/jobb"),
    ("javascript:alert(1)", ""), ("data:text/html,x", ""), (None, ""),
])
def test_bara_webbadresser(url, ut):
    assert jobbsok.webblank(url) == ut


def test_arbetsgivarkorten_ar_hela():
    from datetime import date
    for a in jobbsok.ARBETSGIVARE:
        assert a["namn"] and a["text"] and a["url"].startswith(("https://", "mailto:"))
        for x in (a, a.get("nu", {})):
            if "till" in x:
                date.fromisoformat(x["till"])
