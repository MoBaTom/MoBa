# ==============================================================================
# Gleisplan Generator (draw.io -> Home Assistant SVG, Signal-PNGs & YAML)
# Aufgaben: Validiert Gleisplan.drawio, baut bereinigte GP-SVGs, dreht
#           Signalbilder (0/90/180/270 Grad) und erzeugt gleisplan_dashboard.yaml.
# Aufruf  : python build_from_drawio.py [--check] [--help] [svg_zielordner]
# Struktur:
#   TEIL 1    : Header, CLI-Argumente, main() & stabiler draw.io-Parser
#   TEIL 2    : Regel-Validierung & CMD-Warnungsliste ([Ebene] Code | (x,y) | ToDo)
#   TEIL 3    : Signal-PNG-Extraktion/Drehung & SVG-Bearbeitung
#   TEIL 4++  : Home Assistant YAML-Builder, Export-Loop & Schluss-Klammer
#
# WICHTIGE FARB-REGELN (draw.io -> SVG):
#   - 14_Weiche: Abzweig (on) MUSS in draw.io GELB (#FFFF00) und Gerade (off)
#                SpDrS60-GRAU (#575D5E) gezeichnet sein! Das Skript tauscht beide
#                Farben fuer weiche_<id>_off.svg (Gerade) und _on.svg (Abzweig).
#   - 99_Legende: Alle 7 Bahnhofsfarben werden dynamisch aus fillColor (ebene='03') gelesen.
# ==============================================================================
import os
import re
import sys
import html
import time
import base64
import xml.etree.ElementTree as ET
from collections import Counter

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

DRAWIO_FILE = "Gleisplan.drawio"
SVG_INPUT_FILE = "Gleisplan.svg"
TARGET_RATIO_UGP = 2.15
TF_GRID_PT = 20.0
TOUCH_SIZE_PT = 18.0
WEICHE_AKTIV_FARBE = "#FFFF00"
WEICHE_RUHE_FARBE = "#575D5E"
ENTKUPPLER_RUHE_FARBE = "#FFFFFF"
ZUGLAUF_KETTE = ["B", "H", "S", "R"]
BHF_ZU_UGP = {
    "B": "gp_beb",
    "H": "gp_hgw", "G": "gp_hgw", "Z": "gp_hgw",
    "S": "gp_sbf",
    "R": "gp_rbf", "A": "gp_rbf",
}

def print_help():
    print("Verwendung: python build_from_drawio.py [Optionen] [svg_zielordner]")
    print("Optionen:")
    print("  -h, --help     Zeigt diese Hilfe an.")
    print("  -c, --check    Prueft nur Gleisplan.drawio auf Fehler/Warnungen (schreibt keine Dateien).")
    print("Zielpfade:")
    print("  Ohne Pfad      Schreibt SVGs + gleisplan_dashboard.yaml ins aktuelle Verzeichnis (.).")
    print(r"  Mit ...\www\.. Schreibt SVGs in diesen Ordner und YAML oberhalb von \www\ (config\).")

def resolve_output_paths(target_arg):
    if not target_arg:
        return ".", os.path.join(".", "gleisplan_dashboard.yaml")
    svg_dir = os.path.normpath(target_arg)
    parts = svg_dir.split(os.sep)
    lower_parts = [p.lower() for p in parts]
    if "www" in lower_parts:
        idx = lower_parts.index("www")
        yaml_dir = os.sep.join(parts[:idx]) or "."
    else:
        yaml_dir = svg_dir
    return svg_dir, os.path.join(yaml_dir, "gleisplan_dashboard.yaml")

def main():
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print_help()
        return

    check_only = False
    target_arg = ""
    for a in args:
        if a in ("-c", "--check"):
            check_only = True
        elif not a.startswith("-"):
            target_arg = a

    if not os.path.exists(DRAWIO_FILE):
        print(f"[FEHLER] '{DRAWIO_FILE}' nicht gefunden.")
        return

    layers, all_cells = parse_drawio(DRAWIO_FILE)
    bhf_colors, sig_imgs, gp_frames, layer_elements, warnings = analyze_and_validate(layers, all_cells)

    print(f"Ebenen: {len(layers)} | BHF: {len(bhf_colors)} | FS={len(layer_elements['10'])}, "
          f"Links={len(layer_elements['11'])}, ZFs={len(layer_elements['13'])}, "
          f"Weichen={len(layer_elements['14'])}, Signale={len(layer_elements['15'])}, "
          f"Entkuppler={len(layer_elements['16'])}, Melder={len(layer_elements['17'])}")
    print()

    for w in warnings:
        print(f"  [WARNUNG] {w}")

    if check_only:
        print_done_banner(check_only=True, warning_count=len(warnings))
        return

    if not os.path.exists(SVG_INPUT_FILE):
        print(f"[FEHLER] '{SVG_INPUT_FILE}' nicht gefunden. Bitte zuerst in draw.io als SVG exportieren.")
        return

    svg_dir, yaml_path = resolve_output_paths(target_arg)
    created_files = build_all_outputs(layers, all_cells, bhf_colors, sig_imgs, gp_frames, svg_dir, yaml_path)
    print_done_banner(check_only=False, warning_count=len(warnings), file_count=len(created_files), out_path=svg_dir)

def strip_html(text):
    if not text:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()

