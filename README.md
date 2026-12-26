# DXF → LST (Trumpf TruLaser, Sinumerik 840D)

Webová aplikace: nahrajete 2D DXF kontury, backend z nich sestaví pálicí plán a vygeneruje `.LST`
ve stejné struktuře jako váš vzorek `12603551.LST` (TruLaser 3060 / L66, St37 5 mm, N2, 4000 W).

## Struktura

```
dxf2lst/
├── backend/
│   ├── app/
│   │   ├── main.py        FastAPI: POST /api/convert (JSON + náhled), POST /api/convert/lst (soubor)
│   │   ├── pipeline.py    celý řetěz DXF → LST + statistiky + náhled pro frontend
│   │   ├── dxf_reader.py  ezdxf: LINE, ARC, CIRCLE, (LW)POLYLINE s bulge, INSERT, SPLINE → úsečky
│   │   ├── chain.py       spojení prvků do uzavřených kontur (tolerance, duplicity)
│   │   ├── topology.py    shapely: díra / obrys / ostrov, zanoření, orientace (díra CCW, obrys CW)
│   │   ├── leadin.py      čistá matematika nájezdu a výjezdu (přímka → přímka → tečný oblouk)
│   │   ├── planner.py     shapely: kandidáti startu, kontrola nájezdu v odpadu, pořadí, bezkolizní přejezdy
│   │   ├── lst_writer.py  post-processor: NC (G91, TC_LASER_ON, T_LEFT …) + šablony LST
│   │   ├── config.py      KONSTANTY: tabule, materiál, technologie, nájezd/výjezd, plánování
│   │   ├── geometry.py    Seg (úsečka/oblouk), Contour
│   │   ├── models.py      Operation, Plan, JobMeta
│   │   ├── cli.py         python -m app.cli vstup.dxf -o vystup.LST
│   │   └── templates/     statické bloky LST vytažené ze vzorku (LTT_STAMM 417 sloupců apod.)
│   ├── tests/             pytest (proti vašemu vzorku i generované případy)
│   └── requirements.txt
└── frontend/              React + Vite + TypeScript + TailwindCSS
    └── src/components/
        ├── DxfConverter.tsx   nahrání (drag & drop), parametry, chyby, varování, stažení LST
        ├── DxfGenerator.tsx   záložka „Generování DXF“: tvar, rozměry, otvory, stažení DXF (výpočty v src/dxfgen.ts)
        ├── PdfImport.tsx, PdfPreview.tsx, RasterImport.tsx, RasterPreview.tsx, FinishFields.tsx  výkres z PDF a z obrázku
        ├── DrawingPreview.tsx náhled kresleného dílu s kótami
        └── PathPreview.tsx    SVG náhled: pořadí pálení, přejezdy, zoom, posun, přehrávání
```

## Spuštění

```bash
# backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# frontend (jiný terminál; /api se proxuje na :8000)
cd frontend && npm install && npm run dev      # http://localhost:5173

# testy
cd backend && pip install -r requirements-dev.txt && pytest
```

## Co se děje s geometrií

1. **Spojení** prvků do uzavřených kontur; otevřené řetězce se ohlásí a nepálí se.
2. **Klasifikace** podle zanoření (vrstvy se nepoužívají – ve vašem DXF jsou všechny entity na vrstvě `0`):
   lichá hloubka = díra (CCW, G03), sudá = obrys / ostrov (CW, G02). Odpad je tak vždy vlevo (`T_LEFT`).
3. **Nájezd** z odpadu: propal → přímka 5,7 mm (SprintLine) → přímka 0,3 mm (LTT2) → tečný oblouk R0,8 / 90°
   do bodu na kontuře. U díry uvnitř díry, u obrysu vně dílu. Ověřuje se proti oblasti odpadu
   (odstup propalu 2 mm, dráhy 0,25 mm); u malých děr se zkouší kratší varianty.
4. **Výjezd**: přesah po kontuře (overcut 1 mm) + tečný oblouk do odpadu (R0,8).
5. **Pořadí**: kontura až po všech konturách uvnitř ní (díry před obrysem); uvnitř dílu hladový výběr nejbližšího propalu.
6. **Přejezdy** nesmějí vést přes už vyříznuté díry (zóna +3 mm); překážky se objíždějí po konvexní obálce.
   Když to nejde, přejezd se označí `lifted`, vypíše varování a do NC jde komentář.
