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

class ForecastTests(unittest.TestCase):
    def predict(self,food,grill=()):
        from alerts import forecast
        pts=sorted([(n,60*i,v) for n,series in [(1,food),*grill] for i,v in enumerate(series)],key=lambda p:p[1])
        t=60*(len(food)-1)
        return forecast(pts,dict(n=1,v=food[-1],t=t),145,t)

    def test_robust_and_adaptive(self):
        food=list(range(100,116))
        self.assertEqual(self.predict(food)["minutes"],30)
        food[7]=200
        self.assertAlmostEqual(self.predict(food)["rate"],1)
        slowing=[100+2*i for i in range(11)]+[121,122,123,124,125]
        self.assertLess(self.predict(slowing)["rate"],1.4)
        self.assertNotIn("minutes",self.predict(food+[115]*5))

    def test_chamber_disagreement(self):
        food=list(range(100,116))
        pit=[190]*16
        fit=self.predict(food,[(5,pit),(6,[300]*16)])
        self.assertTrue(fit["disagree"])
        self.assertGreater(fit["minutes"],self.predict(food,[(6,[300]*16)])["minutes"])
        self.assertEqual(fit,self.predict(food,[(5,pit),(6,[300]*16),(8,[500]*16)]))
        self.assertNotIn("minutes",self.predict(food,[(5,[140]*16)]))
