import extras
import base64, time, os, threading, sqlite3, json, sys, getpass, mimetypes
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from devices import Signals,Demo
from journal import Journal
from grill import LocalGrill, MockGrill

root=Path(__file__).resolve().parent
lock=threading.RLock()
wake=threading.Event()

def backup():
    path=folder/(mode+"-"+time.strftime("%Y-%m-%d")+".sqlite")
    if not path.exists():
        tmp=path.with_suffix(".tmp")
        dest=sqlite3.connect(tmp)
        try:
            j.db.backup(dest)
            if dest.execute("pragma quick_check").fetchone()[0]!="ok": raise ValueError("Invalid backup")
        finally: dest.close()
        tmp.replace(path)
        for old in sorted(folder.glob(mode+"-*.sqlite"))[:-14]: old.unlink()
    with j.db: j.set("backup",path.name)

def retry_after(exc,now):
    value=exc.headers.get("Retry-After","60")
    try: return int(value)
    except ValueError:
        try: return parsedate_to_datetime(value).timestamp()-now
        except Exception: return 60

def poll_grill(grill):
    while True:
        try:
            rows,status=grill.read()
        except Exception:
            rows,status=[],"Unreachable · retrying"
        with lock,j.db:
            was_idle=j.active() is None
            j.ingest(rows,time.time(),"gmg",status)
            if was_idle and j.active(): wake.set()
        time.sleep(10 if rows else 60)

