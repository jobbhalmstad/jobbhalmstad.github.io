"""Logg över annonserna, för framtida statistik.

data/annonser.jsonl  en rad per annons: vad, vem, var, krav, när den kom och försvann
data/dagar.jsonl     en rad per dag: hur läget såg ut

Filerna är offentliga. Därför sparas ALDRIG kontaktpersoner, telefonnummer,
mejladresser, annonstexter eller organisationsnummer (enskilda firmors
organisationsnummer är ägarens personnummer).

Kör:  python logg.py            (skriver ut en sammanfattning)
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

HAR = Path(__file__).resolve().parent


def idag() -> str:
    nu = dt.datetime.now(dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        nu = nu.astimezone(ZoneInfo("Europe/Stockholm"))
    except Exception:  # noqa: BLE001  (Windows utan tzdata)
        nu = nu.astimezone()
    return nu.date().isoformat()


def las(fil: Path) -> list[dict]:
    if not fil.exists():
        return []
    return [json.loads(r) for r in fil.read_text(encoding="utf-8").splitlines() if r.strip()]


def skriv(fil: Path, rader: list[dict]) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    tmp = fil.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rader),
                   encoding="utf-8", newline="\n")
    tmp.replace(fil)


def nyckel(p: dict) -> tuple[str, str, str]:
    """Samma tjänst = samma källa, arbetsgivare och rubrik, bortsett från siffror och skiljetecken."""
    def norm(s: str) -> str:
        s = s.lower().replace("skapad kopia", "")
        return " ".join(re.findall(r"[a-zåäöéü]+", s))
    return p.get("kalla", ""), norm(p["arbetsgivare"].split(" – ")[0]), norm(p["rubrik"])


def post(j: dict, a: dict | None = None) -> dict:
    """Det vi sparar om en annons. j = analyserad annons, a = råannonsen om den finns."""
    a = a or {}

    def lab(falt: str) -> str:
        return (a.get(falt) or {}).get("label") or ""

    adress, grad = a.get("workplace_address") or {}, a.get("scope_of_work") or {}
    p = {
        "id": j["id"], "kalla": j.get("kalla") or "Platsbanken",
        "rubrik": j["rubrik"], "arbetsgivare": j["arbetsgivare"],
        "arbetsplats": (a.get("employer") or {}).get("workplace") or "",
        "kommun": j.get("ort") or "", "postort": adress.get("city") or "",
        "yrke": j.get("yrke") or "", "grupp": j["grupp"],
        "yrkesgrupp": lab("occupation_group"), "yrkesomrade": lab("occupation_field"),
        "omfattning": j.get("omfattning") or "",
        "grad": [grad["min"], grad["max"]] if grad.get("min") is not None and grad.get("max") is not None else None,
        "varaktighet": j.get("varaktighet") or "", "anstallning": lab("employment_type"),
        "lon": lab("salary_type"), "platser": a.get("number_of_vacancies"),
        "erfarenhet_kravs": a.get("experience_required"),
        "sprak": [s["label"] for s in (a.get("must_have") or {}).get("languages") or []],
        "hinder": sorted(j.get("hinder") or {}), "passform": j["hog"],
        "korkort": j.get("korkortsklass") or "B" if "Körkort" in (j.get("hinder") or {}) else "",
        "sommar": j.get("sommar") or None, "bemanning": j.get("bemanning") or "",
        "publicerad": a.get("publication_date") or j.get("publicerad") or "",
        "sista": j.get("sista") or "",
    }
    return {k: v for k, v in p.items() if v not in ("", None, [])}


# Bedömningen av kraven kan ändras när filtret förbättras; då gäller den nya, även om den är tom
BEDOMNING = ("hinder", "passform", "korkort", "sommar", "bemanning", "grupp")


def uppdatera(gamla: list[dict], nu: list[dict], datum: str, kallor_ok: set[str]) -> list[dict]:
    """Lägger ihop loggen med dagens annonser.

    kallor_ok: källor som gick att läsa. Annonser från en källa som låg nere
    räknas aldrig som borttagna."""
    logg = {p["id"]: dict(p) for p in gamla}
    idn = {p["id"] for p in nu}

    # Säkerhetsspärr: halveras en källa på en gång är det troligare ett fel än verkligheten
    for k in list(kallor_ok):
        aktiva = sum(p["kalla"] == k and "borta" not in p for p in logg.values())
        if aktiva >= 20 and sum(p["kalla"] == k for p in nu) < aktiva / 2:
            print(f"VARNING: {k} gav ovanligt få annonser, inga markeras som borttagna")
            kallor_ok = kallor_ok - {k}
    # Borttagna först, så att en tjänst som läggs ut på nytt samma dag känns igen
    for p in logg.values():
        if p["id"] not in idn and "borta" not in p and p["kalla"] in kallor_ok:
            p["borta"] = datum

    tidigare = collections.defaultdict(list)
    for p in logg.values():
        tidigare[nyckel(p)].append(p)

    for p in nu:
        if p["id"] in logg:
            g = logg[p["id"]]
            if g.pop("borta", None):
                g["aterkom"] = g.get("aterkom", 0) + 1
            if p.get("sista") and g.get("sista") and p["sista"] > g["sista"]:
                g.setdefault("sista_forst", g["sista"])
                g["forlangd"] = g.get("forlangd", 0) + 1
            for f in BEDOMNING:
                g.pop(f, None)
            g.update(p)
        else:
            g = dict(p, forst=datum)
            lika = tidigare[nyckel(g)]
            avslutade = [x for x in lika if "borta" in x]
            if avslutade:                      # samma tjänst har legat ute förut
                forra = max(avslutade, key=lambda x: (x["borta"], x["forst"]))
                g["omgang"], g["forra"] = forra.get("omgang", 1) + 1, forra["id"]
            elif lika:                         # två likadana annonser ute samtidigt
                g["dubblett_av"] = lika[0]["id"]
            logg[g["id"]] = g
            lika.append(g)
    return sorted(logg.values(), key=lambda p: (p["forst"], p["id"]))


def dagsrad(logg: list[dict], nu: list[dict], jobb: list[dict], datum: str, forsta: str) -> dict:
    bra = [p for p in nu if p["passform"] in ("passar", "nastan")]
    return {
        "datum": datum, "annonser": len(nu), "platser": sum(p.get("platser", 1) for p in nu) if any("platser" in p for p in nu) else None,
        # Första dagen är allt "nytt" bara för att loggen börjar där
        "nya": sum(p["forst"] == datum for p in logg) if datum != forsta else None,
        "borta": sum(p.get("borta") == datum for p in logg),
        "sokbara": len(bra), "med_b_korkort": sum(j.get("utan_korkort") == "B" for j in jobb),
        "sommar": sum(bool(p.get("sommar")) for p in nu),
        "grupper": dict(collections.Counter(p["grupp"] for p in nu).most_common()),
        "sokbara_grupper": dict(collections.Counter(p["grupp"] for p in bra).most_common()),
    }


def logga(mapp: Path, jobb: list[dict], annonser: list[dict], kallor_ok: set[str], datum: str = "") -> str:
    datum = datum or idag()
    ra = {a["id"]: a for a in annonser}
    nu = [post(j, ra.get(j["id"])) for j in jobb]
    logg = uppdatera(las(mapp / "annonser.jsonl"), nu, datum, kallor_ok)
    dagar = [d for d in las(mapp / "dagar.jsonl") if d["datum"] != datum]
    forsta = min([d["datum"] for d in dagar] + [datum])
    rad = dagsrad(logg, nu, jobb, datum, forsta)
    skriv(mapp / "annonser.jsonl", logg)
    skriv(mapp / "dagar.jsonl", sorted(dagar + [rad], key=lambda d: d["datum"]))
    return f"Logg: {len(logg)} annonser totalt, {rad['nya'] or 0} nya och {rad['borta']} borttagna i dag"


def sammanfatta(mapp: Path) -> None:
    logg, dagar = las(mapp / "annonser.jsonl"), las(mapp / "dagar.jsonl")
    if not logg:
        print("Loggen är tom.")
        return

    def topp(rubrik: str, varden, n: int = 10) -> None:
        print(f"\n{rubrik}")
        for v, antal in collections.Counter(varden).most_common(n):
            print(f"  {antal:4}  {v}")

    print(f"{len(logg)} annonser, {len(dagar)} dagar ({dagar[0]['datum']} till {dagar[-1]['datum']}), "
          f"{sum('borta' not in p for p in logg)} ute nu")
    topp("Yrkeskategori", (p["grupp"] for p in logg), 13)
    topp("Arbetsgivare", (p["arbetsgivare"].split(" – ")[0] for p in logg))
    topp("Vanligaste hindren", (h for p in logg for h in p.get("hinder", [])))
    om = [p for p in logg if p.get("omgang")]
    print(f"\nUtlagda på nytt: {len(om)}   Förlängda: {sum('forlangd' in p for p in logg)}   "
          f"Dubbletter samtidigt: {sum('dubblett_av' in p for p in logg)}")
    for p in om[:10]:
        print(f"  omgång {p['omgang']}: {p['rubrik'][:60]} ({p['arbetsgivare'][:30]})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sammanfatta(HAR / "data")