def parse_style(style_str):
    res = {}
    for part in (style_str or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            res[k.strip()] = v.strip()
    return res

def extract_hex_color(val, fallback="#FFFFFF"):
    if not val or val == "none":
        return fallback
    m = re.search(r"#[0-9a-fA-F]{6}", val)
    return m.group(0).upper() if m else fallback

def get_rotation_deg(style_dict):
    if "rotation" in style_dict:
        try:
            return int(round(float(style_dict["rotation"]))) % 360
        except ValueError:
            pass
    d = style_dict.get("direction", "east")
    return {"east": 0, "south": 90, "west": 180, "north": 270}.get(d, 0)

def parse_drawio(filepath):
    mx_root = ET.parse(filepath).getroot().find(".//mxGraphModel/root")
    if mx_root is None:
        raise RuntimeError("Konnte <mxGraphModel><root> nicht finden.")

    layers, all_cells = {}, {}
    for elem in mx_root:
        if elem.tag == "mxCell" and elem.attrib.get("parent") == "0":
            cid = elem.attrib.get("id", "")
            if cid not in ("0", "1"):
                layers[cid] = elem.attrib.get("value", "").strip()

    for elem in mx_root:
        if elem.tag == "object":
            cid = elem.attrib.get("id", "")
            cell = elem.find("mxCell")
            if cell is None:
                continue
            attrs = dict(elem.attrib)
        elif elem.tag == "mxCell":
            cid = elem.attrib.get("id", "")
            cell = elem
            attrs = {"label": elem.attrib.get("value", "")}
        else:
            continue

        if cid in ("0", "1") or cid in layers:
            continue

        geom = cell.find("mxGeometry")
        x = float(geom.attrib.get("x", 0)) if geom is not None else 0.0
        y = float(geom.attrib.get("y", 0)) if geom is not None else 0.0
        w = float(geom.attrib.get("width", 0)) if geom is not None else 0.0
        h = float(geom.attrib.get("height", 0)) if geom is not None else 0.0
        points = [(float(p.attrib.get("x", 0)), float(p.attrib.get("y", 0)))
                  for p in (geom.findall(".//mxPoint") if geom is not None else [])]

        all_cells[cid] = {
            "id": cid, "parent": cell.attrib.get("parent", ""), "children": [],
            "label": strip_html(attrs.get("label", "")),
            "code": attrs.get("code", "").strip(),
            "bhf": attrs.get("bhf", "").strip(),
            "ebene_attr": (attrs.get("ebene") or attrs.get("Ebene") or "").strip(),
            "zustand": attrs.get("zustand", "").strip().lower(),
            "style": parse_style(cell.attrib.get("style", "")),
            "is_edge": cell.attrib.get("edge") == "1",
            "is_vertex": cell.attrib.get("vertex") == "1",
            "x": x, "y": y, "w": w, "h": h, "points": points,
        }

    for cid, cobj in all_cells.items():
        if cobj["parent"] in all_cells:
            all_cells[cobj["parent"]]["children"].append(cobj)
        visited, curr, lid = set(), cid, ""
        while curr and curr not in visited:
            visited.add(curr)
            if curr in layers:
                lid = curr
                break
            curr = all_cells.get(curr, {}).get("parent", "")
        cobj["layer_id"] = lid
        cobj["layer_name"] = layers.get(lid, "")
        m = re.match(r"^(\d{2})_", cobj["layer_name"])
        cobj["layer_num"] = m.group(1) if m else ""

    return layers, all_cells
# ==============================================================================
# TEIL 2 / 4: REGEL-VALIDIERUNG & CMD-WARNUNGSLISTE
# ==============================================================================
def extract_data_png(style_dict):
    img_val = style_dict.get("image", "")
    if "data:image/png," in img_val:
        b64 = img_val.split("data:image/png,", 1)[1].split(";", 1)[0]
        try:
            return base64.b64decode(b64)
        except Exception:
            return None
    return None

def is_top_level_in_layer(c, all_cells):
    p = all_cells.get(c["parent"])
    return p is None or p["layer_num"] != c["layer_num"]

def get_effective_code(c):
    """Liefert den code der Zelle oder (bei Weichen-Gruppen) aus dem opacity=0 Kind."""
    if c["code"]:
        return c["code"]
    for ch in c.get("children", []):
        if ch["code"]:
            return ch["code"]
    return c["label"]

def get_cell_center(c):
    if c["is_vertex"] and c["w"] != 0 and c["h"] != 0:
        return (c["x"] + c["w"] / 2.0, c["y"] + c["h"] / 2.0)
    if c["points"]:
        xs = [p[0] for p in c["points"]]
        ys = [p[1] for p in c["points"]]
        return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)
    return (c["x"], c["y"])

