"""Small, testable helpers for the verified ls1ok3 XML protocol."""
from collections import Counter
import hashlib
import json
import xml.etree.ElementTree as ET

def coordinates(value):
    if not isinstance(value, list) or len(value) not in (4, 8):
        raise ValueError("Nur Linien und Vierecke mit 4/8 Koordinaten werden unterstützt.")
    if any(type(n) is not int or abs(n) > 50000 for n in value):
        raise ValueError("Ungültige Koordinaten.")
    if len(set(zip(value[::2], value[1::2]))) < len(value)//2:
        raise ValueError("Sperrfläche hat identische Eckpunkte.")
    return value

def revision(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

def same_shapes(left, right):
    def canonical(v):
        p = list(zip(v[::2], v[1::2]))
        return min(tuple(q[i:] + q[:i]) for q in (p, p[::-1]) for i in range(len(p)))
    return Counter(map(canonical, left)) == Counter(map(canonical, right))

def set_xml(map_id, shapes):
    if not shapes:
        raise ValueError("Das Löschen aller Sperrflächen ist in Version 0.1 gesperrt.")
    root = ET.Element("ctl", {"tp": "vw", "msid": str(map_id)})
    for shape in shapes:
        ET.SubElement(root, "m", {"v": json.dumps(coordinates(shape), separators=(",", ":"))})
    return root
