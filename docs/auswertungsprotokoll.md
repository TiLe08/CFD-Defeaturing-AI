# Auswertungsprotokoll AP6, Teil 1 (B0, B1, M1_geo, M1_flow)

Eingefroren am 26.11.2026, bevor die Modelle zum ersten Mal auf den echten
Datensätzen liefen (HANDOFF 3.9: Testsatz nicht unbewusst mitoptimieren).
Der Git-Commit mit diesem Dokument und `models/evaluate.py` ist der
eingefrorene Stand. Jede spätere Änderung am Verfahren bekommt einen eigenen
Abschnitt „Abweichung“ mit Datum und Grund.

## Daten

- Tims Laptop-Läufe (OpenFOAM v2606): `dataset_f1_alle`, `dataset_f2_alle`,
  `dataset_f3`, `dataset_f4`. Nur gültige Features (`excluded` leer).
- Label Druck: relevant, wenn |ΔQ_rel| > τ. Hauptauswertung τ = 1 %,
  Sensitivität 0,5 % und 2 %.
- Label Wärme: relevant, wenn |ΔNu_rel| > τ, nur Familien mit
  Temperaturrechnung (F1, F2, F4; F3 ist turbulent und ohne Temperatur).
- Grauzone (HANDOFF 3.6): U_ΔQ aus den GCI-Fällen liegt bei etwa 0,01 %,
  also rund hundertmal unter τ. Die Grauzone τ ± U_ΔQ enthält damit höchstens
  einzelne Features. Hauptauswertung ohne Ausschluss, die Anzahl wird berichtet.

## Eingaben (nie die Familie oder der Feature-Typ)

- **D_geo:** konvex/konkav, h/L, w/L, h/w, Flächenanteil, Füllgrad,
  Anzahl Elemente, Orientierung, Re.
- **D_flow:** D_geo plus h⁺, h/δ, c_p, dimensionsloser Druckgradient,
  Kraftanteil, Abstand zur Ablösung, Ablösung ja/nein, Re_h.

## Modelle

- **B0:** relevant, wenn h/L ≥ s₀. **B1:** relevant, wenn h⁺ ≥ s₁.
  s₀ und s₁ auf den Trainingsfamilien gewählt (einziger Parameter).
- **M1_geo, M1_flow:** `HistGradientBoostingClassifier` (scikit-learn),
  Raster max_depth ∈ {2, 3}, learning_rate ∈ {0,05; 0,1}, 300 Bäume,
  mindestens 10 Fälle je Blatt, fester Seed. Auswahl nach Average Precision
  in einer inneren LOFO über die Trainingsfamilien.

## Entscheidungsschwelle (Hauptendpunkt)

Auf den Trainingsfamilien so gewählt, dass dort Recall(relevant) ≥ 0,95.
Für M1 aus den Out-of-fold-Wahrscheinlichkeiten der inneren LOFO, für B0/B1
direkt aus den Trainingsdaten. Auf der Testfamilie berichtet: Recall
(Sicherheit) und Spezifität (Anteil korrekt entfernter irrelevanter Features).

## Testschemata

- **LOFO:** vier Folds, je eine Familie als Test.
- **Innerhalb der Familien:** alle Familien gepoolt, 5 Folds gruppiert nach
  Basiskonfiguration (dieselbe Basis nie in Training und Test), Metriken je
  Familie. Innere Auswahl mit 3 gruppierten Folds.
- **Generalisierungslücke (H2):** Spezifität innerhalb minus LOFO, Mittel
  über die Familien.

## Entscheidungskriterien (aus HANDOFF 2)

- **H1:** M1_flow − B1 ≥ 10 Prozentpunkte Spezifität im Mittel, besser in
  mindestens 3 von 4 Folds, mittlerer Test-Recall nicht schlechter als B1.
- **H2:** Lücke von M1_flow höchstens halb so groß wie die von M1_geo.

## Statistik und Interpretation

- 95 %-Intervall der Spezifitätsdifferenz M1_flow − B1 je Testfamilie aus
  einem Cluster-Bootstrap über Basiskonfigurationen (2000 Ziehungen).
- Gruppierte Permutation Importance (Geometrie gegen Strömung) auf der
  Testfamilie, Maß: Abfall der Average Precision, 20 Wiederholungen.
- Regression ergänzend: MAE von ΔQ_rel mit `HistGradientBoostingRegressor`
  (max_depth 3, learning_rate 0,05).

## Nicht in diesem Teil

F5 und R1–R3 folgen. L0/L1 siehe Teil 2 unten.

