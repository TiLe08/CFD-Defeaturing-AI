# Realfälle R1–R3 und Additivität (Plan, 01.12.2026)

Tim hat die Wahl der Bauteile an Claude übergeben (01.12.2026). Die Wahl
ersetzt die Handoff-Tabelle (Flügel, Ahmed-Körper, internes Bauteil): Seit dem
16.11. liegt der Fokus auf dem Elektrolyseur. Der Flügel bleibt Anwendungsbeispiel A1.

## Bauteile

| ID | Bauteil | Strömung | Ähnlichste Familie | Typische Features |
| --- | --- | --- | --- | --- |
| R1 | Bipolarplatte, Ausschnitt mit Sammelkanal und vier parallelen Kanälen | 3D, laminar | F1, F5 | Gravur (Seriennummer), Prägemarken, Fasen an Stegenden, Grat, Positionierbohrung im Sammelkanal |
| R2 | Endplatte mit Medienanschluss: Rohr mündet in eine Verteilkammer | 3D, turbulent | F3 | Sensorbohrung, Gewindeauslauf-Nut, Schweißwulst, Zuganker-Kopf, Schriftzug |
| R3 | Zellrahmen mit Verteilkanal und Einlaufkanälen zur aktiven Fläche | 3D, laminar | F2 | Stützpins, Kleberaupe, Dichtlippe, Fasen, Markierung |

Begründung (Stichpunkte für den Bericht):
- Die drei Bauteile führen das Medium im Stack: Anschluss (R2) → Rahmen (R3) → Flowfield (R1).
- Jedes ist eine echte Fertigungsgeometrie mit vielen kleinen Merkmalen, die beim Vernetzen stören.
- Sie decken laminar und turbulent ab und kommen nie im Training vor.
- Die Geometrien werden parametrisch erzeugt, da keine Firmen-CAD vorliegt (offenlegen).
  Die Features sind damit bekannt (Handoff: „Features manuell markieren“).

## Rechnungen je Realfall (H4)

1. Original mit allen Features (Referenz Q).
2. Voll defeatured (alle Features entfernt), grob = Basisrechnung für die Deskriptoren.
3. Voll defeatured, fein.
4. KI-defeatured: nur die Features, die M1_flow (trainiert auf F1–F5) als relevant einstuft, bleiben.
5. B1-defeatured (Vergleich).

H4: Zellreduktion von 4 ≥ 80 % der Reduktion von 3 und |ΔQ_rel(4 gegen 1)| < τ.

## Additivität (Voraussetzung H4)

F1 mit breitem Slot (6 H): je Basis drei Einzel-Features, ein Paar und ein
Dreier. Maß: Median |ΔQ_kombi − Σ ΔQ_einzel| < τ. Etwa 70 Fälle, wenige Minuten.
