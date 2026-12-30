"""Synthetic XML responses; no physical identifiers or robot I/O."""
import copy
import unittest
from test_settings import p, xml, FakeEditor, MemoryStore

def records(text):
    return p.schedule_records(xml(text))

def fixture():
    return records("<ctl><s n='synthetic-a' o='1' h='9' m='7' r='1111111' f='q'><ctl td='Clean'><clean type='auto'/></ctl></s><s n='opaque' o='0' h='12' m='30' r='1000000' f='p'><ctl td='Clean'><clean type='SpotArea' mid='2'/></ctl></s></ctl>")

class ScheduleProtocolTests(unittest.TestCase):
    def test_exact_xml_create_modify_delete_and_toggle(self):
        before=fixture()
        cmd, req, target, changed=p.schedule_plan(before,"create",new_id="new",time_value="10:30",repeat="0111110")
        self.assertEqual((cmd,changed),("AddSched","new"))
        self.assertEqual(req[0].attrib,{"n":"new","o":"0","h":"10","m":"30","r":"0111110"})
        self.assertEqual(req.find("s/ctl/clean").attrib,{"type":"auto"})
        cmd, req, target, changed=p.schedule_plan(target,"toggle",sid="new",enabled=True)
        self.assertEqual(cmd,"ModSched")
        self.assertEqual(req.find("ModSched").attrib,{"n":"new"})
        self.assertEqual(req.find("ModSched/s").get("o"),"1")
        cmd,req,target,_=p.schedule_plan(target,"update",sid="new",time_value="10:31",repeat="0010100")
        self.assertEqual(cmd,"ModSched")
        self.assertEqual(req.find("ModSched/s").attrib,{"n":"new","o":"1","h":"10","m":"31","r":"0010100"})
        cmd,req,target,_=p.schedule_plan(target,"delete",sid="new")
        self.assertEqual(cmd,"DelSched");self.assertEqual(req[0].tag,"DelSched");self.assertEqual(req[0].attrib,{"n":"new"})
        self.assertEqual(p.schedule_revision(target),p.schedule_revision(before))

    def test_metadata_only_ignored_for_changed_entry(self):
        before=fixture()
        _,_,target,changed=p.schedule_plan(before,"update",sid="synthetic-a",time_value="10:30",repeat="0111110")
        after=copy.deepcopy(target);after[changed].set("f","p")
        self.assertTrue(p.schedules_match(after,target,changed))
        after["opaque"].set("f","q")
        self.assertFalse(p.schedules_match(after,target,changed))
        after=copy.deepcopy(target);after[changed].set("o","0")
        self.assertFalse(p.schedules_match(after,target,changed))
        after=copy.deepcopy(target);after[changed].set("extra","unexpected")
        self.assertFalse(p.schedules_match(after,target,changed))
        self.assertEqual(p.schedule_revision(before),p.schedule_revision(dict(reversed(list(before.items())))))

    def test_invalid_and_opaque_operations(self):
        before=fixture()
        for op,kw in [("create",{"new_id":"new","time_value":"24:00","repeat":"1111111"}),
                      ("create",{"new_id":"new","time_value":"10:30","repeat":"0000000"}),
                      ("create",{"new_id":"new","time_value":"10:30","repeat":"1111111","enabled":True}),
                      ("toggle",{"sid":"opaque","enabled":True}),("delete",{"sid":"opaque"}),
                      ("delete",{"sid":"synthetic-a","enabled":False}),
                      ("update",{"sid":"synthetic-a","enabled":False,"time_value":"10:30","repeat":"1111111"}),
                      ("toggle",{"sid":"synthetic-a","enabled":1}),("delete",{"sid":"missing"})]:
            with self.subTest(op=op,kw=kw),self.assertRaises(ValueError):
                p.schedule_plan(before,op,**kw)
        self.assertFalse(p.schedule_view(before)[1]["editable"])
        extra=copy.deepcopy(before);extra["synthetic-a"].find("ctl/clean").set("extra","1")
        self.assertFalse(p.schedule_view(extra)[0]["editable"])
        once=copy.deepcopy(before);once["synthetic-a"].set("r","0000000");once["synthetic-a"].set("o","0")
        with self.assertRaises(ValueError): p.schedule_plan(once,"toggle",sid="synthetic-a",enabled=True)
        self.assertIsNone(p.schedule_plan(before,"toggle",sid="synthetic-a",enabled=True)[0])
        full={str(i):p.schedule_node(str(i),"10:30","1111111",False) for i in range(10)}
        with self.assertRaises(ValueError): p.schedule_plan(full,"create",new_id="new",time_value="11:00",repeat="1111111")
        duplicate=xml("<ctl/>");duplicate.extend([before["synthetic-a"],before["synthetic-a"]])
        with self.assertRaises(ValueError): p.schedule_records(duplicate)

