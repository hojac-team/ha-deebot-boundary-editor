"""Contract tests for the companion HA entity using fake HA objects."""
import ast
import asyncio
from dataclasses import dataclass
from enum import IntFlag, StrEnum
import importlib.util
import logging
from pathlib import Path
import time
from types import SimpleNamespace
import unittest

component=Path(__file__).parents[1]/"custom_components/deebot_boundary_editor"
spec=importlib.util.spec_from_file_location("editor_protocol",component/"protocol.py")
p=importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class Feature(IntFlag):
    PAUSE=4
    STOP=8
    RETURN_HOME=16
    FAN_SPEED=32
    LOCATE=512
    STATE=4096
    START=8192
    CLEAN_AREA=16384


class Activity(StrEnum):
    DOCKED="docked"
    CLEANING="cleaning"
    PAUSED="paused"
    IDLE="idle"


@dataclass
class Segment:
    id:str
    name:str
    group:str|None=None


class HAError(Exception): pass
class Unauthorized(HAError):
    def __init__(self, **kwargs): super().__init__("Unauthorized")
class Base:
    _context=None
    last_seen_segments=None
    def async_create_segments_issue(self): self.repair=True


tree=ast.parse((component/"vacuum.py").read_text())
nodes=[n for n in tree.body if isinstance(n,ast.ClassDef) or
       isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="FORWARDED" for t in n.targets)]
ns={"StateVacuumEntity":Base,"VacuumEntityFeature":Feature,"VacuumActivity":Activity,
    "Segment":Segment,"callback":lambda f:f,"POLICY_CONTROL":"control",
    "ServiceValidationError":HAError,"HomeAssistantError":HAError,"Unauthorized":Unauthorized,
    "time":time,"room_segments":p.room_segments,"_LOGGER":logging.getLogger(__name__)}
exec(compile(ast.Module(body=nodes,type_ignores=[]),"<vacuum>","exec"),ns)
Vacuum=ns["LegacyRoomVacuum"]


class CompanionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.data={"map_id":"2","rooms":{"0":[0,0,1000,0,1000,1000,0,1000],
                                        "1":[0,1000,1000,1000,1000,2000,0,2000]}}
        self.calls=[]
        self.native=[]
        self.result={"verified":True,"warning":None}
        self.state=SimpleNamespace(state="docked",attributes={"supported_features":int(Feature.START|Feature.FAN_SPEED|Feature.LOCATE),
                                                             "fan_speed":"normal","fan_speed_list":["normal","max"]})
        async def rooms(): return self.data
        async def clean(sid): self.calls.append(sid); return self.result
        async def service(*args,**kwargs): self.native.append((args,kwargs))
        async def get_user(_): return SimpleNamespace(permissions=SimpleNamespace(check_entity=lambda *_:False))
        editor=SimpleNamespace(cfg={"vacuum_entity":"vacuum.original"},get_rooms=rooms,clean_segment=clean,
                               lock=asyncio.Lock(),last_clean_attempt=None)
        self.v=Vacuum(editor,"test-entry")
        self.v.hass=SimpleNamespace(states=SimpleNamespace(get=lambda _:self.state),
                                     services=SimpleNamespace(async_call=service),
                                     auth=SimpleNamespace(async_get_user=get_user))

    async def test_native_segments_and_start(self):
        segments=await self.v.async_get_segments()
        self.assertEqual([x.name for x in segments],["Raum 0","Raum 1"])
        self.assertEqual(self.calls,[])
        await self.v.async_clean_segments([segments[0].id])
        self.assertEqual(self.calls,[segments[0].id])

    async def test_reject_multi_and_denied(self):
        ids=list(p.room_segments(self.data))
        for bad in ([],ids):
            with self.assertRaises(HAError): await self.v.async_clean_segments(bad)
        self.v._context=SimpleNamespace(user_id="restricted")
        with self.assertRaises(Unauthorized): await self.v.async_clean_segments([ids[0]])
        self.assertEqual(self.calls,[])

    async def test_repair_and_unclear(self):
        segments=await self.v.async_get_segments()
        self.v.last_seen_segments=segments
        self.data["rooms"].pop("1")
        await self.v.async_get_segments()
        self.assertTrue(self.v.repair)
        self.result={"verified":False,"warning":"Unclear"}
        with self.assertRaisesRegex(HAError,"Unclear"):
            await self.v.async_clean_segments([segments[0].id])
        self.assertEqual(len(self.calls),1)

    async def test_forward_features_and_no_paused_resume(self):
        self.assertTrue(self.v.available)
        self.assertEqual(self.v.activity,Activity.DOCKED)
        self.assertTrue(self.v.supported_features&Feature.CLEAN_AREA)
        self.assertFalse(self.v.supported_features&Feature.STOP)
        self.assertEqual(self.v.fan_speed_list,["normal","max"])
        await self.v.async_set_fan_speed("max")
        await self.v.async_locate()
        self.assertEqual(self.native[0][0],("vacuum","set_fan_speed",{"entity_id":"vacuum.original","fan_speed":"max"}))
        self.assertEqual(self.native[1][0],("vacuum","locate",{"entity_id":"vacuum.original"}))
        self.state.state="paused"
        with self.assertRaises(HAError): await self.v.async_start()
        self.state.state="unavailable"
        self.assertFalse(self.v.available)
        self.assertIsNone(self.v.activity)
