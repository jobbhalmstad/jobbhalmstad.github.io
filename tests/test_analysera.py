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


def test_flera_ars_erfarenhet_ar_ett_krav_bort():
    res = jobbsok.analysera(annons("Produktionsmedarbetare",
                                   "Flera års erfarenhet är ett krav."))
    assert res["hog"] == "bort"
    assert "Flera års erfarenhet" in res["hinder"]


def test_nagra_ars_erfarenhet_bort():
    res = jobbsok.analysera(annons("Produktionsmedarbetare",
                                   "Vi söker dig som har några års erfarenhet från produktion eller industri."))
    assert res["hog"] == "bort"
    assert "Flera års erfarenhet" in res["hinder"]


def test_minst_tva_ars_yrkesvana_bort():
    res = jobbsok.analysera(annons("Kypare",
                                   "Vi söker dig som har minst två års yrkesvana från servering."))
    assert res["hog"] == "bort"
    assert "Flera års erfarenhet" in res["hinder"]


def test_mjuk_erfarenhet_under_kravrubrik_nastan():
    res = jobbsok.analysera(annons("Kassapersonal", "Krav:\nErfarenhet av kundservice."))
    assert res["hog"] == "nastan"
    assert res["hinder"] == {}


def test_erfarenhet_av_kassa_ar_ett_krav_bort():
    res = jobbsok.analysera(annons("Kassapersonal", "Erfarenhet av kassa är ett krav."))
    assert res["hog"] == "bort"
    assert "Erfarenhet är ett krav" in res["hinder"]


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


def test_must_have_gymnasieexamen_far_egen_kategori():
    res = jobbsok.analysera(annons("Lagerarbetare", "Stort team, roliga kollegor.",
                                   must_have={"education": [{"label": "Gymnasieexamen"}]}))
    assert "Gymnasieexamen" in res["hinder"]


def test_meritrubrik_med_erfarenhet_ar_passar():
    res = jobbsok.analysera(annons("Lagerarbetare",
                                   "Meriterande:\nErfarenhet av kassa."))
    assert res["hog"] == "passar"
    assert res["hinder"] == {}


# --- Flera års erfarenhet, gymnasieexamen och yrkesutbildning ------------

def test_gymnasie_eller_yrkesutbildning_bort():
    res = jobbsok.analysera(annons("Undersköterska", "Har gymnasie- eller yrkesutbildning."))
    assert res["hog"] == "bort"
    assert "Yrke som kräver utbildning" in res["hinder"]


def test_gymnasieutbildning_med_garna_efter_krav_bort():
    # "gärna" här tillägger bara något efter kravet - raden ska inte bli merit.
    res = jobbsok.analysera(annons("Vårdbiträde",
                                   "Gymnasieutbildning inom vård och omsorg, gärna med inriktning mot funktionsnedsättning"))
    assert res["hog"] == "bort"
    assert "Gymnasieexamen" in res["hinder"]


def test_garna_korkort_ar_inte_bort():
    # Negativt test med triggerordet "körkort" - "gärna" FÖRE kravet gör raden till merit.
    res = jobbsok.analysera(annons("Budsarbetare", "Gärna körkort."))
    assert res["hog"] != "bort"
    assert "Körkort" not in res["hinder"]


def test_korkort_garna_ar_inte_bort():
    # Negativt test med triggerordet "körkort" - "gärna" EFTER kravet gör raden till merit.
    res = jobbsok.analysera(annons("Budsarbetare", "Körkort gärna."))
    assert res["hog"] != "bort"
    assert "Körkort" not in res["hinder"]


def test_socionom_likvardig_utbildning_bort():
    res = jobbsok.analysera(annons("Stödpedagog",
                                   "Är utbildad socionom, socialpedagog, beteendevetare eller har likvärdig relevant utbildning"))
    assert res["hog"] == "bort"
    assert "Högskola/eftergymnasial utbildning" in res["hinder"]


def test_forarintyg_kustskepparintyg_bort():
    res = jobbsok.analysera(annons("Båtkaptensförare",
                                   "Har Förarintyg, Kustskepparintyg eller motsvarande nautisk kompetens."))
    assert res["hog"] == "bort"
    assert "Certifikat/yrkesbevis" in res["hinder"]


def test_studerar_50_procent_bort():
    res = jobbsok.analysera(annons("Kafébiträde", "Studerar minst 50 % vid Högskolan i Halmstad."))
    assert res["hog"] == "bort"
    assert "Kräver att man studerar" in res["hinder"]
    assert "Certifikat/yrkesbevis" not in res["hinder"]


# --- Kock i texten ---------------------------------------------------------

def test_soker_kock_i_texten_bort():
    res = jobbsok.analysera(annons("Restaurangbiträde",
                                   "ElVIS AB söker 2 ASIAT KOCK MED ERFARENHET"))
    assert res["hog"] == "bort"
    assert "Kockjobb" in res["hinder"]


def test_hjalpa_kocken_i_texten_ar_inte_bort():
    # Negativt test med triggerordet "kock" - "hjälpa kocken" är inte ett kockjobb.
    res = jobbsok.analysera(annons("Kypare", "Hjälpa kocken i köket."))
    assert res["hog"] != "bort"
    assert "Kockjobb" not in res["hinder"]


def test_fiskerekort_ar_inte_längre_hinder():
    res = jobbsok.analysera(annons("Fiskelärare", "Krav: fiskerekort."))
    assert "Certifikat/yrkesbevis" not in res["hinder"]


def test_socialpedagoger_i_team_ar_inte_bort():
    # Negativt test: "socialpedagog" utan "utbildad" före ska inte ge bort.
    res = jobbsok.analysera(annons("Stödpedagog", "Du jobbar i team med socialpedagoger."))
    assert res["hog"] != "bort"
    assert "Högskola/eftergymnasial utbildning" not in res["hinder"]