def snap_to_tf_center(x, y):
    """Stufe 1: Rastet einen Punkt exakt auf die Mitte seines 20x20-Tischfeldes ein."""
    tf_x = (int(x // TF_GRID_PT) * TF_GRID_PT) + TF_GRID_PT / 2.0
    tf_y = (int(y // TF_GRID_PT) * TF_GRID_PT) + TF_GRID_PT / 2.0
    return (tf_x, tf_y)

def analyze_and_validate(layers, all_cells):
    warnings, bhf_colors, sig_imgs, gp_frames = [], {}, {}, {}

    # 1) 99_Legende & 98_Gleisplan auslesen
    for c in all_cells.values():
        cx, cy = get_cell_center(c)
        if c["layer_num"] == "99":
            if c["ebene_attr"] == "03" and c["bhf"]:
                bhf_colors[c["bhf"]] = extract_hex_color(c["style"].get("fillColor"), "#FFFFFF")
            elif c["ebene_attr"] == "15" and c["zustand"] in ("an", "on", "aus", "off"):
                png_bytes = extract_data_png(c["style"])
                if png_bytes:
                    key = "on" if c["zustand"] in ("an", "on") else "off"
                    sig_imgs[key] = png_bytes
            elif is_top_level_in_layer(c, all_cells) and not c["ebene_attr"]:
                has_code = bool(c["code"] or any(ch["code"] for ch in c.get("children", [])))
                if has_code or (c["bhf"] and c["y"] > 150):
                    warnings.append(f"[99_Legende] {get_effective_code(c)} | ({cx:.0f}, {cy:.0f}) | Liegt ohne 'ebene' auf 99_Legende.")

        elif c["layer_num"] == "98" and c["is_vertex"]:
            name = get_effective_code(c)
            if name.startswith("gp_"):
                gp_frames[name] = (c["x"], c["y"], c["w"], c["h"])
            else:
                warnings.append(f"[98_Gleisplan] {name or '(unbenannt)'} | ({cx:.0f}, {cy:.0f}) | Code muss mit 'gp_' beginnen.")

    for req in ("gp_all", "gp_beb", "gp_hgw", "gp_sbf", "gp_rbf"):
        if req not in gp_frames:
            warnings.append(f"[98_Gleisplan] {req} | (0, 0) | Pflicht-Rahmen '{req}' fehlt.")

    for z_req in ("on", "off"):
        if z_req not in sig_imgs:
            warnings.append(f"[99_Legende] Signalmuster | (0, 0) | Vorlage mit ebene='15' und zustand='{'an' if z_req == 'on' else 'aus'}' fehlt.")

    # 2) Top-Level-Elemente pro Plan-Ebene sammeln
    layer_elements = {f"{i:02d}": [] for i in range(1, 21)}
    for c in all_cells.values():
        lnum = c["layer_num"]
        if lnum in layer_elements and is_top_level_in_layer(c, all_cells):
            layer_elements[lnum].append(c)

    # 3) Aktive 10er-Ebenen (10..17) pruefen
    expected_prefix = {
        "10": ("DF", "Fahrstrasse (Dmm / FS)"),
        "11": ("Q", "UGP-Link (Qbb)"),
        "13": ("GW", "Zonenfeld (Gb0 / Wb0)"),
        "14": ("W", "Weiche (Wba)"),
        "15": ("S", "Signal (Sba)"),
        "16": ("E", "Entkuppler (Eb0)"),
        "17": ("LRXI", "Melder (yb0)"),
    }

    seen_unique_codes = {}
    clickable_points = []

    for lnum, (prefixes, desc) in expected_prefix.items():
        items = layer_elements[lnum]
        size_counter = Counter()
        for c in items:
            cx, cy = get_cell_center(c)
            ident = get_effective_code(c)
            if not ident:
                warnings.append(f"[{c['layer_name']}] (ohne Code) | ({cx:.0f}, {cy:.0f}) | Objekt ohne code/label.")
                continue

            if len(ident) in (0, 1, 2) or ident[0] not in prefixes:
                warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | ID passt nicht zu {desc}.")

            if lnum != "10" and bhf_colors and len(ident) not in (0, 1) and ident[1] not in bhf_colors:
                warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | Unbekannter BHF '{ident[1]}' an 2. Stelle.")

            # Doppelte Codes pruefen (ausser 10_Fahrstrasse & 11_GP_Link, die geteilt/doppelt sein duerfen)
            if lnum in ("13", "14", "15", "16", "17"):
                key = (lnum, ident)
                if key in seen_unique_codes:
                    px, py = seen_unique_codes[key]
                    warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | Doppelter Code (bereits bei ({px:.0f}, {py:.0f})).")
                else:
                    seen_unique_codes[key] = (cx, cy)

            # Klickbare Elemente fuer TF-Kollisionspruefung sammeln
            if lnum in ("11", "14", "15", "16"):
                tf_x, tf_y = snap_to_tf_center(cx, cy)
                clickable_points.append((c["layer_name"], ident, tf_x, tf_y))

            if c["is_vertex"] and c["w"] != 0 and c["h"] != 0 and "group" not in c["style"]:
                size_counter[(round(min(c["w"], c["h"]), 1), round(max(c["w"], c["h"]), 1))] += 1
            elif c["is_edge"]:
                size_counter[("edge", c["style"].get("strokeWidth", "?"))] += 1

        if len(size_counter) not in (0, 1):
            dominant, _ = size_counter.most_common(1)[0]
            for c in items:
                if "group" in c["style"]:
                    continue
                cx, cy = get_cell_center(c)
                ident = get_effective_code(c) or "(unbenannt)"
                sig = (round(min(c["w"], c["h"]), 1), round(max(c["w"], c["h"]), 1)) if c["is_vertex"] else ("edge", c["style"].get("strokeWidth", "?"))
                if sig != dominant:
                    warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | Abweichendes Mass {sig} (Hauptmass: {dominant}).")

    # 4) Systemische 20x20 TF-Kollisionspruefung (max. 1 klickbares Element pro TF)
    for i in range(len(clickable_points)):
        l1, id1, x1, y1 = clickable_points[i]
        for j in range(i + 1, len(clickable_points)):
            l2, id2, x2, y2 = clickable_points[j]
            if abs(x1 - x2) < 12.0 and abs(y1 - y2) < 12.0:
                warnings.append(f"[{l1} / {l2}] {id1} & {id2} | ({x1:.0f}, {y1:.0f}) | Kollision: Zwei klickbare Elemente im selben 20x20 TF.")

    # 5) 0er-Ebenen auf verirrte Objekte & ungueltige bhf pruefen
    for c in layer_elements["01"]:
        if c["is_edge"]:
            cx, cy = get_cell_center(c)
            warnings.append(f"[{c['layer_name']}] (Linie) | ({cx:.0f}, {cy:.0f}) | Verbindungslinie auf 01_Tischfeld entfernen.")

    for lnum in ("02", "03"):
        for c in layer_elements[lnum]:
            cx, cy = get_cell_center(c)
            if c.get("style", {}).get("opacity") == "0":
                warnings.append(f"[{c['layer_name']}] (opacity=0) | ({cx:.0f}, {cy:.0f}) | Unsichtbare Hilfsflaeche auf {c['layer_name']} loeschen.")
            elif lnum == "03" and get_effective_code(c) and not c["label"]:
                warnings.append(f"[{c['layer_name']}] {get_effective_code(c)} | ({cx:.0f}, {cy:.0f}) | Aktiver Code auf 03_Beschriftung.")

    for lnum in ("04", "05", "06", "07"):
        for c in layer_elements[lnum]:
            cx, cy = get_cell_center(c)
            if c["code"]:
                warnings.append(f"[{c['layer_name']}] {c['code']} | ({cx:.0f}, {cy:.0f}) | Aktives Objekt liegt auf Bezeichner-Ebene.")
            elif not c["bhf"] or (bhf_colors and c["bhf"] not in bhf_colors):
                warnings.append(f"[{c['layer_name']}] {c['label'] or '(leer)'} | ({cx:.0f}, {cy:.0f}) | Ungueltiges bhf='{c['bhf']}'.")

    return bhf_colors, sig_imgs, gp_frames, layer_elements, warnings
# ==============================================================================
# TEIL 3 / 4: SIGNAL-PNG-DREHUNG & SVG-BEARBEITUNG
# ==============================================================================
def get_svg_namespaces():
    svg_ns = ET.parse(SVG_INPUT_FILE).getroot().tag.split("}")[0].lstrip("{")
    xlink_ns = svg_ns.replace("2000/svg", "1999/xlink")
    ET.register_namespace("", svg_ns)
    ET.register_namespace("xlink", xlink_ns)
    return svg_ns, xlink_ns

def set_svg_prop(elem, prop, val):
    elem.set(prop, val)
    st = elem.get("style", "")
    if st:
        st_new = re.sub(rf"(^|;)\s*{prop}\s*:[^;]*", rf"\1 {prop}: {val}", st)
        if f"{prop}:" not in st_new:
            st_new = st_new.rstrip(";") + f"; {prop}: {val};"
        elem.set("style", st_new.strip())

def write_clean_svg(v_root, out_path, xlink_ns):
    v_root.attrib.pop("content", None)
    raw = ET.tostring(v_root, encoding="unicode")
    raw = re.sub(r'xmlns:xlink="[^"]*"', f'xmlns:xlink="{xlink_ns}"', raw)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n' + raw)

def export_rotated_signals(sig_imgs, used_angles, svg_dir):
    """Entpackt sig_an / sig_aus PNGs aus 99_Legende und dreht sie verlustfrei in RGBA."""
    created = []
    if not sig_imgs or not used_angles:
        return created
    from io import BytesIO
    for state_key in ("on", "off"):
        raw_png = sig_imgs.get(state_key)
        if not raw_png:
            continue
        prefix = "sig_gruen" if state_key == "on" else "sig_rot"
        for deg in sorted(used_angles):
            out_name = f"{prefix}_{deg}.png"
            out_path = os.path.join(svg_dir, out_name)
            if HAS_PIL:
                img = Image.open(BytesIO(raw_png)).convert("RGBA")
                if deg != 0:
                    img = img.rotate(-deg, expand=True)
                img.save(out_path, format="PNG")
            else:
                with open(out_path, "wb") as f:
                    f.write(raw_png)
            created.append(out_path)
    return created

def export_hw_state_pngs(bhf_colors, svg_dir):
    """Erzeugt PNG-Overlays fuer Entkuppler (#575D5E) & Melder (mit klarem Kontrast)."""
    created = []
    if not HAS_PIL:
        return created
    from PIL import ImageDraw

    # 1) Entkuppler (aus = #575D5E mit schwarzem Rand, an = leuchtend gelb)
    for name, fill_col in (("entk_aus.png", (255, 255, 255, 255)), ("entk_an.png", (255, 214, 0, 255))):
        p = os.path.join(svg_dir, name)
        img = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle([(4, 15), (36, 25)], fill=fill_col, outline=(10, 10, 10, 255), width=2)
        img.save(p, format="PNG")
        created.append(p)

    # 2) Melderpunkte pro BHF-Farbe
    for bhf, hex_col in bhf_colors.items():
        h = hex_col.lstrip("#")
        rgb = tuple(int(h[i:i+2], 16) for i in (0, 2, 4)) + (255,)
        p = os.path.join(svg_dir, f"melder_{bhf.lower()}.png")
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([(3, 3), (29, 29)], fill=rgb, outline=(10, 10, 10, 255), width=2)
        img.save(p, format="PNG")
        created.append(p)

    return created

def get_element_bbox(c):
    if c["is_vertex"] and c["w"] != 0 and c["h"] != 0:
        return (c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"])
    if c["points"]:
        xs = [p[0] for p in c["points"]]
        ys = [p[1] for p in c["points"]]
        return (min(xs), min(ys), max(xs), max(ys))
    return (c["x"], c["y"], c["x"], c["y"])

def collect_descendant_ids(c):
    ids = {c["id"]}
    for ch in c.get("children", []):
        ids.update(collect_descendant_ids(ch))
    return ids

def build_zonenfeld_svg_group(c, bhf_colors, svg_ns):
    zid = get_effective_code(c)
    x, y, w, h = c["x"], c["y"], c["w"], c["h"]
    rot_deg = get_rotation_deg(c["style"])

    is_vertical = (h != w and min(w, h) == w) or (rot_deg in (90, 270))
    cx, cy = x + w / 2.0, y + h / 2.0
    uw, uh = max(w, h), min(w, h)
    ux, uy = cx - uw / 2.0, cy - uh / 2.0

    g = ET.Element(f"{{{svg_ns}}}g")
    if is_vertical:
        g.set("transform", f"rotate(-90 {cx:.2f} {cy:.2f})")

    bhf_code = zid[1] if len(zid) not in (0, 1) else ""
    bez_fill = bhf_colors.get(bhf_code, "#E0E0E0")
    bez_text = zid[2:] if len(zid) not in (0, 1, 2) else zid

    bez_w = uh
    txt_w = max(4.0, uw - bez_w)
    font_sz = f"{uh * 0.72:.1f}"

    ET.SubElement(g, f"{{{svg_ns}}}rect", {
        "x": f"{ux:.2f}", "y": f"{uy:.2f}", "width": f"{bez_w:.2f}", "height": f"{uh:.2f}",
        "fill": bez_fill, "stroke": "#0A0A0A", "stroke-width": "0.3",
    })
    t = ET.SubElement(g, f"{{{svg_ns}}}text", {
        "x": f"{ux + bez_w / 2:.2f}", "y": f"{uy + uh / 2 + uh * 0.25:.2f}",
        "font-family": "Arial, Helvetica, sans-serif", "font-size": font_sz, "font-weight": "bold",
        "fill": "#0A0A0A", "text-anchor": "middle",
    })
    t.text = bez_text

    ET.SubElement(g, f"{{{svg_ns}}}rect", {
        "x": f"{ux + bez_w:.2f}", "y": f"{uy:.2f}", "width": f"{txt_w:.2f}", "height": f"{uh:.2f}",
        "fill": "#FFFFFF", "stroke": "#0A0A0A", "stroke-width": "0.3",
    })
    return g
# ==============================================================================
# TEIL 4A / 4: HOME ASSISTANT YAML-BUILDER
# ==============================================================================
def build_yaml_header():
    return [
        "kiosk_mode:",
        "  entity_settings:",
        "    - entity:",
        "        input_boolean.kiosk_mode: 'on'",
        "      hide_header: true",
        "      hide_sidebar: true",
        "",
        "button_card_templates:",
        "  zf_tpl:",
        "    show_icon: false",
        "    show_name: false",
        "    show_state: false",
        "    show_label: true",
        "    triggers_update:",
        "      - input_select.gleisplan_modus",
        "    tap_action: { action: none }",
        "    label: >-",
        "      [[[",
        "        const mod = states['input_select.gleisplan_modus'] ? states['input_select.gleisplan_modus'].state : 'Live';",
        "        if (mod === 'Check_ID') return entity && entity.attributes && entity.attributes.friendly_name ? entity.attributes.friendly_name : '';",
        "        return entity && entity.attributes && entity.attributes.anzeige ? entity.attributes.anzeige : (entity ? entity.state : '');",
        "      ]]]",
        "    styles:",
        "      grid: [ grid-template-areas: '\"l\"', grid-template-columns: 1fr, grid-template-rows: 1fr, width: 100%, height: 100% ]",
        "      card: [ background: 'rgba(255,255,255,0.01)', box-shadow: none, box-sizing: border-box, padding: '0 0 0 20%', margin: 0, width: 100%, height: 100%, min-width: 100%, min-height: 100%, cursor: pointer ]",
        "      label: [ font-size: 0.88vw, line-height: 1, font-weight: bold, color: '#0A0A0A', font-family: 'Consolas, monospace', padding: 0, margin: 0, align-self: center, justify-self: center ]",
        "  schalt_tpl:",
        "    show_icon: false",
        "    show_name: false",
        "    show_state: false",
        "    styles:",
        "      card: [ background: 'rgba(255,255,255,0.005)', box-shadow: none, padding: 0, width: 100%, height: 100%, cursor: pointer ]",
        "      ripple: [ color: '#FF9800' ]",
        "",
        "title: Gleisplan",
        "views:",
    ]

def build_view_yaml(gp_name, gp_title, version_ts, overlay_elements):
    slug_map = {"B": "gbf", "G": "gbf", "H": "hbf", "Z": "zeb", "S": "sbf", "R": "rbf", "A": "rbf"}
    lines = [
        f"  - title: {gp_title}",
        f"    path: {gp_name}",
        "    panel: true",
        "    cards:",
        "      - type: picture-elements",
        f"        image: /local/Gleise/{gp_name}.svg?v={version_ts}",
        "        elements:",
        "          - type: state-icon",
        "            title: Gleisplan-Modus",
        "            entity: input_select.gleisplan_modus",
        "            style: { left: 1.0%, top: 2.0%, --mdc-icon-size: 1.5vw }",
        "            tap_action: { action: call-service, service: input_select.select_next, target: { entity_id: input_select.gleisplan_modus } }",
        "          - type: state-icon",
        "            title: Kiosk-Mode",
        "            entity: input_boolean.kiosk_mode",
        "            style: { left: 98.0%, top: 3.5%, --mdc-icon-size: 1.5vw }",
        "            tap_action: { action: toggle }",
    ]

    n_kette = len(ZUGLAUF_KETTE)
    for ov in overlay_elements:
        if ov["type"] == "link":
            ziel_path = BHF_ZU_UGP.get(ov["ziel"], "gp_all")
            lines.extend([
                "          - type: icon",
                "            icon: mdi:arrow-right-bold-circle-outline",
                f"            title: {ov['id']}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['tw']:.2f}%, height: {ov['th']:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: navigate, navigation_path: /gleisplan-svg/{ziel_path} }}",
            ])
            if not ov["is_all"] and ov["start"] in ZUGLAUF_KETTE and ov["ziel"] in ZUGLAUF_KETTE:
                i_s = ZUGLAUF_KETTE.index(ov["start"])
                i_z = ZUGLAUF_KETTE.index(ov["ziel"])
                step = 1 if i_z > i_s else -1
                idx_2 = i_s + 2 * step
                if 0 <= idx_2 < n_kette:
                    p2 = BHF_ZU_UGP[ZUGLAUF_KETTE[idx_2]]
                    idx_3 = i_s + 3 * step
                    p3 = BHF_ZU_UGP[ZUGLAUF_KETTE[idx_3]] if 0 <= idx_3 < n_kette else p2
                    lines.append(f"            hold_action: {{ action: navigate, navigation_path: /gleisplan-svg/{p2} }}")
                    lines.append(f"            double_tap_action: {{ action: navigate, navigation_path: /gleisplan-svg/{p3} }}")

        elif ov["type"] == "zf":
            rot_css = ", transform: 'translate(-50%, -50%) rotate(-90deg)'" if ov.get("vertical") else ""
            zid_up = ov["id"].upper()
            hit_w = ov.get("hit_w_pct", ov["w_pct"])
            hit_h = ov.get("hit_h_pct", ov["h_pct"])
            lines.extend([
                "          - type: custom:button-card",
                "            template: zf_tpl",
                f"            entity: sensor.zone_{ov['id'].lower()}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none{rot_css} }}",
                "          - type: icon",
                "            icon: mdi:gesture-tap",
                f"            title: {zid_up}",
                f"            entity: sensor.zone_{ov['id'].lower()}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {hit_w:.2f}%, height: {hit_h:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: call-service, service: script.fl_zone_action, service_data: {{ zone: '{zid_up}', modus: 'tap' }} }}",
                f"            hold_action: {{ action: call-service, service: script.fl_zone_action, service_data: {{ zone: '{zid_up}', modus: 'hold' }} }}",
            ])

        elif ov["type"] == "melder":
            slug = slug_map.get(ov["id"][1:2], "gbf")
            bhf_low = ov["id"][1:2].lower()
            ent_id = f"number.gleise_{slug}_melder_{ov['id'].lower()}"
            lines.extend([
                "          - type: image",
                f"            entity: {ent_id}",
                f"            image: /local/Gleise/melder_{bhf_low}.png?v={version_ts}",
                "            state_filter:",
                "              unavailable: grayscale(100%) brightness(55%)",
                "              unknown: grayscale(100%) brightness(55%)",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none }}",
            ])

        elif ov["type"] in ("signal", "weiche", "entkuppler"):
            slug = slug_map.get(ov["id"][1:2], "gbf")
            ent_id = f"switch.gleise_{slug}_{ov['id'].lower()}"

            if ov["type"] == "signal":
                deg = ov["rot"]
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/sig_rot_{deg}.png?v={version_ts}",
                    "            state_image:",
                    f"              'off': /local/Gleise/sig_rot_{deg}.png?v={version_ts}",
                    f"              'on': /local/Gleise/sig_gruen_{deg}.png?v={version_ts}",
                    "            state_filter:",
                    "              unavailable: grayscale(100%) brightness(55%)",
                    "              unknown: grayscale(100%) brightness(55%)",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none }}",
                ])

            elif ov["type"] == "entkuppler":
                rot_css = f", transform: 'translate(-50%, -50%) rotate({ov['rot']}deg)'" if ov.get("rot") else ""
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/entk_aus.png?v={version_ts}",
                    "            state_image:",
                    f"              'off': /local/Gleise/entk_aus.png?v={version_ts}",
                    f"              'on': /local/Gleise/entk_an.png?v={version_ts}",
                    "            state_filter:",
                    "              unavailable: grayscale(100%) brightness(55%)",
                    "              unknown: grayscale(100%) brightness(55%)",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none{rot_css} }}",
                ])

            elif ov["type"] == "weiche":
                wid = ov["id"].lower()
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/weiche_{wid}_off.svg?v={version_ts}",
                    "            state_image:",
                    f"              'off': /local/Gleise/weiche_{wid}_off.svg?v={version_ts}",
                    f"              'on': /local/Gleise/weiche_{wid}_on.svg?v={version_ts}",
                    "            state_filter:",
                    "              'on': none",
                    "              'off': none",
                    "              unavailable: grayscale(100%) brightness(55%)",
                    "              unknown: grayscale(100%) brightness(55%)",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none }}",
                ])

            b_left = ov.get("btn_left", ov["left"])
            b_top = ov.get("btn_top", ov["top"])
            lines.extend([
                "          - type: icon",
                "            icon: mdi:gesture-tap",
                f"            title: {ov['id']}",
                f"            entity: {ent_id}",
                f"            style: {{ left: {b_left:.2f}%, top: {b_top:.2f}%, width: {ov['tw']:.2f}%, height: {ov['th']:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: call-service, service: script.gleisplan_action, service_data: {{ code: '{ov['id'].upper()}', action: 'toggle' }} }}",
            ])
    return lines

