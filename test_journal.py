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
    def test_cloud(self):
        with patch.object(Signals,"fetch",return_value={"devices":[{"model":"Signals","channels":[dict(number=1,status="NORMAL",value=123,units="F",lastTelemetrySaved=self.t)]}]}) as call:
            self.assertEqual(Signals("test").read()[0]["v"],123)
            call.assert_called_once_with("devices")
    def test_budget(self):
        j=self.j
        self.assertTrue(j.reserve(100))
        self.assertFalse(j.reserve(120))
        self.assertTrue(j.reserve(121))
        j.db.executemany("insert into requests values(?)",[(130,)]*2898)
        self.assertFalse(j.reserve(700))
        self.assertTrue(j.reserve(87000))
        self.assertEqual(retry_after(HTTPError("",429,"",{"Retry-After":"180"},None),0),180)
    def test_auto(self):
        j=self.j
        for i in [0,0,1,2]:
            self.t+=60 if i else 0
            j.ingest([self.row(value=70+2*i)],self.t)
        cid=j.active()["id"]
        self.assertEqual(len(j.detail(cid)["points"]),3)
        self.assertIsNone(j.state(self.t+91)["rows"][0]["v"])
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