# --- Kock i text: bara när annonsen själv söker kock ---

def test_arbetat_som_kock_under_meriterande_ar_inte_bort():
    res = jobbsok.analysera(annons("Restaurangbiträde",
                                   "Meriterande:\nArbetat som kock."))
    assert "Kockjobb" not in res["hinder"]


def test_jobba_nara_kockar_ar_inte_bort():
    res = jobbsok.analysera(annons("Kypare",
                                   "Du kommer att jobba nära våra kockar."))
    assert "Kockjobb" not in res["hinder"]


# --- gärna i första ledet gör hela raden till merit ---

def test_garna_i_forsta_ledet_ar_merit_inte_krav():
    res = jobbsok.analysera(annons("Barnvakt",
                                   "Gärna har erfarenhet av barn med NPF, exempelvis ADHD, autism eller IF"))
    assert res["hinder"] == {}
    assert res["hog"] != "bort"


# --- Utbildningsyrken som slank igenom 2026-12-29 ---

@pytest.mark.parametrize("rubrik, text", [
    ("Distriktssköterska", "Vi söker dig som är vidareutbildad distriktssköterska."),
    ("Mekanikkonstruktör", "Vi tror att du har en ingenjörsexamen inom mekanik."),
    ("HR-partner", "akademisk utbildning inom HR"),
    ("Barberare", "Yrkesutbildning motsvarande svenskt gesällbrev."),
    ("Skötare", "Vi söker dig som studerar till sjuksköterska från termin 3."),
])
def test_utbildningsyrken_ar_bort(rubrik, text):
    assert jobbsok.analysera(annons(rubrik, text))["hog"] == "bort"


@pytest.mark.parametrize("rubrik", ["Skötare", "Barnskötare", "Fastighetsskötare", "Vårdbiträde"])
def test_skotare_ar_inte_skoterska(rubrik):
    assert jobbsok.analysera(annons(rubrik, "Varmt välkommen."))["hog"] == "passar"


# --- Genomgången 2026-12-29 ----------------------------------------------

@pytest.mark.parametrize("rad, hinder", [
    ("B-körkort är ett krav", "Körkort"), ("Krav: B-körkort", "Körkort"), ("Du har B-körkort", "Körkort"),
    ("Truckkort är ett krav", "Certifikat/yrkesbevis"),
    ("Du har en annan huvudsaklig sysselsättning på minst 50%", "Kräver studier eller annat jobb"),
    ("Studera minst 50 % eller vara pensionär", "Kräver studier eller annat jobb"),
])
def test_korta_kravrader_utan_punkt_ar_inte_rubriker(rad, hinder):
    assert list(jobbsok.analysera(annons("Lagerarbetare", rad))["hinder"]) == [hinder]


@pytest.mark.parametrize("text", [
    "Vi söker dig som...\n• har erfarenhet från handel", "För rollen krävs:\nGod erfarenhet av CNC",
    "Extrajobbet passar perfekt för dig som:\nHar erfarenhet av att ha passat barn",
])
def test_erfarenhet_under_kravrubrik_syns(text):
    assert jobbsok.analysera(annons("Butikssäljare", text))["hog"] == "nastan"


@pytest.mark.parametrize("text", [
    "Vi är ett företag med över 20 års erfarenhet av att matcha kompetens.",
    "Då krävs det inte att du har flera års erfarenhet.",
    "Den som vill går över till takmålning, med utbildning och certifikat från oss.",
    "Du behöver genomgå en säkerhetsprövning innan du börjar.",
    "Sysselsättningsgrad: 40 %",
    "Passar dig som studerar eller har en annan sysselsättning.",
    "🚀 Vad får du?\nErfarenhet av ledarskap (perfekt för CV:t!)",
])
def test_det_som_inte_ar_krav_stoppar_ingen(text):
    assert jobbsok.analysera(annons("Lagerarbetare", text))["hog"] == "passar"


def test_utan_yrkesbevis_ar_inte_utbildningsyrke():
    a = annons("Montör", "", occupation={"label": "Snickare, utan yrkesbevis"})
    assert jobbsok.analysera(a)["hog"] == "passar"


def test_flera_orter_visar_halmstad():
    a = annons("Säljare", "", workplace_address={"municipality": "Borlänge"},
               workplace_addresses=[{"municipality": "Borlänge"}, {"municipality": "Halmstad"}, {"municipality": "Falun"}])
    j = jobbsok.analysera(a)
    assert (j["ort"], j["fler_orter"]) == ("Halmstad", 2)


def test_vd_ar_bort():
    assert jobbsok.analysera(annons("VD till X", "Säkerhetsprövning görs."))["hog"] == "bort"


def test_undantag_inom_parentes_ar_inte_krav():
    text = ("Krav:\nDu ska ha fyllt 18 år (Undantag kan endast göras under\nsommaren för dig som läser "
            "vård- och omsorgsprogrammet termin 4 och har fyllt 17 år. Ålderskravet utgår ifrån AFS 2023:2).\n"
            "Du ska ha goda kunskaper i svenska.")
    res = jobbsok.analysera(annons("Timavlönad vikarie", text))
    assert res["hinder"] == {}
    assert res["krav"] == ["Du ska ha fyllt 18 år.", "Du ska ha goda kunskaper i svenska."]


@pytest.mark.parametrize("rad", ["B-körkort (inga undantag).", "Vana (B-körkort krävs, inga undantag).",
                                 "Fyllt 18 år (undantag kan göras) och B-körkort."])
def test_krav_intill_undantag_finns_kvar(rad):
    assert "Körkort" in jobbsok.analysera(annons("Vikarie", "Krav:\n" + rad))["hinder"]