## Aufruf

    python -m models.evaluate --data <Ordner mit dataset_*.parquet> --out results/ap6

## Abweichung 1 (26.11.2026, explorativ)

Grund: H2 wurde im eingefrorenen Lauf widerlegt, vermutete Ursache sind absolute
Regimegrößen (Re, Re_h, h⁺) mit familienweise verschiedenen Wertebereichen.
Zusätzliche Eingabesätze ohne Re/Re_h bzw. mit u_τ/U = h⁺ / (h/L · Re) statt h⁺, Re
und Re_h, sonst identisches Verfahren (`models/explore_h2.py`). Die Ergebnisse
werden nur als explorativ berichtet und ersetzen nicht den Test von H2.

## Teil 2: L0 und L1 (eingefroren am 26.11.2026, vor dem ersten LLM-Lauf)

- Modell: `qwen2.5:7b` (Ollama, 4-Bit, passt in 8 GB VRAM), Temperatur 0, Seed fest,
  höchstens 200 Antwort-Token, Kontext 4096. Andere Modelle nur als zusätzlicher Lauf.
- Eingabe: dieselben Deskriptoren wie M1_flow als Text, nie Familie oder Feature-Typ.
  Systemtext und Prompt stehen wörtlich in `models/llm.py`.
- Antwort als JSON mit Entscheidung, ΔQ-Schätzung und Begründung. Ungültige Antworten
  werden gezählt und als „behalten“ gewertet.
- **L0:** ohne Beispiele, eine Abfrage je Feature.
- **L1:** k = 5 nächste Nachbarn aus den Trainingsfamilien (standardisierter D_flow-Raum,
  Mittelwert und Streuung nur aus den Trainingsfamilien) mit gemessenem ΔQ_rel. Drei
  Wiederholungen mit permutierter Reihenfolge der Beispiele, Entscheidung per Mehrheit.
  Berichtet werden zusätzlich die Spannweite der Spezifität über die Wiederholungen und
  der Anteil der Features mit drei gleichen Antworten.
- LOFO wie in Teil 1, Label Druck bei τ = 1 %. Die Entscheidung des LLM wird direkt
  bewertet, ohne nachträglich gewählte Schwelle.
- **H3:** bestätigt, wenn die mittlere Spezifität von L0 innerhalb ±5 Prozentpunkte von B1
  liegt und L1 mindestens die Hälfte des Abstands L0 → M1_flow schließt.

## Teil 3: Übertragung auf 3D (F5), eingefroren am 01.12.2026, vor dem ersten Lauf auf F5

- Daten: Training auf allen gültigen Features von F1–F4 (wie Teil 1), Test auf
  `dataset_f5` (Tims Laptop-Lauf, Code-Stand 2d0d2a8). F5 wird nie zum Training
  oder zur Wahl von Hyperparametern und Schwellen benutzt.
- Modelle B0, B1, M1_geo, M1_flow genau wie in Teil 1: Hyperparameter und
  Schwelle (Recall ≥ 0,95) aus der inneren LOFO über F1–F4.
- Zusätzlich, nur explorativ: M1_geo_noRe und M1_flow_norm aus Abweichung 1.
- Label Druck, Hauptauswertung τ = 1 %, Sensitivität 0,5 % und 2 %. Keine
  Wärme (F5 ohne Temperaturrechnung).
- Berichtet auf F5: Recall, Spezifität, Average Precision, MAE von ΔQ_rel,
  95 %-Intervall der Spezifitätsdifferenz M1_flow − B1 aus einem
  Cluster-Bootstrap über die 8 Basen (2000 Ziehungen).
- Kriterium (H4, Übertragung 2D → 3D): bestätigt, wenn M1_flow auf F5 einen
  Recall ≥ 0,90 erreicht und eine höhere Spezifität als B1 hat.
- Grenze: F5 hat nur 48 Features aus 8 Basen, die Intervalle sind breit.
- Aufruf: `python -m models.transfer_f5 --data <Ordner> --out results/ap6_f5`

## Abweichung 2 (01.12.2026, nur Bezeichnung)

Das Kriterium aus Teil 3 hieß „H4“. H4 ist im Handoff aber die Hypothese zu
den Realfällen R1–R3. Das F5-Kriterium heißt deshalb ab jetzt „Kriterium Ü“
(Übertragung 2D → 3D). Inhalt, Schwellen und Ergebnis bleiben unverändert.

## Teil 4: Realfälle R1–R3 (H4), eingefroren am 01.12.2026, vor der ersten Rechnung eines Realfalls

