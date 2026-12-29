"""Interactive Windows test host. No key files, no public endpoints."""
import io
import ipaddress
import queue
import secrets
import socket
import sys
import threading
import time
import webbrowser
import os
from http.cookies import SimpleCookie
from urllib.error import HTTPError

import app
import vault
from app import Handler, ThreadingHTTPServer, Journal, Signals, LocalGrill
from app import lock, poll, poll_grill, root

PORT = 8788
PRIVATE = [ipaddress.ip_network(s) for s in ("192.168.0.0/16","10.0.0.0/8","172.16.0.0/12")]
sys.path.append(str(root / "data" / "vendor"))

def addresses():
    candidates = socket.gethostbyname_ex(socket.gethostname())[2]
    return list(dict.fromkeys(a for a in candidates if any(ipaddress.ip_address(a) in n for n in PRIVATE)))

class Pairing:
    def __init__(self,ip):
        self.host = f"{ip}:{PORT}"
        self.net = ipaddress.ip_network(ip+"/24",strict=False)
        self.paired = False
        self.ready = False
        self.last = 0
        self.guard = threading.Lock()
        self.reset()
    def reset(self):
        with self.guard:
            self.expires = time.time()+180
            self.peer = ""
            self.token = secrets.token_urlsafe(24)
            self.session = secrets.token_urlsafe(32)
            self.paired = False
            self.last = 0
            self.progress = ""
            self.url = "http://"+self.host+"/join/"+self.token

class Phone(Handler):
    def report(self,text):
        p=self.server.pair
        peer=self.client_address[0]
        if peer!=p.host.split(":")[0] and ipaddress.ip_address(peer) in p.net:
            p.progress=text

    def handle(self):
        # Record the connection stage only, never a URL, token or cookie.
        self.report("TCP connected. Waiting for the browser request.")
        self.connection.settimeout(15)
        try:
            if self.connection.recv(1,socket.MSG_PEEK)==bytes([22]):
                self.report("HTTPS attempted. Type http://"+self.server.pair.host+"/ in Safari.")
                return
            super().handle()
        except (TimeoutError,ConnectionError):
            pass

    def valid_peer(self):
        p = self.server.pair
        return self.headers.get("Host")==p.host and ipaddress.ip_address(self.client_address[0]) in p.net
    def allowed(self):
        if not self.valid_peer(): return False
        cookies = SimpleCookie()
        try: cookies.load(self.headers.get("Cookie",""))
        except Exception: return False
        value = cookies.get("ember")
        p = self.server.pair
        return bool(p.paired and p.peer==self.client_address[0] and value and value.value.isascii() and secrets.compare_digest(value.value,p.session))
    def do_GET(self):
        p = self.server.pair
        if not self.valid_peer(): return self.send({},code=403)
        self.report("Browser reached PitLog. Scan the current QR code.")
        if self.path.startswith("/join/"):
            with p.guard:
                if time.time()<=p.expires and not p.paired and secrets.compare_digest(self.path,"/join/"+p.token):
                    p.paired = True
                    p.peer= self.client_address[0]
                    self.report("Pairing link opened. Waiting for Safari to return the cookie.")
                    self.send_response(303)
                    self.send_header("Set-Cookie","ember="+p.session+"; Path=/; HttpOnly; SameSite=Lax")
                    self.send_header("Location","/")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Referrer-Policy","no-referrer")
                    self.end_headers()
                    return
        if not self.allowed():
            return self.send(b"PitLog is reachable. Scan a new pairing code on the PC.", "text/plain",403)
        if self.path in ("/","/state"): p.last = time.time()
        if not p.ready:
            return self.send(b'<meta name="viewport" content="width=device-width"><meta http-equiv="refresh" content="4"><h2>PitLog is paired</h2>Finish setup on the Windows PC. This page will refresh.',"text/html")
        return super().do_GET()
    def do_POST(self):
        if not self.server.pair.ready: return self.send({},code=403)
        return super().do_POST()