# ==============================================================================
# TEIL 4B / 4: SVG/YAML-EXPORT-LOOP & SCHLUSS-KLAMMER
# ==============================================================================
def export_single_weiche_svgs(c, dx, dy, svg_ns, xlink_ns, svg_dir):
    """Erzeugt weiche_<id>_on.svg (Abzweig = draw.io Original) und weiche_<id>_off.svg (Gerade = Farben getauscht)."""
    ident = get_effective_code(c).lower()
    x1, y1, x2, y2 = get_element_bbox(c)
    w, h = max(4.0, x2 - x1), max(4.0, y2 - y1)
    vx, vy = x1 + dx, y1 + dy

    created = []
    for state_name in ("off", "on"):
        w_tree = ET.parse(SVG_INPUT_FILE)
        w_root = w_tree.getroot()
        w_root.set("viewBox", f"{vx:.2f} {vy:.2f} {w:.2f} {h:.2f}")
        w_root.set("width", f"{w:.2f}pt")
        w_root.set("height", f"{h:.2f}pt")
        w_root.set("style", "background-color: transparent;")

        keep_ids = collect_descendant_ids(c)
        parent_map = {child: parent for parent in w_root.iter() for child in parent}
        for g in list(w_root.findall(f".//{{{svg_ns}}}g[@data-cell-id]")):
            if g.attrib["data-cell-id"] in keep_ids:
                curr = parent_map.get(g)
                while curr is not None:
                    if "data-cell-id" in curr.attrib:
                        keep_ids.add(curr.attrib["data-cell-id"])
                    curr = parent_map.get(curr)

        for g in list(w_root.findall(f".//{{{svg_ns}}}g[@data-cell-id]")):
            cid = g.attrib["data-cell-id"]
            if cid not in keep_ids and parent_map.get(g) is not None:
                parent_map[g].remove(g)
                continue
            if state_name == "off" and cid in keep_ids:
                for shp in [g] + list(g.iter()):
                    cur_fill = extract_hex_color(shp.get("fill") or "", "")
                    if not cur_fill:
                        m = re.search(r"fill\s*:\s*(#[0-9a-fA-F]{6})", shp.get("style", ""))
                        cur_fill = m.group(1).upper() if m else ""
                    if cur_fill == WEICHE_AKTIV_FARBE:
                        set_svg_prop(shp, "fill", WEICHE_RUHE_FARBE)
                    elif cur_fill == WEICHE_RUHE_FARBE:
                        set_svg_prop(shp, "fill", WEICHE_AKTIV_FARBE)

        out_path = os.path.join(svg_dir, f"weiche_{ident}_{state_name}.svg")
        write_clean_svg(w_root, out_path, xlink_ns)
        created.append(out_path)
    return created

