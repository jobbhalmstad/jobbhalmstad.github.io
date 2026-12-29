"""Jobbsök Halmstad — hittar jobb (och sommarjobb) som går att söka UTAN
gymnasieexamen, körkort eller annan formell merit.

Hämtar annonser från Arbetsförmedlingens öppna JobSearch-API (samma data som
Platsbanken, ingen nyckel behövs), läser igenom kraven i varje annons och
sorterar dem i tre högar:

  PASSAR  – inga krav hittades som personen saknar
  NÄSTAN  – 1–2 "mjuka" glapp (t.ex. "erfarenhet av kundservice")
  BORT    – hårda hinder: körkort, gymnasieexamen, högskola, legitimation,
            certifikat, flera års erfarenhet ...

Resultatet blir en mobilsida (docs/index.html, byggd från mall.html) där
kraven står rakt upp och ner under varje annons, med Ansök-knapp. GitHub
Actions kör skriptet varje natt och GitHub Pages visar docs/. Vad personen
har sett/sökt sparas bara i telefonens webbläsare.

Kör:  python jobbsok.py              (Halmstad)
      python jobbsok.py --grannar    (+ Laholm, Falkenberg, Hylte)
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API = "https://jobsearch.api.jobtechdev.se/search"
HAR = Path(__file__).resolve().parent

# Kommunkoder (JobTech-taxonomin)
KOMMUNER = {"Halmstad": "kUQB_KdK_kAh"}
GRANNAR = {"Laholm": "c1iL_rqh_Zja", "Falkenberg": "qaJg_wMR_C8T", "Hylte": "3XMe_nGt_RcU"}

# Ord i rubriken som nästan alltid betyder utbildningskrav — sparar tid.
RUBRIK_BORT = re.compile(
    r"läkare|sköterska|lärare|förskollärare|ingenjör|engineer|researcher|"
    r"postdoc|doktorand|professor|adjunkt|lektor|psykolog|tandläkare|"
    r"barnmorska|fysioterapeut|arbetsterapeut|socionom|jurist|advokat|"
    r"controller|ekonomichef|specialist|chef\b|chef till|enhetschef|"
    r"platschef|projektledare|arkitekt|utvecklare|developer|apotekare|"
    r"ortoptist|undersköterska|kurator|specialpedagog|speciallärare|"
    r"tandsköterska|medicinsk sekreterare|läkarsekreterare|vårdadministratör|"
    r"manager|tech lead|\bCTO\b|teknologichef|rådgivare|tekniker|"
    r"restaurangchef|handläggare|optiker|audionom|dietist|logoped|"
    r"socialsekreterare|sjuksköterske|snickare|plåtslagare|takläggare|svetsare|"
    r"konstruktör|redovisningsekonom|\bHR-|frisör|barberare|hudterapeut|"
    r"mekaniker|elektriker|produktionsledare|utbildare\b|transportledare|\bVD\b|verkställande direktör|arkivarie|bibliotekarie",
    re.I,
)

# Kockjobb sorteras bort med eget skäl (köksbiträde påverkas inte)
KOCK = re.compile(r"(?<!hjälp[pa]\s)kock(ar|en)?\b", re.I)
# I brödtext krävs att annonsen själv söker en kock i samma
# mening, så att "Arbetat som kock" under Meriterande inte räknas.
KOCK_SOKER = re.compile(
    r"(söker|sökes|ansöker|ansökes|behövs|behöver|tillträde|ser vi|vill ha)[^.!?]{0,40}\bkock(ar|en)?\b", re.I)

# ---------------------------------------------------------------- mönster ---
# Hårda hinder: saknas helt och går inte att "lära sig på jobbet".
# Gymnasieexamen även i strukturerade fält (must_have).
HINDER_GYM = re.compile(
    r"gymnasie(examen|utbildning|kompetens|betyg|nivå)|avslutad gymnasie|"
    r"gymnasie\s*-?\s*examen|"
    r"gymnasie\s*-\s*|"
    r"fullständiga? gymnasie|slutbetyg|high school diploma", re.I)

HINDER = [
    ("Körkort", re.compile(
        r"körkort|driver'?s? licen[cs]e|driving licen[cs]e", re.I)),
    ("Gymnasieexamen", HINDER_GYM),
    ("Högskola/eftergymnasial utbildning", re.compile(
        r"eftergymnasial|högskole(utbildning|examen|ingenjör|poäng)|"
        r"universitets(utbildning|examen)|kandidatexamen|masterexamen|"
        r"magisterexamen|civilingenjör|yrkeshögskol|\bYH-|akademisk (examen|utbildning)|ingenjörsexamen|"
        r"doktorsexamen|\bphd\b|bachelor|master'?s|university degree|degree in|utbildad\s+(?:socionom|socialpedagog|beteendevetare)|likvärdig relevant utbildning",
        re.I)),
    ("Legitimation/behörighet", re.compile(
        r"legitimation|legitimerad|gesällbrev|vidareutbildad|behörighet att|lärarexamen|"
        r"sjuksköterskeexamen|undersköterskeexamen|undersköterskeutbildning|"
        r"barnskötarutbildning|vård- och omsorgs(utbildning|programmet)",
        re.I)),
    ("Certifikat/yrkesbevis", re.compile(
        r"\bYKB\b|yrkeskompetensbevis|truckkort|truckbehörighet|"
        r"certifikat|certifiering|heta arbeten|\bADR\b|svetsbehörighet|"
        r"elbehörighet|auktorisation|förarintyg|kustskepparintyg|nautisk kompetens", re.I)),
    ("Flera års erfarenhet", re.compile(
        # "minst 2 år" räknas bara när det gäller erfarenhet ("minst 18 år" = ålder)
        r"minst\s+(\d+|ett|två|tre|fyra|fem|ett par)\s+års?\b(?=[^.]*(erfaren|anställ|arbetat|yrkesvana|som\s))|flera\s+års?\s+erfarenhet|några\s+års?\s+erfarenhet|flerårig|"
        r"\d+\+?\s*års?\s+(dokumenterad\s+|relevant\s+|tidigare\s+)?"
        r"(erfarenhet|yrkeserfarenhet|arbetslivserfarenhet)|"
        r"several years|\d+\+?\s*years", re.I)),
    ("Egen bil", re.compile(r"tillgång till (egen )?bil|egen bil", re.I)),
    ("Kräver studier eller annat jobb", re.compile(
        r"annan\s+(huvudsaklig\s+)?(huvud)?sysselsättning\s+(på|om)\s+(minst\s+)?\d+|"
        r"söker dig som har en annan huvudsaklig sysselsättning|studera\s+minst\s+\d+\s*%", re.I)),
    ("Kräver att man studerar", re.compile(r"studerar\s+(?:minst\s+)?\d+\s*%|söker dig som studerar till", re.I)),
]

# Mjukt glapp: kan gå ändå, särskilt för extra-/sommarjobb.
ERFARENHET = re.compile(
    r"(tidigare |relevant |dokumenterad )?(yrkes|arbetslivs)?erfarenhet "
    r"(av|från|inom|som|med)|tidigare (arbete|erfarenhet)|"
    r"yrkeserfarenhet|experience (in|with|of|as)|"
    r"erfarenhet[^.]{0,40}\bkrav\b|\bkrav\b[^.]{0,40}erfarenhet", re.I)

# Säger att raden INTE är ett krav.
EJ_KRAV = re.compile(
    r"meriterande|merit|önskvärt|önskar vi|gärna|inget krav|ej krav|inte ett krav|"
    r"inte krav|fördel|ett plus|är plus|bonus|är bra om|uppskattas|"
    r"vi utbildar|utbildning (ges|ingår|tillhandahålls|erbjuds)|"
    r"får (du )?(gå|ta) (en )?utbildning|vi bekostar|ingen (tidigare )?erfarenhet|"
    r"kräv(s|er) (det |vi )?(inte|ingen|inga)\b|behöver (du )?(inte|ingen|inga)\b|behövs (inte|ingen|inga)\b|"
    r"(certifikat|certifiering)\w* från oss|vi erbjuder|"
    r"oavsett om|nice to have|preferred|is a plus|advantage|"
    r"dela med (dig|sig) av|din erfarenhet|dina erfarenheter|bygga .*erfarenhet|"
    r"få erfarenhet|värdefull erfarenhet", re.I)

# "Minst 18 år (Undantag för dig som läser vårdprogrammet ...)" är en lättnad för
# några få, inte ett krav. Parentesen kan löpa över flera rader.
UNDANTAG = re.compile(r"\s*\(\s*undantag\b[^()]{0,400}\)", re.I)

# Rubrikrader som byter "läge" i texten.
RUBRIK_MERIT = re.compile(r"meriterande|önskvärt|plus om|bonus|nice to have", re.I)
RUBRIK_KRAV = re.compile(
    r"krav|kvalifikation|vi söker dig|du har|om dig|din profil|vem är du|"
    r"krävs|vem söker vi|vi letar efter|passar (perfekt |bra )?(för )?dig som|"
    r"förutsättningar|vi tror att du|du som söker|du behöver|requirements|"
    r"qualifications|who you are|we are looking for", re.I)
RUBRIK_ANNAT = re.compile(
    r"^(om (oss|företaget|tjänsten|jobbet|arbetet)|arbetsuppgifter|(detta |det här |vad )?(vi )?erbjud(er|s)|"
    r"(vad|det här) får du|förmåner|vi tror på|praktisk info|därför|ansökan|övrigt|om arbetsplatsen|dina arbetsuppgifter|what we offer)",
    re.I)

# Företaget berättar om sig själv ("med över 20 års erfarenhet av att matcha ...")
OM_FORETAGET = re.compile(r"\b(vi|vår|vårt|våra|oss|företag\w*|bolag\w*|koncern\w*)\b", re.I)
TILL_DIG = re.compile(r"\b(du|dig|din|ditt|dina|you|your|krav|krävs|söker)\b", re.I)

KRAVSIGNAL = re.compile(
    r"\bkrav\b|krävs|ett krav|måste|förutsätter|behöver du|du behöver|"
    r"du har|har du|vi söker dig som|required|must have", re.I)

# Bemanningsföretag som rekryterar till lager, industri, butik och service i
# Halmstadstrakten (urval ur Platsbankens annonser i Hallands län 2026-12-14;
# rena vård-/läkarbemanningar är bortvalda). "bemannar" bygger på vilka yrken
# deras annonser gällde. Länkarna är kontrollerade samma dag.
BEMANNING = [
    {"namn": "Lernia Bemanning", "monster": "lernia", "url": "https://www.lernia.se/jobb/",
     "bemannar": "Industri och livsmedelsproduktion – maskinoperatörer, även extraarbete"},
    {"namn": "Pauder & People", "monster": "pauder", "url": "https://pauderpeople.se/",
     "bemannar": "Industri och produktion – maskinoperatörer och montörer (Halmstad, Laholm)"},
    {"namn": "Konsultia", "monster": "konsultia", "url": "https://konsultia.se/",
     "bemannar": "Lager, truck, produktion och extrajobb"},
    {"namn": "Jobandtalent", "monster": "jobandtalent", "url": "https://jobb.jobandtalent.com/",
     "bemannar": "Butik, lager och produktion"},
    {"namn": "Adecco", "monster": "adecco", "url": "https://www.adecco.com/sv-se/lediga-jobb",
     "bemannar": "Lager och industri"},
    {"namn": "Boxflow Staffing", "monster": "boxflow", "url": "https://jobb.boxflow.com/",
     "bemannar": "Lager, hamn och livsmedel"},
    {"namn": "OnePartnerGroup", "monster": "onepartnergroup", "url": "https://www.onepartnergroup.se/",
     "bemannar": "Lager, truck och bygg"},
    {"namn": "StudentConsulting", "monster": "studentconsulting", "url": "https://www.studentconsulting.com/",
     "bemannar": "Extrajobb – lager, truck, post och produktion"},
    {"namn": "Uniflex", "monster": "uniflex", "url": "https://karriar.uniflex.se/",
     "bemannar": "Lager och industri"},
    {"namn": "Manpower", "monster": "manpower", "url": "https://www.manpower.se/",
     "bemannar": "Lager och industri"},
    {"namn": "Logent", "monster": "logent", "url": "https://jobb.logent.se/",
     "bemannar": "Lager och logistik"},
    {"namn": "Randstad", "monster": "randstad", "url": "https://www.randstad.se/",
     "bemannar": "Industri och produktion"},
    {"namn": "TopWork", "monster": "topwork", "url": "https://www.topwork.se/",
     "bemannar": "Industri, bygg och transport längs Hallandskusten"},
    {"namn": "WRKFRC", "monster": "wrkfrc", "url": "https://careers.wrkfrc.se/",
     "bemannar": "Industri och försäljning"},
]

# Arbetsgivare och vägar in som inte syns bland annonserna. Bara länkar, inget hämtas
# därifrån. Alla sidor är öppnade och lästa 2026-12-29.
#   nu:   något tillfälligt med egen länk, försvinner av sig självt efter "till"
#   till: hela kortet försvinner efter den dagen
#   vag:  "hjalp" = inte en arbetsgivare, står under egen rubrik
ARBETSGIVARE = [
    {"namn": "ICA Maxi Flygstaden", "url": "https://icajobb.com/ica-maxi-flygstaden-45694",
     "text": "Extrajobb i butik, ofta tidiga morgnar. Du ska vara 18 år men behöver ingen erfarenhet.",
     "nu": {"till": "2026-12-31", "text": "Extrajobb, sök senast 31 december. Du behöver cv och personligt brev.",
            "url": "https://nya.yobber.se/jobs/dec7bc39-9d4a-427d-8db8-b5d92e66d1a9"}},
    {"namn": "ICA Maxi Högskolan", "url": "https://maxihogskolan.uhigher.com/register-interest",
     "text": "Stormarknad med egen restaurang. Skicka en spontanansökan även om inget jobb ligger ute.",
     "nu": {"till": "2026-12-31", "text": "Timjobb i restaurangen Bistro Malcus, sök senast 31 december.",
            "url": "https://maxihogskolan.uhigher.com/job-details?job=98bb0004-29d4-44fc-b1b8-61796a69daf9"}},
    {"namn": "MAX", "url": "https://max.varbi.com/se/what:spontaneous/jobID:470/",
     "text": "Restaurangbiträde i kök och kassa. Du gör en intresseanmälan och behöver skapa ett konto."},
    {"namn": "Hotel Tylösand", "url": "https://www.tylosand.se/hotell/jobba-hos-oss/sasongsjobb",
     "text": "Säsongsjobb i restaurang, bar, frukost och disk. Som runner behöver du inte ha mycket erfarenhet."},
    {"namn": "Grand Hotel Halmstad", "url": "mailto:info@grandhalmstad.se?subject=Spontanans%C3%B6kan",
     "knapp": "Mejla hotellet", "text": "Hotell i centrum som gärna tar emot spontanansökningar. Skicka ditt cv till info@grandhalmstad.se."},
    {"namn": "Haverdals golfklubb", "url": "https://www.haverdalsgk.se/nyheter/banarbetare-soekes-saesong/",
     "knapp": "Läs annonsen", "till": "2027-03-31",
     "text": "Söker banarbetare mars till november 2027. Körkort är ett plus, inget krav. Klubben ligger ungefär 1,5 mil från stan."},
    {"namn": "Jobb- och utbildningsmässan", "vag": "hjalp", "till": "2027-01-21", "knapp": "Läs mer",
     "url": "https://www.halmstad.se/upplevaochgora/evenemangochaktiviteter/jobbochutbildningsmassa.23632.html",
     "text": "Träffa arbetsgivare på Halmstad Arena torsdag 21 januari klockan 13–16. Gratis och ingen anmälan. Ta med cv."},
    {"namn": "Jobbtorget i Halmstad", "vag": "hjalp", "knapp": "Läs mer",
     "url": "https://www.halmstad.se/jobbahososs/kommunensomarbetsgivare/insatserforarbetssokande.10691.html",
     "text": "Hjälp att hitta praktik, till exempel i butik, café eller städ. Be kommunen eller Arbetsförmedlingen anvisa dig dit."},
]

# Yrkesgrupper på korten och i loggen: första träffen vinner, ordningen spelar roll.
# Rubriken används bara när yrket saknas. Namn, färg och ikon finns i mall.html (GRUPPER).
YRKESGRUPPER = [
    ("hotell", re.compile(
        r"hotell|camping|aktivitetsguide|rese(säljare|förs|kons)|turist")),
    ("skonhet", re.compile(
        r"frisör|barber|hudterap|nagel|massör|skönhet")),
    ("mat", re.compile(
        r"restaurang|kock|kök|servit|servering|hovmäst|pizza|bagare|barista|barchef|bartender|"
        r"café|kostkons|bistro|måltid")),
    ("stad", re.compile(
        r"städ|lokalvård|fasadreng|fönsterputs|tvätt")),
    ("vard", re.compile(
        r"\bskötare|sköterska|vård|välfärd|läkare|läkar|assistent till|personlig assist|"
        r"stödassist|undersk|behandlingsass|terapeut|psykolog|tand|biomedic|optiker|ortoptist|"
        r"socio|social|omsorg|familjehem|sjuk")),
    ("barn", re.compile(
        r"barn|lärar|förskol|skol|pedagog|fritidsled|cirkelled|utbildning|adjunkt|doktorand")),
    ("traning", re.compile(
        r"tränar|träning|idrott|instruktör|\bgym|dans")),
    ("lager", re.compile(
        r"lager|truck|terminal|förare|chaufför|hamn|transport|trafikled|logisti|bud")),
    ("butik", re.compile(
        r"butik|sälj|kassa|account|försälj|kundtjänst|bensinst|inköp")),
    ("bygg", re.compile(
        r"snickar|träarb|bygg|betong|plåtslag|tak-|målar|måleri|vvs|ventilation|elektrik|"
        r"installat|fastighet|anlägg|vaktmäst|trädgård|låssmed|besiktningst.*bygg|platschef")),
    ("kontor", re.compile(
        r"admin|ekonom|controller|\bhr\b|hr-|handlägg|system|databas|\bit-|support|helpdesk|"
        r"recept|telefonist|registr|arkiv|utred|strateg|projektled|planer|chef|ledare|utveckl|"
        r"kommunikat|redakt|konsult|frontoffice|analyt|vd\b")),
    ("industri", re.compile(
        r"montör|operatör|produktion|industri|mekanik|tekniker|svets|maskin|process|verkstad|"
        r"kvalitetsbed|livsmedel|lackerare|konstruktör|ingenjör|återvinn|automation")),
]


def yrkesgrupp(yrke: str, rubrik: str, arbetsgivare: str) -> str:
    y, r = yrke.lower(), rubrik.lower()
    # En receptionist hör till hotell bara om arbetsplatsen gör det
    if "receptionist" in y and re.search("hotel|camp", f"{r} {arbetsgivare.lower()}"):
        return "hotell"
    return next((k for k, monster in YRKESGRUPPER if monster.search(y or r)), "ovrigt")


# Körkortsklasser i fritext: "C-körkort", "körkort B", "CE-behörighet", "B/BE"
KORKORTSKLASS = re.compile(
    r"\b(BE|B|C1E|C1|CE|C|D1E|D1|DE|D)(?=\s*[-/]?\s*(?:körkort|behörighet|kort\b)|\s*,|\s*och|\s*/)"
    r"|(?<=körkort)\s*(?:klass\s*)?(BE|B|C1E|C1|CE|C|D1E|D1|DE|D)\b", re.I)

SOMMAR = re.compile(r"sommar|semestervikari|säsong|summer|juni|juli", re.I)


# ------------------------------------------------------------- hämtning ---
def anslutning() -> requests.Session:
    """Försöker igen med ökande paus när en server är upptagen eller nere en stund."""
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=Retry(
        total=4, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))))
    return s


def hamta(kommunkoder: list[str]) -> list[dict]:
    annonser, offset, natet = {}, 0, anslutning()
    while True:
        r = natet.get(
            API,
            params={"municipality": kommunkoder, "limit": 100, "offset": offset},
            headers={"accept": "application/json"},
            timeout=30,
        )
        r.raise_for_status()
        d = r.json()
        annonser |= {a["id"]: a for a in d["hits"]}   # samma annons kan komma på två sidor
        offset += 100
        if offset >= min(d["total"]["value"], 2000) or not d["hits"]:
            return list(annonser.values())


# Halmstads kommun annonserar i Varbi. Det mesta går även till Platsbanken,
# men stående annonser (timvikarier, intresseanmälningar) gör det inte.
# Vi läser kommunens offentliga jobblista och hämtar bara de annonser som
# saknas i Platsbanken — ett fåtal sidor per körning, med paus emellan.
VARBI = "https://halmstad.varbi.com"
UA = {"User-Agent": "Mozilla/5.0 (jobbsok-halmstad; liten jobbsokarhjalp, nagra korningar per dygn)"}


def html_till_text(s: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", s, flags=re.S | re.I)
    s = re.sub(r"<li[^>]*>", "\n- ", s, flags=re.I)
    s = re.sub(r"<(br|/p|/li|/h\d|/div|/ul|/strong|h\d)[^>]*>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def annonstext(sida: str) -> str:
    """Texten i Varbi-sidans <div class="job-desc">, läst genom att följa
    div-nästlingen (sidtyperna slutar blocket på olika sätt)."""
    start = re.search(r'<div class="job-desc[^"]*">', sida)
    if not start:
        return ""
    djup, pos = 1, start.end()
    for m in re.finditer(r"<div\b|</div>", sida[pos:]):
        djup += 1 if m.group(0) == "<div" else -1
        if djup == 0:
            return html_till_text(sida[pos:pos + m.start()])
    return html_till_text(sida[pos:pos + 20000])


def hamta_kommunen(redan: set[str]) -> list[dict]:
    """Kommunens Varbi-annonser som inte redan finns i Platsbanken, omgjorda
    till samma form som JobTech-annonserna så att samma kravfilter används."""
    import time

    natet = anslutning()

    def las(url: str) -> str:
        time.sleep(1)
        r = natet.get(url, headers=UA, timeout=30)
        r.raise_for_status()   # en felsida får aldrig bli en annons "utan krav"
        return r.text

    lista = natet.get(f"{VARBI}/se/", headers=UA, timeout=30)
    lista.raise_for_status()
    if not re.search(r"pos-title.*?jobID:\d+", lista.text, re.S):
        raise ValueError("hittar inga annonser i listan, sidan kan ha byggts om")
    ut = []
    for rad in re.findall(r"<tr>(.*?)</tr>", lista.text, re.S):
        m = re.search(r'pos-title.*?href="([^"]*jobID:(\d+)/?)"[^>]*>(.*?)</a>', rad, re.S)
        if not m or m.group(2) in redan:
            continue
        url, jid, titel = m.group(1), m.group(2), html.unescape(m.group(3).strip())
        def cell(klass):
            c = re.search(rf'{klass}"[^>]*>(.*?)</td>', rad, re.S)
            return html.unescape(re.sub(r"<[^>]+>", "", c.group(1))).strip() if c else ""
        ort, enhet, sista = cell("pos-town"), cell("pos-subcompany"), cell("pos-ends")
        if ort and "halmstad" not in ort.lower():
            continue
        sida = las(url)
        text = annonstext(sida)
        if not text:
            raise ValueError(f"hittar ingen annonstext på {url}, sidan kan ha byggts om")
        ansok = re.search(rf'href="({re.escape(VARBI)}/se/apply/[^"]+)"', sida)
        ut.append({
            "id": f"varbi-{jid}",
            "_kalla": "Kommunen",
            "headline": titel,
            "description": {"text": text},
            "employer": {"name": "Halmstads kommun" + (f" – {enhet}" if enhet else "")},
            "workplace_address": {"municipality": ort or "Halmstad"},
            "application_deadline": sista if re.match(r"\d{4}-\d\d-\d\d", sista) else "",
            "webpage_url": url,
            "application_details": {"url": ansok.group(1) if ansok else url},
        })
    # Öppna intresseanmälningar/spontanansökningar (ingen annonstext, länken är formuläret)
    for m in re.finditer(r'spont-title.*?href="([^"]*jobID:(\d+)[^"]*)"[^>]*>(.*?)</a>', lista.text, re.S):
        url, jid, titel = m.group(1), m.group(2), html.unescape(m.group(3).strip())
        if jid in redan:
            continue
        ut.append({
            "id": f"varbi-spont-{jid}",
            "_kalla": "Kommunen",
            "headline": titel,
            "description": {"text": annonstext(las(url))},
            "employer": {"name": "Halmstads kommun"},
            "workplace_address": {"municipality": "Halmstad"},
            "webpage_url": url,
            "application_details": {
                "url": url,
                "information": "Öppen intresseanmälan – ingen specifik tjänst. Du hamnar i deras pool och kontaktas när det finns arbete."},
        })
    return ut


def varbi_id(a: dict) -> set[str]:
    """Varbi-jobbID som en Platsbanken-annons pekar på (för att undvika dubbletter)."""
    s = ((a.get("application_details") or {}).get("url") or "") + " " + (a.get("webpage_url") or "")
    return set(re.findall(r"jobID:(\d+)", s))


# ------------------------------------------------------------- analys -----
def rader(text: str) -> list[str]:
    ut = []
    for rad in UNDANTAG.sub("", text or "").splitlines():
        rad = rad.strip(" \t•·*-–—")
        if not rad:
            continue
        # Långa stycken delas i meningar så att ett krav inte "smittar" hela stycket.
        delar = re.split(r"(?<=[.!?])\s+(?=[A-ZÅÄÖ])", rad) if len(rad) > 160 else [rad]
        ut += [d.strip() for d in delar if d.strip()]
    return ut


def ar_rubrik(rad: str) -> bool:
    return len(rad) < 60 and (rad.endswith((":", "...", "…")) or not re.search(r"[.!?]$", rad))


def ar_kravrad(rad: str) -> bool:
    """Korta rader utan punkt ("B-körkort är ett krav") ser ut som rubriker men är själva kravet."""
    return not rad.endswith(":") and bool(ERFARENHET.search(rad) or any(m.search(rad) for _, m in HINDER))


def webblank(url: str | None) -> str:
    """Bara riktiga webbadresser släpps ut på sidan (aldrig javascript: och liknande)."""
    url = (url or "").strip()
    if re.match(r"www\.[^\s]+$", url, re.I):
        url = "https://" + url
    return url if re.match(r"https?://[^\s]+$", url, re.I) else ""


def analysera(a: dict) -> dict:
    hinder: dict[str, str] = {}   # kategori -> rad som visar det
    mjuka: list[str] = []
    krav_rader: list[str] = []
    merit_rader: list[str] = []

    korkort_rader: list[str] = []
    hinder_alla: dict[str, list[str]] = {}   # alla rader; sidan prövar dem mot besökarens profil

    def lagg_hinder(kat, rad):
        hinder.setdefault(kat, rad)
        if rad not in hinder_alla.setdefault(kat, []):
            hinder_alla[kat].append(rad)
        if kat == "Körkort":
            korkort_rader.append(rad)

    # 1) Strukturerade fält som arbetsgivaren kryssat i Platsbanken
    if a.get("driving_license_required"):
        klasser = ", ".join(x["label"] for x in a.get("driving_license") or []) or "?"
        lagg_hinder("Körkort", f"Körkort {klasser} (ikryssat i annonsen)")
    if a.get("access_to_own_car"):
        lagg_hinder("Egen bil", "Tillgång till egen bil (ikryssat i annonsen)")
    mh = a.get("must_have") or {}
    for e in (mh.get("education") or []) + (mh.get("education_level") or []):
        lab = e["label"]
        if HINDER_GYM.search(lab):
            lagg_hinder("Gymnasieexamen", f"Utbildning: {lab}")
        else:
            lagg_hinder("Högskola/eftergymnasial utbildning", f"Utbildning: {lab}")
    for e in mh.get("work_experiences") or []:
        mjuka.append(f"Erfarenhet som {e['label'].lower()}")

    # 2) Fritexten, rad för rad med koll på om vi är i krav- eller merit-del
    lage = "okänt"
    for rad in rader((a.get("description") or {}).get("text", "")):
        if ar_rubrik(rad) and not ar_kravrad(rad):
            rad = re.sub(r"^[^\wåäöÅÄÖ]+", "", rad)   # rubriker inleds ibland med en symbol
            if RUBRIK_MERIT.search(rad):
                lage = "merit"
                continue
            if RUBRIK_KRAV.search(rad):
                lage = "krav"
                continue
            if RUBRIK_ANNAT.search(rad):
                lage = "annat"
                continue

        # "gärna" efter det första kommat är ett tillägg som får
        # strykas; står "gärna" i första ledet är hela raden merit.
        forsta, _, rest = rad.partition(",")
        rad_utan_garna_tillagg = forsta if "gärna" in rest.lower() else rad
        merit = lage == "merit" or bool(EJ_KRAV.search(rad_utan_garna_tillagg))
        kravlik = lage == "krav" or bool(KRAVSIGNAL.search(rad))

        if merit:
            if lage == "merit" or re.search(r"meriterande|önskvärt|plus", rad, re.I):
                merit_rader.append(rad)
            continue

        traff = False
        for kat, mon in HINDER:
            if mon.search(rad):
                if kat == "Flera års erfarenhet" and OM_FORETAGET.search(rad) and not TILL_DIG.search(rad):
                    continue
                # "eller motsvarande erfarenhet" gör utbildningskrav mjukt
                if kat.startswith("Högskola") and re.search(r"motsvarande", rad, re.I):
                    mjuka.append(rad)
                else:
                    lagg_hinder(kat, rad)
                traff = True
        if not traff and kravlik and ERFARENHET.search(rad):
            if re.search(r"(är ett|är) krav|krävs", rad, re.I):
                lagg_hinder("Erfarenhet är ett krav", rad)
            else:
                mjuka.append(rad)
            traff = True
        if lage == "krav" or traff:
            if len(rad) < 220:
                krav_rader.append(rad)

    rubrik = a.get("headline") or ""
    yrke = (a.get("occupation") or {}).get("label") or ""
    brodtext = (a.get("description") or {}).get("text") or ""
    text = f"{rubrik} {brodtext}"
    # "Snickare, utan yrkesbevis" är Platsbankens namn på jobb utan utbildningskrav
    if RUBRIK_BORT.search(rubrik) or RUBRIK_BORT.search(re.sub(r"[^/]*, utan yrkesbevis", "", yrke)):
        lagg_hinder("Yrke som kräver utbildning", f"{rubrik} ({yrke})")
    if KOCK.search(rubrik) or KOCK.search(yrke) or KOCK_SOKER.search(text):
        lagg_hinder("Kockjobb", "Kräver kockutbildning eller erfarenhet som kock")

    def hog_av(hinder_kvar: dict) -> str:
        if hinder_kvar:
            return "bort"
        return "passar" if not mjuka else "nastan" if len(mjuka) <= 2 else "svarare"

    hog = hog_av(hinder)

    # Körkort-fliken: skulle jobbet gå att söka om körkortet var det enda som saknades?
    klasser = {x["label"].upper() for x in a.get("driving_license") or []}
    # Klassen kan stå i rubriken ("CE chaufför") eller var som helst i texten
    hela = " ".join([rubrik, brodtext] + korkort_rader)
    klasser |= {(m.group(1) or m.group(2) or "").upper() for m in KORKORTSKLASS.finditer(hela)}
    if re.search(r"\b(C|CE|C1|D)[- ]?(chaufför|förare|behörighet)", rubrik, re.I):
        klasser.add("C")
    klasser.discard("")
    tungt = bool(klasser - {"B", "BE", "AM", "A", "A1", "A2"})
    utan_korkort = ""
    if "Körkort" in hinder and hog_av({k: v for k, v in hinder.items() if k != "Körkort"}) in ("passar", "nastan"):
        utan_korkort = "tungt" if tungt else "B"

    # En annons kan gälla flera orter; då är det Halmstad som är intressant här
    orter = list(dict.fromkeys(o["municipality"] for o in a.get("workplace_addresses") or [] if o.get("municipality")))
    ort = (a.get("workplace_address") or {}).get("municipality") or ""
    if ort not in KOMMUNER:
        ort = next((o for o in orter if o in KOMMUNER), ort)

    dur = ((a.get("duration") or {}).get("label") or "")
    ad = a.get("application_details") or {}
    kontakter = [
        {"namn": (k.get("name") or k.get("description") or "").strip(),
         "tel": (k.get("telephone") or "").strip()}
        for k in a.get("application_contacts") or [] if k.get("telephone")
    ]
    return {
        "id": a["id"],
        "kalla": a.get("_kalla", "Platsbanken"),
        "rubrik": rubrik,
        "arbetsgivare": (a.get("employer") or {}).get("name") or "",
        "ort": ort,
        "fler_orter": len([o for o in orter if o != ort]),
        "yrke": ((a.get("occupation") or {}).get("label") or ""),
        "grupp": yrkesgrupp(yrke, rubrik, (a.get("employer") or {}).get("name") or ""),
        "omfattning": ((a.get("working_hours_type") or {}).get("label") or ""),
        "varaktighet": dur,
        "sista": (a.get("application_deadline") or "")[:10],
        "url": webblank(a.get("webpage_url")),
        "ansok_url": webblank(ad.get("url")),
        "ansok_mail": ad.get("email") or "",
        "referens": ad.get("reference") or "",
        "ansok_info": (ad.get("information") or ad.get("other") or "")[:300],
        "kontakter": kontakter[:3],
        "publicerad": (a.get("publication_date") or "")[:10],
        "sommar": bool(SOMMAR.search(rubrik)) or bool(
            re.search(r"sommarjobb|semestervikari|sommarvikari|summer job", text, re.I)),
        "hinder": hinder,
        "hinder_alla": {k: v[:6] for k, v in hinder_alla.items() if len(v) > 1},
        "mjuka": list(dict.fromkeys(mjuka)),
        "krav": list(dict.fromkeys(krav_rader))[:10],
        "merit": list(dict.fromkeys(merit_rader))[:6],
        "hog": hog,
        "utan_korkort": utan_korkort,          # "B", "tungt" eller ""
        "korkortsklass": ", ".join(sorted(klasser)) or "B",
    }


# ------------------------------------------------------------- sidan ------
def forra_sidan(utmapp: Path) -> dict:
    """Datan i den sida som ligger ute nu, eller {} om det inte finns någon."""
    try:
        t = (utmapp / "index.html").read_text(encoding="utf-8")
        return json.JSONDecoder().raw_decode(t, t.index("const D = ") + 10)[0]
    except (OSError, ValueError):
        return {}


def alder(tid: str | None) -> dt.timedelta:
    try:
        return dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(tid or "")
    except (ValueError, TypeError):
        return dt.timedelta(days=999)


def rimligt(antal: int, forra: dict) -> bool:
    """Falskt om Platsbanken plötsligt ger mindre än hälften så många annonser som sist:
    då är det troligare ett fel, och den gamla sidan får ligga kvar i högst två dygn."""
    fore = sum(j.get("kalla") == "Platsbanken" for j in forra.get("jobb", []))
    return antal > 0 and (antal >= fore / 2 or alder(forra.get("uppdaterad")) > dt.timedelta(days=2))


def analysera_alla(annonser: list[dict]) -> list[dict]:
    """En trasig annons hoppas över. Är många trasiga har formatet ändrats, och då avbryter vi."""
    jobb, fel = [], 0
    for a in annonser:
        try:
            jobb.append(analysera(a))
        except Exception as e:  # noqa: BLE001
            fel += 1
            print(f"::warning::Annons {a.get('id')} kunde inte läsas: {e!r}")
    if fel > max(3, len(annonser) // 20):
        raise SystemExit(f"{fel} av {len(annonser)} annonser gick inte att läsa, sidan lämnas orörd")
    return jobb


def skriv_sida(jobb: list[dict], utmapp: Path, orter: str, kommunen_last: str = "") -> None:
    """Fyller i mall.html med annonserna. Allt personligt (sett/sökt) sparas
    sedan i telefonens webbläsare — repot innehåller bara offentliga annonser."""
    ordning = {"passar": 0, "nastan": 1, "svarare": 2, "bort": 3}
    jobb.sort(key=lambda j: (ordning[j["hog"]], not j["sommar"], j["sista"] or "9"))
    bemanning = []
    for b in BEMANNING:
        deras = [j for j in jobb if b["monster"] in j["arbetsgivare"].lower()]
        for j in deras:
            j["bemanning"] = b["namn"]
        bemanning.append(dict(b, antal=len(deras),
                              sokbara=sum(j["hog"] in ("passar", "nastan") for j in deras)))
    bemanning.sort(key=lambda b: (-b["sokbara"], -b["antal"]))
    data = {
        "uppdaterad": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
        "kommunen_last": kommunen_last,
        "orter": orter,
        "jobb": jobb,
        "bemanning": bemanning,
        "arbetsgivare": ARBETSGIVARE,
    }
    # Annonstext får aldrig kunna avsluta eller öppna en tagg i sidan
    js = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    mall = (HAR / "mall.html").read_text(encoding="utf-8")
    if mall.count("/*DATA*/null") != 1:
        raise SystemExit("mall.html saknar platsen för annonserna, sidan lämnas orörd")
    utmapp.mkdir(parents=True, exist_ok=True)
    (utmapp / "index.html").write_text(
        mall.replace("/*DATA*/null", js).replace("{{ORTER}}", html.escape(orter)),
        encoding="utf-8")
    for f in ("manifest.webmanifest", "ikon-192.png", "ikon-512.png"):
        if (HAR / "statiskt" / f).exists():
            (utmapp / f).write_bytes((HAR / "statiskt" / f).read_bytes())


# ------------------------------------------------------------- main -------
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--grannar", action="store_true", help="ta med Laholm, Falkenberg och Hylte")
    p.add_argument("--ut", default=str(HAR / "docs"), help="mapp där sidan sparas")
    p.add_argument("--logg", help="mapp för annonsloggen (se logg.py); utan den loggas inget")
    arg = p.parse_args()

    kommuner = dict(KOMMUNER, **(GRANNAR if arg.grannar else {}))
    sys.stdout.reconfigure(encoding="utf-8")
    ut = Path(arg.ut)
    forra = forra_sidan(ut)
    annonser = hamta(list(kommuner.values()))
    if not rimligt(len(annonser), forra):
        raise SystemExit(f"Platsbanken gav bara {len(annonser)} annonser, sidan lämnas orörd")
    kallor_ok = {"Platsbanken"}
    kommunen_last, sparade = forra.get("kommunen_last") or "", []
    # Kommunens egna annonser — får aldrig fälla hela körningen
    try:
        redan = set().union(*(varbi_id(a) for a in annonser))
        kommunen = hamta_kommunen(redan)
        print(f"Kommunen (Varbi): {len(kommunen)} annonser som saknas i Platsbanken")
        annonser += kommunen
        kallor_ok.add("Kommunen")
        kommunen_last = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Kunde inte läsa kommunens jobbsida: {e}")
        # Behåll de senast lästa i högst tre dygn
        if alder(kommunen_last) < dt.timedelta(days=3):
            sparade = [j for j in forra.get("jobb", []) if j.get("kalla") == "Kommunen"]
            print(f"Behåller {len(sparade)} annonser från förra läsningen")
    jobb = analysera_alla(annonser) + sparade
    skriv_sida(jobb, ut, " + ".join(kommuner), kommunen_last)

    raknat = {h: sum(j["hog"] == h for j in jobb) for h in ("passar", "nastan", "svarare", "bort")}
    print(f"{len(jobb)} annonser -> passar {raknat['passar']}, nästan {raknat['nastan']}, "
          f"svårare {raknat['svarare']}, bort {raknat['bort']}")
    print(f"Sparat: {ut / 'index.html'}")

    if arg.logg:
        import logg
        try:   # loggen får aldrig stoppa själva sidan
            print(logg.logga(Path(arg.logg), jobb, annonser, kallor_ok))
        except Exception as e:  # noqa: BLE001
            print(f"::warning::Loggen kunde inte uppdateras: {e!r}")


if __name__ == "__main__":
    main()
