"""Synthetic legacy DND responses, native schedules and guarded writes."""
import ast
import asyncio
from datetime import datetime, UTC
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
tree = ast.parse((component / "__init__.py").read_text())
editor = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Editor")
async def no_sleep(n): pass
ns = {"asyncio": SimpleNamespace(sleep=no_sleep), "time": time, "ET": ET, "datetime": datetime, "UTC": UTC,
      **{key: getattr(p, key) for key in ("revision", "quiet_settings", "quiet_time_xml", "quiet_switch_xml", "native_schedules", "schedule_records", "schedule_view", "schedule_revision", "schedule_plan", "schedules_match")}}
exec(compile(ast.Module(body=[editor], type_ignores=[]), "<editor>", "exec"), ns)
Editor = ns["Editor"]


def xml(s): return ET.fromstring(s)


class ProtocolTests(unittest.TestCase):
    def test_quiet_crosses_midnight(self):
        data = p.quiet_settings(xml("<ctl ret='ok'><bt sh='21' sm='30' eh='6' em='15'/></ctl>"), xml("<ctl ret='ok' on='1'/>"))
        self.assertEqual(data, {"start": "21:30", "end": "06:15", "enabled": True})
        self.assertEqual(p.quiet_time_xml("21:30", "06:15").find("bt").attrib,
                         {"sh": "21", "sm": "30", "eh": "6", "em": "15"})
        self.assertEqual(p.quiet_switch_xml(False).attrib, {"t": "b", "on": "0"})
        self.assertEqual(p.quiet_switch_xml(True).attrib, {"t": "b", "on": "1"})

    def test_invalid_quiet(self):
        for start, end in [("24:00", "06:00"), ("9:00", "06:00"), ("09:60", "06:00"), ("09:00", "09:00"), (None, "06:00")]:
            with self.assertRaises(ValueError): p.quiet_time_xml(start, end)
        for block, switch in [("<ctl/>", "<ctl on='1'/>"), ("<ctl><bt sh='24' sm='0' eh='6' em='0'/></ctl>", "<ctl on='1'/>"), ("<ctl><bt sh='22' sm='0' eh='6' em='0'/></ctl>", "<ctl st='1'/>"), ("<ctl><bt sh='22' sm='0' eh='6' em='0' extra='0'/></ctl>", "<ctl on='1'/>")]:
            with self.assertRaises(ValueError): p.quiet_settings(xml(block), xml(switch))
        with self.assertRaises(ValueError): p.quiet_switch_xml(1)

    def test_schedules(self):
        response = xml("<ctl ret='ok'><s n='synthetic-1' o='1' h='9' m='7' r='1111111' f='q'><ctl td='Clean'><clean type='auto'/></ctl></s><s n='synthetic-2' o='0' h='12' m='40' r='1000000' f='p'><ctl td='Clean'><clean type='other'/></ctl></s></ctl>")
        self.assertEqual(p.native_schedules(response), [
          {"id":"synthetic-1", "time": "09:07", "enabled": True, "repeat": "1111111", "mode": "auto", "editable":True},
          {"id":"synthetic-2", "time": "12:40", "enabled": False, "repeat": "1000000", "mode": "unknown", "editable":False}])
        self.assertEqual(p.native_schedules(xml("<ctl ret='ok'/>")), [])
        with self.assertRaises(ValueError): p.native_schedules(xml("<ctl><s o='1' h='9' m='7' r='abc'/></ctl>"))


class MemoryStore:
    def __init__(self): self.data = None; self.fail = False
    async def async_load(self): return self.data
    async def async_save(self, data):
        if self.fail: raise OSError("backup failed")
        self.data = data


