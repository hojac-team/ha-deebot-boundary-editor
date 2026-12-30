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


def _decimal(value, maximum):
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal() or len(value) > 2:
        raise ValueError("Ungültiger Zeitwert.")
    number = int(value)
    if not 0 <= number <= maximum:
        raise ValueError("Ungültiger Zeitwert.")
    return number


def _format_time(hour, minute):
    return f"{_decimal(hour, 23):02d}:{_decimal(minute, 59):02d}"


def validate_time(value):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise ValueError("Uhrzeit im Format HH:MM erforderlich.")
    if _format_time(value[:2], value[3:]) != value:
        raise ValueError("Uhrzeit im Format HH:MM erforderlich.")
    return value


def quiet_settings(block, switch):
    """Strictly parse the hardware-tested DND response, not the sleep state."""
    if len(block) != 1 or block[0].tag != "bt" or len(block[0]) or set(block[0].attrib) != {"sh", "sm", "eh", "em"}:
        raise ValueError("Unbekannte Sperrzeitstruktur; keine Änderungen möglich.")
    bt = block[0].attrib
    if switch.get("on") not in ("0", "1"):
        raise ValueError("Sperrzeitstatus nicht eindeutig.")
    return {"start": _format_time(bt["sh"], bt["sm"]),
            "end": _format_time(bt["eh"], bt["em"]), "enabled": switch.get("on") == "1"}


def quiet_time_xml(start, end):
    validate_time(start)
    validate_time(end)
    if start == end:
        raise ValueError("Beginn und Ende müssen unterschiedlich sein.")
    root = ET.Element("ctl")
    ET.SubElement(root, "bt", {"sh": str(int(start[:2])), "sm": str(int(start[3:])),
                               "eh": str(int(end[:2])), "em": str(int(end[3:]))})
    return root


def quiet_switch_xml(enabled):
    if type(enabled) is not bool:
        raise ValueError("Ungültiger Sperrzeitstatus.")
    return ET.Element("ctl", {"t": "b", "on": "1" if enabled else "0"})


# The DE5G XML protocol uses Sunday as the first bit (verified from the app).
SCHEDULE_LIMIT = 10

def schedule_records(response):
    """Keep the original XML nodes, including unrecognized schedules."""
    if response.tag != "ctl" or len(response) > 100 or any(s.tag != "s" for s in response):
        raise ValueError("Unbekannte Zeitplanstruktur.")
    records = {}
    for s in response:
        a = s.attrib
        sid, mask, on = a.get("n"), a.get("r", ""), a.get("o")
        if (not sid or len(sid) > 128 or sid in records or len(mask) != 7 or
                set(mask) - {"0", "1"} or on not in ("0", "1")):
            raise ValueError("Unbekannte oder doppelte Zeitplanstruktur.")
        _format_time(a.get("h"), a.get("m"))
        records[sid] = s
    return records


def schedule_signature(node, *, ignore_f=False):
    """Compare exact structure except insignificant whitespace and optional target f."""
    attrs = dict(node.attrib)
    if ignore_f and node.tag == "s":
        attrs.pop("f", None)
    return [node.tag, attrs, (node.text or "").strip(), (node.tail or "").strip(),
            [schedule_signature(child) for child in node]]


def schedule_revision(records):
    return revision({sid: schedule_signature(node) for sid, node in records.items()})


def _schedule_editable(node):
    """Only the verified plain auto-clean payload may be reconstructed and written."""
    a = node.attrib
    required = {"n", "o", "h", "m", "r"}
    if set(a) - {"f"} != required or len(node) != 1:
        return False
    if not all(c.isascii() and (c.isalnum() or c in "_.-") for c in a["n"]):
        return False
    ctl = node[0]
    if ctl.tag != "ctl" or ctl.attrib != {"td": "Clean"} or len(ctl) != 1:
        return False
    clean = ctl[0]
    return (clean.tag == "clean" and clean.attrib == {"type": "auto"} and not len(clean)
            and not any((n.text or "").strip() or (n.tail or "").strip() for n in (node, ctl, clean)))


