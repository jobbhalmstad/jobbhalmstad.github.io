# -*- coding: utf-8 -*-
"""Testsvit för kravfiltret i jobbsok.py — funktionen analysera(a).

Inga näverkanrop: analysera() är ren textbehandling.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import jobbsok  # noqa: E402


def annons(rubrik, text, **extra):
    """Bygg en minimal annons i JobTech-format."""
    a = {
        "id": "1",
        "headline": rubrik,
        "description": {"text": text},
        "occupation": {"label": rubrik},
        "employer": {"name": "X AB"},
    }
    a.update(extra)
    return a


# --- Grundläggande sortering ---------------------------------------------

def test_inga_krav_alla_passar():
    res = jobbsok.analysera(annons("Lagerarbetare", "Vi söker dig som gillar att jobba aktivt."))
    assert res["hog"] == "passar"
    assert res["hinder"] == {}


def test_mera_an_tva_mjuka_glapp_svarare():
    text = "Krav:\nErfarenhet av kassa.\nErfarenhet av kundservice.\nErfarenhet av försäljning."
    res = jobbsok.analysera(annons("Butiksbiträde", text))
    assert res["hog"] == "svarare"
    assert res["hinder"] == {}


# --- Körkort --------------------------------------------------------------

def test_korkort_i_texten_bort():
    res = jobbsok.analysera(annons("Budsarbetare", "Krav: B-körkort."))
    assert res["hog"] == "bort"
    assert "Körkort" in res["hinder"]


def test_driving_license_required_strukturerat_bort():
    res = jobbsok.analysera(annons("Budsarbetare", "Spännande jobb i city.",
                                   driving_license_required=True))
    assert res["hog"] == "bort"
    assert "Körkort" in res["hinder"]


def test_driving_license_required_med_klass_bort():
    res = jobbsok.analysera(annons("Budsarbetare", "Spännande jobb i city.",
                                   driving_license_required=True,
                                   driving_license=[{"label": "B"}]))
    assert res["hog"] == "bort"
    assert "Körkort" in res["hinder"]
    assert "B" in res["hinder"]["Körkort"]


def test_korkort_meriterande_ar_inte_bort():
    res = jobbsok.analysera(annons("Lagerarbetare", "B-körkort är meriterande."))
    assert res["hog"] != "bort"
    assert "Körkort" not in res["hinder"]


def test_tillgang_till_egen_bil_bort():
    res = jobbsok.analysera(annons("Budsarbetare", "Tillgång till egen bil krävs."))
    assert res["hog"] == "bort"
    assert "Egen bil" in res["hinder"]


def test_access_to_own_car_strukturerat_bort():
    res = jobbsok.analysera(annons("Budsarbetare", "Spännande jobb i city.",
                                   access_to_own_car=True))
    assert res["hog"] == "bort"
    assert "Egen bil" in res["hinder"]


# --- Utbildning och erfarenhet ---

def test_gymnasieexamen_bort():
    res = jobbsok.analysera(annons("Butiksbiträde", "Krav: avslutad gymnasieutbildning."))
    assert res["hog"] == "bort"
    assert "Gymnasieexamen" in res["hinder"]


def test_minst_tva_ars_erfarenhet_bort():
    res = jobbsok.analysera(annons("Lagerarbetare", "Du har minst 2 års erfarenhet av lagerjobb."))
    assert res["hog"] == "bort"
    assert "Flera års erfarenhet" in res["hinder"]


def test_minst_18_ar_ar_alder_inte_bort():
    res = jobbsok.analysera(annons("Sommarjobbare", "Du måste vara minst 18 år gammal."))
    assert res["hog"] != "bort"
    assert "Flera års erfarenhet" not in res["hinder"]


def test_mjuk_erfarenhet_under_kravrubrik_nastan():
    res = jobbsok.analysera(annons("Kassapersonal", "Krav:\nErfarenhet av kundservice."))
    assert res["hog"] == "nastan"
    assert res["hinder"] == {}


def test_erfarenhet_av_kassa_ar_ett_krav_bort():
    res = jobbsok.analysera(annons("Kassapersonal", "Erfarenhet av kassa är ett krav."))
    assert res["hog"] == "bort"
    assert "Erfarenhet är ett krav" in res["hinder"]


@pytest.mark.xfail(reason="Naken meningen matchar varken ERFARENHET- eller "
    "HINDER-mönstret, så filtret ger 'passar' i stället för 'bort'.")
def test_naken_erfarenhet_ar_ett_krav_bort():
    res = jobbsok.analysera(annons("Kassapersonal", "Erfarenhet är ett krav."))
    assert res["hog"] == "bort"


def test_hogskola_motsvarande_erfarenhet_ar_inte_bort():
    res = jobbsok.analysera(annons("Produktionsmedarbetare",
                                   "Högskoleutbildning eller motsvarande erfarenhet."))
    assert res["hog"] != "bort"
    assert res["hinder"] == {}
    assert res["mjuka"]


# --- Rubrikyrken ---------------------------------------------------------

def test_rubrik_sjukskoterska_bort():
    res = jobbsok.analysera(annons("Sjuksköterska", "Våra patienter behöver dig."))
    assert res["hog"] == "bort"
    assert "Yrke som kräver utbildning" in res["hinder"]


def test_rubrik_kock_bort():
    res = jobbsok.analysera(annons("Kock", "Laga mat varje dag."))
    assert res["hog"] == "bort"
    assert "Kockjobb" in res["hinder"]


def test_rubrik_koksbitrade_ar_inte_bort():
    res = jobbsok.analysera(annons("Köksbiträde", "Hjälpa till i köket."))
    assert res["hog"] != "bort"
    assert "Kockjobb" not in res["hinder"]


# --- Certifikat och utbildning på arbetsplatsen --------------------------

def test_truckkort_som_krav_bort():
    res = jobbsok.analysera(annons("Truckförare", "Truckkort krävs."))
    assert res["hog"] == "bort"
    assert "Certifikat/yrkesbevis" in res["hinder"]


def test_vi_utbildar_dig_ar_inte_bort():
    # Innehåller medvetet ordet "Truckkort" (som ANNARS gå av med "bort")
    # så att testet verkligen bevisar att EJ_KRAV-filtret ("inget krav",
    # "vi utbildar") underkänner triggern.
    res = jobbsok.analysera(annons("Lagerarbetare",
                                   "Truckkort är inget krav – vi utbildar dig."))
    assert res["hog"] != "bort"
    assert "Certifikat/yrkesbevis" not in res["hinder"]


# --- Strukturerade falt och merit-rubriker ---

def test_must_have_education_strukturerat_bort():
    res = jobbsok.analysera(annons("Lagerarbetare", "Stort team, roliga kollegor.",
                                   must_have={"education": [{"label": "Gymnasieexamen"}]}))
    assert res["hog"] == "bort"
    assert "Högskola/eftergymnasial utbildning" in res["hinder"]


@pytest.mark.xfail(reason="Kategoriseringsfel i jobbsok.py: must_have-utbildning "
    "hamnar alltid under 'Högskola/eftergymnasial utbildning' oavsett label, "
    "även när det är 'Gymnasieexamen'.")
def test_must_have_gymnasieexamen_far_egen_kategori():
    res = jobbsok.analysera(annons("Lagerarbetare", "Stort team, roliga kollegor.",
                                   must_have={"education": [{"label": "Gymnasieexamen"}]}))
    assert "Gymnasieexamen" in res["hinder"]


def test_meritrubrik_med_erfarenhet_ar_passar():
    res = jobbsok.analysera(annons("Lagerarbetare",
                                   "Meriterande:\nErfarenhet av kassa."))
    assert res["hog"] == "passar"
    assert res["hinder"] == {}