def build_all_outputs(layers, all_cells, bhf_colors, sig_imgs, gp_frames, svg_dir, yaml_path):
    os.makedirs(svg_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(yaml_path)), exist_ok=True)

    svg_ns, xlink_ns = get_svg_namespaces()
    svg_root = ET.parse(SVG_INPUT_FILE).getroot()
    svg_groups = {g.attrib["data-cell-id"]: g for g in svg_root.findall(f".//{{{svg_ns}}}g[@data-cell-id]")}

    dx = dy = 0.0
    for cid, c in all_cells.items():
        if c["layer_num"] == "01" and c["is_vertex"] and cid in svg_groups:
            rect = svg_groups[cid].find(f".//{{{svg_ns}}}rect")
            if rect is not None and "x" in rect.attrib and "y" in rect.attrib:
                dx = float(rect.attrib["x"]) - c["x"]
                dy = float(rect.attrib["y"]) - c["y"]
                break

    ugp_keys = [k for k in ("gp_beb", "gp_hgw", "gp_sbf", "gp_rbf") if k in gp_frames]
    ugp_target_h = max((gp_frames[k][3] for k in ugp_keys), default=200.0)
    ugp_target_w = max(max((gp_frames[k][2] for k in ugp_keys), default=440.0), ugp_target_h * TARGET_RATIO_UGP)

    version_ts = int(time.time())
    yaml_lines = build_yaml_header()
    gp_titles = {"gp_all": "All", "gp_beb": "BEb", "gp_hgw": "HBf", "gp_sbf": "SBf", "gp_rbf": "RBf"}
    ordered_gps = [k for k in ("gp_all", "gp_beb", "gp_hgw", "gp_sbf", "gp_rbf") if k in gp_frames]

    created_files = []
    used_signal_angles = set()
    exported_weichen = set()

    weiche_sub_ids = set()
    for c in all_cells.values():
        if c["layer_num"] == "14" and is_top_level_in_layer(c, all_cells):
            weiche_sub_ids.update(collect_descendant_ids(c))

    for gp_name in ordered_gps:
        fx, fy, fw, fh = gp_frames[gp_name]
        target_h = fh if gp_name == "gp_all" else ugp_target_h
        target_w = fw if gp_name == "gp_all" else ugp_target_w

        pad_x, pad_y = (target_w - fw) / 2.0, (target_h - fh) / 2.0
        vx, vy = fx - pad_x + dx, fy - pad_y + dy

        view_tree = ET.parse(SVG_INPUT_FILE)
        v_root = view_tree.getroot()
        v_root.set("viewBox", f"{vx:.2f} {vy:.2f} {target_w:.2f} {target_h:.2f}")
        v_root.set("width", f"{target_w:.2f}pt")
        v_root.set("height", f"{target_h:.2f}pt")
        v_root.set("style", "background-color: transparent;")

        parent_map = {child: parent for parent in v_root.iter() for child in parent}
        overlay_elements = []
        tw_pct = (TOUCH_SIZE_PT / target_w) * 100.0
        th_pct = (TOUCH_SIZE_PT / target_h) * 100.0

        for g in list(v_root.findall(f".//{{{svg_ns}}}g[@data-cell-id]")):
            cid = g.attrib["data-cell-id"]
            c = all_cells.get(cid)
            if not c:
                continue

            lnum = c["layer_num"]
            check_c = all_cells[c["parent"]] if (cid in weiche_sub_ids and not is_top_level_in_layer(c, all_cells)) else c
            x1, y1, x2, y2 = get_element_bbox(check_c)
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            in_frame = (min(fx, cx) == fx) and (max(cx, fx + fw) == fx + fw) and (min(fy, cy) == fy) and (max(cy, fy + fh) == fy + fh)

            if lnum.startswith("9") or lnum == "10" or not in_frame:
                if parent_map.get(g) is not None:
                    parent_map[g].remove(g)
                continue

            ident = get_effective_code(c)
            left_pct = ((cx - (fx - pad_x)) / target_w) * 100.0
            top_pct = ((cy - (fy - pad_y)) / target_h) * 100.0

            tf_x, tf_y = snap_to_tf_center(cx, cy)
            tf_left_pct = ((tf_x - (fx - pad_x)) / target_w) * 100.0
            tf_top_pct = ((tf_y - (fy - pad_y)) / target_h) * 100.0

            if lnum == "07":
                for rect in g.findall(f".//{{{svg_ns}}}rect"):
                    set_svg_prop(rect, "fill", "none")
                    set_svg_prop(rect, "stroke", "none")

            elif lnum in ("04", "05", "06") and c["bhf"] in bhf_colors:
                for rect in g.findall(f".//{{{svg_ns}}}rect"):
                    set_svg_prop(rect, "fill", bhf_colors[c["bhf"]])

            elif lnum == "11" and len(ident) not in (0, 1, 2):
                is_incoming = (gp_name != "gp_all" and BHF_ZU_UGP.get(ident[1]) == gp_name)
                farb_bhf = ident[2] if is_incoming else ident[1]
                nav_start = ident[1] if is_incoming else ident[2]
                for shp in g.findall(f".//{{{svg_ns}}}path") + g.findall(f".//{{{svg_ns}}}polygon"):
                    set_svg_prop(shp, "fill", bhf_colors.get(farb_bhf, "#FFFFFF"))
                overlay_elements.append({"type": "link", "id": ident, "ziel": farb_bhf, "start": nav_start, "is_all": gp_name == "gp_all", "left": tf_left_pct, "top": tf_top_pct, "tw": tw_pct, "th": th_pct})

            elif lnum == "13" and ident:
                zf_svg = build_zonenfeld_svg_group(c, bhf_colors, svg_ns)
                zf_svg.set("transform", f"translate({dx:.2f},{dy:.2f}) {zf_svg.get('transform', '')}".strip())
                for child in list(g):
                    g.remove(child)
                g.append(zf_svg)

                rot_deg = get_rotation_deg(c["style"])
                is_vert = (c["h"] != c["w"] and min(c["w"], c["h"]) == c["w"]) or (rot_deg in (90, 270))
                uw, uh = max(c["w"], c["h"]), min(c["w"], c["h"])
                hit_w_pt = uh if is_vert else uw
                hit_h_pt = uw if is_vert else uh
                overlay_elements.append({
                    "type": "zf", "id": ident, "vertical": is_vert,
                    "left": left_pct,
                    "top": top_pct,
                    "w_pct": (uw / target_w) * 100.0,
                    "h_pct": (uh / target_h) * 100.0,
                    "hit_w_pct": (hit_w_pt / target_w) * 100.0,
                    "hit_h_pct": (hit_h_pt / target_h) * 100.0,
                })

            elif lnum == "14" or cid in weiche_sub_ids:
                for child in list(g):
                    g.remove(child)
                if is_top_level_in_layer(c, all_cells) and ident:
                    if ident not in exported_weichen:
                        created_files.extend(export_single_weiche_svgs(c, dx, dy, svg_ns, xlink_ns, svg_dir))
                        exported_weichen.add(ident)
                    overlay_elements.append({
                        "type": "weiche", "id": ident,
                        "left": left_pct, "top": top_pct,
                        "btn_left": tf_left_pct, "btn_top": tf_top_pct,
                        "w_pct": ((x2 - x1) / target_w) * 100.0,
                        "h_pct": ((y2 - y1) / target_h) * 100.0,
                        "tw": tw_pct, "th": th_pct,
                    })

            elif lnum == "15":
                for child in list(g):
                    g.remove(child)
                if ident:
                    deg = get_rotation_deg(c["style"])
                    used_signal_angles.add(deg)
                    eff_w = c["h"] if deg in (90, 270) else c["w"]
                    eff_h = c["w"] if deg in (90, 270) else c["h"]
                    overlay_elements.append({
                        "type": "signal", "id": ident, "rot": deg,
                        "left": left_pct, "top": top_pct,
                        "btn_left": tf_left_pct, "btn_top": tf_top_pct,
                        "w_pct": (eff_w / target_w) * 100.0,
                        "h_pct": (eff_h / target_h) * 100.0,
                        "tw": tw_pct, "th": th_pct,
                    })

            elif lnum == "16":
                for child in list(g):
                    g.remove(child)
                if ident:
                    deg = get_rotation_deg(c["style"])
                    overlay_elements.append({
                        "type": "entkuppler", "id": ident, "rot": deg,
                        "left": left_pct, "top": top_pct,
                        "btn_left": tf_left_pct, "btn_top": tf_top_pct,
                        "w_pct": (16.0 / target_w) * 100.0,
                        "h_pct": (16.0 / target_h) * 100.0,
                        "tw": tw_pct, "th": th_pct,
                    })

            elif lnum == "17" and len(ident) not in (0, 1):
                for child in list(g):
                    g.remove(child)
                overlay_elements.append({
                    "type": "melder", "id": ident,
                    "left": left_pct, "top": top_pct,
                    "w_pct": (max(6.0, x2 - x1) / target_w) * 100.0,
                    "h_pct": (max(6.0, y2 - y1) / target_h) * 100.0,
                })

        out_svg = os.path.join(svg_dir, f"{gp_name}.svg")
        write_clean_svg(v_root, out_svg, xlink_ns)
        created_files.append(out_svg)
        yaml_lines.extend(build_view_yaml(gp_name, gp_titles[gp_name], version_ts, overlay_elements))

    created_files.extend(export_rotated_signals(sig_imgs, used_signal_angles, svg_dir))
    created_files.extend(export_hw_state_pngs(bhf_colors, svg_dir))

    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write("\n".join(yaml_lines) + "\n")
    created_files.append(yaml_path)
    return created_files

def print_done_banner(check_only=False, warning_count=0, file_count=0, out_path="."):
    print()
    if check_only:
        if warning_count == 0:
            print("CHECK OK: 0 Warnungen gefunden.")
        else:
            print(f"CHECK FERTIG: {warning_count} Warnung(en) gefunden.")
    else:
        print(f"OK ({warning_count} Warnungen): {file_count} Dateien in {os.path.abspath(out_path)} erzeugt")

if __name__ == "__main__":
    main()
