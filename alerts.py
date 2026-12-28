"""Local alert decisions. Only fixed phrases may be delivered."""
import math
import re
from statistics import mean

def chamber(state):
    grill=state.get("grill") or {}
    now=state["now"]
    if grill.get("status")!="Connected" or now-grill["t"]>90:
        return []
    rows=[r for r in grill["rows"] if r["n"] in (5,6,7) and r["v"] and -10<=now-r["t"]<=90]
    return [r for r in rows if r["n"]!=5] or rows

def eta(points,row,target,heat,now):
    t=row["t"]
    series=[(x,v) for n,x,v in points if n==row["n"] and t-600<=x<=t]
    def gaps(s,limit):
        return len(s)<3 or any(b[0]-a[0]>limit for a,b in zip(s,s[1:]))
    if gaps(series,120) or t-series[0][0]<180 or series[-1][0]!=t:
        return math.inf
    start,first=series[0]
    current=row["v"]
    rate=(current-first)*60/(t-start)
    if rate<.08 or current>=target:
        return math.inf
    linear=(target-current)/rate
    if not heat or re.search(r"\b(pit|ambient|grill|chamber|smoker|air)\b",row.get("label") or "",re.I):
        return linear
    traces=[[(x,v) for n,x,v in points if n==r["n"] and start<=x<=now] for r in heat]
    if any(gaps(s,90) or s[0][0]>start+90 or now-s[-1][0]>90 for s in traces):
        return linear
    gap=mean(mean(v for x,v in s) for s in traces)-(current+first)/2
    recent=mean(mean(v for x,v in s if now-x<=90) for s in traces)
    temp=(recent+mean(r["v"] for r in heat))/2
    if gap<5 or temp<=target:
        return math.inf
    return gap/rate*math.log((temp-current)/(temp-target))

def pending(j,now,config):
    state=j.state(now)
    heat=chamber(state)
    sent=j.get("alertsSent",{})
    for cook in state["cooks"]:
        info=cook["info"]
        cid=cook["id"]
        def new(key):
            return f"{cid}:{key}" not in sent
        if cook["stop"] is not None:
            due=info.get("reviewAt")
            if config["review"] and due and config["since"]<=due<=now and new("review"):
                yield f"{cid}:review","Time for a photo and tasting notes. How did it turn out?"
            continue
        points=list(j.q("select n,t,v from samples where cook=? and t>=? order by t",(cid,now-700)))
        for row in state["rows"]:
            n,v=row["n"],row["v"]
            if v is None: continue
            target,high,low=info.get("targets",{}).get(str(n),[None]*3)
            if target and v>=target and config["target"] and new(f"{n}:target:{target}"):
                yield f"{cid}:{n}:target:{target}",f"Channel {n} reached its target."
            elif target and v<target and config["eta"] and new(f"{n}:eta:{target}") and new(f"{n}:target:{target}") and eta(points,row,target,heat,now)<=config["lead"]:
                yield f"{cid}:{n}:eta:{target}",f"Channel {n} may reach its target within {config['lead']} minutes."
            for name,limit in (("high",high),("low",low)):
                key=f"{n}:{name}:{limit}"
                if config["limits"] and limit is not None and new(key) and (v>=limit if name=="high" else v<=limit):
                    yield f"{cid}:{key}",f"Channel {n} reached the {name} alert limit."
        goal=info.get("smokerGoal")
        if goal and heat and config["pit"]:
            delta=mean(r["v"] for r in heat)-float(goal)
            direction="above" if delta>0 else "below"
            key=f"pit:{goal}:{direction}"
            if abs(delta)>=config["band"] and new(key):
                yield f"{cid}:{key}",f"Smoker temperature is {direction} the planned range."
