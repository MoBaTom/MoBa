# 05 – Stelltisch-Spezifikation (`Gleisplan.drawio` → Home Assistant)

Verbindliche Zeichen-, Ebenen-, Farb- und Code-Regeln für `Gleisplan.drawio` und den Generator `build_from_drawio.py` (Stand: Dezember 2026).

---

## 1. Grundprinzipien & Haptik

* **Single Source of Truth:** `Gleisplan.drawio` enthält alle Pläne, Farben, Signalbilder (`Base64-PNGs`), Rahmen und aktiven Elemente.
* **Tischfeld-Raster & Touch-Haptik:** Das Grundraster beträgt `20 × 20 pt` (`TF_GRID_PT = 20.0`) mit `5 pt`-Feinraster. Alle klickbaren Aktoren und Links (`11`, `14`, `15`, `16`) werden zweistufig auf den Mittelpunkt ihres `20 × 20 pt`-Tischfeldes eingerastet (`snap_to_tf_center`) und erhalten eine zentrierte **`18 × 18 pt`** (`TOUCH_SIZE_PT = 18.0`) Schaltfläche (`2 pt` Puffer zwischen Nachbar-Tischfeldern).
* **Nomenklatur-Regel:** Bei allen 10er-Elementen steht der farbgebende **Bahnhofsbuchstabe (`B/G/H/Z/S/R/A`) an der 2. Stelle** des `code`-Attributs — ein zusätzliches `bhf`-Attribut wird nur auf den Bezeichner-Ebenen `03–07` benötigt.

---

## 2. Ebenen-Aufbau in `Gleisplan.drawio`

* **`01_Tischfeld`:** `20 × 20 pt`-Kacheln und `45°`-Dreiecke (`#D7D7D7`, Rand `0.25 pt`).
* **`02_Gleis`:** Gleise in `6 pt` (`#0A0A0A`) + innenbündige Prellböcke (`10 pt` breit, `4 pt` Strichstärke, `2 pt` innenbündig zur TF-Kante).
* **`03_Beschriftung`:** Bahnhofs-/Insel-Namen (`bhf="B/H/G/Z/S/R/A"`) + starre weiße DKW-Referenzzunge.
* **`04_Weiche_Bez`, `05_Signal_Bez`, `06_Entkuppler_Bez`:** `6 × 6 pt`-Kästchen mit `6 px`-Schrift in der TF-Ecke (`1 pt` Lichtspalt zum `6 pt`-Gleis), gefärbt über `bhf`.
* **`07_Melder_Bez`:** Melder-Beschriftung ohne Rahmen und ohne Hintergrundfüllung (`fill="none"`, `stroke="none"`).
* **`10_Fahrstrasse`:** `2 pt` durchgehend Gelb (`#FFFF33`) mittig im Gleis (`code="D<Start><Ziel>"`), wird beim Basis-SVG-Export ausgeblendet und später dynamisch geschaltet.
* **`11_GP_Link`:** Navigationspfeile (`code="Q<Ziel><Start>"`). Zeigt in `gp_all` sowie bei ausgehenden Pfeilen die Ziel-Bahnhofsfarbe (`ident[1]`), bei eingehenden Pfeilen in UGPs die Herkunftsfarbe (`ident[2]`). Klick (`tap`) springt zum angezeigten UGP; `hold` springt `2` Stationen weiter, `double_tap` springt `3` Stationen weiter (begrenzt auf `2`) entlang `B ↔ H ↔ S ↔ R`.
* **`13_Zonenfeld`:** `8 × 40 pt` (`GB9`, `WG2` …): links farbiges Bez-Quadrat mit einstelliger Nummer, rechts Textfeld (`sensor.zone_<id>`, Attribut `anzeige` in `0.88vw`, vertikal & horizontal zentriert). Vollflächig klickbar für den Fahrdienstleiter (`script.fl_zone_action` mit `tap` / `hold`).
* **`14_Weiche`:** Gruppierte Weichenzungen (`code="W..."`, `switch.gleise_<bhf>_<id>`):
  * **Verbindliche Farb-Regel in `draw.io`:** Abzweig (`on` = langer Schenkel) **muss** Gelb (`#FFFF00`) und Gerade (`off` = kurzer Schenkel) SpDrS60-Grau (`#575D5E`) gezeichnet sein.
  * `build_from_drawio.py` erzeugt `weiche_<id>_on.svg` (Abzweig) und `weiche_<id>_off.svg` (Gerade).
* **`15_Signal`:** In `99_Legende` beide aufrechten `0°`-PNGs (`ebene="15"`, `zustand="an"` / `"aus"`); im Plan platziert & gedreht (`0°/90°/180°/270°`), in HA als `state_image` (`switch.gleise_<bhf>_<id>`).
* **`16_Entkuppler`:** Balken (`code="E..."`), passiv Weiß (`#FFFFFF`) mit schwarzem Rand, aktiv Gelb (`#FFD600`), geschaltet über `switch.gleise_<bhf>_<id>` (`1,5-s`-Langpuls auf ESP32).
* **`17_Melder`:** Kreis (`code="L/R/X/I..."`), Farbe = Bahnhofsfarbe (`number.gleise_<bhf>_melder_<id>`).
* **`98_Gleisplan` & `99_Legende`:** 5 Rahmen (`gp_all` `1:1`; `gp_beb`, `gp_hgw`, `gp_sbf`, `gp_rbf` auf einheitliche Kiosk-Breite `TARGET_RATIO_UGP = 2.15` skaliert) sowie alle Muster und die 7 BHF-Farben (`ebene="03"`).

---

## 3. Home Assistant Status-Filter & Schalt-Skripte

* **Hardware-Online/Offline-Erkennung (`state_filter`):** Alle Hardware-Elemente (`Weiche`, `Signal`, `Entkuppler`, `Melder`) liegen als `type: image` im Dashboard. Sobald ein Kincony-Board offline ist (`unavailable` / `unknown`), dunkelt Home Assistant alle zugehörigen Elemente automatisch über `grayscale(100%) brightness(55%)` ab.
* **Zentrale Klick-Skripte:**
  * **Stellwerker (`script.gleisplan_action`):** Empfängt `code` und `action: toggle`. Schaltet Entkuppler per `switch.turn_on` (ESP32-`1,5-s`-Timer) und Weichen/Signale über `input_text.weichen_abzweig` bzw. `input_text.weichen_gerade` (bei Weichen ohne führendes `W`, z. B. `"GD"`).
  * **Fahrdienstleiter (`script.fl_zone_action`):** Empfängt `zone` und `modus` (`tap` / `hold`) beim Antippen eines Zonenfeldes (`13_Zonenfeld`).