def schedule_view(records):
    result = []
    for sid, s in records.items():
        a = s.attrib
        ctl, clean = s.find("ctl"), s.find("ctl/clean")
        mode = ("auto" if ctl is not None and ctl.get("td") == "Clean" and clean is not None
                and clean.get("type") == "auto" else "unknown")
        result.append({"id": sid, "time": _format_time(a["h"], a["m"]),
                       "enabled": a["o"] == "1", "repeat": a["r"], "mode": mode,
                       "editable": _schedule_editable(s)})
    return sorted(result, key=lambda s: (s["time"], s["id"]))


def native_schedules(response):
    return schedule_view(schedule_records(response))


def schedule_fields(time_value, repeat):
    validate_time(time_value)
    if not isinstance(repeat, str) or len(repeat) != 7 or set(repeat) - {"0", "1"} or repeat == "0000000":
        raise ValueError("Mindestens einen Wochentag auswählen.")
    return time_value, repeat


def schedule_node(sid, time_value, repeat, enabled):
    validate_time(time_value)
    if (not isinstance(sid, str) or not sid or len(sid) > 128 or
            not all(c.isascii() and (c.isalnum() or c in "_.-") for c in sid) or
            not isinstance(repeat, str) or len(repeat) != 7 or set(repeat) - {"0", "1"} or
            type(enabled) is not bool):
        raise ValueError("Ungültiger Zeitplan.")
    s = ET.Element("s", {"n": sid, "o": "1" if enabled else "0",
                         "h": str(int(time_value[:2])), "m": str(int(time_value[3:])), "r": repeat})
    ET.SubElement(ET.SubElement(s, "ctl", {"td": "Clean"}), "clean", {"type": "auto"})
    return s


def schedule_plan(records, op, *, sid=None, time_value=None, repeat=None, enabled=None, new_id=None):
    """Generate one hardware-tested command and its expected complete list.

    Never reconstruct/delete an unknown mode. New schedules start disabled;
    one-time schedules can be disabled/deleted, but not enabled or created here.
    """
    target = dict(records)
    xml = ET.Element("ctl")
    if op == "create":
        if sid is not None or enabled is not None or not new_id or new_id in records:
            raise ValueError("Ungültiger neuer Zeitplan.")
        if len(records) >= SCHEDULE_LIMIT:
            raise ValueError("Maximal zehn Zeitpläne werden unterstützt.")
        schedule_fields(time_value, repeat)
        new = schedule_node(new_id, time_value, repeat, False)
        xml.append(new)
        target[new_id] = new
        return "AddSched", xml, target, new_id
    if op not in ("update", "toggle", "delete") or not isinstance(sid, str) or sid not in records:
        raise ValueError("Zeitplan nicht gefunden. Aktualisieren.")
    old = records[sid]
    if not _schedule_editable(old):
        raise ValueError("Unbekannter Zeitplantyp; nur lesen.")
    if op == "delete":
        if any(v is not None for v in (time_value, repeat, enabled)):
            raise ValueError("Ungültige Löschanfrage.")
        ET.SubElement(xml, "DelSched", {"n": sid})
        del target[sid]
        return "DelSched", xml, target, sid
    a = old.attrib
    if op == "toggle":
        if type(enabled) is not bool or time_value is not None or repeat is not None:
            raise ValueError("Ungültiger Aktivierungsstatus.")
        if enabled and a["r"] == "0000000":
            raise ValueError("Zeitpläne ohne Wiederholung können hier nicht aktiviert werden.")
        time_value, repeat = _format_time(a["h"], a["m"]), a["r"]
    else:
        if enabled is not None:
            raise ValueError("Aktivierung getrennt ändern.")
        schedule_fields(time_value, repeat)
        enabled = a["o"] == "1"
    new = schedule_node(sid, time_value, repeat, enabled)
    if (_format_time(a["h"], a["m"]) == time_value and a["r"] == repeat and
            (a["o"] == "1") == enabled):
        return None, None, target, sid
    ET.SubElement(xml, "ModSched", {"n": sid}).append(new)
    target[sid] = new
    return "ModSched", xml, target, sid


def schedules_match(actual, expected, changed_id):
    """All other entries must stay byte-structure-equivalent; only target f may vary."""
    return (set(actual) == set(expected) and all(
        schedule_signature(actual[sid], ignore_f=(sid == changed_id)) ==
        schedule_signature(node, ignore_f=(sid == changed_id))
        for sid, node in expected.items()))
