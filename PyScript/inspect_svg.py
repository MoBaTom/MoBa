import xml.etree.ElementTree as ET

root = ET.parse("Gleisplan.svg").getroot()
print("ROOT attrib:", root.attrib)

def show(el, depth=0):
    tag = el.tag.split("}")[-1]
    if depth <= 3:
        info = {k: v for k, v in el.attrib.items() if k in ("id", "transform", "clip-path", "x", "y", "width", "height", "fill", "class")}
        print("  " * depth + f"<{tag}> {info}")
    for ch in el:
        show(ch, depth + 1)

show(root)
