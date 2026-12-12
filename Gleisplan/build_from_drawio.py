# ==============================================================================
# Gleisplan Generator (draw.io -> Home Assistant SVG, Signal-PNGs & YAML)
# Aufgaben: Validiert Gleisplan.drawio, baut bereinigte GP-SVGs, dreht
#           Signalbilder (0/90/180/270 Grad) und erzeugt gleisplan_dashboard.yaml.
# Aufruf  : python build_from_drawio.py [--check] [--help] [svg_zielordner]
# Struktur:
#   TEIL 1    : Header, CLI-Argumente, main() & stabiler draw.io-Parser
#   TEIL 2    : Regel-Validierung & CMD-Warnungsliste ([Ebene] Code | (x,y) | ToDo)
#   TEIL 3    : Signal-PNG-Extraktion/Drehung & SVG-Bearbeitung
#   TEIL 4A   : Home Assistant YAML-Builder
#   TEIL 4B   : SVG/YAML-Export-Loop & Schluss-Klammer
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
WEICHE_PAD_PT = 2.0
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
    if m:
        return m.group(0).upper()
    m_rgb = re.search(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", val, re.I)
    if m_rgb:
        r, g, b = int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
        return f"#{r:02X}{g:02X}{b:02X}"
    return fallback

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
    if "base64," in img_val:
        return base64.b64decode(img_val.split("base64,", 1)[1])
    return b""

def is_top_level_in_layer(cobj, all_cells):
    p = all_cells.get(cobj["parent"])
    return not p or p["layer_id"] != cobj["layer_id"]

def get_effective_code(cobj):
    if cobj["code"]:
        return cobj["code"]
    for ch in cobj["children"]:
        if ch["code"]:
            return ch["code"]
    if cobj["layer_num"] == "13" and cobj["label"]:
        return cobj["label"]
    return ""

def get_element_bbox(cobj):
    xs, ys = [], []
    def collect(c, ox=0.0, oy=0.0):
        ax, ay = ox + c["x"], oy + c["y"]
        if c["is_edge"] and c["points"]:
            for px, py in c["points"]:
                xs.append(ox + px)
                ys.append(oy + py)
        elif c["w"] > 0 or c["h"] > 0:
            xs.extend([ax, ax + c["w"]])
            ys.extend([ay, ay + c["h"]])
        for ch in c["children"]:
            collect(ch, ax, ay)
    collect(cobj)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (cobj["x"], cobj["y"], cobj["x"], cobj["y"])

def snap_to_tf_center(cx, cy):
    tx = int(cx // TF_GRID_PT) * TF_GRID_PT + (TF_GRID_PT / 2.0)
    ty = int(cy // TF_GRID_PT) * TF_GRID_PT + (TF_GRID_PT / 2.0)
    return tx, ty

def collect_descendant_ids(cobj):
    ids = {cobj["id"]}
    for ch in cobj["children"]:
        ids.update(collect_descendant_ids(ch))
    return ids

def analyze_and_validate(layers, all_cells):
    bhf_colors = {}
    sig_imgs = {"aus": b"", "an": b""}
    gp_frames = {}
    layer_elements = {k: [] for k in ("10", "11", "13", "14", "15", "16", "17")}
    warnings = []

    for c in all_cells.values():
        if c["layer_num"] == "99":
            if c["ebene_attr"] == "03" and c["bhf"]:
                bhf_colors[c["bhf"]] = extract_hex_color(c["style"].get("fillColor", "#FFFFFF"))
            elif c["ebene_attr"] == "15" and c["zustand"] in ("aus", "an"):
                png_bytes = extract_data_png(c["style"])
                if png_bytes:
                    sig_imgs[c["zustand"]] = png_bytes
        elif c["layer_num"] == "98" and c["code"].startswith("gp_"):
            gp_frames[c["code"]] = (c["x"], c["y"], c["w"], c["h"])

    for c in all_cells.values():
        lnum = c["layer_num"]
        if lnum in layer_elements and is_top_level_in_layer(c, all_cells):
            layer_elements[lnum].append(c)

    expected_prefix = {
        "10": ("DF", "Fahrstrasse (Dmm / FS)"),
        "11": ("Q", "UGP-Link (Qbb)"),
        "13": ("GW", "Zonenfeld (Gb0 / Wb0)"),
        "14": ("WX", "Weiche (Wba / DKW-Partner Xba)"),
        "15": ("S", "Signal (Sba)"),
        "16": ("E", "Entkuppler (Eb0)"),
        "17": ("LRXI", "Melder (yb0)"),
    }

    seen_unique_codes = {}
    touch_slots = {}

    for lnum, (prefixes, desc) in expected_prefix.items():
        for c in layer_elements[lnum]:
            x1, y1, x2, y2 = get_element_bbox(c)
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            ident = get_effective_code(c)

            if not ident:
                warnings.append(f"[{c['layer_name']}] (ohne Code) | ({cx:.0f}, {cy:.0f}) | Code-Attribut ergaenzen ({desc}).")
                continue

            if ident[0] not in prefixes:
                warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | Falscher Prefix '{ident[0]}' (erwartet {prefixes}) oder falsche Ebene.")

            if lnum in ("13", "14", "15", "16", "17"):
                key = (lnum, ident)
                if key in seen_unique_codes:
                    ox, oy = seen_unique_codes[key]
                    warnings.append(f"[{c['layer_name']}] {ident} | ({cx:.0f}, {cy:.0f}) | Doppelter Code auf Ebene (bereits bei ({ox:.0f}, {oy:.0f})).")
                else:
                    seen_unique_codes[key] = (cx, cy)

            if lnum in ("11", "14", "15", "16"):
                tf_key = snap_to_tf_center(cx, cy)
                touch_slots.setdefault(tf_key, []).append((c["layer_name"], ident))

    for (lnum, ident), (cx, cy) in seen_unique_codes.items():
        if lnum == "14" and ident.startswith("X"):
            partner_w = "W" + ident[1:]
            if ("14", partner_w) not in seen_unique_codes:
                warnings.append(f"[14_Weiche] {ident} | ({cx:.0f}, {cy:.0f}) | DKW-Gegenstueck '{partner_w}' fehlt.")

    for (tx, ty), items in touch_slots.items():
        if len(items) > 1:
            desc_list = ", ".join(f"{el} ({ly})" for ly, el in items)
            warnings.append(f"[Touch-Kollision] TF ({tx:.0f}, {ty:.0f}) | Mehrere klickbare Elemente im selben 20x20-TF: {desc_list}.")

    return bhf_colors, sig_imgs, gp_frames, layer_elements, warnings

# ==============================================================================
# TEIL 3 / 4: SIGNAL-PNG-DREHUNG & SVG-BEARBEITUNG
# ==============================================================================
def get_svg_namespaces():
    svg_ns = "http://www.w3.org/2000/svg"
    xlink_ns = "http://www.w3.org/1999/xlink"
    try:
        for _, (prefix, uri) in ET.iterparse(SVG_INPUT_FILE, events=["start-ns"]):
            if prefix == "":
                svg_ns = uri
            elif prefix == "xlink":
                xlink_ns = uri
    except ET.ParseError:
        pass
    return svg_ns, xlink_ns

def write_clean_svg(root_elem, out_path, xlink_ns):
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", xlink_ns)
    ET.ElementTree(root_elem).write(out_path, encoding="utf-8", xml_declaration=True)

def set_svg_prop(elem, prop, val):
    elem.set(prop, val)
    st = elem.get("style", "")
    if st:
        st_new = re.sub(rf"(^|;)\s*{prop}\s*:[^;]*", rf" {prop}: {val}", st)
        if f"{prop}:" not in st_new:
            st_new = st_new.rstrip(";") + f"; {prop}: {val};"
        elem.set("style", st_new.strip())

def build_zonenfeld_svg_group(cobj, bhf_colors, svg_ns):
    bhf = (cobj["bhf"] or get_effective_code(cobj)[:1]).upper()
    fill_hex = bhf_colors.get(bhf, "#FFFFFF")
    rot_deg = get_rotation_deg(cobj["style"])
    is_vert = (cobj["h"] != cobj["w"] and min(cobj["w"], cobj["h"]) == cobj["w"]) or (rot_deg in (90, 270))

    uw, uh = max(cobj["w"], cobj["h"]), min(cobj["w"], cobj["h"])
    cx, cy = cobj["x"] + cobj["w"] / 2.0, cobj["y"] + cobj["h"] / 2.0
    rx, ry = cx - uw / 2.0, cy - uh / 2.0

    g = ET.Element(f"{{{svg_ns}}}g")
    if is_vert:
        g.set("transform", f"rotate(270 {cx:.2f} {cy:.2f})")

    rect = ET.SubElement(g, f"{{{svg_ns}}}rect", {
        "x": f"{rx:.2f}", "y": f"{ry:.2f}",
        "width": f"{uw:.2f}", "height": f"{uh:.2f}",
        "fill": fill_hex, "stroke": "#575D5E", "stroke-width": "0.5",
    })
    txt = ET.SubElement(g, f"{{{svg_ns}}}text", {
        "x": f"{cx:.2f}", "y": f"{cy:.2f}",
        "fill": "#0A0A0A", "font-family": "Helvetica, Arial, sans-serif",
        "font-size": "6", "font-weight": "bold",
        "text-anchor": "middle", "dominant-baseline": "central",
    })
    txt.text = get_effective_code(cobj)
    return g

def export_rotated_signals(sig_imgs, used_angles, svg_dir):
    created = []
    if not HAS_PIL:
        print("[HINWEIS] Pillow (PIL) fehlt -> Signal-PNGs nicht erzeugt. Bitte 'pip install pillow' ausfuehren.")
        return created

    os.makedirs("temp", exist_ok=True)
    for state_name in ("aus", "an"):
        raw = sig_imgs.get(state_name, b"")
        if not raw:
            continue
        tmp_png = os.path.join("temp", f"_sig_base_{state_name}.png")
        with open(tmp_png, "wb") as f:
            f.write(raw)
        base_img = Image.open(tmp_png).convert("RGBA")

        for deg in sorted(used_angles):
            rot_ccw = (360 - (deg % 360)) % 360
            out_img = base_img.rotate(rot_ccw, expand=True) if rot_ccw != 0 else base_img
            out_name = os.path.join(svg_dir, f"signal_{state_name}_{deg}.png")
            out_img.save(out_name, "PNG")
            created.append(out_name)
    return created

def export_hw_state_pngs(bhf_colors, svg_dir):
    """Erzeugt 1x1-Status-PNGs fuer Entkuppler (off=weiss, on=rot) und Melder (off=grau, on=BHF-Farbe)."""
    created = []
    if not HAS_PIL:
        return created

    def hex_to_rgba(h):
        h = h.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)

    for name, col in (("entkuppler_off.png", "#FFFFFF"), ("entkuppler_on.png", "#FF0000"), ("melder_off.png", "#575D5E")):
        out_p = os.path.join(svg_dir, name)
        Image.new("RGBA", (4, 4), hex_to_rgba(col)).save(out_p, "PNG")
        created.append(out_p)

    for bhf_key, col in bhf_colors.items():
        out_p = os.path.join(svg_dir, f"melder_on_{bhf_key.lower()}.png")
        Image.new("RGBA", (4, 4), hex_to_rgba(col)).save(out_p, "PNG")
        created.append(out_p)

    return created

# ==============================================================================
# TEIL 4A / 4: HOME ASSISTANT YAML-BUILDER
# ==============================================================================
def build_yaml_header():
    return [
        "# Automatisch generiert aus Gleisplan.drawio (Single Source of Truth)",
        "views:",
    ]

def build_view_yaml(gp_name, title, version_ts, overlay_elements):
    slug_map = {"B": "gbf", "G": "gbf", "H": "hbf", "Z": "zeb", "S": "sbf", "R": "rbf", "A": "rbf"}
    lines = [
        f"  - title: {title}",
        f"    path: {gp_name}",
        "    panel: true",
        "    cards:",
        "      - type: picture-elements",
        f"        image: /local/Gleise/{gp_name}.svg?v={version_ts}",
        "        elements:",
    ]

    for ov in overlay_elements:
        if ov["type"] == "link":
            if ov["is_all"]:
                target_ugp = BHF_ZU_UGP.get(ov["ziel"], "gp_beb")
                nav_path = f"/lovelace/{target_ugp}"
            else:
                nav_path = "/lovelace/gp_all"
            lines.extend([
                "          - type: icon",
                "            icon: mdi:arrow-decision",
                f"            title: {ov['id']}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['tw']:.2f}%, height: {ov['th']:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: navigate, navigation_path: {nav_path} }}",
            ])

        elif ov["type"] == "zf":
            zf_lower = ov["id"].lower()
            rot_css = " transform: translate(-50%, -50%) rotate(-90deg);" if ov["vertical"] else ""
            lines.extend([
                "          - type: state-label",
                f"            entity: sensor.zf_{zf_lower}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, font-size: 9px, font-weight: bold, color: '#0A0A0A', text-align: center, pointer-events: none,{rot_css} }}",
                "          - type: icon",
                "            icon: mdi:square-outline",
                f"            title: {ov['id']}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['hit_w_pct']:.2f}%, height: {ov['hit_h_pct']:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: call-service, service: script.fl_zone_action, service_data: {{ zone: '{ov['id']}', mode: 'click' }} }}",
                f"            hold_action: {{ action: call-service, service: script.fl_zone_action, service_data: {{ zone: '{ov['id']}', mode: 'hold' }} }}",
            ])

        elif ov["type"] in ("signal", "weiche", "entkuppler"):
            slug = slug_map.get(ov["id"][1:2], "gbf")
            hw_code = ("W" + ov["id"][1:]) if (ov["type"] == "weiche" and ov["id"].upper().startswith("X")) else ov["id"]
            ent_id = f"switch.gleise_{slug}_{hw_code.lower()}"
            if ov["type"] == "signal":
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/signal_aus_{ov['rot']}.png?v={version_ts}",
                    "            state_image:",
                    f"              'on': /local/Gleise/signal_an_{ov['rot']}.png?v={version_ts}",
                    f"              'off': /local/Gleise/signal_aus_{ov['rot']}.png?v={version_ts}",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none }}",
                ])
            elif ov["type"] == "weiche":
                wid = ov["id"].lower()
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/weiche_{wid}_off.svg?v={version_ts}",
                    "            state_image:",
                    f"              'on': /local/Gleise/weiche_{wid}_on.svg?v={version_ts}",
                    f"              'off': /local/Gleise/weiche_{wid}_off.svg?v={version_ts}",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none }}",
                ])
            elif ov["type"] == "entkuppler":
                rot_css = f" transform: translate(-50%, -50%) rotate({ov['rot']}deg);" if ov["rot"] else ""
                lines.extend([
                    "          - type: image",
                    f"            entity: {ent_id}",
                    f"            image: /local/Gleise/entkuppler_off.png?v={version_ts}",
                    "            state_image:",
                    f"              'on': /local/Gleise/entkuppler_on.png?v={version_ts}",
                    f"              'off': /local/Gleise/entkuppler_off.png?v={version_ts}",
                    f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, pointer-events: none,{rot_css} }}",
                ])
            b_left = ov.get("btn_left", ov["left"])
            b_top = ov.get("btn_top", ov["top"])
            lines.extend([
                "          - type: icon",
                "            icon: mdi:gesture-tap",
                f"            title: {ov['id']}",
                f"            entity: {ent_id}",
                f"            style: {{ left: {b_left:.2f}%, top: {b_top:.2f}%, width: {ov['tw']:.2f}%, height: {ov['th']:.2f}%, opacity: 0.01 }}",
                f"            tap_action: {{ action: call-service, service: script.gleisplan_action, service_data: {{ code: '{hw_code.upper()}', action: 'toggle' }} }}",
            ])

        elif ov["type"] == "melder":
            bhf_char = ov["id"][1:2].upper()
            slug = slug_map.get(bhf_char, "gbf")
            ent_id = f"binary_sensor.gleise_{slug}_{ov['id'].lower()}"
            lines.extend([
                "          - type: image",
                f"            entity: {ent_id}",
                f"            image: /local/Gleise/melder_off.png?v={version_ts}",
                "            state_image:",
                f"              'on': /local/Gleise/melder_on_{bhf_char.lower()}.png?v={version_ts}",
                f"              'off': /local/Gleise/melder_off.png?v={version_ts}",
                f"            style: {{ left: {ov['left']:.2f}%, top: {ov['top']:.2f}%, width: {ov['w_pct']:.2f}%, height: {ov['h_pct']:.2f}%, border-radius: 50%, pointer-events: none }}",
            ])

    return lines

