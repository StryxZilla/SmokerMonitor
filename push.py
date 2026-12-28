"""Opt-in Windows notifications. Never expose the topic through HTTP."""
import io
import secrets
import threading
import time
from http.client import HTTPSConnection
import tkinter as tk
import segno
import vault
from alerts import pending

TOPIC=vault.KEY_FILE.with_name("notifications.dpapi")
DEFAULTS=dict(target=True,limits=True,pit=True,eta=True,review=True,band=25,lead=15,enabled=False)

def send(topic,message):
    conn=HTTPSConnection("ntfy.sh",timeout=10)
    try:
        conn.request("POST","/"+topic,message.encode(),{"Title":"PitLog","Content-Type":"text/plain"})
        response=conn.getresponse()
        if response.status!=200: raise OSError("Notification rejected")
    finally:
        conn.close()

def deliver(j,lock,now):
    with lock:
        cfg=j.get("push",DEFAULTS)
        if not cfg["enabled"]: return False
        item=next(pending(j,now,cfg),None)
        if not item: return False
        topic=vault.load(TOPIC)
    key,msg=item
    send(topic,msg)
    with lock,j.db:
        sent=j.get("alertsSent",{})
        sent[key]=now
        j.set("alertsSent",sent)
    return True

def attach(win,j,lock,button):
    note=tk.StringVar(value="iPhone alerts")
    control=button("iPhone alerts",lambda:settings())
    control.config(textvariable=note)
    def worker():
        while True:
            try:
                if deliver(j,lock,time.time()): note.set("iPhone alerts")
                time.sleep(10)
            except Exception:
                note.set("iPhone alerts - retrying in 2 minutes")
                time.sleep(120)
    threading.Thread(target=worker,daemon=True).start()
    def settings():
        w=tk.Toplevel(win)
        w.title("PitLog | iPhone alerts")
        w.configure(padx=18,pady=12)
        w.grab_set()
        def label(text):
            tk.Label(w,text=text,wraplength=400,justify="left").pack(anchor="w",pady=3)
        with lock: cfg=j.get("push",DEFAULTS)
        try:
            topic=vault.load(TOPIC)
            if not topic:
                topic="pitlog-"+secrets.token_hex(16)
                vault.save(topic,TOPIC)
        except (ValueError,OSError):
            label("Cannot open the notification topic for this Windows account.")
            return
        label("Install ntfy on iPhone and allow notifications. In ntfy, tap + and subscribe on ntfy.sh using this topic. Use Scan Text to paste it.")
        field=tk.Entry(w,width=41,font=("Consolas",11))
        field.insert(0,topic)
        field.config(state="readonly")
        field.pack()
        data=io.BytesIO()
        segno.make_qr(topic).save(data,kind="png",scale=4)
        w.picture=tk.PhotoImage(data=data.getvalue())
        tk.Label(w,image=w.picture).pack()
        label("Keep this topic private. Anyone with it can read or post alerts. The free ntfy.sh service receives generic messages only.")
        status=tk.Label(w,text="Test before enabling alerts.")
        status.pack()
        def test():
            testbutton.config(state="disabled")
            def run():
                try:
                    send(topic,"Test alert. Your phone is ready for PitLog.")
                    result="Accepted by ntfy. Check your iPhone."
                except Exception: result="Send failed. Check your internet connection."
                if w.winfo_exists():
                    status.config(text=result)
                    testbutton.config(state="normal")
            threading.Thread(target=run,daemon=True).start()
        testbutton=tk.Button(w,text="Send test alert",command=test)
        testbutton.pack()
        flags={}
        for k,title in [("enabled","Enable iPhone alerts"),("target","Probe targets"),("limits","High and low limits"),("pit","Smoker outside planned range"),("eta","Estimated time to target"),("review","Photo and tasting reminder")]:
            flags[k]=tk.BooleanVar(value=cfg[k])
            tk.Checkbutton(w,text=title,variable=flags[k]).pack(anchor="w")
        fields={}
        for k,title in [("band","Smoker tolerance (+/- °F)"),("lead","Estimated finish warning (minutes)")]:
            frame=tk.Frame(w)
            frame.pack(fill="x")
            tk.Label(frame,text=title).pack(side="left")
            fields[k]=tk.Spinbox(frame,from_=1,to=120,width=5)
            fields[k].delete(0,"end")
            fields[k].insert(0,cfg[k])
            fields[k].pack(side="right")
        def save():
            try:
                values={k:int(v.get()) for k,v in fields.items()}
                if any(not 1<=x<=120 for x in values.values()): raise ValueError
            except ValueError:
                status.config(text="Choose numbers from 1 to 120.")
                return
            values.update({k:v.get() for k,v in flags.items()})
            values["since"]=cfg["since"] if cfg["enabled"] else time.time()
            with lock,j.db: j.set("push",values)
            note.set("iPhone alerts")
            w.destroy()
        tk.Button(w,text="Save settings",command=save).pack(fill="x",pady=6)
