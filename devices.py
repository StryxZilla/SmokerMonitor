"""Read-only sources. All downstream temperatures are Fahrenheit."""
import math, random, json, time
from datetime import datetime
from urllib.request import Request, build_opener, HTTPRedirectHandler

def timestamp(value):
    if isinstance(value,(int,float)):
        return value / 1000 if value > 1e11 else value
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timezone required")
    return dt.timestamp()

def normalize(c, now):
    status=str(c.get("status","")).upper().strip()
    row=dict(n=int(c["number"]), label=c.get("label") or "Probe "+str(c["number"]),
             status=status or "Unknown", t=None, v=None, alarm=bool(c.get("alarming")),
             low=None,high=None,raw=c.get("lastTelemetrySaved"))
    try:
        row["t"]=timestamp(row["raw"])
    except (ValueError,TypeError,AttributeError):
        pass
    if c.get("probeFailed") or c.get("enabled") is False:
        row["status"]="Failed / disabled"
    elif status in ("NORMAL","CONNECTED","OK","ACTIVE","VALID","READING","GOOD","HIGH","LOW"):
        # The native alarm and measurement can arrive together.
        marker=status if status in ("HIGH","LOW") else str(c.get("value")).strip().upper()
        if marker in ("HIGH","LOW"):
            row.update(alarm=True,alarmStatus=marker)
        unit=str(c.get("units","")).upper().strip("° ")
        def convert(x):
            if type(x) not in (int,float) or not math.isfinite(x): return None
            if unit in ("C","CELSIUS"): return round(x*1.8+32,2)
            if unit in ("F","FAHRENHEIT"): return x
        row.update(low=convert(c.get("alarmLow")),high=convert(c.get("alarmHigh")))
        if row["t"] is None or not -10<=now-row["t"]<=90:
            row["status"]="Stale"
            if row["t"] is not None and 0<row["t"]<now-90:
                row["historical"]=convert(c.get("value"))
        elif convert(c.get("value")) is None:
            row["status"]=row["alarmStatus"]+" · no reading" if row.get("alarmStatus") else "Invalid"
        else:
            row.update(v=convert(c["value"]),status="Live")
    return row

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

class Signals:
    def __init__(self,key):
        self.key=key
    def fetch(self,path):
        assert path in ("me","devices")
        req=Request("https://cloud.thermoworks.com/api/v1/"+path,
                    headers={"Authorization":"Bearer "+self.key})
        with build_opener(NoRedirect).open(req,timeout=12) as f:
            return json.load(f)
    def read(self):
        data=self.fetch("devices")
        if isinstance(data,dict): data=data.get("devices",data.get("data",[]))
        if isinstance(data,dict): data=data.get("devices",[])
        matches=[d for d in data if "signal" in str(d.get("model","")).lower() or "signal" in str(d.get("type","")).lower()]
        if len(matches)!=1: raise ValueError("Expected one Signals")
        d=matches[0]
        return [normalize(dict(c,units=c.get("units") or d.get("displayUnits")),time.time()) for c in d["channels"]]

class Demo:
    def __init__(self,start): self.start=start
    def read(self,now=None):
        t=int(now or time.time())//15*15
        m=(t-self.start)/60
        r=random.Random(t)
        vals=[44+150*(1-math.exp(-m/100)),40+153*(1-math.exp(-m/128)),
              229+6*math.sin(m*.48)+r.uniform(-2,2)-23*math.exp(-((m-53)/2)**2),86.5]
        return [normalize(dict(number=i,label=label,value=round(v,1),units="F",
               lastTelemetrySaved=t if i<4 else t-86400,status="NORMAL" if i<4 else "NO PROBE",
               alarmHigh=[165,165,265,None][i-1]),t)
               for i,(label,v) in enumerate(zip(["Flat","Point","Pit","Spare"],vals),1)]
