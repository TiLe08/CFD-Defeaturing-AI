# Anleitung für Windows: vom leeren Laptop zum ersten Ergebnis

Du brauchst dafür nur Doppelklicks und einmal ein Passwort. Insgesamt dauert es etwa 30–45 Minuten, das meiste davon ist Warten. Du machst das nur einmal. Später reicht Schritt 3.

Was im Hintergrund passiert: OpenFOAM läuft nur unter Linux. Windows bringt dafür „WSL“ mit, ein Ubuntu-Linux, das innerhalb von Windows läuft. Die Skripte installieren WSL, darin OpenFOAM und Python, und rechnen dann die 14 Fälle des Machbarkeitsnachweises.

## Schritt 0: Dateien herunterladen

1. Die ZIP-Datei `CFD-Start-Windows.zip` aus dem Projekt herunterladen. Alternativ auf https://github.com/TiLe08/CFD-Defeaturing-AI auf den grünen Knopf **Code** und dann **Download ZIP** klicken.
2. Rechtsklick auf die ZIP-Datei, **Alle extrahieren…**, als Ziel z. B. `Dokumente` wählen.
3. Den entpackten Ordner öffnen und darin den Ordner `windows`. Dort liegen die Dateien `1_WSL_installieren`, `2_Einrichten`, `3_AP2_rechnen`, `4_Defeaturing_Tool`, `5_F1_Datensatz_rechnen`, `6_F2_Datensatz_rechnen`, `7_F4_Datensatz_rechnen`, `8_F3_Datensatz_rechnen` und `9_LLM_auswerten`.

Falls Windows beim Doppelklick „Der Computer wurde durch Windows geschützt“ meldet: auf **Weitere Informationen** und dann **Trotzdem ausführen** klicken. Die Skripte sind kurz und stehen offen im Repo.

## Schritt 1: WSL installieren (einmalig, mit Neustart)

1. Doppelklick auf `1_WSL_installieren`.
2. Die Frage „Möchten Sie zulassen, dass…“ mit **Ja** beantworten.
3. Warten, bis im Fenster „Computer NEU STARTEN“ steht. Eine Taste drücken, dann den Computer neu starten.
4. Nach dem Neustart öffnet sich ein schwarzes Ubuntu-Fenster. Falls nicht: im Startmenü „Ubuntu 24.04“ suchen und anklicken.
5. Ubuntu fragt nach einem Benutzernamen: z. B. `tim` eingeben (klein, ohne Leerzeichen), Enter.
6. Dann nach einem Passwort, zweimal. **Beim Tippen erscheinen keine Zeichen, das ist normal.** Ein einfaches Passwort reicht, aber merk es dir.
7. Wenn eine Zeile wie `tim@ANTIKYTHERA_1:~$` erscheint, ist Ubuntu fertig. Das Fenster kannst du schließen.

## Schritt 2: Einrichten (einmalig, ca. 15–20 Minuten)

1. Doppelklick auf `2_Einrichten`.
2. Wenn `[sudo] password for tim:` erscheint: das Ubuntu-Passwort aus Schritt 1 eintippen (wieder unsichtbar), Enter.
3. Warten. Am längsten dauert „OpenFOAM … das dauert einige Minuten“.
4. Am Ende steht `FERTIG. OpenFOAM-Version: v…, Python-Tests bestanden.` Dann eine Taste drücken.

## Schritt 3: Machbarkeitsnachweis rechnen (wenige Minuten)

