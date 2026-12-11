# MoBa-Anlage & System-Architektur – Gesamtzusammenfassung

**Anlagen-Konzept, Mechanik, Bahnhofsstruktur, Zeitraffer-System & Ausbaustufen (Stand: Dezember 2026)**

---

## 1. Raumgeometrie & Decken-Lichtkonzept

* **Anlagenform & Raummaße:** U-förmige H0-Anlage direkt an den Raumwänden bei **2,50 m Deckenhöhe**; Hauptbereich links/mittig (ca. `283,6 × 172 cm`, Frontbreite bis `365,7 cm`) sowie rechte Nische (`85,5 cm` Tiefe unterhalb der Wärmepumpe).
* **Deckenabhängung & Beleuchtung:** Rigips-Decke mit **5 integrierten Deckenspots** (verteilt auf Links, Mitte und Nische) sowie umlaufender Schattenfuge (`25 cm` Rücksprung, `9 cm` Höhe) mit adressierbarem **WLED-Lichtband** für Tageslicht-Simulation (Sonnenauf- und -untergang, Nachtmodus).
* **Raumakustik:** Durch die U-Form mindestens Stereo-, perspektivisch **3-Kanal-/Surround-Beschallung** mit versteckten Lautsprechern in der Anlage statt eingebauter Lok-Sounddecoder.

---

## 2. Mechanischer Aufbau („2× 1,5 Ebenen“) & 7 Bahnhofs-Bereiche

* **Unterbau & Gleisbettung:** Tragegestell (`995 mm`) mit Leimholzstützen, `10 mm` MDF-Platte und `4 mm` Kork-Dämmung für **Märklin M-Gleis**.
* **Untere 1,5 Ebenen (verdeckter Bereich):**
  * **Schatten-Ebene (`1,0`):** Vollfläche mit dem 6-gleisigen Durchgangs-**Schatten-Bf** (rechts, inkl. Kehrschleife) sowie dem **Rangier-Bf** und **Abstell-Bf** (links, 9 Stumpfgleise); zentrale I/O-Verteilung (Weichen, Rückmelder, Signale, VCC+LAN) am linken Innensteg.
  * **Zwischen-Ebene (`+0,5`):** Aufgeständerte zweigleisige Steigungs- und Kehrschleifen-Trasse zwischen verdecktem und sichtbarem Bereich (Steigung ca. `8 mm/Gleis`).
* **Obere 1,5 Ebenen (sichtbarer Bereich):**
  * **Haupt-Ebene (`1,0`):** Vollfläche mit dem mehrgleisigen **Haupt-Bf** (unten), dem **Güter-Bf** (oben), dem Villenviertel (links) und der Burg-Wendeschleife (rechts).
  * **Brücken-Ebene (`+0,5`):** Aufgeständerte Bogen- und Fachwerkbrücken-Trasse (`110 mm` lichte Durchfahrtshöhe) zwischen Güter-Bf und Burg-Wendeschleife.
* **Die 7 Bahnhofs- und Ebenenbereiche (verbindliche Namensgebung & Kürzel):**
  * `H` = **Haupt-Bf** (`HBf`, UGP: `gp_hgw`)
  * `G` = **Güter-Bf** (`GBf`, UGP: `gp_hgw`)
  * `B` = **Brücken-Eb** (`BEb`, UGP: `gp_beb`)
  * `Z` = **Zwischen-Eb** (`ZEb`, UGP: `gp_hgw`)
  * `R` = **Rangier-Bf** (`RBf`, UGP: `gp_rbf`)
  * `A` = **Abstell-Bf** (`ABf`, UGP: `gp_rbf`)
  * `S` = **Schatten-Bf** (`SBf`, UGP: `gp_sbf`)
* **Wartungsfreundlichkeit:** Die **Stadtmitte** (nur beleuchtete Gebäude über einen zentralen Stecker, ohne Gleis-I/O) ist verschiebbar gelagert, sodass alle Anlagenteile bequem innerhalb von `90 cm` Armlänge erreichbar bleiben.

---

## 3. Zentrales Modellbahn-Zeitraffer-System (`1 : 60`)

* **Zeitskalierung:** Ein Modellbahn-Tag (24 Stunden) läuft in exakt **24 Echtzeit-Minuten** ab.
* **Praktischer Takt:** **1 Modell-Minute = 1 Echtzeit-Sekunde** (`1 Modell-Stunde = 1 Echtzeit-Minute`). Diese zentrale Modellbahn-Uhr bildet die verbindliche Taktbasis für Fahrpläne, Aufenthaltszeiten, Fahrdienstleiter-Abläufe sowie den Tag-/Nacht-Lichtzyklus.

---

## 4. Software-Architektur & Ausbaustufen

* **Zentrale Steuerung:** Home Assistant (`192.168.178.10`) mit **Pyscript** und automatischer Package-Generierung unter `/config/packages/`.
* **Lok-Steuerung (`LF` – Aktiv / Fertig):** `Fuehrerstand.py` & `moba_csv.py` steuern 9 Loks über die DCC-EX Zentrale `CSB1` (`<t 1 addr speed dir>`, `<F addr fn state>`) im schmalen Sections-Layout mit automatischer Standort-Nachführung.
* **Stellwerk & Gleisplan (`SW` – Aktiv / In Feinschliff):** `stellwerk.py` (170 Elementar-Fahrstraßen, 79 Kincony-Melder, 92 Ausgänge, `stellwerk_state.json`) und der Stelltisch-Generator `build_from_drawio.py` (`Gleisplan.drawio` → 5 Plan-SVGs + HA-Dashboard).
* **Fahrdienstleiter (`FL` – In Planung):** `fahrdienstleiter.py` & `FahrtenSelect.py` für Fahrplan- und Zugfolgesteuerung (`Fahrten.csv`, `Verbindungen.csv`) sowie grafische `Von → Nach`-Auswahl über die Zonenfelder im Gleisplan.
* **Rangierer (`RG` – Geplant):** `rangierer.py` für Verschubfahrten, Lok-Umsetzen und Entkupplungsvorgänge in `RBf`, `ABf` und `GBf`.
* **Lichtgott (`LG` – Geplant):** `gott.py` / `Licht LL.yaml` zur Steuerung der 5 Deckenspots, des WLED-Bandes und der Gebäudebeleuchtung (`KR1–KR3`) nach der 24-Minuten-Uhr.
* **Anlagen-Sound (Geplant):** Mehrkanal-/Surround-Audioausgabe (Bahnhofsdurchsagen, Signalhörner, Lokgeräusche) gesteuert durch Echtzeit-Position und Geschwindigkeit der Züge.
