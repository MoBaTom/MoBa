# 02 – Rollenmodell & Daten-Hierarchie

Aufgabentrennung zwischen den Betriebsrollen, mehrstufige Stammdaten-Struktur und Datensicherung (Stand: Dezember 2026).

---

## 1. Das Rollenmodell (100 % Touch & Maus, ohne Tastatur)

* **Lokführer (`LF`):** Nutzt das LF-Büro (`Fuehrerstand.py`, 3–4 Spalten am Monitor / 1 Spalte am Handy) und 9 Einzel-Führerstände über `CSB1`. Steuert Tempo, Fahrtrichtung, Licht, Bremse, Horn und Telex-Kupplung, sieht Ausfahrsignal und Standort, stellt aber keine Weichen.
* **Stellwerker (`SW`):** Arbeitet auf 5 Gleisplänen (`stellwerk.py` + `build_from_drawio.py`, 1 Gesamtplan + 4 Unterstellwerke). Bedient per Tipp direkt Weichen, Signale und Entkuppler (`gleisplan_action`), prüft Frei- und Flankenschutz, zählt Hardware-Impulse (`3 → 2 → 1 → 0`) und überwacht Geisterfahrten (`< 0`).
* **Fahrdienstleiter (`FL`):** Plant und steuert den Gesamtbetrieb (`fahrdienstleiter.py`, `FahrtenSelect.py`) über Fahrplan-Ansicht und grafische `Von → Nach`-Auswahl auf den Zonenfeldern (`fl_zone_action`). Zerlegt mehrteilige Verbindungen in Elementar-Fahrstraßen und übergibt sie nacheinander an den Stellwerker.
* **Rangierer (`RG`):** Übernimmt künftig Verschubfahrten, Lok-Umsetzen und gezielte Entkupplungsabläufe in den Rangier- und Güterbereichen.
* **Gott (`LG`):** Steuert künftig Deckenspots, WLED-Schattenfuge und Gebäudebeleuchtung (`KR1–KR3`) passend zum 24-Minuten-Zeitraffer.

---

## 2. Die 5-stufige Daten-Hierarchie (Unten stabil, oben flexibel)

* **Ebene 1 — Zonen (`Zonen.csv`):** Kleinste Sicherungseinheiten (Gleiszonen `G...` und Weichenzonen `W...`, z. B. `GZ1`, `WB1`) für Frei-/Flankenschutzprüfung und 8-Zeichen-Zonenanzeiger.
* **Ebene 2 — Melder & Pfade (`Melder.csv`, `Pfade.csv`):** Richtungsgebundene Grenzpunkte (`L/R/X/I`) zwischen zwei Zonen sowie Einzelabschnitte samt benötigter Weichenlage (`I/Y`) und Abschnittslänge.
* **Ebene 3 — Elementar-Straßen (`Strasse.csv`):** Feste Basis-Fahrstraßen von Signal zu Signal (`D + Start + Ziel`, z. B. `DRZ1RZ3`) mit Weichenlagen und OK-Melder-Zählern.
* **Ebene 4 — Verbindungen (`Verbindungen.csv`):** Ketten aus mehreren Elementar-Fahrstraßen für durchgängige Laufwege (z. B. Schattenbahnhof → Hauptbahnhof).
* **Ebene 5 — Fahrten (`Fahrten.csv` + Live-Touch):** Geplante Umläufe sowie spontane Touch-Wünsche des Fahrdienstleiters (`Von → Nach` über Zonenfelder) und Zielgleis-Wünsche des Lokführers.

---

## 3. Datensicherung & Wiederanlauf nach Stromausfall

* **Strikte Trennung:** CSV-Dateien enthalten ausschließlich unveränderliche Stammdaten — ein CSV-Reload (`MoBa_Stellwerk_Reload`) überschreibt niemals aktive Zugpositionen oder Zonenbelegungen.
* **Kontinuierliche Live-Sicherung (`stellwerk_state.json`):** Bei jeder Zonen- oder Standortänderung sichert `stellwerk.py` den Betriebszustand atomar auf die Platte und stellt ihn nach einem normalen Home-Assistant-Neustart automatisch wieder her.
* **Stromausfall-Strategie:** Nach Spannungsausfall synchronisieren sich alle Weichen mechanisch über `weichen_init_sync`. Da globales RailCom bei mehreren Loks pro Booster-Kreis kollidieren kann, zeigt das Stellwerk die zuletzt gesicherten Zug-Standorte zur kurzen Touch-Bestätigung (oder Korrektur über das Standort-Pop-up) an, bevor der Automatikbetrieb wieder freigegeben wird.
