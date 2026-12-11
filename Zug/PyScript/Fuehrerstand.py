import importlib
import os
import re
import socket
import sys

if "/config/pyscript" not in sys.path:
    sys.path.append("/config/pyscript")
import moba_csv

CSB1_HOST = "194d6409-device-proxy"
CSB1_PORT = 2560
YAML_OUT = "/config/packages/loks_auto.yaml"

LOKS = {}
LOK_BY_ID = {}
LOK_STATE = {}
MELDER_MAP = {}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


@pyscript_compile
def _native_build():
    importlib.reload(moba_csv)
    return moba_csv.build_all_from_csv()


@pyscript_compile
def _write_yaml(content: str):
    os.makedirs(os.path.dirname(YAML_OUT), exist_ok=True)
    with open(YAML_OUT, "w", encoding="utf-8") as f:
        f.write(content)


@pyscript_compile
def _send_dcc(cmd: str):
    try:
        with socket.create_connection((CSB1_HOST, CSB1_PORT), timeout=2.0) as sock:
            sock.sendall((cmd + "\n").encode("ascii"))
    except Exception as exc:
        print(f"CSB1 Fehler: {exc}")


def _lade_csvs():
    global LOKS, LOK_BY_ID, MELDER_MAP
    neue, m_map, _, _ = task.executor(_native_build)
    if neue:
        LOKS, MELDER_MAP = neue, m_map
        LOK_BY_ID = {_slug(n): {"name": n, **cfg} for n, cfg in LOKS.items()}
        for lid, cfg in LOK_BY_ID.items():
            st = LOK_STATE.setdefault(lid, {"licht": "off", "richtung": "Vorwärts", "bremse": "off", "ist_tempo": 0, "signal": "off"})
            st["signal"] = "on" if cfg.get("sig_init_on") else "off"
            _sync(lid)


def _sync(lid: str):
    cfg, st = LOK_BY_ID.get(lid), LOK_STATE.get(lid)
    if cfg and st:
        state.set(f"sensor.lok_{lid}_ist_tempo", st["ist_tempo"], {"unit_of_measurement": "km/h"})
        state.set(f"sensor.lok_{lid}_licht", st["licht"])
        state.set(f"sensor.lok_{lid}_richtung", st["richtung"])
        state.set(f"sensor.lok_{lid}_bremse", st["bremse"])
        state.set(f"sensor.lok_{lid}_signal", st["signal"], {"sig_id": cfg.get("sig_id", "")})
        state.set(f"sensor.lok_{lid}_info", cfg["name"], {"lok_id": lid, **cfg})


def _set_melder(lid: str, mid: str, sync_zone: bool = False):
    cfg, st = LOK_BY_ID.get(lid), LOK_STATE.get(lid)
    m = MELDER_MAP.get((mid or "").strip().upper())
    if cfg and st and m:
        neu_z = m.get("zone", "")
        zug_id = cfg.get("zug") or cfg.get("code") or cfg["name"]
        cfg["standort"], cfg["sig_id"], cfg["sig_sichtbar"] = m["id"], m["sig_id"], bool(m["sig_id"])
        st["signal"] = "on" if m["sig_on"] else "off"
        if sync_zone and neu_z:
            alt_werte = {zug_id, cfg.get("code", ""), cfg["name"], f"res:{zug_id}", f"res:{cfg.get('code', '')}"}
            for z_ent in state.names(domain="sensor"):
                if z_ent.startswith("sensor.zone_") and state.get(z_ent) in alt_werte:
                    state.set(z_ent, "frei")
            state.set(f"sensor.zone_{neu_z.lower()}", zug_id)
            service.call("pyscript", "stellwerk_save")


def _push(lid: str):
    cfg, st = LOK_BY_ID.get(lid), LOK_STATE.get(lid)
    if cfg and st:
        dir_bit = 1 if st["richtung"] == "Vorwärts" else 0
        soll = int(float(state.get(f"input_number.lok_{lid}_tempo") or 0))
        st["ist_tempo"] = 0 if st["bremse"] == "on" else soll
        task.executor(_send_dcc, f"<t 1 {cfg['addr']} {st['ist_tempo']} {dir_bit}>")
        _sync(lid)


