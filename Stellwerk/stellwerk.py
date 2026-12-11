import asyncio
import importlib
import sys

if "/config/pyscript" not in sys.path:
    sys.path.append("/config/pyscript")
import moba_csv

ROUTEN = {}
MELDER_DEF = {}
ZONEN_DEF = {}
HW_MELDER = {}   # MID -> "number.gleise_rbf_melder_lb1"
HW_SWITCH = {}   # SID -> "switch.gleise_bhf_shb"
VIRT_COUNT = {}  # MID -> int (für Melder mit Ersatz wie RB1)
_TRIGGER_TASKS = []


@pyscript_compile
def _load_tables():
    importlib.reload(moba_csv)
    return moba_csv.build_all_from_csv()


def _discover_hw():
    global HW_MELDER, HW_SWITCH
    HW_MELDER, HW_SWITCH = {}, {}
    for ent in state.names("number"):
        if "_melder_" in ent:
            mid = ent.rsplit("_melder_", 1)[1].upper()
            HW_MELDER[mid] = ent
    for ent in state.names("switch"):
        if ent.startswith("switch.gleise_"):
            code = ent.rsplit("_", 1)[1].upper()
            if len(code) == 3:
                HW_SWITCH[code] = ent


def _bind_triggers():
    global _TRIGGER_TASKS
    _TRIGGER_TASKS = []
    for ent in HW_MELDER.values():
        @state_trigger(ent)
        def _melder_cb(var_name=None, value=None, old_value=None):
            try:
                val, old_val = int(float(value)), int(float(old_value))
            except (ValueError, TypeError):
                return
            if val >= old_val or "_melder_" not in var_name:
                return
            mid = var_name.rsplit("_melder_", 1)[1].upper()
            _verarbeite_puls(mid, val)
            for v_mid, minfo in MELDER_DEF.items():
                if mid in minfo.get("ersatz", []) and v_mid in VIRT_COUNT:
                    nv = VIRT_COUNT[v_mid] - 1
                    _set_count(v_mid, nv)
                    _verarbeite_puls(v_mid, nv)

        _TRIGGER_TASKS.append(_melder_cb)


def _init_stellwerk():
    global ROUTEN, MELDER_DEF, ZONEN_DEF, VIRT_COUNT
    loks, m_def, routen, zonen = task.executor(_load_tables)
    MELDER_DEF, ROUTEN, ZONEN_DEF = m_def, routen, zonen
    VIRT_COUNT = {}
    _discover_hw()
    for zid, zinfo in ZONEN_DEF.items():
        state.set(f"sensor.zone_{zid.lower()}", "frei", {"melder": " ".join(zinfo["melder"]), "relais": zinfo["relais"]})
    for lcfg in loks.values():
        pos = lcfg.get("standort", "")
        z1 = MELDER_DEF.get(pos, {}).get("zone")
        if z1:
            state.set(f"sensor.zone_{z1.lower()}", lcfg.get("zug_id", "belegt"))
    for mid, minfo in MELDER_DEF.items():
        if mid not in HW_MELDER and minfo.get("ersatz"):
            VIRT_COUNT[mid] = 0
            state.set(f"sensor.melder_{mid.lower()}", 0, {"ersatz": " ".join(minfo["ersatz"])})
    _bind_triggers()
    log.warning(f"Stellwerk aktiv: {len(ROUTEN)} Fahrstraßen, {len(HW_MELDER)} HW-Melder, {len(HW_SWITCH)} Ausgänge.")


def _get_count(mid: str) -> int:
    if mid in HW_MELDER:
        return int(float(state.get(HW_MELDER[mid]) or 0))
    return int(VIRT_COUNT.get(mid, 0))


def _set_count(mid: str, val: int):
    if mid in HW_MELDER:
        number.set_value(entity_id=HW_MELDER[mid], value=val)
    elif mid in VIRT_COUNT:
        VIRT_COUNT[mid] = val
        state.set(f"sensor.melder_{mid.lower()}", val)


def _verarbeite_puls(mid: str, val: int):
    if val  {z2}")


@service
def stellwerk_reload():
    _init_stellwerk()


@service
async def fahrstrasse_stellen(route_id=None):
    rid = (route_id or "").strip().upper()
    if rid not in ROUTEN:
        log.error(f"Unbekannte Fahrstraße: {rid}")
        return
    r = ROUTEN[rid]
    m_start = MELDER_DEF.get(r["start"], {})
    m_ziel = MELDER_DEF.get(r["ziel"], {})
    z_start, z_ziel = m_start.get("zone", ""), m_ziel.get("zone", "")
    zug = state.get(f"sensor.zone_{z_start.lower()}") if z_start else None

    if not zug or zug in ("frei", "unknown", "unavailable"):
        log.warning(f"FS {rid} gesperrt: Startzone {z_start} ist frei!")
        return
    if z_ziel and state.get(f"sensor.zone_{z_ziel.lower()}") != "frei":
        log.warning(f"FS {rid} gesperrt: Zielzone {z_ziel} belegt!")
        return
    for mid in r["ok_melder"]:
        if _get_count(mid) != 0:
            log.warning(f"FS {rid} gesperrt: OK-Melder {mid} aktiv ({_get_count(mid)})!")
            return

    pulse = 3 if "-" in str(zug) or any(x in str(zug) for x in ("A", "B", "P", "G")) else 2
    for mid in r["ok_melder"]:
        _set_count(mid, pulse)
    if z_ziel:
        state.set(f"sensor.zone_{z_ziel.lower()}", f"res:{zug}")

    if r["weichen_i"]:
        input_text.set_value(entity_id="input_text.weichen_gerade", value=r["weichen_i"])
        await asyncio.sleep(0.3)
    if r["weichen_y"]:
        input_text.set_value(entity_id="input_text.weichen_abzweig", value=r["weichen_y"])
        await asyncio.sleep(0.3)
    input_text.set_value(entity_id="input_text.weichen_gerade", value="")
    input_text.set_value(entity_id="input_text.weichen_abzweig", value="")

    sig = m_start.get("sig_id", "")
    if sig and sig in HW_SWITCH:
        switch.turn_on(entity_id=HW_SWITCH[sig])
    log.info(f"FS {rid} für '{zug}' ({pulse} Impulse) gestellt!")


@time_trigger("startup")
def startup_stellwerk():
    _init_stellwerk()
