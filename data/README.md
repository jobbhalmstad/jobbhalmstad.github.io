# Annonsloggen

Fylls på automatiskt vid varje uppdatering. Källa: Arbetsförmedlingens JobSearch-API och Halmstads kommuns jobbsida.

**annonser.jsonl** har en rad per annons. Tomma fält utelämnas.

| Fält | Betyder |
|---|---|
| `forst` / `borta` | dagen vi först såg annonsen / dagen den försvann |
| `publicerad` | när arbetsgivaren lade ut den |
| `sista`, `sista_forst`, `forlangd` | sista ansökningsdag, den ursprungliga, antal förlängningar |
| `omgang`, `forra` | samma tjänst har legat ute förut: vilken gång i ordningen, och förra annonsens id |
| `dubblett_av` | en likadan annons låg redan ute samtidigt |
| `aterkom` | antal gånger samma annons försvunnit och kommit tillbaka |
| `grupp` | sidans yrkeskategori; `yrke`, `yrkesgrupp`, `yrkesomrade` är Arbetsförmedlingens |
| `hinder`, `passform`, `korkort` | filtrets bedömning av kraven, för någon utan gymnasieexamen och körkort |
| `platser`, `anstallning`, `lon`, `grad`, `erfarenhet_kravs`, `sprak` | ur annonsen |

**dagar.jsonl** har en rad per dag med antal annonser, nya, borttagna och fördelning på yrkeskategorier.

Bra att veta:
- Loggen börjar 2026-12-14. Dagarna till och med 2026-12-28 är återskapade ur sidans äldre versioner. Annonser som försvann före 2026-12-29 saknar därför bland annat `platser`, `anstallning` och `lon`, och de dagarna saknar antal platser.
- `sokbara` och `passform` beror på kravfiltret, som skärptes 2026-12-15 och 2026-12-29. Skillnader runt de dagarna säger inget om arbetsmarknaden.
- "Utlagd på nytt" avgörs av samma arbetsgivare och rubrik. En omskriven rubrik räknas som en ny tjänst.
- Kontaktpersoner, annonstexter och organisationsnummer sparas aldrig, eftersom filerna är offentliga.