- Bauteile: R1 Bipolarplatte, R2 Endplatte mit Medienanschluss, R3 Zellrahmen
  (`docs/realfaelle_plan.md`). Die Features sind benannt und bekannt.
- Regeln: M1_flow (Hauptregel) und B1 (Vergleich), trainiert auf allen gültigen
  Features von F1–F5, Hyperparameter und Schwelle (Recall ≥ 0,95) aus der
  inneren LOFO über F1–F5, Label Druck bei τ = 1 % (`models/apply_real.py`).
  Kein Realfall wird zum Training oder zur Schwellenwahl benutzt.
- Deskriptoren: aus der groben Basisrechnung des voll defeatureten Bauteils,
  Definitionen wie im Training, in Richtung der lokalen Wandschubspannung.
  Referenzlänge ist die örtliche Kanalhöhe, Referenzgeschwindigkeit das
  Mittel des Profils über diese Höhe.
- Rechnungen je Realfall: Original (alle Features, Verfeinerung um jedes
  Feature), voll defeatured (keine Features, keine Verfeinerung), Kontrolle
  (keine Features, alle Verfeinerungen), je Regel eine Variante mit den
  behaltenen Features und nur deren Verfeinerung.
- U_ΔQ je Realfall: |Q(Kontrolle) / Q(voll defeatured) − 1| (Einfluss der
  Verfeinerung allein).
- **H4** (Handoff) je Realfall und Regel: Zellreduktion
  (Zellen Original − Zellen Variante) ≥ 80 % von (Zellen Original − Zellen
  voll defeatured) und |Q(Variante) / Q(Original) − 1| < τ. Eine Abweichung
  zählt nur, wenn sie größer als U_ΔQ ist. Fallstudie, n = 3, kein Test.
- Zusätzlich berichtet: Fehler des vollen Defeaturings |Q(voll) / Q(Original) − 1|,
  Laufzeit je Variante, Einzelentscheidungen je Feature.

## Abweichung 3 (03.12.2026, Realfälle)

Grund: In Tims Lauf hat eine R2-Rechnung (turbulent) den Konvergenztest knapp
verfehlt (relative Schwankung von Q 1,5·10⁻⁴ statt < 10⁻⁴ nach 4000 Iterationen),
und die Auswertung brach ab. Teil 4 sagt nicht, wie solche Rechnungen zu
behandeln sind. Ab jetzt werden sie nicht ausgeschlossen, sondern mit ihrer
Schwankung σ_iter markiert (*). Fehlende oder nicht gelöste Rechnungen
stoppen die Auswertung weiterhin. Kriterien und Schwellen bleiben unverändert.

## Abweichung 4 (11.12.2026, Korrekturen nach der Prüfung, vor dem Lauf festgelegt)

Grund: Eine Prüfung des ganzen Projekts vor der Abgabe fand fünf Punkte. Die
Korrekturen sind hier festgelegt, bevor sie laufen; Kriterien, Schwellen,
Modelle und Hyperparameter-Raster bleiben unverändert.

1. **Konvergenz (Beschreibung):** Ein Fall gilt als konvergiert, wenn die
   Residuen ihre Grenze erreichen **oder** Q stabil ist (σ_iter < 10⁻⁴). So
   steht es im Code seit AP2; der Bericht beschrieb es bisher mit „und“.
2. **F3-Neurechnung:** Die Basen f3_b013 (alle Fälle, σ_iter bis 5,8·10⁻³)
   und f3_b001 (f3_b001_with_f8, σ_iter 4·10⁻³) werden mit gleichem Netz neu
   gerechnet: kein Residuen-Stopp, 8000 Iterationen, Mittel über die letzten
   2000 (`pipeline/rerun_unsteady.py`). Für diese 22 Fälle entscheidet damit
   allein der Stabilitätstest. Wer ihn verfehlt, wird wie bisher als „not
   converged“ ausgeschlossen. Danach laufen Teil 1, Abweichung 1, Teil 3
   und Teil 4 unverändert auf dem neuen F3-Datensatz. Die bisherigen
   Ergebnisse bleiben als „vor Abweichung 4“ erhalten und werden mit
   berichtet.
3. **LLM:** Abfragen, die mit einer Zeitüberschreitung endeten (6), werden
   wiederholt. L1-Abfragen, deren Beispiele aus f3_b013/f3_b001 stammen,
   werden neu gestellt, weil sich deren gemessenes ΔQ ändert. Alle anderen
   Antworten bleiben.