class FakeEditor(Editor):
    def __init__(self):
        self.lock = asyncio.Lock(); self.quiet_store = MemoryStore()
        self.cfg = {"vacuum_entity": "vacuum.test"}
        self.state = "docked"; self.last_clean_attempt = None
        self.hass = SimpleNamespace(states=SimpleNamespace(get=lambda _: SimpleNamespace(state=self.state)))
        self.quiet = {"enabled": True, "start": "21:30", "end": "06:15"}
        self.calls = []; self.lost_ack = False; self.no_apply = False; self.bad_schedule = False; self.bad_read = False; self.read_fails_after_write = False

    async def command(self, name, request):
        self.calls.append(name)
        if name == "GetBlockTime":
            if self.bad_read or (self.read_fails_after_write and any(c.startswith("Set") for c in self.calls)): raise TimeoutError
            return p.quiet_time_xml(self.quiet["start"], self.quiet["end"])
        if name == "GetOnOff": return xml("<ctl on='" + ("1" if self.quiet["enabled"] else "0") + "'/>")
        if name == "GetSched":
            if self.bad_schedule: raise TimeoutError
            return xml("<ctl><s n='synthetic' h='9' m='7' o='1' r='1111111'><ctl td='Clean'><clean type='auto'/></ctl></s></ctl>")
        if name in ("SetBlockTime", "SetOnOff"):
            if not self.no_apply:
                if name == "SetBlockTime": self.quiet.update(p.quiet_settings(request, xml("<ctl on='" + ("1" if self.quiet["enabled"] else "0") + "'/>")))
                else: self.quiet["enabled"] = request.get("on") == "1"
            if self.lost_ack: raise TimeoutError
            return xml("<ctl ret='ok'/>")
        raise AssertionError(name)


class EditorSettingsTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_reads_are_independent(self):
        e=FakeEditor(); r=await e.get_settings()
        self.assertEqual(r["quiet"], e.quiet); self.assertEqual(r["schedules"][0]["time"], "09:07")
        e.bad_schedule=True; r=await e.get_settings(); self.assertIsNone(r["schedules"]); self.assertEqual(r["quiet"], e.quiet)
        e.bad_schedule=False; e.bad_read=True; r=await e.get_settings(); self.assertIsNone(r["quiet"]); self.assertEqual(len(r["schedules"]),1)
        self.assertFalse(any(c.startswith("Set") for c in e.calls))

    async def test_save_times_and_toggle_preserves_other_fields(self):
        e=FakeEditor(); before=dict(e.quiet)
        r=await e.save_quiet(p.revision(before), start="22:30", end="07:20")
        self.assertEqual(r["quiet"], {"enabled": True, "start": "22:30", "end": "07:20"})
        self.assertEqual(e.calls, ["GetBlockTime", "GetOnOff", "SetBlockTime", "GetBlockTime", "GetOnOff"])
        self.assertEqual({k:e.quiet_store.data["history"][0][k] for k in before}, before)
        r=await e.save_quiet(r["quiet_revision"], enabled=False)
        self.assertEqual(r["quiet"], {"enabled": False, "start": "22:30", "end": "07:20"})
        self.assertEqual(e.calls[-5:], ["GetBlockTime", "GetOnOff", "SetOnOff", "GetBlockTime", "GetOnOff"])
        self.assertEqual(len(e.quiet_store.data["history"]), 2)

    async def test_stale_not_docked_cooldown_and_noop(self):
        e=FakeEditor(); rev=p.revision(e.quiet)
        await e.save_quiet(rev, enabled=True)
        with self.assertRaisesRegex(ValueError, "zwischenzeitlich"): await e.save_quiet("stale", enabled=False)
        with self.assertRaises(ValueError): await e.save_quiet(rev, start="25:00", end="06:00")
        e.state="cleaning"
        with self.assertRaisesRegex(ValueError, "angedocktem"): await e.save_quiet(rev, enabled=False)
        e.state="docked"; e.last_clean_attempt=time.monotonic()
        with self.assertRaisesRegex(ValueError, "Reinigungsstart"): await e.save_quiet(rev, enabled=False)
        self.assertFalse(any(c.startswith("Set") for c in e.calls)); self.assertIsNone(e.quiet_store.data)

    async def test_backup_failure_prevents_write(self):
        e=FakeEditor(); e.quiet_store.fail=True
        with self.assertRaises(OSError): await e.save_quiet(p.revision(e.quiet), enabled=False)
        self.assertNotIn("SetOnOff", e.calls)

    async def test_ack_lost_readback_and_mismatch_no_retry(self):
        e=FakeEditor(); e.lost_ack=True
        r=await e.save_quiet(p.revision(e.quiet), enabled=False); self.assertTrue(r["warning"]); self.assertFalse(r["quiet"]["enabled"])
        e.no_apply=True
        with self.assertRaisesRegex(ValueError,"abweichend"): await e.save_quiet(p.revision(e.quiet), enabled=True)
        self.assertEqual(e.calls.count("SetOnOff"),2)
        e.no_apply=False; e.read_fails_after_write=True; e.calls=[]
        with self.assertRaisesRegex(ValueError,"status unklar"): await e.save_quiet(p.revision(e.quiet), enabled=True)
        self.assertEqual(e.calls.count("SetOnOff"),1)

if __name__ == "__main__": unittest.main()
