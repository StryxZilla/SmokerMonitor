import sqlite3, json, time, csv, io, math, hashlib
from grill import MockGrill
from devices import Demo,timestamp

class Journal:
    def __init__(self,file):
        self.db=d=sqlite3.connect(file,check_same_thread=False)
        d.row_factory=sqlite3.Row
        self.q=d.execute
        d.executescript("""
        pragma journal_mode=WAL;
        create table if not exists cooks(id integer primary key,start real,stop real,info text);
        create unique index if not exists active on cooks((1)) where stop is null;
        create table if not exists samples(source text,n int,t real,v real,cook int,meta text,primary key(source,n,t));
        create index if not exists trace on samples(cook,t);
        create table if not exists events(cook int,t real,n int,note text);
        create table if not exists photos(id integer primary key,cook int,img text);
        create table if not exists requests(t real);
        create table if not exists settings(k text primary key,v text);
        create table if not exists predictions(cook integer,n integer,t real,target real,eta real,early real,late real,reason text,version text,primary key(cook,n,t));
        create table if not exists picture_times(photo integer primary key,t real);
        create table if not exists outdoor(cook integer,t real,v real,source text,primary key(cook,t));
        create table if not exists moves(cook integer,n integer,t real,setup text);
        create index if not exists photo_cooks on photos(cook);
        pragma user_version=2;
        """)
    def get(self,k,fallback=None):
        r=self.q("select v from settings where k=?",(k,)).fetchone()
        return json.loads(r[0]) if r else fallback
    def set(self,k,v):
        self.q("insert or replace into settings values(?,?)",(k,json.dumps(v)))
    def configure_polling(self,account):
        limits=account.get("rateLimit") or {}
        minute=int(limits.get("perMinute") or 4)
        day=int(limits.get("perDay") or 3000)
        self.set("budget",max(1,min(2900 if day<=3000 else day,int(day*.97))))
        self.set("interval",max(16,math.ceil(60/max(1,minute))+1,
                                int(account.get("recommendedPollSeconds") or 16)))

    def spacing(self):
        count,first,last=self.q("select count(*),min(t),max(t) from requests").fetchone()
        cap=self.get("budget",2900)
        # Keep enough requests to check once per reporting cycle until the window rolls.
        baseline=max(60,math.ceil(86400/cap))
        horizon=max(0,86400-((last or 0)-(first or 0)))
        fast=cap-count>math.ceil(horizon/baseline)+1
        return max(self.get("interval",16),0 if fast else baseline)

    def reserve(self,t):
        self.q("delete from requests where t<=?",(t-86400,))
        count,last=self.q("select count(*),max(t) from requests").fetchone()
        if count>=self.get("budget",2900) or (last and t-last<self.spacing()) or t<self.get("retry",0): return False
        self.q("insert into requests values(?)",(t,))
        return True
    def active(self):
        return self.q("select * from cooks where stop is null").fetchone()
    def create(self,t,title,stop=None,**info):
        return self.q("insert into cooks(start,stop,info) values(?,?,?)",(t,stop,json.dumps(dict(title=title,**info)))).lastrowid
    def check_interruption(self,t,launch=False):
        """Hold new observations separately until long interruptions are resolved."""
        row=self.active()
        if not row or self.get("recovery"): return
        cid=row["id"]
        last=self.q("select max(t) from samples where cook=? and n!=8",(cid,)).fetchone()[0] or row["start"]
        if t-max(last,self.get("resumed",0))>=1800:
            self.set("recovery",dict(id=cid,last=last,detected=t))
        elif launch and t-last>120:
            self.q("insert into events values(?,?,0,'Collector restarted')",(cid,t))

    def recover(self,b,now):
        pending=self.get("recovery")
        if not pending or pending["id"]!=b["id"] or b["choice"] not in ("resume","finish","split"): raise ValueError()
        cid=pending["id"]
        dest=cid
        if b["choice"]=="resume":
            self.q("insert into events values(?,?,0,'Recording resumed after interruption')",(cid,now))
        else:
            self.finish(cid,pending["last"],now)
            if b["choice"]=="split":
                start=self.q("select min(t) from samples where cook=?",(-cid,)).fetchone()[0] or now
                dest=self.create(start,"New cook")
            else:
                dest=None
                self.set("pause",now+1800)
        self.q("update samples set cook=? where cook=?",(dest,-cid))
        self.set("gap",False)
        self.set("recovery",None)
        self.set("resumed",now)
        self.set("heartbeat",now)
        return dest or cid

    def capture(self,t):
        from alerts import add_forecasts
        active=self.active()
        if not active or self.get("recovery"): return
        info=json.loads(active["info"])
        rows=self.get("rows",[])
        add_forecasts(self,rows,t,self.get("grill"))
        for r in rows:
            n=r["n"]
            target=info.get("targets",{}).get(str(n),[None])[0]
            f=r.get("forecast",{})
            previous=self.q("select target,reason from predictions where cook=? and n=? order by t desc limit 1",(active["id"],n)).fetchone()
            if not target or f.get("reason")=="Below target":
                if previous and previous[0] is not None:
                    self.q("insert or ignore into predictions values(?,?,?,null,null,null,null,?,?)",(active["id"],n,t,"Target off","trend-1"))
                continue
            reason="Reached" if r["v"] is not None and r["v"]>=target and t-(r.get("t") or 0)<=90 else f.get("reason")
            if not reason and "minutes" not in f: reason="Unavailable"
            def stamp(key):
                return r["t"]+60*f[key] if key in f else None
            self.q("insert or ignore into predictions values(?,?,?,?,?,?,?,?,?)",
                   (active["id"],n,t,target,stamp("minutes"),stamp("early"),stamp("late"),reason,"trend-1"))

    def ingest(self,rows,t,source="device",status=None):
        last_tick=self.get("heartbeat",t)
        if t-last_tick>=1800: self.check_interruption(t)
        self.set("heartbeat",t)
        pending=self.get("recovery")
        active=self.active()
        cid=active["id"] if active else None
        if source=="gmg":
            self.set("grill",dict(rows=rows,status=status,t=t))
        else:
            self.set("rows",rows)
            if rows: self.set("seen",t)
        fresh=[r for r in rows if r["v"] is not None]
        for r in rows:
            v=r["v"] if r["v"] is not None else r.get("historical")
            if v is None: continue
            stamp=r["t"]
            owner=cid if active and stamp>=active["start"] else None
            if pending and owner and stamp>pending["last"]: owner=-cid
            if owner is None and (r["v"] is None or active):
                prior=self.q("select id from cooks where start<=? and stop>=? and stop>=? order by stop desc limit 1",
                             (stamp,stamp,t-1800)).fetchone()
                if prior:
                    owner=prior[0]
                    if self.q("select 1 from samples where cook=? and n=? and t=?",(owner,r["n"],stamp)).fetchone(): continue
                elif r["v"] is None and stamp<t-900: continue
            self.q("insert or ignore into samples values(?,?,?,?,?,?)",(source,r["n"],stamp,v,owner,json.dumps(r)))
        if pending: return self.spacing()
        if not active:
            since=max(t-900,self.get("pause",0))
            for r in fresh:
                if r["n"]==8: continue
                series=self.q("select t,v from samples where cook is null and n=? and t>=? order by t",(r["n"],since)).fetchall()
                if len(series)>=3 and series[-1][0]-series[0][0]>=60 and (series[-1][1]-series[0][1]>=3 or min(x[1] for x in series[-3:])>=140):
                    start=self.q("select min(t) from samples where cook is null and t>=?",(since,)).fetchone()[0]
                    plan=self.get("plan") or {"title":"Detected cook"}
                    cid=self.create(start,**plan)
                    self.set("plan",None)
                    self.q("update samples set cook=? where cook is null and t>=?",(cid,start))
                    break
        elif any(r["n"]!=8 for r in fresh):
            self.set("gap",False)
        else:
            last=self.q("select max(t) from samples where n!=8 and cook=?",(cid,)).fetchone()[0] or active["start"]
            if t-last>=120 and not self.get("gap"):
                self.q("insert into events values(?,?,0,'Telemetry gap')",(cid,last))
                self.set("gap",True)
            if t-max(last,self.get("resumed",0))>=1800:
                if self.get("error") or (self.get("grill") or {}).get("status") in ("Unreachable · retrying","Waiting for Wi-Fi") and self.q("select 1 from samples where cook=? and n between 5 and 7 limit 1",(cid,)).fetchone():
                    self.check_interruption(t)
                else: self.finish(cid,last,t)
        if self.active() and (source=="device" or fresh): self.capture(t)
        return self.spacing() if cid or fresh or self.get("plan") else max(60,self.spacing())
    def finish(self,cid,stop,now):
        data=json.loads(self.q("select info from cooks where id=?",(cid,)).fetchone()[0])
        data["reviewAt"]=now+60*self.get("minutes",30)
        self.q("update cooks set stop=?,info=? where id=?",(stop,json.dumps(data),cid))

    def seed(self,t):
        if self.q("select count(*) from cooks").fetchone()[0]: return
        for days,title,rate,rating in [(7,"Oak smoked brisket",.9,5),(3,"Pepper crust brisket",1.12,4),(0,"Sunday brisket",1,None)]:
            start=t-days*86400-96*60
            end=start+4*3600 if days else t
            source=Demo(start)
            cid=self.create(start,title,end if days else None,meat="Beef brisket · 9 lb",equipment="GMG pellet smoker",recipe="Coarse pepper, kosher salt and oak pellets",rating=rating,notes=("Juicy flat with a peppery bark." if days else ""),targets={"1":[165,160,None],"2":[165,160,None],"3":[230,265,200]})
            for tick in range(start,end+1,30):
                for r in source.read(tick):
                    if r["v"] is not None:
                        self.q("insert into samples values(?,?,?,?,?,?)",("device",r["n"],r["t"],round(r["v"]*(rate if r["n"]<3 else 1),1),cid,json.dumps(r)))
            self.q("insert into events values(?,?,0,?)",(cid,start+3180,"Spritz · apple cider"))
        self.set("epoch",start)
    def demo_grill(self):
        if self.get("mockGrillSeeded"): return
        for cid,start,end in self.q("select id,start,stop from cooks where id<=3 and id in (select cook from samples where source='device')").fetchall():
            mock=MockGrill(start,{1:220,2:245,3:230}[cid])
            for tick in range(int(start),int(end or min(time.time(),start+86400))+1,30):
                for r in mock.read(tick)[0]:
                    self.q("insert or ignore into samples values('gmg',?,?,?,?,?)",(r["n"],r["t"],r["v"],cid,json.dumps(r)))
        self.set("mockGrillSeeded",True)

    def archive(self,title,content,existing=None,preview=False):
        rows=csv.reader(io.StringIO(content.lstrip("\ufeff")))
        header=next(rows)
        if not 2<=len(header)<=5: raise ValueError()
        samples={}
        for row in rows:
            if not row: continue
            t=timestamp(row[0].strip())
            if not 0<t<4102444800 or len(row)!=len(header): raise ValueError()
            for n,cell in enumerate(row[1:],1):
                if cell.strip().upper() in ("","NO PROBE","--","N/A"): continue
                v=float(cell)
                if not math.isfinite(v): raise ValueError()
                samples[n,t]=v
        times=[t for n,t in samples]
        source=hashlib.sha256(str(sorted(samples.items())).encode()).hexdigest()
        if existing is not None:
            row=self.q("select * from cooks where id=? and stop is not null",(existing,)).fetchone()
            if not row or max(times)<row["start"] or min(times)>row["stop"]: raise ValueError()
            before=self.db.total_changes
            known={(n,t) for n,t in self.q("select n,t from samples where cook=?",(existing,))}
            if preview:
                return dict(added=len(set(samples)-known),start=min(times),stop=max(times),channels=header[1:])
            self.db.executemany("insert or ignore into samples values(?,?,?,?,?,?)",
                [(source,n,t,v,existing,"{}") for (n,t),v in samples.items() if (n,t) not in known])
            added=self.db.total_changes-before
            if added:
                self.q("update cooks set start=min(start,?),stop=max(stop,?) where id=?",
                       (min(times),max(times),existing))
            return {"added":added,"total":len(known)+added}
        if self.q("select 1 from samples where source=?",(source,)).fetchone(): raise ValueError()
        cid=self.create(min(times),title,max(times),channels=header[1:])
        self.db.executemany("insert into samples values(?,?,?,?,?,?)",[(source,n,t,v,cid,"{}") for (n,t),v in samples.items()])
        return cid
    def detail(self,cid):
        return dict(predictions=[dict(r) for r in self.q("select * from predictions where cook=? order by t",(cid,))],
                    outdoor=[dict(r) for r in self.q("select * from outdoor where cook=? order by t",(cid,))],
                    moves=[dict(r) for r in self.q("select * from moves where cook=? order by t",(cid,))],
                    points=[list(r) for r in self.q("select n,t,v from samples where cook=? order by t",(cid,))],
                    events=[dict(r) for r in self.q("select rowid as eventId,* from events where cook=? order by t desc,rowid desc",(cid,))],
                    photos=[r[0] for r in self.q("select img from photos where cook=?",(cid,))])
    def state(self,t):
        rows=self.get("rows",[])
        for r in rows:
            if r["v"] is not None and t-r["t"]>90: r.update(v=None,status="Stale")
        from alerts import add_forecasts
        cooks=[dict(id=i,start=s,stop=e,info=json.loads(j)) for i,s,e,j in self.q("select * from cooks order by start desc")]
        images={}
        for photo_id,cid in self.q("select id,cook from photos order by id desc"):
            images.setdefault(cid,[]).append("/photo/"+str(photo_id))
        for c in cooks: c["images"]=images.get(c["id"],[])
        grill=self.get("grill")
        if grill and t-grill["t"]>90:
            grill.update(rows=[],status="Stale")
        add_forecasts(self,rows,t,grill)
        recovery=self.get("recovery")
        if recovery:
            recovery["buffered"]=self.q("select count(*) from samples where cook=?",(-recovery["id"],)).fetchone()[0]
        tags={str(k):v for k,v in self.q("select photo,t from picture_times")}
        return dict(photoTimes=tags,recovery=recovery,lastSetup=self.get("lastSetup",{}),weather=self.get("weatherName"),weatherStatus=self.get("weatherStatus"),positions=self.get("positions",["",""]),grill=grill,minutes=self.get("minutes",30),plan=self.get("plan"),rows=rows,cooks=cooks,now=t,seen=self.get("seen"),error=self.get("error"),next=self.get("next"),backup=self.get("backup"))
    @staticmethod
    def goals(b):
        result={}
        if "targets" in b:
            targets=b["targets"]
            if not isinstance(targets,dict): raise ValueError()
            for key,values in targets.items():
                if key not in ("1","2","3","4") or not isinstance(values,list) or len(values)!=3: raise ValueError()
                if any(x is not None and (type(x) not in (float,int) or not math.isfinite(x)) for x in values): raise ValueError()
                if values[0] is not None and not 1<=values[0]<=1000: raise ValueError()
            result["targets"]=targets
        if "smokerGoal" in b:
            goal=b["smokerGoal"]
            if goal is not None and (type(goal) not in (int,float) or not 1<=goal<=1000): raise ValueError()
            result["smokerGoal"]=goal
        return result

    def change(self,b):
        action=b["action"]
        now=time.time()
        if action=="recover": return self.recover(b,now)
        if self.get("recovery") and action in ("start","end","plan","placement","event"): raise ValueError()
        if action=="preview": return self.archive("",b["csv"],int(b["id"]),True)
        if action=="tag":
            photo=int(b["photoId"])
            row=self.q("select start,stop from cooks join photos on photos.cook=cooks.id where photos.id=? and cooks.id=?",(photo,b["id"])).fetchone()
            if not row: raise ValueError()
            if b["t"] is None: self.q("delete from picture_times where photo=?",(photo,))
            else:
                if not row[0]<=b["t"]<=(row[1] or now): raise ValueError()
                self.q("insert or replace into picture_times values(?,?)",(photo,b["t"]))
            return photo
        if action=="placement":
            row=self.active()
            n=int(b["n"])
            if not row or row["id"]!=b["id"] or not 1<=n<=7: raise ValueError()
            info=json.loads(row["info"])
            setup={k:str(b.get(k,"")).strip()[:64] for k in ("role","piece","location","depth")}
            if setup["role"] not in ("auto","food","ambient","pit","unknown"): raise ValueError()
            setup["since"]=now
            info.setdefault("setup",{})[str(n)]=setup
            self.set("lastSetup",info["setup"])
            self.q("insert into moves values(?,?,?,?)",(row["id"],n,now,json.dumps(setup)))
            self.q("insert into events values(?,?,?,?)",(row["id"],now,n,"Placement · "+" · ".join(filter(None,[setup[k] for k in ("role","piece","location","depth")]))))
            self.q("update cooks set info=? where id=?",(json.dumps(info),row["id"]))
            self.capture(now)
            return row["id"]
        if action=="merge": return self.archive("",b["csv"],int(b["id"]))
        if action=="import": return self.archive(b["title"],b["csv"])
        if action=="positions":
            self.set("positions",[str(b[k]).strip()[:30] for k in ("one","two")])
            return 0
        if action=="delay":
            delay=int(b["minutes"])
            if not 0<=delay<=10080: raise ValueError()
            self.set("minutes",delay)
            return 0
        if action=="plan":
            plan={"mirror":None}
            if b.get("copy"):
                old=json.loads(self.q("select info from cooks where id=? and stop is not null",(int(b["copy"]),)).fetchone()[0])
                plan={k:old[k] for k in ("recipe","equipment","targets","meat","smokerGoal") if k in old}
                plan["mirror"]=int(b["copy"])
            plan.update(self.goals(b))
            plan.update(title=b["title"],meat=b["meat"] or plan.get("meat",""),protein=b.get("protein",""),cut=b.get("cut",""))
            if b.get("current"):
                row=self.active()
                if not row or row["id"]!=b["current"]: raise ValueError()
                self.q("update cooks set info=? where id=?",(json.dumps({**json.loads(row["info"]),**plan}),row["id"]))
                return row["id"]
            self.set("plan",plan)
            return 0
        if action=="start":
            self.set("gap",False)
            plan=self.get("plan") or {}
            self.set("plan",None)
            floor=max(now-120,self.get("pause",0)-1800,
                      self.q("select max(stop) from cooks where stop<=?",(now,)).fetchone()[0] or 0)
            first=self.q("select min(t) from samples where cook is null and n!=8 and t between ? and ?",(floor,now)).fetchone()[0]
            cid=self.create(first or now,**{**plan,**self.goals(b),"title":b["title"] or "New cook"})
            if first is not None:
                self.q("update samples set cook=? where cook is null and t between ? and ?",(cid,first,now))
            return cid
        cid=int(b["id"])
        _,start,stop,info=self.q("select * from cooks where id=?",(cid,)).fetchone()
        if action=="end" and not stop:
            self.finish(cid,now,now)
            self.set("pause",now+1800)
        elif action=="save":
            data=json.loads(info)
            changes=b["info"]
            if b.get("expected") is not None and any(data.get(k)!=b["expected"].get(k) for k in changes):
                raise ValueError("Cook was edited elsewhere")
            if "targets" in changes or "smokerGoal" in changes:
                if stop: raise ValueError()
                goals=self.goals(changes)
                def record(n,label,before,after):
                    def display(x): return "off" if x is None else f"{x:g}°F"
                    if before!=after:
                        self.q("insert into events values(?,?,?,?)",(cid,now,n,f"{label} · {display(before)} → {display(after)}"))
                if "smokerGoal" in goals:
                    record(0,"Smoker goal",data.get("smokerGoal"),goals["smokerGoal"])
                if "targets" in goals:
                    for n in range(1,5):
                        old=data.get("targets",{}).get(str(n),[None]*3)
                        new=goals["targets"].get(str(n),[None]*3)
                        for label,x,y in zip(("Target","High alert","Low alert"),old,new):
                            record(n,label,x,y)
            if any(k not in ("title","meat","cut","protein","equipment","recipe","rating","notes","lessons","targets","smokerGoal") for k in changes): raise ValueError()
            data.update(changes)
            if stop and (b.get("reviewed") or any(changes.get(k) for k in ("notes","lessons","rating"))):
                data.pop("reviewAt",None)
            self.q("update cooks set info=? where id=?",(json.dumps(data),cid))
            if not stop and "targets" in changes: self.capture(now)
            if b.get("photo","").startswith("data:image/jpeg;base64,"):
                if not self.q("select 1 from photos where cook=? and img=?",(cid,b["photo"])).fetchone():
                    photo_id=self.q("insert into photos(cook,img) values(?,?)",(cid,b["photo"])).lastrowid
                    if b.get("taken") and start<=b["taken"]<=(stop or now):
                        self.q("insert into picture_times values(?,?)",(photo_id,b["taken"]))
        elif action=="event":
            n=int(b["n"])
            note=b["note"].strip()
            stamp=float(b.get("t",now))
            if not start<=stamp<=(stop or now) or not note or n not in range(5): raise ValueError()
            if "eventId" in b:
                previous=self.q("select note from events where cook=? and rowid=?",(cid,b["eventId"])).fetchone()
                if not previous or ("before" in b and b["before"]!=previous[0]) or previous[0]=="Telemetry gap" or previous[0].startswith(("Placement · ","Recording resumed","Collector restarted","Target · ","High alert · ","Low alert · ","Smoker goal · ")):
                    raise ValueError()
                self.q("update events set t=?,n=?,note=? where cook=? and rowid=?",(stamp,n,note,cid,b["eventId"]))
            else:
                self.q("insert into events values(?,?,?,?)",(cid,stamp,n,note))
        else: raise ValueError()
        return cid
