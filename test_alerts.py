import threading
import unittest
from unittest.mock import patch
from journal import Journal
from alerts import pending
import home
import push

class AlertTests(unittest.TestCase):
    def setUp(self):
        self.j=j=Journal(":memory:")
        self.addCleanup(j.db.close)
        self.cfg=dict(push.DEFAULTS,enabled=True,since=100)
        self.cid=j.create(100,"Private name",targets={"1":[120,130,80]},smokerGoal=225)
        for i in range(11):
            j.ingest([dict(n=1,t=100+i*60,v=100+i)],100+i*60)

    def messages(self,t):
        return [msg for key,msg in pending(self.j,t,self.cfg)]

    def test_eta_grill_and_stale(self):
        self.assertEqual(len(self.messages(700)),1)
        self.assertIn("15 minutes",self.messages(700)[0])
        for i in range(11):
            t=100+i*60
            self.j.ingest([dict(n=6,t=t,v=115)],t,"gmg","Connected")
        self.assertEqual(self.messages(700),["Smoker temperature is below the planned range."])
        self.assertEqual(self.messages(800),[])

    def test_review(self):
        self.j.finish(self.cid,700,700)
        self.assertFalse(self.messages(2499))
        self.assertIn("photo",self.messages(2500)[0])
        self.cfg["since"]=2501
        self.assertFalse(self.messages(2600))

    @patch("push.vault.load",return_value="dummy")
    @patch("push.send")
    def test_delivery(self,send,load):
        lock=threading.Lock()
        j=self.j
        self.assertFalse(push.deliver(j,lock,700))
        load.assert_not_called()
        j.set("push",self.cfg)
        j.ingest([dict(n=1,t=710,v=131)],710)
        send.side_effect=OSError()
        with self.assertRaises(OSError): push.deliver(j,lock,710)
        send.side_effect=None
        self.assertTrue(push.deliver(j,lock,720))
        send.assert_called_with("dummy","Channel 1 reached its target.")
        self.assertTrue(push.deliver(j,lock,730))
        send.assert_called_with("dummy","Channel 1 reached the high alert limit.")
        self.assertFalse(push.deliver(j,lock,740))
