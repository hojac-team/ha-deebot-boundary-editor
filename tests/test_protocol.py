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


if __name__ == "__main__":
    unittest.main()
