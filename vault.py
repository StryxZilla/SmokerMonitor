"""Windows DPAPI, current user only. Never fall back to plaintext."""
import ctypes as ct
from ctypes import wintypes as w
import os
from pathlib import Path
import sys
import tempfile

KEY_FILE = Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent / "data" / "thermoworks.dpapi"

class Blob(ct.Structure):
    _fields_ = [("length",w.DWORD),("data",ct.c_void_p)]

def _protect(raw, decrypt=False):
    if sys.platform != "win32":
        raise OSError("Windows DPAPI required")
    crypt = ct.WinDLL("crypt32",use_last_error=True)
    kernel = ct.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes = [ct.POINTER(Blob),ct.c_void_p,ct.c_void_p,ct.c_void_p,ct.c_void_p,w.DWORD,ct.POINTER(Blob)]
    fn.restype = w.BOOL
    buf = ct.create_string_buffer(raw)
    source = Blob(len(raw),ct.addressof(buf))
    dest = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. No machine-wide sharing.
        if not fn(ct.byref(source),None,None,None,None,1,ct.byref(dest)):
            raise ct.WinError(ct.get_last_error())
        return ct.string_at(dest.data,dest.length)
    finally:
        ct.memset(buf,0,ct.sizeof(buf))
        if dest.data:
            ct.memset(dest.data,0,dest.length)
            kernel.LocalFree(dest.data)

def validate(value):
    if not value or len(value)>2048 or not all(33<=ord(c)<=126 for c in value):
        raise ValueError("Invalid key format")
    return value

def save(value,path=KEY_FILE):
    raw = validate(value).encode("ascii")
    protected = _protect(raw)
    if _protect(protected,True) != raw:
        raise OSError("Windows could not verify encrypted storage")
    path.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix=".dpapi") as f:
        tmp = Path(f.name)
        f.write(protected)
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

def load(path=KEY_FILE):
    if not path.exists():
        return None
    return validate(_protect(path.read_bytes(),True).decode("ascii"))

def forget(path=KEY_FILE):
    path.unlink(missing_ok=True)