# ==============================================================================
# TEIL 4B / 4: SVG/YAML-EXPORT-LOOP & SCHLUSS-KLAMMER
# ==============================================================================
def _norm_color(val):
    if not val or val == "none":
        return ""
    m = re.search(r"#[0-9a-fA-F]{6}", val)
    if m:
        return m.group(0).upper()
    m_rgb = re.search(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", val, re.I)
    if m_rgb:
        r, g, b = int(m_rgb.group(1)), int(m_rgb.group(2)), int(m_rgb.group(3))
        return f"#{r:02X}{g:02X}{b:02X}"
    return ""

def export_single_weiche_svgs(c, dx, dy, svg_ns, xlink_ns, svg_dir):
    """Erzeugt weiche_<id>_on.svg (Abzweig = draw.io Original) und weiche_<id>_off.svg (Gerade = Farben getauscht)."""
    ident = get_effective_code(c).lower()
    x1, y1, x2, y2 = get_element_bbox(c)
    pad = WEICHE_PAD_PT
    w, h = max(4.0, x2 - x1) + 2.0 * pad, max(4.0, y2 - y1) + 2.0 * pad
    vx, vy = x1 + dx - pad, y1 + dy - pad

    created = []
    for state_name in ("off", "on"):
        w_tree = ET.parse(SVG_INPUT_FILE)
        w_root = w_tree.getroot()
        w_root.set("viewBox", f"{vx:.2f} {vy:.2f} {w:.2f} {h:.2f}")
        w_root.set("width", f"{w:.2f}pt")
        w_root.set("height", f"{h:.2f}pt")
        w_root.set("style", "background-color: transparent;")

        for bg_rect in list(w_root.findall(f"./{{{svg_ns}}}rect")):
            if bg_rect.get("width") == "100%" and bg_rect.get("height") == "100%":
                w_root.remove(bg_rect)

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
            if cid in ("0", "1"):
                continue
            if cid not in keep_ids and parent_map.get(g) is not None:
                parent_map[g].remove(g)

        if state_name == "off":
            for shp in w_root.iter():
                if not shp.tag.endswith("path"):
                    continue
                for prop in ("fill", "stroke"):
                    cur_col = _norm_color(shp.get(prop) or "")
                    if not cur_col:
                        m = re.search(rf"{prop}\s*:\s*([^;]+)", shp.get("style", ""))
                        cur_col = _norm_color(m.group(1)) if m else ""
                    if cur_col == WEICHE_AKTIV_FARBE:
                        set_svg_prop(shp, prop, WEICHE_RUHE_FARBE)
                    elif cur_col == WEICHE_RUHE_FARBE:
                        set_svg_prop(shp, prop, WEICHE_AKTIV_FARBE)

            grp_g = w_root.find(f".//{{{svg_ns}}}g[@data-cell-id='{c['id']}']")
            if grp_g is not None:
                yellow_sub = []
                for sub in list(grp_g):
                    sub_xml = ET.tostring(sub, encoding="unicode").upper()
                    if "#FFFF00" in sub_xml or "RGB(255, 255, 0)" in sub_xml:
                        yellow_sub.append(sub)
                for sub in yellow_sub:
                    grp_g.remove(sub)
                    grp_g.append(sub)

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
                        "w_pct": (((x2 - x1) + 2.0 * WEICHE_PAD_PT) / target_w) * 100.0,
                        "h_pct": (((y2 - y1) + 2.0 * WEICHE_PAD_PT) / target_h) * 100.0,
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
