"""Tester för annonsloggen (logg.py)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import jobbsok  # noqa: E402
import logg  # noqa: E402

BADA = {"Platsbanken", "Kommunen"}


def p(id, rubrik="Lagerarbetare", arbetsgivare="X AB", kalla="Platsbanken", **extra):
    return {"id": id, "kalla": kalla, "rubrik": rubrik, "arbetsgivare": arbetsgivare,
            "grupp": "lager", "passform": "passar", **extra}


def hitta(rader, id):
    return next(r for r in rader if r["id"] == id)


def test_ny_borta_och_tillbaka():
    l = logg.uppdatera([], [p("1"), p("2", "Städare")], "2026-01-01", BADA)
    l = logg.uppdatera(l, [p("2", "Städare")], "2026-01-05", BADA)
    assert hitta(l, "1")["forst"] == "2026-01-01" and hitta(l, "1")["borta"] == "2026-01-05"
    l = logg.uppdatera(l, [p("1"), p("2", "Städare")], "2026-01-06", BADA)
    assert "borta" not in hitta(l, "1") and hitta(l, "1")["aterkom"] == 1


def test_samma_tjanst_igen_far_omgang():
    l = logg.uppdatera([], [p("1", "Sommarjobb 2026")], "2026-01-01", BADA)
    l = logg.uppdatera(l, [p("2", "Sommarjobb 2027!")], "2026-02-01", BADA)   # bytt samma dag
    assert (hitta(l, "2")["omgang"], hitta(l, "2")["forra"]) == (2, "1")
    l = logg.uppdatera(l, [], "2026-02-05", BADA)
    l = logg.uppdatera(l, [p("3", "Sommarjobb")], "2026-03-01", BADA)
    assert (hitta(l, "3")["omgang"], hitta(l, "3")["forra"]) == (3, "2")


def test_likadana_samtidigt_ar_dubblett_inte_omgang():
    l = logg.uppdatera([], [p("1"), p("2")], "2026-01-01", BADA)
    assert hitta(l, "2")["dubblett_av"] == "1" and "omgang" not in hitta(l, "2")


def test_kalla_nere_raknas_inte_som_borta():
    l = logg.uppdatera([], [p("1"), p("v", kalla="Kommunen")], "2026-01-01", BADA)
    l = logg.uppdatera(l, [p("1")], "2026-01-02", {"Platsbanken"})
    assert "borta" not in hitta(l, "v")


def test_halverad_kalla_sparras():
    alla = [p(str(i), f"Jobb {chr(97 + i)}") for i in range(24)]
    l = logg.uppdatera([], alla, "2026-01-01", BADA)
    l = logg.uppdatera(l, alla[:5], "2026-01-02", BADA)
    assert not any("borta" in r for r in l)


def test_forlangd_ansokningstid():
    l = logg.uppdatera([], [p("1", sista="2026-01-10")], "2026-01-01", BADA)
    l = logg.uppdatera(l, [p("1", sista="2026-01-20")], "2026-01-09", BADA)
    assert (hitta(l, "1")["sista_forst"], hitta(l, "1")["forlangd"]) == ("2026-01-10", 1)


def test_inga_personuppgifter_och_flera_korningar_samma_dag(tmp_path):
    a = {"id": "1", "headline": "Lagerarbetare", "description": {"text": "Ring Kim Testsson 070-1234567"},
         "employer": {"name": "X AB", "organization_number": "7001011234", "email": "kim@x.se"},
         "application_contacts": [{"name": "Kim Testsson", "telephone": "070-1234567"}],
         "application_details": {"email": "kim@x.se"}, "number_of_vacancies": 3}
    j = jobbsok.analysera(a)
    for _ in range(2):
        logg.logga(tmp_path, [j], [a], BADA, "2026-01-01")
    text = (tmp_path / "annonser.jsonl").read_text(encoding="utf-8")
    for hemligt in ("Kim", "070", "kim@", "7001011234"):
        assert hemligt not in text
    dagar = [json.loads(r) for r in (tmp_path / "dagar.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(dagar) == 1 and dagar[0]["platser"] == 3 and len(text.splitlines()) == 1


def test_yrkesgrupper():
    g = jobbsok.yrkesgrupp
    assert g("Fastighetsskötare", "", "") == "bygg"
    assert g("Barnskötare", "", "") == "barn"
    assert g("Receptionist, telefonist", "Receptionist", "First Camp") == "hotell"
    assert g("Receptionist, telefonist", "Receptionist", "Vårdcentralen") == "kontor"
    assert g("", "Vikarie inom lokalvård", "") == "stad"
