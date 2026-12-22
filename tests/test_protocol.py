import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).parents[1] / "custom_components/deebot_boundary_editor/protocol.py"
spec = importlib.util.spec_from_file_location("editor_protocol", path)
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class Tests(unittest.TestCase):
    def setUp(self):
        self.z = [1000, 1000, 1000, 0, 2000, 0, 2000, 1000]
        self.n = [1250, 2000, 1250, 1500, 1750, 1500, 1750, 2000]

    def test_exact_xml(self):
        xml = p.set_xml("1", [self.z, self.n])
        self.assertEqual(xml.attrib, {"tp": "vw", "msid": "1"})
        self.assertEqual(xml[1].attrib["v"], "[1250,2000,1250,1500,1750,1500,1750,2000]")

    def test_revision_and_renumbering(self):
        a = {"map_id": "1", "boundaries": {"1": self.z}}
        b = {"map_id": "1", "boundaries": {"5": self.z}}
        self.assertNotEqual(p.revision(a), p.revision(b))
        self.assertEqual(p.revision(a), p.revision(dict(reversed(list(a.items())))))
        self.assertTrue(p.same_shapes(a["boundaries"].values(), b["boundaries"].values()))

    def test_cyclic_and_reverse(self):
        self.assertTrue(p.same_shapes([self.z], [self.z[2:] + self.z[:2]]))
        r = list(zip(self.z[::2], self.z[1::2]))
        self.assertTrue(p.same_shapes([self.z], [[v for xy in reversed(r) for v in xy]]))
        self.assertFalse(p.same_shapes([self.z, self.n], [self.z]))

    def test_invalid(self):
        for v in ([], [1, 2, 1, 2], ["1", 2, 3, 4], [True, 2, 3, 4], [100000, 2, 3, 4]):
            with self.assertRaises(ValueError):
                p.coordinates(v)
        with self.assertRaises(ValueError):
            p.set_xml("1", [])


    def test_room_polygon(self):
        self.assertEqual(p.room_polygon("0,0;1000,0;1000,500;0,500;0,0"),
                         [0,0,1000,0,1000,500,0,500,0,0])
        for bad in ("0,0;1,1;2,2", "0,0;1;2,2", "0,0;99999,0;0,100", None):
            with self.assertRaises(ValueError):
                p.room_polygon(bad)

    def test_clean_xml(self):
        room = p.clean_xml(room_id="0")
        area = p.clean_xml(rectangle=[1750,-450,500,600])
        self.assertEqual(room.find("clean").attrib,
                         {"type":"SpotArea","act":"s","speed":"standard","deep":"1","mid":"0"})
        self.assertEqual(area.find("clean").get("p"), "500,600,1750,-450")
        for kwargs in ({}, {"room_id":"0","rectangle":[0,0,500,500]},
                       {"room_id":"0,1"}, {"rectangle":[0,0,20,500]},
                       {"rectangle":[0,0,100,100,200,200,300,300]}):
            with self.assertRaises(ValueError):
                p.clean_xml(**kwargs)

    def test_native_segment_identity(self):
        a = {"map_id":"2","rooms":{"0":[0,0,1000,0,1000,1000,0,1000,0,0]}}
        b = {"map_id":"2","rooms":{"0":[1000,0,0,0,0,1000,1000,1000]}}
        self.assertEqual(p.room_segments(a),p.room_segments(b))
        self.assertEqual(list(p.room_segments(a).values()),["0"])
        b["rooms"]["0"][0]=900
        self.assertNotEqual(p.room_segments(a),p.room_segments(b))
        self.assertNotEqual(p.room_segments(a),p.room_segments({**a,"map_id":"3"}))
        self.assertNotEqual(p.room_segments(a),p.room_segments({**a,"rooms":{"1":a["rooms"]["0"]}}))

    def test_clean_readback(self):
        from xml.etree import ElementTree as ET
        request = p.clean_xml(rectangle=[500,600,1750,-450])
        ok = ET.fromstring("<ctl><clean type='SpotArea' st='s' deep='1' p='500.000000,600,1750,-450'/></ctl>")
        self.assertTrue(p.clean_matches(ok,request))
        for key,value in (("type","spot"),("st","h"),("p","500,600,1700,-450"),("deep","2")):
            broken = ET.fromstring(ET.tostring(ok))
            broken.find("clean").set(key,value)
            self.assertFalse(p.clean_matches(broken,request))
        room = p.clean_xml(room_id="0")
        self.assertTrue(p.clean_matches(ET.fromstring("<ctl><clean type='SpotArea' mid='0' st='s'/></ctl>"),room))
        self.assertFalse(p.clean_matches(ET.fromstring("<ctl><clean type='SpotArea' mid='1' st='s'/></ctl>"),room))


if __name__ == "__main__":
    unittest.main()