@service
def loks_generieren():
    _lade_csvs()
    if not LOKS:
        log.error("LOKS blieb leer!")
        return
    lines = ["input_select:"]
    for fs in ("fs1", "fs2", "fs3"):
        lines.extend([f"  {fs}_lok:", f"    name: Aktiver Führerstand ({fs.upper()})", "    options:"] + [f'      - "{n}"' for n in LOKS])
    if MELDER_MAP:
        lines.extend(["  melder:", "    name: Melder Auswahl", "    options:"] + [f'      - "{mid}"' for mid in sorted(MELDER_MAP)])
    lines.extend(["", "input_number:"])
    for lid, cfg in LOK_BY_ID.items():
        vm, km = int(cfg["v_max"]), int(cfg["k_max"])
        lines.extend([
            f"  lok_{lid}_tempo:", f"    name: {cfg['name']} Tempo Limit", "    min: 0", f"    max: {vm}", f"    step: {1 if vm <= 60 else 5}", "    unit_of_measurement: km/h",
            f"  lok_{lid}_kraft:", f"    name: {cfg['name']} Kraft Limit", "    min: 0", f"    max: {km}", f"    step: {5 if km <= 100 else 10}", "    unit_of_measurement: kN",
        ])
    task.executor(_write_yaml, "\n".join(lines) + "\n")
    log.warning(f"Excel-CSV Import: {len(LOKS)} Loks & {len(MELDER_MAP)} Melder geladen!")


@state_trigger(
    "input_number.lok_e03_002_tempo", "input_number.lok_v200_006_tempo", "input_number.lok_v200_060_tempo",
    "input_number.lok_br41_334_tempo", "input_number.lok_re4_4_10104_tempo", "input_number.lok_v60_615_tempo",
    "input_number.lok_v60_1009_tempo", "input_number.lok_e63_02_tempo", "input_number.lok_br81_004_tempo",
)
def on_tempo(var_name=None):
    lid = var_name.partition(".")[2].replace("lok_", "").replace("_tempo", "")
    if lid in LOK_BY_ID:
        _push(lid)


@service
def lok_aktion(lok_name="E03-002", aktion="", melder="", ziel_melder=""):
    lid = _slug(lok_name)
    if lid not in LOK_BY_ID:
        return
    cfg, st = LOK_BY_ID[lid], LOK_STATE[lid]
    addr = cfg["addr"]
    if aktion == "licht_toggle":
        st["licht"] = "off" if st["licht"] == "on" else "on"
        task.executor(_send_dcc, f"<F {addr} 0 {1 if st['licht'] == 'on' else 0}>")
    elif aktion == "richtung_toggle":
        st["richtung"] = "Rückwärts" if st["richtung"] == "Vorwärts" else "Vorwärts"
        _set_melder(lid, MELDER_MAP.get(cfg.get("standort", ""), {}).get("opp"), sync_zone=False)
        _push(lid)
        return
    elif aktion == "set_standort":
        target = ziel_melder or melder or state.get("input_select.melder")
        _set_melder(lid, target, sync_zone=not bool(ziel_melder))
    elif aktion == "bremse_toggle":
        st["bremse"] = "off" if st["bremse"] == "on" else "on"
        _push(lid)
        return
    elif aktion == "stop":
        st["ist_tempo"], st["bremse"] = 0, "on"
        input_number.set_value(entity_id=f"input_number.lok_{lid}_tempo", value=0)
        task.executor(_send_dcc, f"<t 1 {addr} -1 {1 if st['richtung'] == 'Vorwärts' else 0}>")
    elif aktion == "signal_toggle":
        st["signal"] = "off" if st["signal"] == "on" else "on"
    elif aktion == "horn":
        task.executor(_send_dcc, f"<F {addr} 2 1>")
    elif aktion == "telex":
        task.executor(_send_dcc, f"<F {addr} 1 1>")
    _sync(lid)


@time_trigger("startup")
def init_loks():
    _lade_csvs()


init_loks()
