"""Optional integrations. No network use unless enabled by the host."""
import base64, io, json, math, re, time
from urllib.parse import urlencode
from urllib.request import urlopen

def photo(raw):
    from PIL import Image, ImageOps
    if raw[4:8]==b"ftyp":
        import pillow_heif
        pillow_heif.register_heif_opener()
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height>52000000: raise ValueError()
        exif=im.getexif()
        taken=exif.get_ifd(34665).get(36867) or exif.get(306)
        im.thumbnail((1440,1440))
        rgb=ImageOps.exif_transpose(im).convert("RGB")
        out=io.BytesIO()
        rgb.save(out,format="JPEG",quality=84,exif=b"")
        when=None
        if taken:
            try: when=time.mktime(time.strptime(str(taken),"%Y:%m:%d %H:%M:%S"))
            except (ValueError,OverflowError,OSError): pass
        return dict(photo="data:image/jpeg;base64,"+base64.b64encode(out.getvalue()).decode(),taken=when)

def weather_json(url,**params):
    with urlopen(url+"?"+urlencode(params),timeout=8) as response:
        return json.loads(response.read(512000))

def locate(postal):
    if not re.fullmatch("[A-Za-z0-9 -]{3,12}",postal): raise ValueError()
    rows=weather_json("https://geocoding-api.open-meteo.com/v1/search",name=postal,count=5).get("results",[])
    return [dict(name=", ".join(filter(None,[r["name"],r.get("admin1"),r.get("country_code")])),
                 lat=round(r["latitude"],2),lon=round(r["longitude"],2)) for r in rows]

def weather_once(j,lock):
    with lock:
        place=j.get("weather")
        active=j.active()
        if not place or not active or j.get("recovery"): return
        cid=active["id"]
        last=j.q("select max(t) from outdoor where cook=?",(cid,)).fetchone()[0]
        if last and time.time()-last<900: return
    data=weather_json("https://api.open-meteo.com/v1/forecast",latitude=place["lat"],longitude=place["lon"],
                      current="temperature_2m",temperature_unit="fahrenheit",timeformat="unixtime")["current"]
    v=float(data["temperature_2m"])
    if not math.isfinite(v) or not -120<v<160 or abs(time.time()-data["time"])>3600: raise ValueError()
    with lock,j.db:
        current=j.active()
        if current and current["id"]==cid and j.get("weather")==place and not j.get("recovery"):
            j.q("insert into outdoor values(?,?,?,?)",(cid,time.time(),v,"Open-Meteo"))
            j.set("weatherStatus","Recording")

def weather_worker(j,lock):
    while True:
        try: weather_once(j,lock)
        except Exception:
            with lock,j.db: j.set("weatherStatus","Weather unavailable")
        time.sleep(60)