def start_live(key,events):
    try:
        source=Signals(key)
        with lock, app.j.db:
            if not app.j.reserve(time.time()):
                events.put(("error","Please wait for the API request budget, then retry."))
                return
        account=source.fetch("me")
        if not isinstance(account,dict): raise ValueError()
        with lock, app.j.db:
            app.j.configure_polling(account)
            delay=max(22,app.j.spacing())
        events.put(("status",f"Account accepted. Waiting {delay} seconds for the device check…"))
        time.sleep(delay)
        with lock, app.j.db:
            if not app.j.reserve(time.time()): raise RuntimeError()
        rows=source.read()
        if not rows: raise ValueError()
        with lock, app.j.db:
            app.j.ingest(rows,time.time())
            app.j.set("error",None)

        app.source=source
        threading.Thread(target=poll,daemon=True).start()
        events.put(("ready","Running"))
    except HTTPError as exc:
        if exc.code==429:
            with lock,app.j.db:
                app.j.set("retry",time.time()+max(60,app.retry_after(exc,time.time())))
        events.put(("error",f"Cloud HTTP {exc.code}. Check key, permissions or rate limit."))
    except Exception as exc:
        events.put(("error","Device check failed ("+type(exc).__name__+"). Check connection and Signals model."))

def windows_clipboard():
    """Read Unicode text only on an explicit paste action."""
    import ctypes as ct
    from ctypes import wintypes
    user=ct.WinDLL("user32",use_last_error=True)
    kernel=ct.WinDLL("kernel32",use_last_error=True)
    user.OpenClipboard.argtypes=[wintypes.HWND]
    user.GetClipboardData.argtypes=[wintypes.UINT]
    user.GetClipboardData.restype=wintypes.HANDLE
    kernel.GlobalLock.argtypes=[wintypes.HANDLE]
    kernel.GlobalLock.restype=ct.c_void_p
    kernel.GlobalUnlock.argtypes=[wintypes.HANDLE]
    for _ in range(8):
        if user.OpenClipboard(None):
            try:
                handle=user.GetClipboardData(13)  # CF_UNICODETEXT
                if handle:
                    ptr=kernel.GlobalLock(handle)
                    if ptr:
                        try: return ct.wstring_at(ptr)
                        finally: kernel.GlobalUnlock(handle)
            finally:
                user.CloseClipboard()
        time.sleep(0.04)
    raise OSError("Windows clipboard unavailable")


def powershell_clipboard():
    import subprocess
    import os
    ps=os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe")
    result=subprocess.run([ps,"-NoProfile","-NonInteractive","-Command",
        "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); [Console]::Write((Get-Clipboard -Raw))"],
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,
        creationflags=subprocess.CREATE_NO_WINDOW)
    return result.stdout.decode("utf-8-sig")


def clipboard_text(tk_read):
    readers=(windows_clipboard,powershell_clipboard,tk_read) if sys.platform=="win32" else (tk_read,)
    for reader in readers:
        try:
            value=reader()
            if value and value.strip(): return value
        except Exception:
            continue
    raise OSError("No clipboard text")


def paste_key(entry, status, read_clipboard):
    """Replace the entire masked entry without logging or submitting the key."""
    if entry["state"] != "normal":
        return "break"
    try:
        value = read_clipboard().strip()
    except Exception:
        status.config(text="No clipboard text. Copy the key again. If this persists, close PitLog and run Start-Live.cmd from File Explorer.")
        return "break"
    if not value or not all(33 <= ord(c) <= 126 for c in value):
        status.config(text="Copy just the API key without spaces or extra lines.")
        return "break"
    entry.delete(0, "end")
    entry.insert(0, value)
    entry.focus_set()
    status.config(text="Key pasted. Click Connect Signals when ready.")
    return "break"


