import csv

# 1. CSV-Stammdaten einmalig beim Start laden
VERBINDUNGEN = {}
with open("/config/pyscript/data/Verbindungen.csv", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f, delimiter=";"):
        VERBINDUNGEN[row["ID"]] = {
            "start_opt": row["Start Optionen"].split(),
            "weg": row["Verbindung"].split(),
            "ziel_opt": row["Ziel Optionen"].split(),
            "beschreibung": row["Beschreibung"],
        }

FAHRSTRASSEN = {}
with open("/config/pyscript/data/Fahrstrassen.csv", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f, delimiter=";"):
        FAHRSTRASSEN[(row["Start"], row["Ziel"])] = {
            "id": row["ID"],
            "laenge": int(row["Länge"] or 0),
        }

GLEISE = {}
with open("/config/pyscript/data/Gleise.csv", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f, delimiter=";"):
        GLEISE[row["ID"]] = {
            "laenge": int(row["Länge Gleis"] or 0),
            "prio": int(row["Prio"] or 9),
        }


# 2. Entspricht VerbSelectList(Target) -> Trigger bei Zugwahl
@state_trigger("input_select.moba_zug")
def on_zug_selected():
    zug_id = state.get("input_select.moba_zug")
    if not zug_id or zug_id == "Wähle":
        return

    # Aktuellen Standort-Melder des Zuges aus deinem Stellwerk-State holen (z. B. "RH3")
    start_melder = state.get(f"sensor.moba_zug_{zug_id.lower()}_melder")
    state.set("input_text.moba_fahrt_start", start_melder)

    # Mögliche Verbindungen filtern (exaktes Wort-Matching!)
    moegliche = ["Wähle"]
    for v_id, v_data in VERBINDUNGEN.items():
        if start_melder in v_data["start_opt"]:
            moegliche.append(v_id)

    input_select.set_options(entity_id="input_select.moba_verbindung", options=moegliche)
    input_select.select_option(entity_id="input_select.moba_verbindung", option="Wähle")


# 3. Entspricht ZielSelectList(Target) -> Trigger bei Verbindungswahl
@state_trigger("input_select.moba_verbindung")
def on_verbindung_selected():
    v_id = state.get("input_select.moba_verbindung")
    if not v_id or v_id == "Wähle" or v_id not in VERBINDUNGEN:
        return

    zug_id = state.get("input_select.moba_zug")
    zug_laenge = int(state.get(f"sensor.moba_zug_{zug_id.lower()}_laenge") or 0)

    # Ziel-Optionen filtern: nur freie Gleise, die lang genug für den Zug sind (nach Prio sortiert!)
    kandidaten = []
    for ziel_melder in VERBINDUNGEN[v_id]["ziel_opt"]:
        zone_id = "G" + ziel_melder[1:]  # z. B. "LH1" -> "GH1"
        gleis_info = GLEISE.get(zone_id, {"laenge": 9999, "prio": 9})
        ist_frei = state.get(f"binary_sensor.moba_zone_{zone_id.lower()}") == "off"

        if ist_frei and gleis_info["laenge"] >= zug_laenge:
            kandidaten.append((gleis_info["prio"], ziel_melder))

    # Nach Gleis-Priorität (Prio 1..8) sortieren
    kandidaten.sort(key=lambda x: x[0])
    ziel_liste = ["Wähle"] + [m for _, m in kandidaten]

    input_select.set_options(entity_id="input_select.moba_ziel", options=ziel_liste)
    input_select.select_option(entity_id="input_select.moba_ziel", option="Wähle")


# 4. Entspricht LängeFahrt(Target) -> Trigger bei Zielwahl
@state_trigger("input_select.moba_ziel")
def on_ziel_selected():
    ziel = state.get("input_select.moba_ziel")
    if not ziel or ziel == "Wähle":
        return

    start = state.get("input_text.moba_fahrt_start")
    v_id = state.get("input_select.moba_verbindung")
    wege = [start] + VERBINDUNGEN[v_id]["weg"] + [ziel]

    # Gesamtlänge in mm über die Fahrstraßen-Kette aufsummieren
    gesamt_mm = 0
    for i in range(1, len(wege)):
        fs = FAHRSTRASSEN.get((wege[i - 1], wege[i]))
        if fs:
            gesamt_mm += fs["laenge"]

    # Fahrtlänge in Metern setzen & Zwischenhalt-Dropdown füllen
    state.set("sensor.moba_fahrt_laenge", round(gesamt_mm / 1000, 1))
    input_select.set_options(entity_id="input_select.moba_halt", options=["Kein Halt"] + wege[1:-1])
    input_select.select_option(entity_id="input_select.moba_halt", option="Kein Halt")