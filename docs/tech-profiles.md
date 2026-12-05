# Technologické profily vytěžené z programů LST

Zdroj: 61 programů LST (TruTops; TruLaser 3060 L66, 4 kW; 30 mm také 8 kW). Jedna tabulka platí pro jednu tloušťku St37.

| Tloušťka | Tabulka | Plyn | Laser | Tryska | Řezná rychlost | Postup | Propal + přísun [mm] | R oblouku [mm] | Zdroj |
|---|---|---|---|---|---|---|---|---|---|
| 2 mm | ST020MD0-N2S0-30-2 | N2 | 4000 W | EAA23 | 22 m/min | SprintLine + LTT2 (generuje se) | 3.6 + 0.9 | 0.15 | 12604154 |
| 3 mm | ST030MD0-N2S0-30-2 | N2 | 4000 W | EAA23 | 10 m/min | SprintLine + LTT2 (generuje se) | 4.0 + 1.0 | 0.8 | 12604101 |
| 4 mm | ST040MD0-N2S0-30-2 | N2 | 4000 W | EAA27 | 7.2 m/min | SprintLine + LTT2 (generuje se) | 4.4 + 1.1 | 0.8 | 12604142 |
| 5 mm | ST050MD0-N2S0-30-2 | N2 | 4000 W | EAA27 | 4.7 m/min | SprintLine + LTT2 (generuje se) | 5.7 + 0.3 | 0.8 | 12603551 |
| 6 mm | ST060MD0-O2S0-30-2 | O2 | 4000 W | EAA10 | 2.9 m/min | ABDAMPFEN průjezd + SprintLine + LTT2 (generuje se) | 5.2 + 1.3 | 0.4 | 12604141 |
| 8 mm | ST080MD0-O2S0-30-2 | O2 | 4000 W | EAA10 | 2.4 m/min | ABDAMPFEN průjezd + SprintLine + LTT2 (generuje se) | 6.0 + 1.5 | 0.4 | 12604145 |
| 10 mm | ST100MD0-O2B0-30-2 | O2 | 4000 W | EAA12 | 1.7 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604150 |
| 12 mm | ST120MD0-O2B0-30-2 | O2 | 4000 W | EAA12 | 1.68 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604152 |
| 15 mm | ST150MD0-O2BW-30-2 | O2 | 4000 W | EGL14 | 1.3 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604149 |
| 16 mm | ST160MD0-O2BW-30-2 | O2 | 4000 W | EGL14 | 1.2 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604161 |
| 20 mm | ST200MD0-O2BW-30-2 | O2 | 4000 W | EGL17 | 0.9 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604148 |
| 25 mm | ST250MD0-O2BW-30-2 | O2 | 4000 W | EGL20 | 0.65 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604121 |
| 30 mm | ST300MD0-O2BW-30-2 | O2 | 8000 W | EGL20 | 0.85 m/min | ABDAMPFEN + EINST/SCHN (negeneruje se) | – | – | 12604156 |

## Postupy
- **sprint (2–5 mm, N2):** `TC_LASER_ON(9,…,10,110);SprintLine` → `TC_LASERCORR_ON(T_LEFT)` → přímka → `TC_LASER_ON(11,…,0,100);LTT2` → přísun → oblouk → kontura → `TC_LASER_OFF(3);SprintLine_ENDE`.
- **evap_sprint (6–8 mm, O2):** před každou konturou projede laser celou dráhu (`TC_LASER_ON(11,…,0,400);ABDAMPFEN_SprintLine`, bez kompenzace a bez propalu, rychlost 15 m/min), `ABDAMPFEN-ENDE_SprintLine`, `G01` zpět na začátek nájezdu a potom běžný propal a řez jako u `sprint`.
- **evap_einst (10–30 mm, O2):** průjezd ABDAMPFEN, návrat, propal `EINST` (`TC_LASER_ON(1,…,10,100)`) a řez `SCHN`; od 15 mm navíc `VORSCHNITT` (F282000). Aplikace tento postup negeneruje – vloží správnou tabulku a upozorní.

## Nalezeno, ale aplikací nepodporováno
- Zkosení hran (bevel): program 12604143 (`ST080MD0-O2SB`, `BEVELCUT`, 473 sloupců LTT_STAMM).
- Nerez (tabulky `SS040MD0-N2H0`, `SS050MD0-N2H0`, `SS080MD0-N2H0`; programy 12604106, 12604160, 12604107): jiný propal a technologie, v hlavičce zůstává označení materiálu St37.
- Značení dílů (`KENNZ_SprintLine`), dělicí řezy pásu se `SCHNEIDENONLY` a měřením tloušťky (`BLECHDICKE_MESSEN`), mikrospoje `MIJO-1`.

## Poznámky
- Propal a přísun jsou změřeny z NC velkých kontur; u malých kontur TruTops volí kratší hodnoty (aplikace zkouší zkrácené varianty).
- Přesah (overcut) se v NC nedal spolehlivě změřit – zůstává odhadem 0,2 × tloušťka (min. 0,5 mm; pro 5 mm přesně 1,0 jako ve vzorku).
- Tloušťka mimo profil (např. 7 mm) dostane technologii nejbližšího profilu s upozorněním.
