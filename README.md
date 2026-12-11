# MoBa – Digitales Modellbahn-Gesamtsystem (Home Assistant, Pyscript, DCC-EX & ESPHome)

Umfassendes Steuerungs-, Stellwerks-, Licht- und Betriebssystem für eine H0-Modellbahnanlage (Märklin M-Gleis, „2× 1,5 Ebenen“ mit 7 Bahnhofs- und Ebenenbereichen). 
Die komplette Bedienung erfolgt zu 100 % per Touch & Maus auf Monitor, Tablet und Smartphone – ohne Tastatur.

---

## 1. Das Rollenmodell (Betrieb & Architektur)

Die Steuerung folgt strikt den realen Eisenbahn- und Anlagenrollen:

| Rolle | Modul / Arbeitsplatz | Status | Aufgaben & Verantwortung |
| :--- | :--- | :--- | :--- |
| **Lokführer (`LF`)** | `Fuehrerstand.py` & `moba_csv.py`<br>*(LF-Büro + 9 Einzel-Führerstände)* | **Aktiv / Fertig** | Steuert Loks individuell über DCC-EX (`CSB1`): Tempo, Richtung, Licht, Bremse, Horn und Telex-Kupplung. Sieht sein Ausfahrsignal, den aktuellen Standort und seinen Zugverband. Stellt keine Weichen. |
| **Stellwerker (`SW`)** | `stellwerk.py` & `build_from_drawio.py`<br>*(1 Gesamtplan + 4 Unterstellwerke)* | **Aktiv / In Feinschliff** | Herr der Weichen, Signale, Entkuppler und Gleiszonen auf 5× Kincony KC868-A16 (`ESPHome`). Prüft Flankenschutz, schaltet Fahrstraßen (`MoBa_Stellwerk_Fahrstrasse`), zählt Hardware-Impulse (`3 → 2 → 1 → 0`) und überwacht Geisterfahrten (`< 0`). |
| **Fahrdienstleiter (`FL`)** | `fahrdienstleiter.py`<br>*(Fahrplan-Ansicht & ZF-Start/Ziel)* | **In Planung** | Chef der Stellwerker. Verwaltet den Gesamt-Fahrplan (`Fahrten.csv`, 24-Minuten-Zeitraffer `1:60`) sowie spontane Touch-Wünsche (`Von → Nach` über Zonenfelder), zerlegt Verbindungen in Elementar-Fahrstraßen und übergibt sie nacheinander an den `SW`. |
| **Rangierer (`RG`)** | `rangierer.py` *(geplant)*<br>*(Rangier- & Abstell-Bf / Entkuppler)* | **In Planung** | Koordiniert Verschubfahrten, Zugbildung, Umsetzen von Loks und gezielte Entkupplungsvorgänge im Rangier- (`RBf`), Abstell- (`ABf`) und Güterbahnhof (`GBf`). |
| **Gott (`Gott`)** | `gott.py` / WLED & Spots *(geplant)*<br>*(24-Minuten-Zeitraffer-Licht)* | **In Planung** | Steuert Deckenspots, das umlaufende WLED-Schattenfugenband (Sonnenauf- und -untergang, Nachtmodus) sowie die Anlagen- und Gebäudebeleuchtung (`KR1–KR3`) synchron zur Modellbahn-Uhr. |

---

## 2. System- & Hardware-Architektur

* **Zentrale Steuerung:** Home Assistant mit **Pyscript** und automatischer Package-Generierung (`/config/packages/`).
* **Fahrdienst (Loks):** DCC-EX Zentrale (`CSB1`, 4 Booster-Kreise A–D mit 12 abschaltbaren Gleisgruppen `KA1–KD3`).
* **Stellwerk & I/O:** 5× **Kincony KC868-A16** (`mb_kc868_gbf`, `zeb`, `rbf`, `hbf`, `sbf`) mit 104 entprellten Eingängen (40 ms, autarke Impulszählung) und 96 Ausgängen (bistabile Weichen/Signale mit 250-ms-Spulenschutz, Entkuppler mit 1,5-s-Langpuls, monostabile Relais).
* **Zentrales Zeitraffer-System (`1 : 60`):** 1 Modellbahn-Tag (24 h) = 24 Echtzeit-Minuten (`1 Modell-Minute = 1 Echtzeit-Sekunde`).

---

## 3. Repository-Struktur

* **`docs/`** – Verbindliche System-Dokumentation als Markdown (`01_Anlage_Architektur.md`, `02_Rollenmodell_LF_SW_FL.md`, `03_Handbuch_Stellwerker.md`, `04_ESPHome_Kincony_IO.md`, `05_Stelltisch_Spezifikation.md`).
* **`gleisplan/`** – `Gleisplan.drawio` (*Single Source of Truth*) und der Generator `build_from_drawio.py` (erzeugt die 5 Plan-SVGs, Signal-/Weichen-/Melder-Grafiken und `gleisplan_dashboard.yaml`).
* **`pyscript/`** – Python-Module (`stellwerk.py`, `moba_csv.py`, `Fuehrerstand.py`, künftig `fahrdienstleiter.py`, `rangierer.py`, `lichtgott.py`) sowie die CSV-Stammdaten (`Data/`).
* **`esphome/`** – Haupt-Konfigurationen der 5 Kincony-Boards und die gemeinsamen Baustein-Pakete (`pack/`).
* **`loks/`** – Führerstands-Grafiken, Lok-Stammdaten und Dashboard-Templates für den Lokführer (`LF`).

---

## 4. Sicherheits-Hinweis

Sensible Zugangsdaten (`secrets.yaml`), Home-Assistant-Tokens (`.storage/`) sowie generierte Laufzeit- und Cache-Dateien (`stellwerk_state.json`, `gleisplan_dashboard.yaml`, generierte SVGs/PNGs) sind über `.gitignore` strikt vom öffentlichen Repository ausgeschlossen.
