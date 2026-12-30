"""Verify every WSocket entry point before a mocked device can be contacted."""
import ast
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest

component = Path(__file__).parents[1] / "custom_components/deebot_boundary_editor"
access_tree = ast.parse((component / "access.py").read_text())
access_nodes = [n for n in access_tree.body if isinstance(n, ast.FunctionDef)]
ns = {"POLICY_READ": "read", "POLICY_CONTROL": "control"}
exec(compile(ast.Module(body=access_nodes, type_ignores=[]), "<access>", "exec"), ns)
editor_access = ns["editor_access"]
backend = ast.parse((component / "__init__.py").read_text())
handlers = ["active_editor", "respond", "ws_get", "ws_map", "ws_rooms", "ws_save", "ws_clean", "ws_settings", "ws_quiet_save", "ws_quiet_toggle", "ws_schedule_write"]
nodes = [n for n in backend.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in handlers]
for n in nodes:
    n.decorator_list = []
ns.update({"DOMAIN": "editor", "asyncio": asyncio, "aiohttp": SimpleNamespace(ClientError=OSError),
           "_LOGGER": logging.getLogger(__name__)})
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<handlers>", "exec"), ns)


class User:
    def __init__(self, *, admin=False, denied=()):
        self.is_admin = admin
        self.permissions = SimpleNamespace(check_entity=lambda entity, key: (entity, key) not in denied)


class Connection:
    def __init__(self, user):
        self.user = user
        self.result = None
        self.error = None
    def send_result(self, idx, result): self.result = result
    def send_error(self, idx, code, message): self.error = (idx, code, message)


class FakeEditor:
    cfg = {"vacuum_entity": "vacuum.original", "image_entity": "image.map"}
    def __init__(self): self.calls = []
    def segment_entity_id(self): return "vacuum.rooms"
    async def get(self):
        self.calls.append("get")
        return {"svg": "<svg/>", "boundaries": {}, "segments_entity": "vacuum.rooms"}
    async def svg(self):
        self.calls.append("map")
        return "<svg/>"
    async def get_rooms(self):
        self.calls.append("rooms")
        return {"rooms": {"0": [0,0,500,0,500,500]}, "room_names": {"0": "Synthetic room"}}
    async def save(self, *args):
        self.calls.append("save")
        return {"saved": True}
    async def get_settings(self):
        self.calls.append("settings")
        return {"schedules": [], "quiet": {"enabled": True}}
    async def save_quiet(self, *args, **kwargs):
        self.calls.append("quiet_toggle" if "enabled" in kwargs else "quiet_save")
        return {"quiet": {"enabled": True}}
    async def save_schedule(self, *args, **kwargs):
        self.calls.append("schedule_write")
        return {"schedules": []}
    async def clean(self, *args, **kwargs):
        self.calls.append("clean")
        return {"verified": True}


class AuthorizationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.editor = FakeEditor()
        self.hass = SimpleNamespace(data={"editor": {"editor": self.editor}})
        self.msg = {"id": 1, "revision": "test", "map_id": "1", "shapes": [], "room_id": "0", "start": "22:00", "end": "07:00", "enabled": False, "op":"delete","schedule_id":"test"}

    async def call(self, kind, user):
        con = Connection(user)
        await ns["ws_" + kind](self.hass, con, self.msg)
        return con

    async def test_admin_can_access_every_operation(self):
        for kind in ("get", "map", "rooms", "clean", "save", "settings", "quiet_save", "quiet_toggle", "schedule_write"):
            con = await self.call(kind, User(admin=True))
            self.assertIsNone(con.error)
            self.assertEqual(con.result["permissions"], {"read": True, "control": True, "edit_boundaries": True, "edit_settings": True})
        self.assertEqual(self.editor.calls, ["get", "map", "rooms", "clean", "save", "settings", "quiet_save", "quiet_toggle", "schedule_write"])

    async def test_normal_user_can_read_and_clean_but_cannot_write(self):
        for kind in ("get", "map", "rooms", "clean", "settings"):
            con = await self.call(kind, User())
            self.assertIsNone(con.error)
            self.assertEqual(con.result["permissions"], {"read": True, "control": True, "edit_boundaries": False, "edit_settings": False})
        for kind in ("save", "quiet_save", "quiet_toggle", "schedule_write"):
            con = await self.call(kind, User())
            self.assertEqual(con.error[1], "unauthorized")
        self.assertEqual(self.editor.calls, ["get", "map", "rooms", "clean", "settings"])

    async def test_map_permission_missing_blocks_all_endpoints(self):
        for denied in (("vacuum.original", "read"), ("image.map", "read")):
            for kind in ("get", "map", "rooms", "clean", "save", "settings", "quiet_save", "quiet_toggle", "schedule_write"):
                con = await self.call(kind, User(denied=[denied]))
                self.assertEqual(con.error[1], "unauthorized")
                self.assertIsNone(con.result)
        self.assertEqual(self.editor.calls, [])

    async def test_read_only_user_cannot_control_or_save(self):
        viewer = User(denied=[("vacuum.original", "control")])
        for kind in ("get", "map", "rooms", "settings"):
            con = await self.call(kind, viewer)
            self.assertEqual(con.result["permissions"], {"read": True, "control": False, "edit_boundaries": False, "edit_settings": False})
            self.assertIsNone(con.result["segments_entity"])
        for kind in ("clean", "save", "quiet_save", "quiet_toggle", "schedule_write"):
            con = await self.call(kind, viewer)
            self.assertEqual(con.error[1], "unauthorized")
        self.assertEqual(self.editor.calls, ["get", "map", "rooms", "settings"])

    async def test_companion_restrictions_filter_details_and_names(self):
        user = User(denied=[("vacuum.rooms", "read")])
        con = await self.call("get", user)
        self.assertIsNone(con.result["segments_entity"])
        self.assertTrue(con.result["permissions"]["control"])
        con = await self.call("rooms", user)
        self.assertEqual(con.result["room_names"], {})
        user = User(denied=[("vacuum.rooms", "control")])
        con = await self.call("rooms", user)
        self.assertIsNone(con.result["segments_entity"])
        self.assertIn("0", con.result["room_names"])

    async def test_permission_rechecked_for_every_call(self):
        user = User()
        con = await self.call("get", user)
        self.assertIsNone(con.error)
        user.permissions.check_entity = lambda ent, key: key != "control"
        con = await self.call("clean", user)
        self.assertEqual(con.error[1], "unauthorized")
        self.assertEqual(self.editor.calls, ["get"])

    async def test_client_cannot_inject_capability(self):
        self.msg["permissions"] = {"read": True, "control": True, "edit_boundaries": True, "edit_settings": True}
        con = await self.call("save", User())
        self.assertEqual(con.error[1], "unauthorized")
        self.assertEqual(self.editor.calls, [])