DASHBOARD_URL="http://127.0.0.1:8787/"


def open_dashboard():
    """Use the registered Windows HTTP handler or system browser."""
    try:
        if sys.platform=="win32":
            os.startfile(DASHBOARD_URL)
            return True
        return webbrowser.open(DASHBOARD_URL)
    except OSError:
        return False


def running_live():
    from http.client import HTTPConnection
    import json
    conn=HTTPConnection("127.0.0.1",8787,timeout=2)
    try:
        conn.request("GET","/state")
        response=conn.getresponse()
        return response.status==200 and json.loads(response.read()).get("mode")=="live"
    except (OSError,ValueError,AttributeError):
        return False
    finally:
        conn.close()


def manage_key():
    import tkinter as tk
    win=tk.Tk()
    win.title("PitLog | Remember on this PC")
    win.configure(padx=20,pady=18)
    win.attributes("-topmost",True)
    win.after(1500,lambda:win.attributes("-topmost",False))
    tk.Label(win,text="Remember ThermoWorks key",font=("Segoe UI",16)).pack(anchor="w")
    tk.Label(win,text="Windows encrypts the key for your account. Your running collector stays connected.",wraplength=430,justify="left").pack(anchor="w",pady=10)
    entry=tk.Entry(win,show="*",exportselection=False,width=42,font=("Consolas",12))
    entry.pack(fill="x",ipady=6)
    status=tk.Label(win,text="Key already saved." if vault.KEY_FILE.exists() else "Paste once for future launches.",wraplength=420)
    status.pack(pady=8)
    def paste(event=None):
        result=paste_key(entry,status,lambda:clipboard_text(win.clipboard_get))
        if status["text"].startswith("Key pasted"): status.config(text="Ready to save on this PC.")
        return result
    def store(event=None):
        try:
            vault.save(entry.get().strip())
        except (OSError,ValueError):
            status.config(text="Could not save. Check the key and try again.")
            return
        entry.delete(0,"end")
        status.config(text="Saved and verified. You can close this window.")
        remove.config(state="normal")
    def forget():
        try: vault.forget()
        except OSError:
            status.config(text="Could not remove the saved key.")
            return
        remove.config(state="disabled")
        status.config(text="Saved key removed. Current session unchanged.")
    entry.bind("<Return>",store)
    for event in ("<<Paste>>","<Control-v>","<Control-V>","<Shift-Insert>"):
        entry.bind(event,paste)
    entry.focus_set()
    for text,command in (("Paste key",paste),("Save for future launches",store)):
        tk.Button(win,text=text,command=command,font=("Segoe UI",11)).pack(fill="x",pady=3)
    remove=tk.Button(win,text="Forget saved key",command=forget,state="normal" if vault.KEY_FILE.exists() else "disabled")
    remove.pack(fill="x",pady=4)
    win.mainloop()


