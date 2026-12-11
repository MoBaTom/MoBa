# 03 – Betriebshandbuch Stellwerker (SW) & Zonenanzeige

Sicherungslogik, 8-Zeichen-Zonenanzeige, Weichenzonen-Sonderfälle und Melder-Zählerlogik des Moduls `stellwerk.py` (Stand: Dezember 2026).

---

## 1. Rollen-Schnittstellen des Stellwerkers (`stellwerk.py`)

* **Nach oben (Fahrdienstleiter `FL`, `fahrdienstleiter.py`):** Der `FL` zerlegt Verbindungen und Fahrpläne in einzelne Elementar-Fahrstraßen und übergibt sie nacheinander an den `SW`. Der `SW` kennt weder Verbindungen noch Fahrpläne.
* **Zur Seite (Lokführer `LF`, `Fuehrerstand.py`):** Der `LF` steuert Tempo, Richtung und Funktionen der Loks, stellt aber keine Weichen. Der `SW` meldet Fahrtfreigabe (Signal `Hp1`) und löst bei Geisterfahrt sofortigen Nothalt aus.
* **Nach unten (5× Kincony KC868-A16 / ESPHome):** Die IO-Boards entprellen Melder in Hardware (`40 ms`), zählen Impulse autark herunter (`3 → 2 → 1 → 0`) und schalten Weichen sowie Formsignale per `250-ms`-Spulenimpuls (Entkuppler mit `1,5-s`-Langpuls).

---

## 2. Arbeitsplatz & Dienste des Stellwerkers

* **5 Gleisplan-Ansichten (`gleisplan_dashboard.yaml`):** 1 Gesamt-Übersicht (`gp_all`) am Monitor sowie 4 mobile Unterstellwerke (`gp_beb`, `gp_hgw`, `gp_sbf`, `gp_rbf`) für Tablet und Smartphone.
* **Zonen-Farblogik:** Frei (neutral/grün), Reserviert (gelb/orange für gestellte Fahrstraße), Belegt (blau/aktiv für stehenden oder fahrenden Zug) und Konflikt / Geistermelder (weiße Schrift auf rotem Hintergrund).
* **Dienst-Aktionen:** `MoBa_Stellwerk_Reload` (CSV-Stammdaten + JSON-Betriebszustand laden), `MoBa_Stellwerk_Reset` (Werkreset inkl. Melder-Offset-Nullung), `MoBa_Stellwerk_Fahrstrasse` (Fahrstraße stellen) sowie `script.gleisplan_action` (einzelne Weichen, Signale oder Entkuppler per Touch schalten).

---

## 3. Die 8-Zeichen-Zonenanzeige (`sensor.zone_<id>`)

Jede Zone berechnet ein exakt **8 Zeichen** langes Anzeigefeld (Attribut `anzeige`) nach der **Pfeil-Öffnungs-Regel**: *Wo sich der Pfeil öffnet, steht der Zug — wo sich der Pfeil schließt, liegt das Ziel und die Ausfahrtrichtung.* In der Mitte stehen stets die beiden Restimpuls-Zähler (links / rechts).

| Betriebszustand | Anzeige (8 Zeichen) | Bedeutung & Lesart |
| :--- | :--- | :--- |
| **Frei** | `-->00<--` | Zone ist frei, keine Fahrstraße aktiv, beide Melderzähler auf `0`. |
| **Steht / Belegt (links)** | `2W>00<--` | Zug `2W` steht im Gleis und kam von links (wahrscheinliche Weiterfahrt nach rechts). |
| **Steht / Belegt (rechts)** | `-->00<3A` | Zug `3A` steht im Gleis und kam von rechts (wahrscheinliche Weiterfahrt nach links). |
| **Fahrt nach rechts (`>`)** | `34>03>B2` | Zug `34` (links) fährt nach rechts Richtung Zielgleis `B2`; rechter Ausfahrmelder hat noch `3` Restimpulse. |
| **Fahrt nach links (`<`)** | `B2<30<34` | Zug `34` (rechts) fährt nach links Richtung Zielgleis `B2`; linker Ausfahrmelder hat noch `3` Restimpulse. |
| **Geisterzug von links** | `23>>0>3A` | **Alarm (Weiß auf Rot):** Geisterzug `23` dringt von links in belegte Zone (`3A` rechts) ein → Nothalt. |
| **Geisterzug von rechts** | `-->0<<3A` | **Alarm (Weiß auf Rot):** Geisterzug `3A` überfährt geschlossenen Grenzmelder von rechts → Nothalt. |

---

## 4. Weichenzonen & Sonderfall Gleiszone mit Ausfahrtweiche (`GH1`)

* **Weichenzonen (`WZ1`, `WB2`):** Fassen Weichenstraßen zwischen den Gleisen zusammen und nutzen dieselbe 8-Zeichen-Anzeige (z. B. `34>00>B2` bei Durchfahrt oder `-->0<<3A` im Konfliktfall). Jede Ein- und Ausfahrt ist zwingend von der Stellung der enthaltenen Weichen abhängig.
* **Sonderfall Gleiszone mit Ausfahrtweiche (z. B. `GH1`):** Fährt ein Zug über eine Weiche in eine solche Gleiszone ein, ist seine spätere Ausfahrtrichtung bereits konstruktiv festgelegt: Die Ausfahrtweiche darf vor dem nächsten Fahrtantritt nicht gegen die Einfahrtslage verstellt werden (Gefahr des Aufschneidens / Entgleisens).

---

## 5. Ablauf & Sicherung einer Fahrstraße (`MoBa_Stellwerk_Fahrstrasse`)

1. **Prüfung:** Alle Ziel- und Wegzonen müssen frei sein; bei Gleiszonen mit Ausfahrtweiche darf die Ausfahrtweiche nicht gegen die Einfahrtslage verstellt werden.
2. **Stellen & Zähler laden:** Benötigte Weichen (`I` = Gerade / `Y` = Abzweig) über `input_text.weichen_gerade` bzw. `input_text.weichen_abzweig` stellen, alle OK-Melder auf Sollwert `S = 3` (Zug mit Wagen) bzw. `S = 2` (Solo-Lok) setzen und Startsignal (`SigID`) auf Fahrt (`Hp1`) schalten.
3. **Zugfahrt & Zugschluss (`0`):** Die IO-Boards zählen Impulse autark herunter (`3 → 2 → 1 → 0`). Bei `0` werden Start- und Wegzonen freigegeben, das Signal fällt auf Halt (`Hp0`) und der Lok-Standort springt im Führerstand auf den Zielmelder.
4. **Geistermelder (`< 0`):** Sinkt ein unreservierter Melder unter `0`, lösen beide angrenzenden Zonen sofortigen Nothalt aus und die Zielzone wechselt auf die 8-Zeichen-Warnanzeige (Weiß auf Rot).
5. **Pyscript-Regeln:** Keine Wildcards in `@state_trigger`, kein `asyncio` (stattdessen `task.sleep()`), keine Generator-Expressions (`any(... for ...)`) und keine spitzen Klammern in Log-Strings.