def poll():
    failures=0
    day=""
    while True:
        try:
            now=time.time()
            with lock:
                if day!=time.strftime("%Y%m%d"):
                    try:
                        backup()
                        day=time.strftime("%Y%m%d")
                    except Exception:
                        with j.db: j.set("backup","Backup failed")
                with j.db: ready=mode=='demo' or j.reserve(now)
            if not ready:
                time.sleep(1)
                continue
            rows=source.read()
            with lock,j.db:
                delay=j.ingest(rows,time.time())
                if mode=="live":
                    delay=max(0,delay-(time.time()-now))
                j.set("error",None)
                j.set("next",time.time()+delay)
            failures=0
        except Exception as exc:
            failures+=1
            delay=min(900,21*2**min(6,failures))
            message="Source unavailable · "+type(exc).__name__
            if isinstance(exc,HTTPError):
                message="Cloud HTTP "+str(exc.code)
                delay=max(delay,retry_after(exc,time.time()))
            with lock,j.db:
                j.set("error",message)
                j.set("retry",time.time()+delay)
                j.set("next",time.time()+delay)
                j.ingest([],time.time())
        wake.wait(delay)
        wake.clear()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,obj,mime="application/json",code=200):
        body=obj if isinstance(obj,bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        try: self.wfile.write(body)
        except ConnectionError: pass
    def allowed(self):
        return self.headers.get("Host") in ("127.0.0.1:8787","localhost:8787",os.getenv("PUBLIC_HOST","invalid.invalid"))
    def do_GET(self):
        if not self.allowed(): return self.send({},code=403)
        path=self.path.split("?")[0]
        if path=="/state":
            with lock: data=dict(j.state(time.time()),mode=mode)
            return self.send(data)
        if path.startswith("/photo/") and path[7:].isdigit():
            with lock: row=j.q("select img from photos where id=?",(int(path[7:]),)).fetchone()
            if not row: return self.send({},code=404)
            try: image=base64.b64decode(row[0].split(",",1)[1],validate=True)
            except (ValueError,IndexError): return self.send({},code=404)
            return self.send(image,"image/jpeg")
        if path.startswith("/cook/") and path[6:].isdigit():
            with lock:
                data=j.detail(int(path[6:]))
                if self.headers.get("X-Chart")=="1": data.pop("photos",None)
            return self.send(data)
        name=path[1:] or "index.html"
        if name in ("index.html","app.js","style.css","sw.js","app.webmanifest","192.png","512.png"):
            return self.send((root/name).read_bytes(),{"js":"text/javascript","webmanifest":"application/manifest+json"}.get(name.split(".")[-1],mimetypes.guess_type(name)[0]))
        self.send({},code=404)
    def do_POST(self):
        if not self.allowed() or self.path!="/change" or self.headers.get("X-Journal")!="1":
            return self.send({},code=403)
        try:
            size=int(self.headers["Content-Length"])
            if self.headers.get("X-Photo")=="1":
                if not 0<size<=24000000: raise ValueError()
                return self.send(extras.photo(self.rfile.read(size)))
            if not 0<size<=12000000: raise ValueError()
            b=json.loads(self.rfile.read(size))
            if b["action"] in ("locate","weather"):
                if self.client_address[0]!="127.0.0.1" or mode!="live": raise ValueError()
                if b["action"]=="locate":
                    locations=extras.locate(b["postal"])
                    with lock,j.db: j.set("places",locations)
                    return self.send([r["name"] for r in locations])
                with lock,j.db:
                    place=None if b["choice"] is None else j.get("places",[])[int(b["choice"])]
                    j.set("weather",place)
                    j.set("weatherName",place["name"] if place else None)
                    j.set("weatherStatus","Waiting for cook" if place else None)
                    j.set("places",[])
                return self.send(True)
            with lock,j.db: cid=j.change(b)
            if b.get("action") in ("plan","start"): wake.set()
        except Exception: return self.send({},code=400)
        self.send(cid)

if __name__=="__main__":
    mode="live" if any(arg in sys.argv for arg in ("--live","--check","--gmg-only")) else "demo"
    folder=root/"data"
    folder.mkdir(exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",8787),Handler)
    j=Journal(folder/(mode+".db"))
    if mode=="live":
        with j.db: j.check_interruption(time.time(),True)
    grill=source=None
    if mode=="demo":
        with j.db:
            j.seed(int(time.time())//30*30)
            j.demo_grill()
        source=Demo(j.get("epoch"))
        grill=MockGrill(j.get("epoch"))
    elif "--gmg-only" in sys.argv:
        with j.db:
            j.set("rows",[])
            j.set("seen",None)
            j.set("error",None)
    else:
        key=os.environ.pop("THERMOWORKS_KEY","") or getpass.getpass("ThermoWorks key (hidden): ").strip()
        if not key or not all(33<=ord(c)<=126 for c in key): sys.exit("Invalid key format")
        source=Signals(key)
        if "--check" in sys.argv:
            with j.db:
                if not j.reserve(time.time()): sys.exit("Budget unavailable. Try later.")
            try: account=source.fetch("me")
            except Exception: sys.exit("Could not check account")
            def limits(obj):
                if isinstance(obj,dict):
                    for k,v in obj.items():
                        if isinstance(v,dict): limits(v)
                        elif type(v) in (int,float) and any(x in k.lower() for x in ("limit","minute","daily","interval","request")):
                            print(k,v)
            with j.db: j.configure_polling(account)
            print("Account reachable. Recognized numeric limits follow if present.")
            limits(account)
            sys.exit()
    if mode=="live":
        sys.path.append(str(folder/"vendor"))
        try:
            from gmg_local import discover
            grill=LocalGrill(discover,os.getenv("GMG_IP") or None)
        except ImportError:
            if not source: sys.exit("Install gmg-local first. See README.")
        with j.db: j.set("grill",dict(rows=[],t=time.time(),status="Connecting" if grill else "Adapter not installed"))
    if mode=="live": threading.Thread(target=extras.weather_worker,args=(j,lock),daemon=True).start()
    if source: threading.Thread(target=poll,daemon=True).start()
    if grill: threading.Thread(target=poll_grill,args=(grill,),daemon=True).start()
    if not source:
        def daily():
            while True:
                with lock: backup()
                time.sleep(3600)
        threading.Thread(target=daily,daemon=True).start()
    print(mode,"http://127.0.0.1:8787",flush=True)
    server.serve_forever()