4. **Realfälle, Deskriptoren:** Die örtliche Geschwindigkeit geht als
   Betrag ein (`models/apply_real.py`). Vorher war sie im Rückströmgebiet
   negativ (R2, Zuganker-Kopf 1: Re = −238). Ändert sich eine Entscheidung,
   wird die neue Variante gerechnet; die alte Rechnung bleibt erhalten.
5. **GCI:** Die bereits gerechneten GCI-Fälle aller Familien werden
   ausgewertet (`pipeline/gci_report.py`), bisher war nur F1 belegt.

Zusätzlich berichtet (nur Sensitivität, keine neue Entscheidung): H1 ohne
die Gravuren (94 Features, alle irrelevant).

Aufruf: `windows/13_Korrekturen_rechnen.bat` (`scripts/run_korrekturen.sh`).

## Abweichung 5 (15.12.2026, explorativ, nach Kenntnis der Ergebnisse)

Grund: Nach Abweichung 4 verfehlt H1 bei τ = 1 % das Teilkriterium „Recall
nicht schlechter als B1“ (M1_flow 93 % gegen B1 96 %), während der
Spezifitätsgewinn (+31 pp, 4/4 Folds) stabil bleibt. Diese Abweichung wurde
**nach** dem Ergebnis festgelegt. Sie ist deshalb ausdrücklich explorativ und
ändert die Bewertung von H1 nicht: H1 bleibt bei τ = 1 % „nicht erfüllt“.

1. **Vergleich bei gleicher Sicherheit:** Die Recall-Vorgabe auf den
   Trainingsfamilien (bestätigend 0,95) wird für alle Modelle gleich auf
   0,95 / 0,96 / 0,97 / 0,98 / 0,99 gesetzt; sonst alles wie Teil 1
   (`models/explore_recall.py`). Berichtet werden alle Stufen, nicht nur
   eine günstige.
2. **GCI nachrechnen:** Die GCI-Fälle, bei denen `checkMesh` scheiterte
   (5 von 14 Basen), werden mit einem um 1 % einer feinen Zelle
   verschobenen Hintergrundnetz neu vernetzt (wie die Netz-Wiederholung der
   Merkmalsfälle seit AP3). Das betrifft nur die Unsicherheitsangabe
   (Anhang Netzstudie), keine Labels und keine Hypothese.

Aufruf: `windows/14_GCI_nachrechnen.bat` (`scripts/run_gci_nachrechnen.sh`).

## Abweichung 6 (17.12.2026, explorativ, nach Kenntnis der Ergebnisse)

Grund: H3 wurde mit `qwen2.5:7b` widerlegt, einem kleinen lokalen Modell. Offen
ist, ob das am Ansatz (LLM mit Deskriptoren als Text) oder nur an der Größe des
Modells liegt. Die Abweichung wurde **nach** dem qwen-Ergebnis festgelegt, ist
deshalb explorativ und ändert die Bewertung von H3 nicht: H3 bleibt widerlegt.

- Modell: Gemini über die Google-API (`gemini-4-carbon`, ersatzweise
  `gemini-4-hydrogen`), Standard-Temperatur von Google (für Modelle mit
  Denkphase wird von Temperatur 0 abgeraten), Denkstufe „low“, JSON-Antwort.
- Stichprobe: je Familie F1–F4 30 Features, innerhalb der Familie nach Label
  (Druck, τ = 1 %) geschichtet, Seed fest (`models/llm_gemini.py`,
  `sample_features`). 120 Features, 480 Abfragen.
- Prompts, Beispiele (k = 5, LOFO) und Reihenfolge der drei L1-Wiederholungen
  sind dieselben wie im qwen-Lauf; Auswertung wie Teil 2 (ungültig = behalten,
  L1 per Mehrheit).
- Verglichen werden B1, M1_flow, qwen L0/L1 und Gemini L0/L1 auf genau dieser
  Stichprobe. Zusätzlich: Anteil der Antworten, deren Entscheidung der eigenen
  ΔQ-Schätzung widerspricht, Vielfalt der L0-Schätzungen, MAE der Schätzung,
  Übereinstimmung der L1-Wiederholungen, Token und Kosten.
- Kostengrenze je Lauf (15 USD bzw. 6 USD); der API-Schlüssel wird nicht gespeichert.
- Grenze: 30 Features je Familie, die Spezifität je Fold beruht auf etwa
  15–22 nicht relevanten Features; Unterschiede unter etwa 10 pp sind nicht belastbar.

Aufruf: `windows/15_LLM_Gemini.bat` (`scripts/run_llm_gemini.sh`).