def run():
    import tkinter as tk
    from tkinter import messagebox
    if running_live():
        if not open_dashboard():
            messagebox.showinfo("PitLog","Already connected. Open "+DASHBOARD_URL)
        return
    win=tk.Tk()
    win.title("PitLog  |  Windows  |  0.2.0")
    win.iconphoto(True,tk.PhotoImage(file=str(root/"192.png")))
    bg="#f6f5ef"
    win.configure(bg=bg,padx=22,pady=16)
    win.resizable(False,False)
    win.attributes("-topmost",True)
    win.after(1500,lambda:win.attributes("-topmost",False))
    app.mode="live"
    app.folder=vault.KEY_FILE.parent
    app.folder.mkdir(exist_ok=True)
    try:
        local=ThreadingHTTPServer(("127.0.0.1",8787),Handler)
    except OSError:
        messagebox.showerror("PitLog","Port 8787 is busy. Close any existing PitLog server before launching Live.")
        win.destroy()
        return
    try:
        app.j=Journal(app.folder/"live.db")
        with app.j.db:
            if app.j.q("pragma quick_check").fetchone()[0]!="ok": raise app.sqlite3.DatabaseError()
            app.j.check_interruption(time.time(),True)
            app.j.set("grill",dict(rows=[],status="Connecting",t=time.time()))
    except app.sqlite3.DatabaseError:
        messagebox.showerror("Journal unavailable","PitLog could not verify the journal. Keep the original files. Open a copy of a dated backup in a separate folder before restoring.")
        local.server_close()
        win.destroy()
        return
    app.source=None
    threading.Thread(target=local.serve_forever,daemon=True).start()
    threading.Thread(target=app.extras.weather_worker,args=(app.j,lock),daemon=True).start()
    def start_grill():
        try:
            from gmg_local import discover
            grill=LocalGrill(discover,app.os.getenv("GMG_IP") or None)
            threading.Thread(target=poll_grill,args=(grill,),daemon=True).start()
        except ImportError:
            with lock, app.j.db:
                app.j.set("grill",dict(rows=[],status="Adapter not installed",t=time.time()))
    start_grill()
    events=queue.Queue()
    retry_at=0
    auto_open=False
    def label(text,size=11):
        w=tk.Label(win,text=text,bg=bg,fg="#192920",font=("Segoe UI",size),wraplength=490,justify="left")
        w.pack(anchor="w",pady=3)
        return w
    def button(text,callback):
        w=tk.Button(win,text=text,command=callback,bg="#214532",fg="white",padx=12,pady=5,font=("Segoe UI",11))
        w.pack(fill="x",pady=5)
        return w
    label("PitLog   /   Cook journal",19)
    intro=label("Connect to ThermoWorks. Saved keys are encrypted for this Windows account.")
    remember=tk.BooleanVar(value=True)
    check=tk.Checkbutton(win,text="Remember on this PC",variable=remember,bg=bg)
    check.pack(anchor="w")
    saved_status=label("")
    def remove_key():
        try: vault.forget()
        except OSError:
            saved_status.config(text="Could not remove saved key.")
            return
        remember.set(False)
        saved_status.config(text="Saved key removed. Current session unchanged.")
        remove_button.config(state="disabled")
    remove_button=button("Forget saved key",remove_key)
    if not vault.KEY_FILE.exists(): remove_button.config(state="disabled")
    key_row=tk.Frame(win,bg=bg)
    key_row.pack(fill="x",pady=4)
    key=tk.Entry(key_row,show="*",font=("Consolas",13),width=34,exportselection=False)
    key.pack(side="left",fill="x",expand=True,ipady=5)
    def paste(event=None):
        return paste_key(key,status,lambda:clipboard_text(win.clipboard_get))
    paste_button=tk.Button(key_row,text="Paste key",command=paste,padx=10,pady=4,font=("Segoe UI",11))
    paste_button.pack(side="right",padx=(8,0))
    for sequence in ("<<Paste>>","<Control-v>","<Control-V>","<Shift-Insert>"):
        key.bind(sequence,paste)
    key.focus_set()
    def connect(saved=None):
        secret=saved or key.get().strip()
        if not secret and vault.KEY_FILE.exists():
            try:
                secret=vault.load()
            except (ValueError,OSError):
                status.config(text="Cannot unlock the saved key. Paste it once to replace it.")
                return
        key.delete(0,"end")
        if not secret or not all(33<=ord(c)<=126 for c in secret):
            status.config(text="Enter a valid key without spaces or control characters.")
            return
        key.config(state="disabled")
        paste_button.config(state="disabled")
        connect_button.config(state="disabled")
        status.config(text="Checking ThermoWorks account…")
        def worker():
            start_live(secret,events)
        threading.Thread(target=worker,daemon=True).start()
    connect_button=button("Connect Signals",connect)
    key.bind("<Return>",lambda e:connect() if key["state"]=="normal" else None)
    status=label("Enter your ThermoWorks Cloud API key.")
    def launch_dashboard():
        if not open_dashboard():
            dashboard.config(text="Copy dashboard address")
            def copy_address():
                win.clipboard_clear()
                win.clipboard_append(DASHBOARD_URL)
                dashboard.config(text="Copied. Paste in your browser.")
            dashboard.config(command=copy_address)
    dashboard=button("Open PC dashboard",launch_dashboard)
    pair=server=None
    def network():
        nonlocal pair,server
        if pair:
            pair.reset()
            server.shutdown()
            server.server_close()
            pair=server=None
            phone.config(text="Home access off")
            sharing.config(text="Home network…")
            code.config(image="")
            return
        try: hosts=addresses()
        except OSError: hosts=[]
        if not hosts:
            messagebox.showinfo("PitLog","No home IPv4 address found.")
            return
        w=tk.Toplevel(win)
        w.title("Home network")
        w.grab_set()
        addr=tk.StringVar(value=hosts[0])
        tk.Label(w,wraplength=360,justify="left",padx=14,pady=14,text="Use only on trusted Wi-Fi. HTTP is unencrypted. Whoever scans the code can view and edit this journal. The code expires in 3 minutes. PitLog will not change firewall rules.").pack()
        tk.OptionMenu(w,addr,*hosts).pack()
        def enable():
            nonlocal pair,server
            import segno
            try: server=ThreadingHTTPServer((addr.get(),PORT),Phone)
            except OSError:
                messagebox.showerror("PitLog","Cannot use that address. Check Wi-Fi or choose another adapter.")
                return
            pair=server.pair=Pairing(addr.get())
            pair.ready=True
            out=io.BytesIO()
            segno.make_qr(pair.url,error="m").save(out,kind="png",scale=4,border=4)
            code.image=tk.PhotoImage(data=out.getvalue())
            code.config(image=code.image)
            sharing.config(text="Stop sharing and revoke access")
            threading.Thread(target=server.serve_forever,daemon=True).start()
            w.destroy()
        tk.Button(w,text="Enable and show QR",command=enable).pack(pady=10)
    sharing=button("Home network…",network)
    phone=label("Home access off",10)
    code=tk.Label(win,bg=bg)
    code.pack()
    label("Leave this window open to record. The journal works offline.",10)
    import push
    push.attach(win,app.j,lock,button)
    if getattr(sys,"frozen",False):
        import winreg
        run_key=r"Software\Microsoft\Windows\CurrentVersion\Run"
        def startup():
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,run_key) as handle:
                    if enabled.get():
                        winreg.SetValueEx(handle,"PitLog",0,winreg.REG_SZ,'"'+sys.executable+'" --watch')
                    else:
                        try: winreg.DeleteValue(handle,"PitLog")
                        except FileNotFoundError: pass
                with lock,app.j.db: app.j.set("startup",enabled.get())
            except OSError:
                enabled.set(not enabled.get())
                messagebox.showerror("PitLog","Windows could not change startup.")
        enabled=tk.BooleanVar(value=app.j.get("startup",False))
        tk.Checkbutton(win,text="Start at Windows sign-in and restart on crash",variable=enabled,command=startup,bg=bg).pack(anchor="w")
    def tick():
        nonlocal retry_at,auto_open
        while not events.empty():
            kind,text=events.get_nowait()
            status.config(text=text)
            if kind=="error":
                if vault.KEY_FILE.exists() and not any(x in text for x in ("401","403")):
                    retry_at=time.time()+65
                    status.config(text=text+" Retrying in a minute.")
                with lock,app.j.db: app.j.set("error",text)
                saved_status.config(text="Saved key retained." if vault.KEY_FILE.exists() else "")
                key.config(state="normal")
                paste_button.config(state="normal")
                connect_button.config(state="normal",text="Retry with saved key" if vault.KEY_FILE.exists() else "Connect Signals")
            elif kind=="ready":
                if remember.get():
                    try:
                        vault.save(app.source.key)
                        saved_status.config(text="Key saved for this Windows account.")
                        remove_button.config(state="normal")
                    except (OSError,ValueError):
                        saved_status.config(text="Live, but Windows could not save the key.")
                elif vault.KEY_FILE.exists():
                    remove_key()
                retry_at=0
                if pair: pair.ready=True
                dashboard.config(state="normal")
                for widget in (intro,check,remove_button,key_row,connect_button): widget.pack_forget()
                if not auto_open:
                    win.after(100,launch_dashboard)
                    auto_open=True
        if retry_at and time.time()>=retry_at and connect_button["state"]=="normal":
            retry_at=0
            if vault.KEY_FILE.exists(): connect()
        if app.source and connect_button.winfo_manager()=="":
            with lock: s=app.j.state(time.time())
            status.config(text=(s["error"] or str(sum(r["v"] is not None for r in s["rows"]))+" fresh Signals channels")+"   /   GMG: "+s["grill"]["status"])
        if pair:
            if pair.last:
                phone.config(text="Paired "+pair.peer+" · last request "+str(int(time.time()-pair.last))+" seconds ago")
                code.config(image="")
            else:
                if time.time()>pair.expires and not pair.paired:
                    network()
                else: phone.config(text=pair.progress or "Waiting for Safari at "+pair.host+" · scan with Camera")
        win.after(1000,tick)
    tick()
    try:
        saved=vault.load()
    except (ValueError,OSError):
        saved=None
        saved_status.config(text="Cannot unlock the saved key. Paste it once to replace it.")
    if saved:
        auto_open=True
        win.after(100,launch_dashboard)
        saved_status.config(text="Connecting with saved key…")
        connect(saved)
        del saved
    win.mainloop()

