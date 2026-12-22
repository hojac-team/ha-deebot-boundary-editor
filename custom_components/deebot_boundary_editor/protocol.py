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


def room_polygon(value):
    """Parse the semicolon-delimited room outline returned by older XML robots."""
    if not isinstance(value, str) or len(value) > 40000:
        raise ValueError("Ungültiger Raumumriss.")
    try:
        pairs = [part.split(",") for part in value.split(";") if part.strip()]
        if any(len(pair) != 2 for pair in pairs):
            raise ValueError
        points = [tuple(int(n) for n in pair) for pair in pairs]
    except (ValueError, TypeError) as err:
        raise ValueError("Ungültiger Raumumriss.") from err
    if len(points) > 2000 or len(set(points)) < 3 or any(abs(n) > 50000 for p in points for n in p):
        raise ValueError("Ungültiger Raumumriss.")
    if not sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1])):
        raise ValueError("Raumumriss ohne Fläche.")
    return [n for p in points for n in p]

def room_segments(data):
    """Map HA segment IDs to legacy room IDs; remapping must not silently retarget.

    The legacy room-set ID alone may be reused. Fingerprint each actual outline,
    ignoring only winding direction, start vertex and a repeated closing vertex.
    """
    segments = {}
    for room_id, coords in data["rooms"].items():
        points = list(zip(coords[::2], coords[1::2]))
        while len(points) > 1 and points[-1] == points[0]:
            points.pop()
        smallest = min(points)
        canonical = min(tuple(p[i:] + p[:i]) for p in (points, points[::-1])
                        for i, point in enumerate(p) if point == smallest)
        segment_id = "sa:" + revision({"map": data["map_id"], "room": room_id,
                                       "outline": canonical})
        segments[segment_id] = room_id
    return segments


def clean_rectangle(value):
    """Normalize four robot coordinates to upper-left and lower-right."""
    v = coordinates(value)
    if len(v) != 4 or abs(v[2]-v[0]) < 100 or abs(v[3]-v[1]) < 100:
        raise ValueError("Reinigungsrechteck muss mindestens 10 × 10 cm groß sein.")
    return [min(v[0], v[2]), max(v[1], v[3]), max(v[0], v[2]), min(v[1], v[3])]


def clean_xml(*, room_id=None, rectangle=None):
    """Hardware-tested legacy SpotArea XML. One pass, exactly one target."""
    if (room_id is None) == (rectangle is None):
        raise ValueError("Genau ein Raum oder Rechteck ist erforderlich.")
    args = {"type": "SpotArea", "act": "s", "speed": "standard", "deep": "1"}
    if room_id is not None:
        if not isinstance(room_id, str) or not room_id.isascii() or not room_id.isdecimal() or len(room_id) > 8:
            raise ValueError("Ungültige Raum-ID.")
        args["mid"] = room_id
    else:
        args["p"] = ",".join(map(str, clean_rectangle(rectangle)))
    root = ET.Element("ctl")
    ET.SubElement(root, "clean", args)
    return root


def clean_matches(response, request):
    """Verify the reported mode and selected target, not physical completion."""
    actual, expected = response.find("clean"), request.find("clean")
    if actual is None or expected is None or actual.get("type") != "SpotArea" or actual.get("st") != "s":
        return False
    if "mid" in expected.attrib:
        return actual.get("mid") == expected.get("mid")
    try:
        numbers = [float(n) for n in actual.get("p", "").split(",")]
        return len(numbers) == 4 and numbers == [float(n) for n in expected.get("p", "").split(",")] and actual.get("deep") == "1"
    except ValueError:
        return False
