"""Backend tests without a live Home Assistant instance (only fake device I/O)."""
import ast
import asyncio
import importlib.util
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

component = Path(__file__).parents[1] / "custom_components/deebot_boundary_editor"
spec = importlib.util.spec_from_file_location("editor_protocol", component / "protocol.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
# Load the unchanged class definition without HA-specific setup/imports.
tree = ast.parse((component / "__init__.py").read_text())
editor = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Editor")
ns = {"asyncio": asyncio, "time": time, "ET": ET, "revision": p.revision,
      "clean_xml": p.clean_xml, "clean_matches": p.clean_matches, "room_polygon": p.room_polygon,
      "room_segments": p.room_segments}
exec(compile(ast.Module(body=[editor], type_ignores=[]), "<editor>", "exec"), ns)
Editor = ns["Editor"]


class FakeEditor(Editor):
    def __init__(self):
        self.lock = asyncio.Lock()
        self.cfg = {"vacuum_entity":"vacuum.test"}
        self.state = "docked"
        self.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _: SimpleNamespace(state=self.state)))
        self.last_clean_attempt = None
        self.calls = []
        self.before = {"map_id":"1","boundaries":{"1":[0,0,0,500,500,500,500,0]}}
        self.rooms = {"map_id":"2","rooms":{"0":[0,0,1000,0,1000,1000,0,1000]}}
        self.response = "<ctl ret='ok'><clean type='SpotArea' st='s' mid='0'/></ctl>"
        self.uncertain = False

    async def read(self):
        return self.before

    async def read_rooms(self):
        return self.rooms

    async def command(self,name,xml):
        self.calls.append((name,xml))
        if self.uncertain and name == "Clean":
            raise TimeoutError
        return ET.fromstring(self.response if name=="GetCleanState" else "<ctl ret='ok'/>")


class TestEditor(unittest.IsolatedAsyncioTestCase):
    async def test_native_mapped_room(self):
        e=FakeEditor()
        sid=next(iter(p.room_segments(e.rooms)))
        r=await e.clean_segment(sid)
        self.assertTrue(r["verified"])
        self.assertEqual(e.calls[0][1].find("clean").get("mid"),"0")
        with self.assertRaises(ValueError):
            await e.clean_segment(sid)
        self.assertEqual(len(e.calls),2)

    async def test_native_stale_room_and_busy(self):
        e=FakeEditor()
        sid=next(iter(p.room_segments(e.rooms)))
        e.rooms["rooms"]["0"]=[0,0,1200,0,1200,1000,0,1000]
        with self.assertRaisesRegex(ValueError,"Raumkarte geändert"):
            await e.clean_segment(sid)
        e.state="cleaning"
        with self.assertRaisesRegex(ValueError,"angedocktem"):
            await e.clean_segment(next(iter(p.room_segments(e.rooms))))
        self.assertEqual(e.calls,[])

    async def test_verified_room_and_cooldown(self):
        e=FakeEditor()
        r=await e.clean(p.revision(e.before),"1",room_id="0",room_revision=p.revision(e.rooms))
        self.assertTrue(r["verified"])
        self.assertEqual([x[0] for x in e.calls],["Clean","GetCleanState"])
        with self.assertRaises(ValueError):
            await e.clean(p.revision(e.before),"1",room_id="0",room_revision=p.revision(e.rooms))
        self.assertEqual(len(e.calls),2)

    async def test_guard_invalid_selection_and_state(self):
        e=FakeEditor()
        for kwargs in ({"room_id":"1","room_revision":p.revision(e.rooms)},
                       {"room_id":"0","room_revision":"stale"},{"rectangle":[0,0,50,100]}):
            with self.assertRaises(ValueError):
                await e.clean(p.revision(e.before),"1",**kwargs)
        with self.assertRaises(ValueError):
            await e.clean("stale","1",rectangle=[0,0,500,500])
        e.state="cleaning"
        with self.assertRaises(ValueError):
            await e.clean(p.revision(e.before),"1",rectangle=[0,0,500,500])
        self.assertEqual(e.calls,[])

    async def test_uncertain_start_no_retry(self):
        e=FakeEditor()
        e.uncertain=True
        with self.assertRaisesRegex(ValueError,"Startstatus unklar"):
            await e.clean(p.revision(e.before),"1",rectangle=[0,0,500,500])
        self.assertEqual([x[0] for x in e.calls],["Clean"])

    async def test_area_target_mismatch(self):
        e=FakeEditor()
        r=await e.clean(p.revision(e.before),"1",rectangle=[0,0,500,500])
        self.assertFalse(r["verified"])
        self.assertIsNotNone(r["warning"])
        self.assertEqual(e.calls[0][1].find("clean").get("p"),"0,500,500,0")


if __name__ == "__main__":
    unittest.main()
