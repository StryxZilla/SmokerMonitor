import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import extras
from journal import Journal

def row(t,v=115,n=1):
    return dict(t=t,v=v,n=n,label="Food",status="Live")

class Reliability(unittest.TestCase):
    def setUp(self):
        self.j=Journal(":memory:")
        self.addCleanup(self.j.db.close)
        self.t=int(time.time())
        self.cid=self.j.create(self.t-700,"Original",targets={"1":[155,None,None]})

    def test_crash_mid_write(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db"
            code="""import os,sys,time
from journal import Journal
j=Journal(sys.argv[1])
t=int(time.time())
with j.db:
    cid=j.create(t-60,"Cook",notes="Saved")
    j.ingest([dict(n=1,v=84,t=t)],t)
j.q("update cooks set info='{}'")
os._exit(29)
"""
            proc=subprocess.run([sys.executable,"-c",code,str(db)],cwd=Path(__file__).parent)
            self.assertEqual(proc.returncode,29)
            for _ in range(2):
                j=Journal(db)
                try:
                    with j.db: j.check_interruption(time.time(),True)
                    self.assertIn("Saved",j.active()["info"])
                    self.assertEqual(len(j.detail(1)["points"]),1)
                    self.assertIsNone(j.get("recovery"))
                    self.assertEqual(j.q("pragma integrity_check").fetchone()[0],"ok")
                finally: j.db.close()

    def interrupt(self):
        self.j.ingest([row(self.t-120)],self.t-120)
        self.j.ingest([row(self.t+2700)],self.t+2700)
        self.j.ingest([row(self.t+2700)],self.t+2701)
        self.assertEqual(self.j.state(self.t+2701)["recovery"]["buffered"],1)
        self.assertEqual(len(self.j.detail(self.cid)["points"]),1)

    def test_resume(self):
        self.interrupt()
        cmd=dict(action="recover",choice="resume",id=self.cid)
        self.j.recover(cmd,self.t+2701)
        self.assertEqual(len(self.j.detail(self.cid)["points"]),2)
        self.assertEqual(self.j.active()["id"],self.cid)
        with self.assertRaises(ValueError): self.j.recover(cmd,self.t+2702)

    def test_split(self):
        self.interrupt()
        cid=self.j.recover(dict(choice="split",id=self.cid),self.t+2701)
        self.assertNotEqual(cid,self.cid)
        self.assertEqual(len(self.j.detail(cid)["points"]),1)
        self.assertEqual(self.j.q("select stop from cooks where id=?",(self.cid,)).fetchone()[0],self.t-120)

    def test_finish_at_last(self):
        self.interrupt()
        self.j.recover(dict(choice="finish",id=self.cid),self.t+2701)
        self.assertIsNone(self.j.active())
        self.assertFalse(self.j.get("recovery"))

    def test_history_without_dashboard(self):
        for i in range(10):
            t=self.t-540+60*i
            self.j.ingest([row(t,100+i)],t)
        before=self.j.detail(self.cid)["predictions"]
        self.assertIsNotNone(before[-1]["eta"])
        self.j.change(dict(action="save",id=self.cid,info={"targets":{"1":[165,None,None]}}))
        after=self.j.detail(self.cid)["predictions"]
        self.assertEqual(after[:-1],before)
        self.assertEqual(after[-1]["target"],165)
        self.j.change(dict(action="placement",id=self.cid,n=1,role="ambient",location="rack"))
        self.assertEqual(len(self.j.detail(self.cid)["moves"]),1)
        self.assertNotIn("minutes",self.j.state(self.t)["rows"][0]["forecast"])

    def test_weather_opt_in(self):
        lock=threading.Lock()
        with patch("extras.weather_json",return_value={"current":{"time":self.t,"temperature_2m":42}}) as call:
            extras.weather_once(self.j,lock)
            call.assert_not_called()
            self.j.set("weather",dict(lat=40,lon=-73))
            for _ in range(2): extras.weather_once(self.j,lock)
            self.assertEqual(call.call_count,1)
            self.assertEqual(self.j.detail(self.cid)["outdoor"][0]["v"],42)

    def test_photo_and_time(self):
        from PIL import Image
        import pillow_heif
        pillow_heif.register_heif_opener()
        for fmt in ("JPEG","HEIF","PNG"):
            f=io.BytesIO()
            Image.new("RGB",(50,60),"red").save(f,format=fmt)
            self.assertTrue(extras.photo(f.getvalue())["photo"].startswith("data:image/jpeg;base64,"))
        cmd=dict(action="save",id=self.cid,info={},photo=extras.photo(f.getvalue())["photo"])
        self.j.change(cmd)
        self.j.change(cmd)
        self.assertEqual(len(self.j.detail(self.cid)["photos"]),1)
        self.j.change(dict(action="tag",photoId=1,id=self.cid,t=self.t-200))
        self.assertEqual(self.j.state(self.t)["photoTimes"]["1"],self.t-200)
        with self.assertRaises(ValueError):
            self.j.change(dict(action="tag",photoId=1,id=self.cid,t=self.t+100))