1. Doppelklick auf `3_AP2_rechnen`.
2. Warten, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse` in deinem Benutzerordner.
3. Die Datei `fuer_claude.txt` aus diesem Ordner an Claude schicken (hochladen oder den Inhalt kopieren).

Schritt 3 kannst du jederzeit wiederholen. Er holt sich automatisch den neuesten Code und rechnet nur, was noch fehlt.

## Schritt 4: Defeaturing-Tool (STL prüfen und bereinigen)

1. Doppelklick auf `4_Defeaturing_Tool`. Beim ersten Start werden noch ein paar Pakete installiert (ca. 1 Minute).
2. Der Browser öffnet sich mit dem Tool. Das schwarze Fenster offen lassen, solange du das Tool benutzt.
3. Links die STL hineinziehen und die Einheit angeben, dann **Features suchen**. Zum Ausprobieren gibt es **Beispielplatte laden**.
4. Im Bild auf ein Feature klicken schaltet zwischen grün (entfernen) und rot (behalten) um.
5. **STL + Protokoll herunterladen.** Eine Kopie landet zusätzlich im Ordner `CFD-Ergebnisse\Defeaturing` in deinem Benutzerordner.
6. Fertig? Das schwarze Fenster schließen.

Mehr dazu, auch zu den Grenzen: `docs/defeaturing_tool.md`.

## Schritt 5: F1-Datensatz rechnen (ca. 20–40 Minuten)

Das ist der volle Datensatz für die Kanal-Familie F1 (etwa 500 Rechnungen mit allen sieben Feature-Typen, Druck und Temperatur), aus dem später das Modell lernt.

1. Doppelklick auf `5_F1_Datensatz_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\f1_alle_<Datum>`.
3. Aus diesem Ordner die beiden Dateien `fuer_claude.txt` und `dataset_f1_alle.parquet` an Claude schicken.

Abbrechen geht jederzeit (Fenster schließen). Ein neuer Doppelklick rechnet nur, was noch fehlt.

## Schritt 6: F2-Datensatz rechnen (ca. 20–40 Minuten)

Das ist der Datensatz für den Verteiler F2 (etwa 400 Rechnungen mit allen sieben Feature-Typen), mit Druck und Temperatur.

1. Doppelklick auf `6_F2_Datensatz_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\f2_alle_<Datum>`.
3. Aus diesem Ordner die beiden Dateien `fuer_claude.txt` und `dataset_f2_alle.parquet` an Claude schicken.

Hinweis: Wenn du Schritt 5 schon gerechnet hast, starte ihn nach einem Update einfach noch einmal. Dann wird nur die Temperatur nachgerechnet (wenige Minuten).

## Schritt 7: F4-Datensatz rechnen (ca. 20–30 Minuten)

Das ist der Datensatz für das Pin-Flowfield F4 (etwa 250 Rechnungen mit allen sieben Feature-Typen), mit Druck und Temperatur.

1. Doppelklick auf `7_F4_Datensatz_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\f4_<Datum>`.
3. Aus diesem Ordner die beiden Dateien `fuer_claude.txt` und `dataset_f4.parquet` an Claude schicken.

## Schritt 8: F3-Datensatz rechnen (ca. 30–60 Minuten)

Das ist der Datensatz für den Einlass-Port F3 (etwa 250 Rechnungen, turbulent, mit allen sieben Feature-Typen). Hier gibt es nur den Druck, keine Temperatur.

1. Doppelklick auf `8_F3_Datensatz_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\f3_<Datum>`.
3. Aus diesem Ordner die beiden Dateien `fuer_claude.txt` und `dataset_f3.parquet` an Claude schicken.

## Schritt 9: LLM auswerten (ca. 2–4 Stunden)

Hier beantwortet ein Sprachmodell (LLM) auf deiner Grafikkarte für jedes Feature die Frage „entfernen oder behalten?“, einmal ohne und einmal mit Beispielen. Gerechnet wird nichts Neues, das Skript nutzt die Datensätze aus den Schritten 5 bis 8.

1. Doppelklick auf `9_LLM_auswerten`.
2. Beim ersten Mal wird Ollama installiert. Dafür fragt das Fenster nach deinem Ubuntu-Passwort, danach lädt es das Modell (ca. 5 GB).
3. Das Fenster offen lassen, bis `FERTIG` erscheint. Abbrechen ist möglich, ein neuer Start macht dort weiter. Danach öffnet sich ein Ordner `CFD-Ergebnisse\llm_<Datum>`.
4. Aus diesem Ordner die Dateien `fuer_claude.txt` und `antworten_qwen2.5_7b.jsonl` an Claude schicken.

Meldet das Fenster „Datensatz fehlt“, dann fehlt eine Datei `dataset_….parquet`. Lege sie in einen beliebigen Unterordner von `CFD-Ergebnisse` und starte neu.

## Schritt 10: F5-Datensatz rechnen (ca. 30–60 Minuten)

Das ist der Datensatz für F5, einen echten 3D-Abschnitt eines Bipolarplatten-Kanals (etwa 70 Rechnungen, laminar, mit Loch, Pin, Nut-Stück und Rippen-Stück). Hier gibt es nur den Druck, keine Temperatur. Jede Rechnung ist größer als in 2D, das Fenster braucht deshalb länger pro Fall.

1. Doppelklick auf `10_F5_Datensatz_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\f5_<Datum>`.
3. Aus diesem Ordner die beiden Dateien `fuer_claude.txt` und `dataset_f5.parquet` an Claude schicken.

## Schritt 11: Realfälle rechnen (ca. 2–4 Stunden)

Hier werden drei Elektrolyseur-Bauteile mit vielen kleinen Features gerechnet: Bipolarplatte, Endplatte mit Anschluss und Zellrahmen. Das KI-Modell entscheidet, welche Features entfernt werden dürfen, danach wird nachgerechnet. Vorher prüft das Skript, ob sich die Wirkungen mehrerer Features addieren (Additivität). Es braucht die Datensätze aus den Schritten 5 bis 8 und 10.

1. Doppelklick auf `11_Realfaelle_rechnen`.
2. Das Fenster offen lassen, bis `FERTIG` erscheint. Abbrechen ist möglich, ein neuer Start rechnet nur, was fehlt. Danach öffnet sich ein Ordner `CFD-Ergebnisse\realfaelle_<Datum>`.
3. Aus diesem Ordner die Datei `fuer_claude.txt` an Claude schicken.

Bricht das Fenster nach den Rechnungen mit einer Fehlermeldung ab, ist nichts verloren: Erst `Aktualisieren` doppelklicken, dann `12_Realfaelle_Bericht`. Das erstellt nur den Bericht neu (etwa 1 Minute) und rechnet nichts noch einmal.

## Schritt 13: Korrekturen rechnen (ca. 1,5–3 Stunden)

Nach der Prüfung vom 11.12.2026 werden fünf Punkte korrigiert: GCI aller Familien auswerten, zwei unruhige F3-Basen mit langer Mittelung neu rechnen, die Modelle und das LLM neu auswerten (nur die geänderten Abfragen) und die Realfälle mit korrigierten Deskriptoren neu entscheiden. Alte Ergebnisse bleiben erhalten.

1. Doppelklick auf `Aktualisieren` (holt den neuen Code).
2. Doppelklick auf `13_Korrekturen_rechnen`.
3. Das Fenster offen lassen, bis `FERTIG` erscheint. Abbrechen ist möglich, ein neuer Start macht dort weiter. Danach öffnet sich ein Ordner `CFD-Ergebnisse\korrekturen_<Datum>`.
4. Aus diesem Ordner die Dateien `fuer_claude.txt` und `fuer_claude_alles.zip` an Claude schicken.

## Schritt 14: GCI nachrechnen (ca. 1 Stunde)

Bei 5 von 14 Netzstudien-Basen ist ein Netz an ein, zwei Zellflächen zu schief geworden (`checkMesh`). Diese Netze werden minimal verschoben neu erzeugt und gerechnet. Alte Rechnungen bleiben erhalten.

1. Doppelklick auf `Aktualisieren` (holt den neuen Code).
2. Doppelklick auf `14_GCI_nachrechnen`.
3. Das Fenster offen lassen, bis `FERTIG` erscheint. Danach öffnet sich ein Ordner `CFD-Ergebnisse\gci_<Datum>`.
4. Aus diesem Ordner die Datei `fuer_claude.txt` an Claude schicken.

## Schritt 15: LLM-Vergleich mit Gemini (ca. 15–40 Minuten, kostet etwas)

Dieselben Fragen wie in Schritt 9 gehen an ein großes Gemini-Modell über die Google-API, aber nur für eine Stichprobe von 120 Features (480 Abfragen). Du brauchst deinen Gemini-API-Schlüssel aus Google AI Studio.

1. Doppelklick auf `Aktualisieren` (holt den neuen Code).
2. Doppelklick auf `15_LLM_Gemini`.
3. Das Modell ist `gemini-4-neon` (etwa 4–11 USD, Kostengrenze 18 USD, knapp unter deinem Guthaben von 19 USD). Es hat keine Gratis-Stufe, für den Schlüssel muss in Google AI Studio die Abrechnung eingerichtet sein.
4. Dann den API-Schlüssel einfügen: in Google AI Studio kopieren, im Fenster **Rechtsklick** (fügt ein), Enter. Man sieht dabei nichts, das ist Absicht. Der Schlüssel wird nirgends gespeichert. **Schick den Schlüssel nie an Claude oder in den Chat.**
5. Zuerst kommt eine Testabfrage. Geht sie schief, steht die Meldung von Google im Fenster, darunter was zu tun ist.
6. Das Fenster offen lassen, bis `FERTIG` erscheint. Ist die Kostengrenze erreicht, hält der Lauf an; ein neuer Start fragt nur die fehlenden Antworten ab. Danach öffnet sich ein Ordner `CFD-Ergebnisse\llm_gemini_<Datum>`.
7. Aus diesem Ordner die Dateien `fuer_claude.txt` und `antworten_gemini-….jsonl` an Claude schicken.

## Wenn etwas schiefgeht

Schick Claude einfach den Text aus dem Fenster: mit der Maus markieren, Strg+C, im Chat einfügen. Ein Foto vom Bildschirm geht auch. Häufige Fälle:

| Meldung | Bedeutung | Lösung |
| --- | --- | --- |
| `0x80370102` oder „Virtualisierung“ | Virtualisierung ist im BIOS ausgeschaltet | Claude fragen, Anleitung für dein Gerät folgt |
| `Ubuntu-24.04 not found` / „Es gibt keine Distribution“ | Schritt 1 ist nicht fertig | Schritt 1 wiederholen, Neustart nicht vergessen |
| `Sorry, try again.` | Passwort falsch getippt | Langsam neu eingeben |
| `FEHLER: Kein OpenFOAM-Paket gefunden` | Paketquelle von openfoam.com nicht erreichbar | Text an Claude schicken |

## Die Ergebnisse ansehen (optional)

Die gerechneten Fälle liegen in Ubuntu unter `~/CFD-Defeaturing-AI/data/raw`. Im Windows-Explorer erreichst du sie, indem du in die Adresszeile `\\wsl$\Ubuntu-24.04\home\` eingibst. Jeder Fallordner enthält eine Datei `case.foam`, die du in ParaView öffnen kannst.
