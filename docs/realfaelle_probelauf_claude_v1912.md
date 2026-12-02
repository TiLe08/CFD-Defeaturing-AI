# Realfälle und Additivität: Probelauf (Sandbox, OpenFOAM v1912, ohne Function Objects)

Stand 01.12.2026. Protokoll Teil 4 (H4) wurde vor diesen Rechnungen
eingefroren (Commit cd54dd3). Die offiziellen Ergebnisse kommen aus Tims
Laptop-Lauf (`11_Realfaelle_rechnen`); dies ist der Funktionstest.

## Additivität (F1, Slot 6 H, 10 Basen)

- 19 von 20 Kombinationen auswertbar (eine nicht konvergiert).
- Median |ΔQ gemeinsam − Σ ΔQ einzeln| = 0,19 % (Kriterium < 1 %): erfüllt.
- Maximum 2,8 % (Paar Buckel + Rippe bei Re 204, Summe +15,9 %, gemeinsam +13,2 %).
  Das gemeinsame ΔQ ist meist etwas kleiner: Das stromab liegende Feature steht im Nachlauf.
- Gleiche Entscheidung (τ = 1 %) aus Summe und gemeinsamer Rechnung: 19 von 19.

## H4 (R1 und R3 komplett, R2 nur Original)

| Fall | Variante | behalten | Zellen | Zellreduktion | ΔQ | U | H4 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1 | voll defeatured | 0 von 8 | 636 206 | 100 % | −2,73 % | 0,06 % | – |
| R1 | M1_flow | 2 | 638 862 | 77 % | −0,23 % | 0,06 % | nein |
| R1 | B1 | 8 | 647 818 | 0 % | 0 % | 0,06 % | nein |
| R3 | voll defeatured | 0 von 8 | 541 874 | 100 % | −2,47 % | 0,12 % | – |
| R3 | M1_flow | 3 | 549 228 | 49 % | −0,73 % | 0,12 % | nein |
| R3 | B1 | 7 | 554 640 | 11 % | +0,01 % | 0,12 % | nein |

- Volles Defeaturing verfehlt τ in beiden Fällen (−2,5 bis −2,7 %). Eine Auswahl ist also nötig.
- M1_flow hält den Fehler unter τ (−0,23 % und −0,73 %) und behält alle relevanten
  Features (2 von 2). Von 14 irrelevanten entfernt es 11. B1 entfernt nur 1 von 14.
- H4 scheitert an der Zellreduktion (77 % und 49 % statt ≥ 80 %). Gründe: Die behaltenen
  Features (Stützpins, Rippenrest) sind die größten, ihre Verfeinerungsboxen tragen die
  meisten Zellen. Außerdem ist die Zellersparnis insgesamt klein (2–3 % der Zellen),
  weil die Wände ohnehin eine Stufe verfeinert sind.
- Fehlentscheidungen M1_flow (behalten, obwohl irrelevant): Schweißpunkt (+0,65 %),
  Stützpin 1 und 2 (+0,06 / +0,10 %). Alle auf der sicheren Seite.
- Summe der Einzeleffekte gegen volles Defeaturing: R1 +2,74 % gegen +2,73 %, R3 +2,54 %
  gegen +2,47 %. Die Additivität gilt auch hier.

## R2 Endplatte (turbulent)

- Erster Entwurf mit mittigem Anschluss: Residuen blieben bei 3·10⁻⁴ stehen
  (bistabiler, flatternder Strahl in der symmetrischen Erweiterung). Anschluss an die
  Seitenwand verlegt (Strahl legt sich an), Re 5·10³.
- Danach: p-Residuum < 10⁻⁵, U bei 2·10⁻⁶ (Ziel 10⁻⁶) nach 4000 Iterationen. Ohne
  Function Objects lässt sich die Stabilität von Q hier nicht prüfen. Auf dem Laptop
  entscheidet das Stabilitätskriterium von Q (wie bei F3).
- Original mit allen Features: checkMesh bestanden, 115 420 Zellen, Residuum U 1,7·10⁻⁶.
  Q (Totaldruckverlust) liegt 10,9 % über dem voll defeatureten Bauteil: Hier sind die
  Features deutlich wirksamer als in R1 und R3.

## Grenzen (für den Bericht)

- Die Bauteile sind parametrisch nachgebaut, keine Firmen-CAD. Die Features sind benannt
  und bekannt (keine automatische Erkennung).
- Deskriptoren im Bauteil: Referenzlänge = örtliche Kanalhöhe, Referenzgeschwindigkeit =
  Profilmittel über diese Höhe. area_frac ist kleiner als im Training (größere
  Gesamtfläche). has_sep wird durch Vorzeichenwechsel der Wandschubspannung in den
  Sammelkanälen fast immer 1, anders als im Training.