if __name__=="__main__":
    if "--self-test" in sys.argv:
        import tkinter as tk
        import gmg_local, push, ssl, pillow_heif, extras
        from PIL import Image
        pillow_heif.register_heif_opener()
        sample=io.BytesIO()
        Image.new("RGB",(32,32),"red").save(sample,"HEIF")
        assert extras.photo(sample.getvalue())["photo"].startswith("data:image/jpeg;")
        ssl.create_default_context()
        win=tk.Tk()
        win.withdraw()
        tk.PhotoImage(file=str(root/"192.png"))
        for f in ("512.png","app.webmanifest","sw.js","index.html","app.js","style.css"):
            if not (root/f).is_file(): raise FileNotFoundError(f)
        Journal(":memory:").db.close()
        win.destroy()
    elif "--check-cloud" in sys.argv:
        # Read-only hardware check with the same request ledger as the launcher.
        app.j=Journal(vault.KEY_FILE.parent/"live.db")
        secret=vault.load()
        if not secret: sys.exit(2)
        source=Signals(secret)
        try:
            for endpoint in ("me","devices"):
                with app.j.db:
                    if not app.j.reserve(time.time()): sys.exit(3)
                if endpoint=="me":
                    with app.j.db:
                        app.j.configure_polling(source.fetch(endpoint))
                    time.sleep(max(22,app.j.spacing()))
                elif len(source.read())!=4: sys.exit(4)
        except HTTPError as exc:
            if exc.code==429:
                with app.j.db:
                    app.j.set("retry",time.time()+max(60,app.retry_after(exc,time.time())))
            sys.exit(exc.code)
        except Exception:
            sys.exit(5)
        finally:
            app.j.db.close()
    elif "--manage-key" in sys.argv: manage_key()
    elif getattr(sys,"frozen",False) and "--watch" in sys.argv:
        import subprocess
        env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT="1")
        for delay in (3,10,30,60):
            result=subprocess.run([sys.executable,"--collector"],env=env)
            if not result.returncode: break
            time.sleep(delay)
    else: run()
