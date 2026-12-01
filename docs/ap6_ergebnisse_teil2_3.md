# AP6 Ergebnisse Teil 2 (LLM) und Teil 3 (F5, 2D → 3D)

Stichpunkte als Grundlage für den Bericht. Daten: Tims Laptop-Läufe
(Code-Stand 2d0d2a8). Protokoll: `docs/auswertungsprotokoll.md`.

## Teil 2: LLM (qwen2.5:7b), Druck, τ = 1 %, LOFO

| Testfamilie | B1 | M1_flow | L0 | L1 |
| --- | --- | --- | --- | --- |
| F1 | 13 % (95 %) | 35 % (100 %) | 37 % (45 %) | 51 % (90 %) |
| F2 | 55 % (91 %) | 61 % (96 %) | 6 % (75 %) | 6 % (90 %) |
| F3 | 0 % (100 %) | 47 % (92 %) | 18 % (82 %) | 67 % (78 %) |
| F4 | 39 % (97 %) | 70 % (98 %) | 63 % (35 %) | 39 % (91 %) |
| Mittel | 27 % | 53 % | 31 % (59 %) | 41 % (88 %) |

Spezifität (Recall).

- **H3 nicht bestätigt.** L0 liegt mit +4 pp im Band um B1 (erfüllt). L1 schließt
  aber nur 44 % des Abstands L0 → M1_flow (gefordert ≥ 50 %).
- **Wichtiger als die Spezifität ist der Recall.** Die LLM-Entscheidung wird
  ohne kalibrierte Schwelle bewertet (Protokoll). L0 behält im Mittel nur 59 %
  der relevanten Features, in F4 nur 35 %. In F1 waren 61 % der von L0
  entfernten Features relevant. Damit ist L0 als Defeaturing-Regel unsicher.
- Beispiele (L1) heben den Recall stark an (59 → 88 %), die Spezifität nur
  wenig (31 → 41 %). Das LLM lernt aus den Nachbarn vor allem Vorsicht.
- F2 (Verteiler): L0 und L1 entfernen fast nichts (6 %), B1 dagegen 55 %.
- Stabilität: drei Wiederholungen mit permutierter Beispielreihenfolge stimmen
  nur bei 69–85 % der Features überein. Die Reihenfolge der Beispiele beeinflusst
  die Entscheidung.
- Ungültige Antworten: 1 (L0) und 5 (L1) von 1 081 Features (als „behalten“ gewertet).
- Einordnung: Ein lokales 7B-Modell ersetzt den trainierten Klassifikator
  nicht. Seine Stärke wäre die Begründung in Textform, nicht die Entscheidung.

## Teil 3: Übertragung 2D → 3D (Training F1–F4, Test F5)

F5: 48 Features aus 8 Basen, alle gültig. Bei τ = 1 % sind 24 relevant.

| τ | B0 | B1 | M1_geo | M1_flow |
| --- | --- | --- | --- | --- |
| 0,5 % | 0 % (100 %) | 0 % (100 %) | 82 % (97 %) | 94 % (100 %) |
| 1 % | 0 % (100 %) | 0 % (100 %) | 79 % (100 %) | 83 % (100 %) |
| 2 % | 8 % (100 %) | 4 % (100 %) | 96 % (100 %) | 96 % (100 %) |

Spezifität (Recall).

- **Kriterium Ü (Übertragung) erfüllt.** M1_flow erreicht auf F5 einen Recall von 100 % und eine
  Spezifität von 83 %, B1 dagegen 0 %. Das 95 %-Intervall der Differenz liegt
  bei [+69; +100] pp.
- Die Schwellenmodelle versagen bei der Übertragung: Die auf F1–F4 gewählten
  Schwellen (h/L ≥ 0,07, h⁺ ≥ 1,2) liegen unter dem kleinsten F5-Feature, deshalb
  wird nichts entfernt.
- **Einschränkung, unbedingt nennen:** F5 ist leicht zu trennen. Bei τ = 1 % sind
  alle Erhebungen bis auf zwei Pins relevant, alle Vertiefungen irrelevant.
  Die Permutation Importance zeigt das: Die Geometrie-Gruppe trägt 0,41, die
  Strömungsgruppe 0,04 (Abfall der AP). Der Erfolg kommt also vor allem von
  konvex/konkav, nicht von den Strömungsgrößen.
- Fehlentscheidungen M1_flow (τ = 1 %): 4 irrelevante Features behalten
  (zwei Nut-Stücke und ein Loch mit ΔQ ≈ −0,9 %, knapp unter τ, und ein Pin
  mit +0,4 %). Kein relevantes Feature entfernt.
- Explorativ (Abweichung 1): Ohne Re liegen M1_geo_noRe und M1_flow_norm
  ähnlich (79 %, Recall 96–100 %). Auf F5 bringt das Weglassen der Regimegrößen
  nichts, weil der Re-Bereich von F5 (25–167) im Trainingsbereich liegt.
- Regression ΔQ_rel: MAE 1,8 % (M1_geo) bis 2,6 % (M1_flow). Die großen
  Fehler liegen bei hohen Rippen-Stücken (ΔQ bis +43 %).
- Grenze: nur 48 Features, 8 Basen, laminar, keine Temperatur.

## Laufzeit F5 (Tims Laptop, 7 Worker)

Median 236 s je Fall, Summe 3,9 h seriell; die GCI-Fälle mit 14 Zellen je H
brauchen bis 40 min.