7. **LST**: pozice v `SP1` jsou G91 přírůstky počítané ze zaokrouhlených absolutních poloh (bez driftu),
   `HP` najíždí absolutně na první propal. Díl se na tabuli klade na (10; 10) jako ve vzorku.

## Tloušťka materiálu a počet kusů

- **Tloušťka** (0,5–30 mm): z ní se vybere technologický profil (tabulka LTT_STAMM, řezná rychlost, LEAD_IN, tolerance) – viz `docs/tech-profiles.md` – a dopočtou se nájezd (propal, přísun, poloměr), výjezd (poloměr, přesah), odstup
  propalu od kontur, odsazení od okraje a mezera mezi kusy – pravidla jsou ve funkci `thickness_rules` v `config.py`.
  Propal, přísun a poloměr jsou změřené z vašich programů (2, 4, 5, 8 mm); přesah a odstupy jsou odhad.
  Každou hodnotu lze ve formuláři přepsat (prázdné pole = automaticky).
- **Technologie**: profily existují pro 2, 3, 4, 5, 6, 8, 10, 12, 15, 16, 18, 20, 25, 30 mm (St37). Do LST se vždy vloží
  správná tabulka a NC dráhy se generují postupem TruTops: 2–5 mm SprintLine, 6–8 mm průjezd ABDAMPFEN + SprintLine,
  10–30 mm průjezd ABDAMPFEN + propal EINST/SCHN (od 20 mm s předřezem VORSCHNITT), viz `docs/tech-profiles.md`.
  Mezilehlá tloušťka dostane technologii nejbližšího profilu s upozorněním.
- **Počet kusů** = kopie dílu v mřížce na jedné tabuli (řádky zleva doprava, odspodu). Každý kus je vlastní podprogram
  `SPk`, `HP` je vypálí postupně jako ve vzorku. Nevejdou-li se, převod skončí chybou s maximálním počtem.
  Tabuli (X, Y) a mezeru lze zadat. Přejezdy mezi kusy se plánují mimo už vyříznuté kusy.

## Kontrola DXF, pořadí řezání, mobil

- **Kontrola DXF** (`POST /api/check`): hned po nahrání se v náhledu červeně ukážou otevřené řetězce (kroužky = konce mezery),
  duplicitní čáry a díl větší než tabule; po změně tabule / počtu kusů se kontrola obnoví.
- **Optimalizace pořadí** (`app/ordering.py`): po hladovém „nejbližší další“ se pořadí v každém dílu vylepšuje přesuny úseků
  (Or-opt) a přepínáním varianty startu; díry zůstávají před obrysem. Výsledek se přijme jen tehdy, když je
  skutečná délka přejezdů (včetně objížděk) kratší. Vypnutí: zaškrtávátko ve formuláři / `optimize_order=false`.
  Časový limit celé optimalizace `PlanConfig.opt_time_s` (3 s).
- **Mobil / PWA**: manifest + service worker + ikony; na telefonu „Přidat na plochu“ (Chrome: Instalovat aplikaci,
  Safari: Sdílet → Přidat na plochu). Funguje jen přes HTTPS (např. Render). Převod vždy potřebuje server.

## Generátor DXF

Záložka „Generování DXF“: základní tvar + otvory → DXF R12 (úsečky, oblouky, kružnice, vrstva 0, mm).
Počítá se celé v prohlížeči (`frontend/src/dxfgen.ts`), server není potřeba. Otvor mimo díl nebo překryv otvorů stažení
zablokuje, méně než 2 mm materiálu mezi konturami jen upozorní. Testy: `backend/tests/test_generator.py` (Node 22.18+).

- **Popis textem** (`frontend/src/textparse.ts`): pevná pravidla pro češtinu, bez AI; co nepoznají, vypíší.
- **Gravírování z PDF** (`frontend/src/pdfmarks.ts`, `PdfPreview.tsx`): v DXF je řez ve vrstvě `0`, gravírování ve vrstvě
  `YELLOW` (barva 2). Předem se označí žluté čáry, výkres s legendou GRAVÍROVAT (pálí se jen obrys) a skupiny úzkých
  obdélníků (polohy přivařených dílů). Zbytek se přepíná kliknutím v náhledu. Lze přidat číslo výkresu a materiál a díl zrcadlit.
  Převod na LST vrstvy `YELLOW` a `*GRAV*` nepálí a upozorní na ně, gravírovat zatím neumí.
