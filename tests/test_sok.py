"""Sökningen i mall.html körs på riktigt i Node, med några påhittade annonser."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

MALL = (Path(__file__).parent.parent / "mall.html").read_text(encoding="utf-8")
JOBB = [
    {"id": "stad", "rubrik": "Lokalvårdare sökes", "arbetsgivare": "Rent AB", "yrke": "Lokalvårdare", "grupp": "stad"},
    {"id": "mat", "rubrik": "Restaurangbiträde i Halmstad", "arbetsgivare": "Burgare AB", "yrke": "Restaurangbiträde", "grupp": "mat"},
    {"id": "lager", "rubrik": "Sommarvikarie lager", "arbetsgivare": "Halmstads kommun", "yrke": "", "grupp": "lager", "sommar": True},
    {"id": "butik", "rubrik": "Säljare", "arbetsgivare": "Klädbutiken i Halmstad", "yrke": "Butikssäljare", "grupp": "butik"},
]


def sok(*fraser):
    if not shutil.which("node"):
        pytest.skip("node saknas")
    grupper = MALL[MALL.index("const GRUPPER = ["):MALL.index("// ---- profil:")]
    kod = MALL[MALL.index("// ---- sökning ---"):MALL.index("// ---- hjälpare ---")]
    js = (f"const D={json.dumps({'orter': 'Halmstad', 'jobb': JOBB})};{grupper}{kod}"
          f"console.log(JSON.stringify({json.dumps(fraser)}.map(f=>{{const t=sokTraffar(D.jobb,f);"
          "return t&&[...t.direkt,...t.liknande].map(j=>j.id)})))")
    ut = subprocess.run(["node", "-"], input=js, capture_output=True, encoding="utf-8", check=True)
    return json.loads(ut.stdout)


def test_exemplen_i_sokfaltet_ger_traffar():
    assert sok("lager", "café", "städ") == [["lager"], ["mat"], ["stad"]]


def test_utan_prickar_synonymer_och_kok():
    assert sok("stad", "cafe", "städning", "kök", "kock") == [["stad"], ["mat"], ["stad"], ["mat"], ["mat"]]


def test_stavfel_och_sammansatta_ord():
    assert sok("resturang", "lagerarbetare", "vikarie") == [["mat"], ["lager"], ["lager"]]


def test_staden_filtrerar_inte_och_nonsens_ger_inget():
    assert sok("jobb i Halmstad", "stadium", "xyzzy") == [None, [], []]
