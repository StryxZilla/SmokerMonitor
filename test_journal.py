import unittest, tempfile, sqlite3, time
from pathlib import Path
from unittest.mock import patch
from journal import Journal
from devices import normalize, Signals, Demo
from app import retry_after
from urllib.error import HTTPError

class Tests(unittest.TestCase):
    def setUp(self):
        self.j=Journal(":memory:")
        self.addCleanup(self.j.db.close)
        self.t=int(time.time())
    def row(self,**keys):
        c=dict(number=1,units="F",status="NORMAL",value=85,lastTelemetrySaved=self.t)
        c.update(keys)
        return normalize(c,self.t)
    def test_freshness(self):
        for args in [dict(status="NO PROBE"),dict(probeFailed=True),dict(enabled=False),dict(value=None),dict(lastTelemetrySaved=self.t-91),dict(status="unexpected")]:
            self.assertIsNone(self.row(**args)["v"])
        self.assertEqual(self.row(units="C",value=10)["v"],50)
    def test_native_alarm_keeps_measurements(self):
        cid=self.j.create(self.t-120,"Alarm test")
        for status in ("HIGH","LOW"):
            row=self.row(status=status.lower(),units="C",value=60,alarming=False,alarmHigh=59)
            self.assertEqual(row["v"],140)
            self.assertTrue(row["alarm"])
            self.assertEqual(row["alarmStatus"],status)
            self.assertEqual(row["high"],138.2)
            self.j.ingest([row],self.t)
            self.j.ingest([row],self.t)
            self.t+=16
        self.assertEqual([p[2] for p in self.j.detail(cid)["points"]],[140,140])

    def test_alarm_without_usable_measurement(self):
        cid=self.j.create(self.t-120,"Alarm test")
        for value in ("HIGH","LOW"):
            self.assertEqual(self.row(value=value)["status"],value+" · no reading")
        for value in (None,"HIGH","LOW",float("nan")):
            row=self.row(status="HIGH",value=value,alarmHigh=135)
            self.assertIsNone(row["v"])
            self.assertIn("no reading",row["status"])
            self.j.ingest([row],self.t)
        self.assertEqual(self.j.detail(cid)["points"],[])
        for flags in (dict(enabled=False),dict(probeFailed=True),dict(units="unknown")):
            self.assertIsNone(self.row(status="LOW",**flags)["v"])
        late=self.row(status="HIGH",lastTelemetrySaved=self.t-100)
        self.assertIsNone(late["v"])
        self.assertEqual(late["status"],"Stale")
        self.j.ingest([late],self.t)
        self.assertEqual(self.j.detail(cid)["points"],[[1,self.t-100,85]])

    def test_cloud(self):
        with patch.object(Signals,"fetch",return_value={"devices":[{"model":"Signals","channels":[dict(number=1,status="NORMAL",value=123,units="F",lastTelemetrySaved=self.t)]}]}) as call:
            self.assertEqual(Signals("test").read()[0]["v"],123)
            call.assert_called_once_with("devices")
    def test_budget(self):
        j=self.j
        self.assertTrue(j.reserve(100))
        self.assertFalse(j.reserve(115))
        self.assertTrue(j.reserve(116))
        j.db.executemany("insert into requests values(?)",[(130,)]*2898)
        self.assertFalse(j.reserve(700))
        self.assertTrue(j.reserve(87000))
        self.assertEqual(retry_after(HTTPError("",429,"",{"Retry-After":"180"},None),0),180)
    def test_capture_and_merge(self):
        from datetime import datetime, timezone
        j=self.j
        cid=j.create(self.t,"Test",lessons="Keep")
        for k in range(200):
            t=self.t+k*16
            rows=[normalize(dict(number=n,units="F",status="NORMAL",value=85,lastTelemetrySaved=t),t) for n in range(1,5)]
            for _ in range(2): j.ingest(rows,t)
        j.finish(cid,t,t)
        stamp=lambda x:datetime.fromtimestamp(x,timezone.utc).isoformat()
        csv=f"Time,A,B\n{stamp(self.t)},92,90\n{stamp(self.t+8)},89,87"
        self.assertEqual(j.archive("",csv,cid),dict(added=2,total=802))
        self.assertEqual(j.archive("",csv,cid)["added"],0)
        self.assertEqual(j.q("select v from samples where n=1 and t=?",(self.t,)).fetchone()[0],85)
        self.assertIn("Keep",j.q("select info from cooks").fetchone()[0])
    def test_account_spacing(self):
        self.j.configure_polling(dict(rateLimit=dict(perMinute=2,perDay=1000),recommendedPollSeconds=25))
        self.assertEqual(self.j.spacing(),31)
        self.assertEqual(self.j.get("budget"),970)
    def test_auto(self):
        j=self.j
        for i in [0,0,1,2]:
            self.t+=60 if i else 0
            j.ingest([self.row(value=70+2*i)],self.t)
        cid=j.active()["id"]
        self.assertEqual(len(j.detail(cid)["points"]),3)
        self.assertIsNone(j.state(self.t+91)["rows"][0]["v"])
        for offset in range(60,1801,60): j.ingest([],self.t+offset)
        j.ingest([],self.t+1801)
        self.assertFalse(j.active())
        self.assertEqual(len(j.detail(cid)["events"]),1)
        self.assertIn("reviewAt",j.state(self.t)["cooks"][0]["info"])
    def test_review_and_mirror(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"a.db"
            j=Journal(path)
            with j.db:
                cid=j.create(self.t,"Steak",recipe="Pepper",rating=5,notes="Juicy",targets={"1":[100,90,None]})
                j.change(dict(action="delay",minutes=7))
                j.change(dict(action="end",id=cid))
                j.change(dict(action="plan",copy=cid,title="Second steak",meat=""))
            j.db.close()
            j=Journal(path)
            try:
                c=j.state(self.t)["cooks"][0]
                self.assertAlmostEqual(c["info"]["reviewAt"]-c["stop"],420)
                j.change(dict(action="start",title="Second steak"))
                info=next(c["info"] for c in j.state(self.t)["cooks"] if not c["stop"])
                self.assertEqual(info["recipe"],"Pepper")
                self.assertNotIn("rating",info)
                self.assertNotIn("notes",info)
                j.change(dict(action="save",id=cid,info={"notes":"Updated"}))
                self.assertNotIn("reviewAt",j.state(self.t)["cooks"][0]["info"])
            finally: j.db.close()
    def test_csv(self):
        data="Time,Edge,Pit\n2024-01-01T12:00:00-06:00,94,220\n2024-01-01T12:01:00-06:00,,222"
        cid=self.j.archive("Old",data)
        self.assertEqual(len(self.j.detail(cid)["points"]),3)
        with self.assertRaises(ValueError): self.j.archive("Duplicate",data)
        with self.assertRaises(ValueError): self.j.archive("Invalid",data.replace("-06:00",""))
    def test_mock(self):
        self.assertIsNone(Demo(self.t).read()[-1]["v"])
    def test_grill(self):
        from grill import decode
        status=dict(powerState=1,temp=243,probe1_temp=217,probe2_temp=607,grill_set_temp=225)
        rows=decode(status,self.t)
        self.assertEqual([r["v"] for r in rows],[243,217,None,225])
        self.assertFalse(decode(dict(status,powerState=0),self.t))
        for t in range(self.t-60,self.t+1,30):
            self.j.ingest(decode(status,t),t,"gmg","Connected")
        cid=self.j.active()["id"]
        self.j.ingest([self.row()],self.t)
        self.assertEqual({n for n,t,v in self.j.detail(cid)["points"]},{1,5,6,8})
        self.assertEqual(self.j.state(self.t+91)["grill"]["rows"],[])
        self.j.ingest([],self.t+95,"gmg","Offline")
        self.assertTrue(self.j.active())
    def test_setpoint_alone(self):
        from grill import decode
        for t in range(self.t-60,self.t+1,30):
            self.j.ingest(decode(dict(powerState=1,grill_set_temp=225),t),t,"gmg")
        self.assertFalse(self.j.active())
    def test_plan_categories(self):
        self.j.change(dict(action="plan",title="Roast",protein="Beef",cut="Brisket",meat="4 lb"))
        self.j.change(dict(action="start",title="Roast"))
        info=self.j.state(self.t)["cooks"][0]["info"]
        self.assertEqual((info["protein"],info["cut"]),("Beef","Brisket"))
    def test_grill_reconnect(self):
        from grill import LocalGrill
        from unittest.mock import Mock
        grill=Mock()
        grill.status.side_effect=[TimeoutError(),dict(powerState=1,temp=211)]
        find=Mock(return_value=[grill])
        adapter=LocalGrill(find)
        with self.assertRaises(TimeoutError): adapter.read()
        self.assertEqual(adapter.read()[0][0]["v"],211)
        self.assertEqual(find.call_count,2)
        self.assertEqual(len(grill.method_calls),2)
    def test_benchmark_override(self):
        j=self.j
        ref=j.create(1,"Reference",2,targets={"1":[165,160,None]},smokerGoal=225)
        j.change(dict(action="plan",copy=ref,title="New",meat="",targets={"1":[177,160,None]},smokerGoal=240))
        j.change(dict(action="start",title="New"))
        new,old=j.state(self.t)["cooks"]
        self.assertEqual(new["info"]["targets"]["1"],[177,160,None])
        self.assertEqual(new["info"]["smokerGoal"],240)
        self.assertEqual(old["info"]["targets"]["1"][0],165)
        self.assertEqual(old["info"]["smokerGoal"],225)
        with self.assertRaises(ValueError):
            j.goals({"targets":{"1":[-1,None,None]}})
    def test_gallery(self):
        j=self.j
        cid=j.create(1,"Roast",2)
        img="data:image/jpeg;base64,AA=="
        j.change(dict(action="save",id=cid,info={},photo=img))
        self.assertEqual(j.state(self.t)["cooks"][0]["images"],["/photo/1"])
        self.assertEqual(j.detail(cid)["photos"],[img])

    def test_manual_pre_roll_and_delayed_readings(self):
        j=self.j
        j.ingest([self.row(lastTelemetrySaved=self.t-60)],self.t)
        with patch("journal.time.time",return_value=self.t):
            cid=j.change(dict(action="start",title="Dinner"))
        self.assertEqual(j.active()["start"],self.t-60)
        late=normalize(dict(number=1,value=90,units="F",status="NORMAL",
                            lastTelemetrySaved=self.t+30),self.t+180)
        self.assertIsNone(late["v"])
        j.ingest([late],self.t+180)
        j.ingest([late],self.t+181)
        self.assertEqual(j.detail(cid)["points"],[[1,self.t-60,85],[1,self.t+30,90]])
        self.assertIsNone(j.state(self.t+181)["rows"][0]["v"])
        j.finish(cid,self.t+200,self.t+200)
        j.ingest([normalize(dict(number=2,lastTelemetrySaved=self.t+110,units="F",status="NORMAL",value=92),self.t+300)],self.t+300)
        self.assertEqual(len(j.detail(cid)["points"]),3)

    def test_goals_preserve_history(self):
        j=self.j
        cid=j.create(self.t,"Cook",targets={"1":[140,150,None]},smokerGoal=225)
        change=dict(action="save",id=cid,info=dict(targets={"1":[145,150,None]},smokerGoal=235))
        j.change(change)
        j.change(change)
        events=j.detail(cid)["events"]
        self.assertEqual(len(events),2)
        self.assertEqual({e["n"] for e in events},{1,0})
        self.assertEqual(j.state(self.t)["cooks"][0]["info"]["targets"]["1"],[145,150,None])
        j.finish(cid,self.t+10,self.t+10)
        with self.assertRaises(ValueError): j.change(change)

    def test_full_day_budget(self):
        j=self.j
        t=100
        while t<=86500:
            self.assertTrue(j.reserve(t))
            delay=j.spacing()
            self.assertTrue(16<=delay<=60)
            t+=delay
        self.assertLessEqual(j.q("select count(*) from requests").fetchone()[0],2900)

    def test_event_time_and_edit(self):
        j=self.j
        cid=j.create(self.t-300,"Cook")
        event=dict(action="event",id=cid,n=1,note="Wrap",t=self.t-190)
        j.change(event)
        old=j.detail(cid)["events"][0]
        self.assertEqual(old["t"],self.t-190)
        j.finish(cid,self.t,self.t)
        event.update(eventId=old["eventId"],t=self.t-100,note="Rest")
        j.change(event)
        self.assertEqual(j.detail(cid)["events"],[{**old,"t":self.t-100,"note":"Rest"}])
        for t in [self.t-400,self.t+30]:
            with self.assertRaises(ValueError): j.change(dict(event,t=t))
        j.change(dict(event,id=cid,t=self.t-150,note="Note"))
        other=j.create(self.t-300,"Other",self.t)
        with self.assertRaises(ValueError): j.change(dict(event,id=other))

    def test_review_survives_photos_and_metadata(self):
        j=self.j
        cid=j.create(self.t-600,"Cook")
        j.finish(cid,self.t,self.t)
        def pending():
            return j.state(self.t)["cooks"][0]["info"].get("reviewAt")
        due=pending()
        self.assertEqual(due,self.t+1800)
        for i in range(4):
            j.change(dict(action="save",id=cid,info={},photo=f"data:image/jpeg;base64,A{i}=="))
            self.assertEqual(pending(),due)
        j.change(dict(action="save",id=cid,info={"title":"New title","notes":"","rating":""}))
        self.assertEqual(pending(),due)
        j.change(dict(action="save",id=cid,info={},reviewed=True))
        self.assertIsNone(pending())
        self.assertEqual(len(j.detail(cid)["photos"]),4)
