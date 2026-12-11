import csv
from pathlib import Path

DATA_DIR = Path("/config/pyscript/Data")
LOKS, LOKS_BY_NAME, LOKS_BY_CODE, ANHAENGER, ZUEGE, MELDER, WEICHEN, ZONEN, PFADE, STRASSEN, VERBINDUNGEN, FAHRTEN = {}, {}, {}, {}, {}, {}, {}, [], {}, {}, {}, []


def _read_csv(filename: str) -> list:
    p = DATA_DIR / filename
    if not p.exists():
        return []
    raw_bytes = p.read_bytes()
    try:
        raw = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = raw_bytes.decode("cp1252", errors="replace")
    delim = ";" if raw.count(";") >= raw.count(",") else ","
    return list(csv.DictReader(raw.splitlines(), delimiter=delim))


def _slug(text: str) -> str:
    out = ""
    for ch in text.strip().lower():
        out += ch if ch.isalnum() else "_"
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def reload_all():
    ANHAENGER.clear()
    for r in _read_csv("Anhaenger.csv"):
        aid = (r.get("ID") or r.get("Name") or "").strip()
        if aid:
            ANHAENGER[aid] = {
                "id": aid,
                "name": (r.get("Bezeichnung") or r.get("Name") or aid).strip(),
                "laenge": float(str(r.get("Länge") or r.get("Laenge") or 0).replace(",", ".")),
            }

    ZUEGE.clear()
    code_zu_zug = {}
    for r in _read_csv("Zuege.csv"):
        zid = (r.get("ID") or r.get("Zug") or "").strip().upper()
        if not zid:
            continue
        raw_lok = (r.get("Lok") or "").strip()
        lok_code = raw_lok.zfill(2) if raw_lok.isdigit() else raw_lok.upper()
        raw_wagen = (r.get("Anhänger") or r.get("Anhaenger") or r.get("Reihung") or "").strip()
        wagen = [w.strip() for w in raw_wagen.replace("-", " ").replace(",", " ").split() if w.strip()]
        gesamt_l = float(str(r.get("Länge") or r.get("Laenge") or 0).replace(",", "."))
        effektiv_id = zid if wagen else lok_code
        ZUEGE[zid] = {
            "id": effektiv_id,
            "zug_id": zid,
            "lok_code": lok_code,
            "zs": (r.get("ZS") or "Z").strip().upper(),
            "wagen": wagen,
            "reihung": raw_wagen if wagen else f"Solo ({lok_code})",
            "gesamt_laenge": gesamt_l,
        }
        if lok_code:
            code_zu_zug[lok_code] = ZUEGE[zid]

    MELDER.clear()
    zone_melder = {}
    for r in _read_csv("Melder.csv"):
        mid = (r.get("ID") or r.get("Melder") or "").strip().upper()
        if mid:
            z1 = (r.get("Zone 1") or r.get("Zone") or "").strip().upper()
            MELDER[mid] = {
                "id": mid,
                "zone": z1,
                "dir": (r.get("Dir") or "").strip().upper(),
                "weiche_2": (r.get("Weiche 2") or "").strip().upper(),
                "zone_2": (r.get("Zone 2") or "").strip().upper(),
                "io": (r.get("IO") or "").strip().upper(),
                "ersatz": [x.strip().upper() for x in (r.get("Ersatz") or "").split() if x.strip()],
                "sig_id": (r.get("SigID") or "").strip(),
                "sig_on": str(r.get("Signal") or r.get("SigOn") or "").strip().lower() in ("1", "on", "true", "hp1"),
                "opp": "",
            }
            if z1:
                zone_melder.setdefault(z1, []).append(mid)

    for z_mids in zone_melder.values():
        if len(z_mids) == 2:
            MELDER[z_mids[0]]["opp"] = z_mids[1]
            MELDER[z_mids[1]]["opp"] = z_mids[0]

    LOKS.clear()
    LOKS_BY_NAME.clear()
    LOKS_BY_CODE.clear()
    for r in _read_csv("Loks.csv"):
        name = (r.get("Name") or r.get("Lok") or "").strip()
        if not name:
            continue
        lid = _slug(name)
        raw_code = (r.get("ID") or "").strip()
        code = raw_code.zfill(2) if raw_code.isdigit() else raw_code[:2].upper()
        addr = int(float(r.get("Adr") or r.get("Adresse") or (raw_code if raw_code.isdigit() else 3)))
        z_info = code_zu_zug.get(code, {})
        lok_l = float(str(r.get("Länge") or r.get("Laenge") or 0).replace(",", "."))
        start_m = (r.get("Standort") or "").strip().upper()
        m_cfg = MELDER.get(start_m, {})
        gesamt = z_info.get("gesamt_laenge") or lok_l
        cfg = {
            "id": lid,
            "code": code,
            "name": name,
            "addr": addr,
            "v_max": int(float(r.get("Vmax") or r.get("Tempo") or 80)),
            "k_max": int(float(r.get("Kmax") or r.get("Kraft") or 100)),
            "bild": (r.get("FS") or r.get("Bild") or "").strip(),
            "wiki_url": (r.get("Wiki") or r.get("Link") or "").strip(),
            "telex": str(r.get("Telex") or "").strip().lower() in ("1", "ja", "true", "x"),
            "zug": z_info.get("id", code),
            "reihung": z_info.get("reihung", f"Solo ({code})"),
            "laenge": round(gesamt / 1000.0, 2) if gesamt > 20 else round(gesamt, 2),
            "standort": start_m,
            "sig_id": m_cfg.get("sig_id", ""),
            "sig_init_on": m_cfg.get("sig_on", False),
            "sig_sichtbar": bool(m_cfg.get("sig_id")),
            "sig_top": (r.get("Top") or r.get("SigTop") or "38%").strip(),
            "sig_left": (r.get("Left") or r.get("SigLeft") or "63%").strip(),
            "sig_width": (r.get("Scale") or r.get("SigWidth") or "5.5%").strip(),
        }
        LOKS[lid] = cfg
        LOKS_BY_NAME[name] = cfg
        if code:
            LOKS_BY_CODE[code] = cfg

    WEICHEN.clear()
    for r in _read_csv("Weichen.csv"):
        wid = (r.get("ID") or r.get("Weiche") or "").strip().upper()
        if wid:
            WEICHEN[wid] = {"id": wid, "zone": (r.get("Zone") or "").strip().upper()}

    ZONEN.clear()
    weiche_zu_zone = {}
    for r in _read_csv("Zonen.csv"):
        zid = (r.get("ID") or r.get("Zone") or "").strip().upper()
        if not zid:
            continue
        w_list = [w.strip().upper() for w in (r.get("Weichen") or "").replace(",", " ").split() if w.strip()]
        m_list = [m.strip().upper() for m in (r.get("Melder") or "").replace(",", " ").split() if m.strip()]
        for w in w_list:
            weiche_zu_zone[w] = zid
        raw_z = (r.get("Zug") or r.get("StartZug") or "").strip().upper()
        if raw_z in ZUEGE:
            raw_z = ZUEGE[raw_z]["id"]
        ZONEN.append({
            "id": zid,
            "weichen": w_list,
            "melder": m_list,
            "start_zug": raw_z,
        })

    PFADE.clear()
    for r in (_read_csv("Pfade.csv") or _read_csv("Pfad.csv")):
        id_hin = (r.get("ID Hin") or "").strip().upper()
        id_rueck = (r.get("ID Rück") or r.get("ID Rueck") or "").strip().upper()
        ml = (r.get("Melder L") or "").strip().upper()
        mr = (r.get("Melder R") or "").strip().upper()
        zone = (r.get("Zone") or "").strip().upper()
        wi = [w.strip().upper() for w in (r.get("Weichen I") or "").replace(",", " ").split() if w.strip()]
        wy = [w.strip().upper() for w in (r.get("Weichen Y") or "").replace(",", " ").split() if w.strip()]
        laenge = int(float(str(r.get("Länge Pfad") or r.get("Laenge Pfad") or 0).replace(",", ".")))
        if ml and mr:
            PFADE[(ml, mr)] = {"id": id_hin, "von": ml, "nach": mr, "zone": zone, "weichen_i": wi, "weichen_y": wy, "laenge": laenge}
            PFADE[(mr, ml)] = {"id": id_rueck, "von": mr, "nach": ml, "zone": zone, "weichen_i": wi, "weichen_y": wy, "laenge": laenge}

    STRASSEN.clear()
    for r in _read_csv("Strasse.csv"):
        sid = (r.get("ID") or "").strip().upper()
        if not sid:
            continue
        st_m = (r.get("Start") or "").strip().upper()
        zi_m = (r.get("Ziel") or "").strip().upper()
        ueber = [m.strip().upper() for m in (r.get("Über") or r.get("Ueber") or "").replace(",", " ").split() if m.strip()]
        wi = [w.strip().upper() for w in (r.get("Weichen I") or "").replace(",", " ").split() if w.strip()]
        wy = [w.strip().upper() for w in (r.get("Weichen Y") or "").replace(",", " ").split() if w.strip()]
        ok_m = [m.strip().upper() for m in (r.get("OK Melder") or "").replace(",", " ").split() if m.strip()]
        laenge = int(float(str(r.get("Länge") or r.get("Laenge") or 0).replace(",", ".")))
        melder_kette = [st_m] + ueber + [zi_m]
        pfad_zonen = []
        for i in range(len(melder_kette) - 1):
            p_info = PFADE.get((melder_kette[i], melder_kette[i + 1]))
            if p_info and p_info["zone"]:
                pfad_zonen.append((melder_kette[i], melder_kette[i + 1], p_info["zone"]))
        wz_set = []
        for w in wi + wy:
            wz = weiche_zu_zone.get(w)
            if wz and wz not in wz_set:
                wz_set.append(wz)
        STRASSEN[sid] = {
            "id": sid,
            "start": st_m,
            "ueber": ueber,
            "ziel": zi_m,
            "weichen_i": wi,
            "weichen_y": wy,
            "ok_melder": ok_m,
            "w_zonen": wz_set,
            "pfad_zonen": pfad_zonen,
            "laenge": laenge,
        }

    VERBINDUNGEN.clear()
    for r in _read_csv("Verbindungen.csv"):
        vid = (r.get("ID") or "").strip().upper()
        if vid:
            VERBINDUNGEN[vid] = {
                "id": vid,
                "start_opt": [x.strip().upper() for x in (r.get("Start Optionen") or "").split() if x.strip()],
                "mitte": [x.strip().upper() for x in (r.get("Verbindung") or "").split() if x.strip()],
                "ziel_opt": [x.strip().upper() for x in (r.get("Ziel Optionen") or "").split() if x.strip()],
                "beschreibung": (r.get("Beschreibung") or "").strip(),
            }

    FAHRTEN.clear()
    for r in _read_csv("Fahrten.csv"):
        FAHRTEN.append(dict(r))


def build_all_from_csv():
    reload_all()
    return dict(LOKS_BY_NAME), dict(MELDER), dict(STRASSEN), list(ZONEN)
