"""Read-only Green Mountain Grills telemetry. No control methods."""
import math
import time

LABELS=("GMG pit","GMG probe 1","GMG probe 2","GMG setpoint")
KEYS=("temp","probe1_temp","probe2_temp","grill_set_temp")

def decode(status,t):
    if status.get("powerState") not in (1,3):
        return []
    rows=[]
    for n,(label,key) in enumerate(zip(LABELS,KEYS),5):
        v=status.get(key)
        # Open circuits can differ between sockets. Suppress suspect high probes.
        maximum=525 if n in (6,7) else 650
        reason="No reading" if v is None else "Outside supported range"
        if type(v) not in (int,float) or not 0<v<=maximum:
            v=None
        rows.append(dict(n=n,label=label,t=t,v=v,status="Live" if v else "Unavailable",reason=None if v else reason))
    return rows

class LocalGrill:
    def __init__(self,discover,target=None):
        self.discover=discover
        self.target=target
        self.grill=None

    def read(self):
        if not self.grill:
            devices=self.discover(target=self.target)
            if len(devices)!=1:
                return [],"Multiple grills · specify GMG_IP" if devices else "Waiting for Wi-Fi"
            self.grill=devices[0]
        try:
            status=self.grill.status(retries=2)
            rows=decode(status,time.time())
            return rows,"Connected" if rows else "Off or cooling"
        except Exception:
            self.grill=None
            raise

class MockGrill:
    def __init__(self,start,setting=230):
        self.start=start
        self.setting=setting

    def read(self,t=None):
        t=int(t or time.time())//15*15
        m=(t-self.start)/60
        pit=self.setting+5*math.sin(.48*m)-23*math.exp(-((m-53)/2)**2)
        return decode(dict(powerState=1,temp=round(pit),probe1_temp=round(pit-7+3*math.cos(m*.41)),
                           probe2_temp=round(pit+6+4*math.sin(m*.33)),grill_set_temp=self.setting),t),"Simulated"
