# MoBa – Digitales Modellbahn-Gesamtsystem

Steuerungs-, Stellwerks-, Licht- und Sound-System für eine H0-Anlage
(Märklin M-Gleis, 2× 1,5 Ebenen, 7 Bereiche).
Bedienung: 100 % Touch & Maus (Monitor, Tablet, Handy) ohne Tastatur.

---

## 1. Rollenmodell

* **Lokführer        (`LF` – aktiv):**   `Zug/Fuehrerstand.py`          Steuert Loks über DCC-EX (`CSB1`), sieht Signal & Standort.
* **Stellwerker      (`SW` – aktiv):**   `Stellwerk/stellwerk.py`       Schaltet Weichen, Signale, Entkuppler & Fahrstraßen.
* **Fahrdienstleiter (`FL` – Planung):** `Fahrplan/fahrdienstleiter.py` Verwaltet Fahrpläne (`1:60`) und ZF-Start/Ziel-Wünsche.
* **Rangierer        (`RG` – Planung):** `rangierer.py`                 Steuert Verschub, Lok-Umsetzen und Entkuppler im Betrieb.
* **DJ               (`DJ` – Planung):** `Licht.py`, `Ton.py`           Steuert Deckenspots, WLED-Schattenfuge, Gebäudelicht und Sound

---

## 2. Technik & Hardware

* **Zentrale:**            Home Assistant + Pyscript (`/config/packages/`)
* **Fahrdienst:**          DCC-EX (`CSB1`, 4 Booster-Kreise `A–D`)
* **Stellwerk-IO:**        5× Kincony KC868-A16 (`ESPHome`, 104 In / 96 Out)
* **Zeitraffer (`1:60`):** 24 h Modellzeit = 24 min Echtzeit

---

## 3. Repository-Struktur

* `_DOCs/`     – System-Doku (`00_KI_Verhalten.md` bis `05_Stelltisch_Spezifikation.md`)
* `_TOOLS/`    – Hilfsskripte (`inspect_svg.py`)
* `CSV/`       – Stammdaten (`*.csv`) & Datenloader (`moba_csv.py`)
* `Fahrplan/`  – Fahrdienstleiter (`FahrtenSelect.py`)
* `Gleisplan/` – `Gleisplan.drawio` & `build_from_drawio.py`
* `IO/`        – 5 Board-YAMLs, `pack/*.yaml` & Schaltplan-PDF
* `Licht/`     – Lichtsteuerung (`Licht LL.yaml`, `MB-Decke.png`)
* `Sound/`     – Audio-Konzept (`Sound README.txt`)
* `Stellwerk/` – Stellwerk (`stellwerk.py`, `csb1.py`)
* `Zug/`       – Lokführer (`Fuehrerstand.py` & Bilder)

---

## 4. Sicherheit

Zugangsdaten (`secrets.yaml`), Tokens (`.storage/`), `_Backup/` sowie
generierte Laufzeitdateien sind per `.gitignore` ausgeschlossen.