- **Popisy vytištěné jako čáry** (`backend/app/vector_text.py`): číslice technického písma a vyšrafované šipky se poznají podle
  tvaru, takže se měřítko vezme z kót i u PDF bez textu. Díl s nadpisem Rozvin nebo Abwicklung se vybere jako první.
- **Výkres PDF** (`POST /api/pdf`, `backend/app/pdf_reader.py`): čáry přímo z vektorového PDF, i pro více výkresů
  najednou. Měřítko se bere z kót (vyplněné šipky + číslo), jinak z razítka; uživatel vybere díl a šířku potvrdí. Popisek
  typu „20mm, S235JR, 6x“ se přenese do převodu jako tloušťka a počet kusů. Ohýbané díly aplikace nerozvine.
- **Výkres TIF, JPG, PNG** (`frontend/src/trace.ts`, vlákno `trace.worker.ts`, úpravy `raster.ts`): celé v prohlížeči, bez
  serveru a bez AI. Tenké čáry kót se odfiltrují podle tloušťky, z ploch mezi čarami vznikne díl a otvory a ty se proloží
  úsečkami, oblouky a kružnicemi. Čísla kót aplikace nečte: šířku dílu zadá uživatel, přesnost je asi 1 až 2 body obrázku a
  otvory, hrany i zaoblení jdou v náhledu přepsat. Přerušené pohledy a fotky z úhlu nejdou. TIF rozbaluje knihovna `utif2`.
  Test: `backend/tests/test_trace.py`.
- **Naskenované PDF** (`POST /api/pdf-image`, `backend/app/pdf_scan.py`): `/api/pdf` u skenu odpoví 415, frontend si řekne
  o první stranu jako obrázek (knihovna `pypdfium2`) a dál ji čte stejně jako TIF.
- **Závity a zahloubení v obrázku** (`frontend/src/circles.ts`): kruh se třemi čtvrtinami většího kruhu je závit a do DXF
  nejde, dva celé soustředné kruhy jsou zahloubení a pálí se menší z nich. U tlustých plechů, kde se díra vrtá celá, ji
  uživatel odebere. Závit jde naopak zapnout jako díra.
- **Úpravy pro výrobu** (`FinishFields.tsx`, `growLoop` a `mirrorLoop` v `dxfgen.ts`): zrcadlení, přídavek na obrys na každé
  straně a gravírovaný popis, stejně pro PDF i obrázek.

## Kde jsou „hardcodované“ hodnoty

`backend/app/config.py` (tabule 3650×1500, 5 mm, `St37-50`, tabulka `ST050MD0-N2S0-30-2`, nájezd, výjezd, rychlosti)
a `backend/app/templates/*.tpl` (technologická tabulka LTT_STAMM a ostatní statické bloky ze vzorku).

## Omezení – přečtěte před použitím na stroji

- **Vždy nejdřív simulace v TruTops / na řídicím systému.** Program nebyl na stroji spuštěn.
- TruTops u vzorku **zaobluje ostré rohy** (oblouky R≈0,4) a **naklání** nájezdovou přímku o 5–9°;
  tento generátor jede přesně po DXF a nájezd je kolmý (oblouk 90°). Dráha je proto o pár mm jiná.
- Negeneruje se `SP2` ze vzorku (dělicí řez pásu, `BLECHDICKE_MESSEN`) ani mikrospoje (tabulka `MIJO-1` je jen přenesená ze vzorku).
- Časy a spotřeby plynu jsou odhad kalibrovaný na vzorek.
- Kódování LST je cp1250 s CRLF; české texty v šablonách jsou záměrně bez diakritiky.

## Nasazení na web (zdarma)

Soubor `Dockerfile` sestaví frontend i backend do jednoho kontejneru (jedna adresa, bez CORS).
Postup pro Render.com je v konverzaci / viz níže: GitHub repozitář → Render „New Web Service“ → Docker → tarif Free.
