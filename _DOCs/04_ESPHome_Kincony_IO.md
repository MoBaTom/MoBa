# 04 – ESPHome & Kincony KC868-A16 Hardware-Referenz

Verbindliche Hardware-, Bus- und Schnittstellen-Spezifikation der 5 Kincony KC868-A16 Boards (Stand: Dezember 2026 — ESPHome-YAMLs sind stabil und eingefroren).

---

## 1. Übersicht der 5 Kincony KC868-A16 Boards & I²C-Topologie

Jedes Board steuert einen Anlagenbereich (`area: Gleise`), ist per Ethernet (`LAN8720`) an Home Assistant angebunden und nutzt über den I²C-Bus (`SDA: GPIO4`, `SCL: GPIO5`) zwei Onboard-Eingangs-PCF8574 (`inputs_1_8` an `0x22`, `inputs_9_16` an `0x21`), zwei Onboard-Ausgangs-PCF8574 (`outputs_1_8` an `0x24`, `outputs_9_16` an `0x25`) sowie genau ein externes I²C-Erweiterungsboard:

|ESPHome-Datei / Board                      |Bereich             |Kürzel|Statische IP    |Eingänge     |Ausgänge & I²C-Erweiterung                                                             |
|`IO-Modul-G_kc686-a16.yaml`(`mb_kc868_gbf`)|**GBf**(Güter-Bf)   | `G/B`|`192.168.178.28`|`Inp01–Inp24`|`16 FET`(`13` Weichen + `3` Entkuppler `EG4–EG6`) + I²C-Input `0x23`                   |
|`IO-Modul-Z_kc686-a16.yaml`(`mb_kc868_zeb`)|**ZEb**(Zwischen-Eb)|  `Z` |`192.168.178.37`|`Inp01–Inp16`|`16 FET`(`11`  Weichen + `5` Reserve) + `8` I²C-Relais `0x26` (`KC1–KD3`, `KR1–KR2`)   |
|`IO-Modul-R_kc686-a16.yaml`(`mb_kc868_rbf`)|**RBf**(Rangier-Bf) | `R/A`|`192.168.178.40`|`Inp01–Inp16`|`16 FET`(`10` Weichen + `5` Entkuppler) + `8` I²C-Relais `0x26` (`KA1–KB3`, `KR3–KR4`) |
|`IO-Modul-H_kc686-a16.yaml`(`mb_kc868_hbf`)|**HBf**(Haupt-Bf)   |  `H` |`192.168.178.42`|`Inp01–Inp24`|`16 FET`(` 8` Weichen + `8` Formsignale `SGa–SHg`) + I²C-Input `0x23`                  |
|`IO-Modul-S_kc686-a16.yaml`(`mb_kc868_sbf`)|**SBf**(Schatten-Bf)|  `S` |`192.168.178.51`|`Inp01–Inp24`|`16 FET`(`15` Weichen + `1` Reserve) + I²C-Input `0x23`                                |

---

## 2. Die 5 ESPHome-Include-Pakete (`IO/pack/*.yaml`)

* **`pack/kc868_uni.yaml` (Board-Basis & H-Brücke):** 
Konfiguriert LAN, OTA, API, I²C-Hubs, 
die Weichen-Polungs-Relais `ht1` (`GPIO32` = Abzweig `Y`) und `ht2` (`GPIO33` = Gerade `I`, gegenseitig verriegelt) 
sowie die HA-Brücken `weichen_gerade` (`← input_text.weichen_gerade`), `weichen_abzweig` (`← input_text.weichen_abzweig`) und `weichen_init_sync` (`← input_boolean.weichen_init_sync`).
* **`pack/kc868_inp.yaml` (Gleis- & Grenzmelder):** 
Entprellt Eingang `in${nr}` (`40 ms`), 
dekrementiert bei `on_press` autark `c${nr}` (`number.gleise_<bhf>_melder_<id>`) 
und misst bei `on_release` die Belegungsdauer `d${nr}` (`0–5000 ms`).
* **`pack/kc868_out.yaml` (Bistabile Weichen & Formsignale):** 
Erzeugt Status-Switch `switch.gleise_<bhf>_<id>` (`OFF` = Gerade/`Hp0`, `ON` = Abzweig/`Hp1`) und Spulenausgang `out${nr}` mit automatischer `250-ms`-Abschaltung. 
Reagiert per `!extend` auf `weichen_gerade`, `weichen_abzweig` (Weichen ohne führendes `W`, z. B. `"GD GE GF"`) und `weichen_init_sync` (`nr × 250 ms`).
* **`pack/kc868_kup.yaml` (Entkupplungsgleise):** 
Aktiviert `ht2` (Gerade-Masse) und schaltet die Spule nach `1500 ms` automatisch wieder ab; 
reagiert auf `weichen_gerade` sowie auf direkten Switch-Klick (`switch.turn_on` auf `switch.gleise_<bhf>_<id>`).
* **`pack/kc868_rel.yaml` (Monostabile I²C-Relais `outputs_17_24`):** 
Schaltet Dauer-Relais (`inverted: true`) ohne automatische Rückfallzeit für Gleis-Abschaltung (`KA1–KD3`), 
Anlagenlicht (`KR1–KR3`) und Zubehör-VCC (`KR4`).

---

## 3. CSB1-Booster-Aufteilung & Monostabile NC-Relais (`KA1–KR4`)

Die DCC-EX Zentrale `CSB1` versorgt die Anlage über 4 Booster-Kreise (`A, B, C, D` mit je `5 A`), unterteilt in 12 einzeln abschaltbare Gleisgruppen (`je 1,5 A` abgesichert):

* **Booster A (`KA1–KA3`):** `RBf` Relais `RY17–RY19` (`Out17–Out19`)
* **Booster B (`KB1–KB3`):** `RBf` Relais `RY20–RY22` (`Out20–Out22`)
* **Booster C (`KC1–KC3`):** `ZEb` Relais `ZY17–ZY19` (`Out17–Out19`)
* **Booster D (`KD1–KD3`):** `ZEb` Relais `ZY20–ZY22` (`Out20–Out22`)
* **Licht & VCC (`KR1–KR4`):** `KR1` (`ZY23`, Licht A), `KR2` (`ZY24`, Licht B), `KR3` (`RY23`, Licht C), `KR4` (`RY24`, Steuer-/Zubehörspannung).

---

## 4. `MELDER_OFFSET` in `stellwerk.py` (ESPHome-YAMLs bleiben eingefroren)

* **Verhalten von `c${nr}`:** In `kc868_inp.yaml` besitzt `c${nr}` die Einstellung `set_action: delay: 0ms` und `restore_value: true`. Ein `number.set_value` aus Home Assistant überschreibt nicht das interne ESPHome-Register — beim nächsten Hardware-Impuls dekrementiert der ESP32 ab seinem gespeicherten Chip-Stand weiter.
* **Lösung in `stellwerk.py`:** Pyscript führt pro Melder ein internes Offset `MELDER_OFFSET[mid]`. Beim `MoBa_Stellwerk_Reset` setzt Pyscript `MELDER_OFFSET[mid] = -raw_val` (effektiver Zähler `= 0`); beim Stellen einer Fahrstraße auf Sollwert `S` (`3` oder `2`) setzt es `MELDER_OFFSET[mid] = S - raw_val`. Jeder Hardware-Impuls liefert damit über `eff_val = raw_val + MELDER_OFFSET[mid]` exakt die Schrittfolge `3 → 2 → 1 → 0` (und `< 0` = Geisterfahrt).
