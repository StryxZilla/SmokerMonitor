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

def forecast(points,row,target,now):
    """Estimate target crossing from measured data only. Bounds are scenarios."""
    from statistics import median
    t,current=row.get("t"),row.get("v")
    if current is None or t is None or not -10<=now-t<=90: return {}
    def tail(n,end,seconds,gap):
        out=[]
        for channel,x,v in reversed(points):
            if x<end-seconds: break
            if channel!=n or x>end: continue
            if (out[-1][0] if out else end)-x>gap: break
            out.append((x,v))
        return out[::-1]
    trace=tail(row["n"],t,900,120)
    if len(trace)<4 or trace[-1][0]!=t or t-trace[0][0]<180:
        return dict(reason="Learning trend")
    def slope(seconds):
        samples=[p for p in trace if p[0]>=t-seconds]
        # Median of separated slopes reduces sensitivity to individual spikes.
        return median((v-u)*60/(y-x) for i,(x,u) in enumerate(samples)
                      for y,v in samples[i+1:] if y-x>=75)
    if not any(x<=t-75 for x,v in trace if x>=t-240): return {}
    fast,medium,long=[slope(s) for s in (240,480,900)]
    rate=.65*fast+.25*medium+.10*long
    result=dict(rate=rate,source="Signals")
    if not target or target<=current: return result
    if re.search(r"\b(pit|ambient|grill|chamber|smoker|air)\b",row.get("label") or "",re.I):
        return dict(result,reason="Below target")
    if fast<.06 or rate<.06:
        return dict(result,reason="Cooling" if fast<-.1 else "Plateau")
    if abs(current-median(v for _,v in trace[-3:]))>max(6,abs(rate)*2):
        return dict(result,reason="Probe changed")
    # Use only sustained measurements. Socket and pit can differ by location.
    temps={}
    for n in (5,6,7):
        data=tail(n,now,240,90)
        if len(data)>=3 and now-data[0][0]>=120:
            temps[n]=median(v for _,v in data)
    pit=temps.get(5)
    probes=[temps[n] for n in (6,7) if n in temps]
    divergence=0
    minutes=(target-current)/rate
    if temps:
        ambient=mean(probes) if probes else pit
        if pit is not None and probes:
            divergence=abs(ambient-pit)
            weight=.25 if divergence>35 else .75
            ambient=weight*ambient+(1-weight)*pit
        spread=max(temps.values())-min(temps.values())
        result.update(source="GMG",disagree=spread>35)
        if ambient<=target+1:
            return dict(result,reason="Check pit heat")
        # Integrate exponential heating at the current inferred local slope.
        minutes=(ambient-current)/rate*math.log1p((target-current)/(ambient-target))
        divergence=max(divergence,spread)
    if minutes>720: return dict(result,reason="ETA uncertain")
    variation=abs(fast-medium)/rate+.35*abs(medium-long)/rate
    uncertainty=min(.70,.10+.5*variation+min(.25,divergence/250)+(.15 if t-trace[0][0]<420 else 0))
    return dict(result,minutes=minutes,early=minutes*(1-uncertainty),late=minutes*(1+uncertainty))

def add_forecasts(j,rows,now,grill):
    active=j.active()
    if not active: return
    import json
    info=json.loads(active["info"])
    targets=info.get("targets",{})
    setup=info.get("setup",{})
    points=list(j.q("select n,t,v from samples where cook=? and t>=? order by t",(active["id"],now-1000)))
    available={r["n"] for r in (grill or {}).get("rows",[]) if r.get("v") is not None}
    points=[p for p in points if p[0]<=4 or p[0] in available]
    for row in rows:
        n=str(row["n"])
        sensor=setup.get(n,{})
        if sensor.get("role") in ("pit","ambient","unknown"):
            row["forecast"]=dict(reason="Below target")
            continue
        if j.get("recovery"):
            row["forecast"]=dict(reason="Interrupted")
            continue
        filtered=[p for p in points if p[1]>=sensor.get("since",0) and
                  (p[0]<=4 or (setup.get(str(p[0]),{}).get("role") not in ("food","unknown") and
                               p[1]>=setup.get(str(p[0]),{}).get("since",0)))]
        reading=dict(row,label="Food") if sensor.get("role")=="food" else row
        row["forecast"]=forecast(filtered,reading,targets.get(n,[None])[0],now)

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
        if state.get("recovery"): continue
        for row in state["rows"]:
            n,v=row["n"],row["v"]
            if v is None: continue
            target,high,low=info.get("targets",{}).get(str(n),[None]*3)
            if target and v>=target and config["target"] and new(f"{n}:target:{target}"):
                yield f"{cid}:{n}:target:{target}",f"Channel {n} reached its target."
            elif target and v<target and config["eta"] and new(f"{n}:eta:{target}") and new(f"{n}:target:{target}") and row.get("forecast",{}).get("minutes",math.inf)<=config["lead"]:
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