class ScheduleEditor(FakeEditor):
    def __init__(self):
        super().__init__()
        self.records=fixture();self.schedule_store=MemoryStore()
        self.mismatch=False;self.mutate_other=False
    async def command(self,name,request):
        if name=="GetSched":
            self.calls.append(name)
            if self.read_fails_after_write and any(c in self.calls for c in ("AddSched","ModSched","DelSched")): raise TimeoutError
            result=xml("<ctl/>");result.extend(copy.deepcopy(list(self.records.values())))
            return result
        if name in ("AddSched","ModSched","DelSched"):
            self.calls.append(name)
            if not self.no_apply:
                if name=="DelSched": del self.records[request[0].get("n")]
                else:
                    node=copy.deepcopy(request[0] if name=="AddSched" else request[0][0])
                    node.set("f","p")
                    if self.mismatch: node.set("o","1" if node.get("o")=="0" else "0")
                    self.records[node.get("n")]=node
                if self.mutate_other: self.records["opaque"].set("f","q")
            if self.lost_ack: raise TimeoutError
            return xml("<ctl ret='ok'/>")
        return await super().command(name,request)

class ScheduleWriterTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_cycle_and_backups(self):
        e=ScheduleEditor();start=p.schedule_revision(e.records)
        r=await e.save_schedule(start,"create",time_value="10:30",repeat="0111110")
        s=next(s for s in r["schedules"] if s["id"] not in ("synthetic-a","opaque"));sid=s["id"]
        self.assertFalse(s["enabled"])
        r=await e.save_schedule(r["schedule_revision"],"toggle",sid=sid,enabled=True)
        self.assertTrue(next(s for s in r["schedules"] if s["id"]==sid)["enabled"])
        r=await e.save_schedule(r["schedule_revision"],"update",sid=sid,time_value="10:31",repeat="1000001")
        r=await e.save_schedule(r["schedule_revision"],"toggle",sid=sid,enabled=False)
        r=await e.save_schedule(r["schedule_revision"],"delete",sid=sid)
        self.assertEqual(r["schedule_revision"],start)
        self.assertEqual(len(e.schedule_store.data["history"]),5)
        self.assertEqual(e.calls,["GetSched","AddSched","GetSched","GetSched","ModSched","GetSched","GetSched","ModSched","GetSched","GetSched","ModSched","GetSched","GetSched","DelSched","GetSched"])

    async def test_stale_backup_docked_noop_unknown(self):
        e=ScheduleEditor();rev=p.schedule_revision(e.records)
        await e.save_schedule(rev,"toggle",sid="synthetic-a",enabled=True)
        with self.assertRaisesRegex(ValueError,"zwischenzeitlich"): await e.save_schedule("stale","delete",sid="synthetic-a")
        with self.assertRaises(ValueError): await e.save_schedule(rev,"delete",sid="opaque")
        e.state="cleaning"
        with self.assertRaisesRegex(ValueError,"angedocktem"): await e.save_schedule(rev,"delete",sid="synthetic-a")
        e.state="docked";e.schedule_store.fail=True
        with self.assertRaises(OSError): await e.save_schedule(rev,"delete",sid="synthetic-a")
        self.assertNotIn("DelSched",e.calls);self.assertIsNone(e.schedule_store.data)

    async def test_readback_lost_ack_and_mismatch_no_retry(self):
        e=ScheduleEditor();rev=p.schedule_revision(e.records);e.lost_ack=True
        r=await e.save_schedule(rev,"toggle",sid="synthetic-a",enabled=False)
        self.assertTrue(r["warning"]);self.assertEqual(e.calls.count("ModSched"),1)
        e.no_apply=True
        with self.assertRaisesRegex(ValueError,"abweichend"): await e.save_schedule(r["schedule_revision"],"toggle",sid="synthetic-a",enabled=True)
        self.assertEqual(e.calls.count("ModSched"),2)
        e=ScheduleEditor();e.mutate_other=True
        with self.assertRaisesRegex(ValueError,"abweichend"): await e.save_schedule(p.schedule_revision(e.records),"toggle",sid="synthetic-a",enabled=False)
        self.assertEqual(e.calls.count("ModSched"),1)
        e=ScheduleEditor();e.read_fails_after_write=True
        with self.assertRaisesRegex(ValueError,"status unklar"): await e.save_schedule(p.schedule_revision(e.records),"delete",sid="synthetic-a")
        self.assertEqual(e.calls.count("DelSched"),1)

if __name__=="__main__":unittest.main()
