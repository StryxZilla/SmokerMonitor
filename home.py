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
            self.token = secrets.token_urlsafe(24)
            self.session = secrets.token_urlsafe(32)
            self.paired = False
            self.last = 0
            self.url = "http://"+self.host+"/join/"+self.token

class Phone(Handler):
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
        return bool(p.paired and value and value.value.isascii() and secrets.compare_digest(value.value,p.session))
    def do_GET(self):
        p = self.server.pair
        if not self.valid_peer(): return self.send({},code=403)
        if self.path.startswith("/join/"):
            with p.guard:
                if not p.paired and secrets.compare_digest(self.path,"/join/"+p.token):
                    p.paired = True
                    self.send_response(303)
                    self.send_header("Set-Cookie","ember="+p.session+"; Path=/; HttpOnly; SameSite=Lax")
                    self.send_header("Location","/")
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Referrer-Policy","no-referrer")
                    self.end_headers()
                    return
        if not self.allowed():
            return self.send(b"Ember is reachable. Scan a new pairing code on the PC.", "text/plain",403)
        if self.path in ("/","/state"): p.last = time.time()
        if not p.ready:
            return self.send(b'<meta name="viewport" content="width=device-width"><meta http-equiv="refresh" content="4"><h2>Ember is paired</h2>Finish setup on the Windows PC. This page will refresh.',"text/html")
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
        events.put(("status","Account accepted. Waiting 22 seconds for the device check…"))
        time.sleep(22)
        with lock, app.j.db:
            if not app.j.reserve(time.time()): raise RuntimeError()
        rows=source.read()
        if not rows: raise ValueError()
        with lock, app.j.db:
            app.j.ingest(rows,time.time())
            app.j.set("error",None)
            app.j.set("grill",dict(rows=[],status="Connecting",t=time.time()))
        app.source=source
        threading.Thread(target=poll,daemon=True).start()
        try:
            from gmg_local import discover
            grill=LocalGrill(discover,app.os.getenv("GMG_IP") or None)
            threading.Thread(target=poll_grill,args=(grill,),daemon=True).start()
        except ImportError:
            with lock, app.j.db:
                app.j.set("grill",dict(rows=[],status="Adapter not installed",t=time.time()))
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
        status.config(text="No clipboard text. Copy the key again. If this persists, close Ember and run Start-Live.cmd from File Explorer.")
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


def run():
    import tkinter as tk
    from tkinter import messagebox
    import segno
    win=tk.Tk()
    win.title("Ember  |  Home Wi-Fi  ·  Windows paste")
    bg="#f6f5ef"
    win.configure(bg=bg,padx=22,pady=16)
    win.resizable(False,False)
    win.attributes("-topmost",True)
    win.after(1500,lambda:win.attributes("-topmost",False))
    app.mode="live"
    app.folder=root/"data"
    app.folder.mkdir(exist_ok=True)
    try:
        local=ThreadingHTTPServer(("127.0.0.1",8787),Handler)
    except OSError:
        messagebox.showerror("Ember","Port 8787 is busy. Close any existing Ember server before launching Live.")
        win.destroy()
        return
    app.j=Journal(app.folder/"live.db")
    events=queue.Queue()
    hosts=addresses()
    def label(text,size=11):
        w=tk.Label(win,text=text,bg=bg,fg="#192920",font=("Segoe UI",size),wraplength=490,justify="left")
        w.pack(anchor="w",pady=3)
        return w
    def button(text,callback):
        w=tk.Button(win,text=text,command=callback,bg="#214532",fg="white",padx=12,pady=5,font=("Segoe UI",11))
        w.pack(fill="x",pady=5)
        return w
    label("Ember   /   Live test",19)
    label("1   Paste your ThermoWorks key here on the PC. It stays in memory for this run only.")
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
    def connect():
        secret=key.get().strip()
        key.delete(0,"end")
        if not secret or not all(33<=ord(c)<=126 for c in secret):
            status.config(text="Enter a valid key without spaces or control characters.")
            return
        key.config(state="disabled")
        paste_button.config(state="disabled")
        connect_button.config(state="disabled")
        status.config(text="Checking ThermoWorks account…")
        threading.Thread(target=start_live,args=(secret,events),daemon=True).start()
    connect_button=button("Connect Signals",connect)
    key.bind("<Return>",lambda e:connect() if key["state"]=="normal" else None)
    status=label("Waiting for a key. You can test phone pairing first.")
    def launch_dashboard():
        if not open_dashboard():
            messagebox.showinfo("Ember", "Windows could not open the browser. Open Ember Dashboard.url in the app folder or visit "+DASHBOARD_URL)
    dashboard=button("Open PC dashboard",launch_dashboard)
    dashboard.config(state="disabled")
    label("2   Pair one iPhone on trusted home Wi-Fi. HTTP traffic is unencrypted. Never enter a key on the phone.")
    pair=None
    if hosts:
        addr=tk.StringVar(value=hosts[0])
        if len(hosts)>1: tk.OptionMenu(win,addr,*hosts).pack()
        def pair_phone():
            nonlocal pair
            if pair is None:
                try: server=ThreadingHTTPServer((addr.get(),PORT),Phone)
                except OSError:
                    phone.config(text="Can't bind this address. Check Wi-Fi or close another test.")
                    return
                pair=server.pair=Pairing(addr.get())
                threading.Thread(target=server.serve_forever,daemon=True).start()
            else: pair.reset()
            pair.ready=bool(app.source)
            out=io.BytesIO()
            segno.make_qr(pair.url,error="m").save(out,kind="png",scale=5,border=4)
            code.image=tk.PhotoImage(data=out.getvalue())
            code.config(image=code.image)
            pair_button.config(text="New QR code (disconnect previous phone)")
        pair_button=button("Show iPhone pairing code",pair_phone)
    code=tk.Label(win,bg=bg)
    code.pack()
    phone=label("Phone access is off." if hosts else "No home IPv4 address detected. Check Wi-Fi and restart.")
    label("Keep this PC awake. Closing this window stops collection and invalidates pairing.",10)
    app.source=None
    def tick():
        while not events.empty():
            kind,text=events.get_nowait()
            status.config(text=text)
            if kind=="error":
                key.config(state="normal")
                paste_button.config(state="normal")
                connect_button.config(state="normal")
            elif kind=="ready":
                threading.Thread(target=local.serve_forever,daemon=True).start()
                if pair: pair.ready=True
                dashboard.config(state="normal")
                connect_button.config(text="Connected")
                win.after(100,launch_dashboard)
        if dashboard["state"]=="normal":
            with lock: s=app.j.state(time.time())
            status.config(text=(s["error"] or str(sum(r["v"] is not None for r in s["rows"]))+" fresh Signals channels")+"   /   GMG: "+s["grill"]["status"])
        if pair:
            if pair.last:
                phone.config(text="Paired · last request "+str(int(time.time()-pair.last))+" seconds ago")
                code.config(image="")
            else:
                phone.config(text="Waiting for Safari at "+pair.host+" · scan with Camera")
        win.after(1000,tick)
    tick()
    win.mainloop()

if __name__=="__main__":
    run()
