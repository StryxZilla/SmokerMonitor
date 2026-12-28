import http.client
import threading
import unittest


from home import Pairing, Phone, ThreadingHTTPServer


class PairingTests(unittest.TestCase):
    def test_pairing(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Phone)
        self.addCleanup(server.server_close)
        p=server.pair=Pairing("127.0.0.1")
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)

        def get(path,cookie="",host=None):
            con=http.client.HTTPConnection(*server.server_address,timeout=3)
            try:
                con.request("GET",path,headers={"Host":host or p.host,"Cookie":cookie})
                res=con.getresponse()
                res.read()
                return res.status,res.getheader("Set-Cookie")
            finally:
                con.close()

        self.assertEqual(get("/state")[0],403)
        self.assertEqual(p.progress,"")  # A PC self-check is not phone traffic.
        p.progress="previous request"
        p.reset()
        self.assertEqual(p.progress,"")
        self.assertEqual(get("/join/"+p.token,host="example.org")[0],403)
        code,cookie=get("/join/"+p.token)
        self.assertEqual(code,303)
        self.assertEqual(get("/join/"+p.token)[0],403)
        self.assertEqual(get("/",cookie)[0],200)
        p.ready=True
        self.assertEqual(get("/app.js")[0],403)
        self.assertEqual(get("/app.js",cookie)[0],200)
        self.assertEqual(get("/data/live.db",cookie)[0],404)
        p.reset()
        self.assertEqual(get("/",cookie)[0],403)

class PasteTests(unittest.TestCase):
    def test_masked_paste(self):
        from home import paste_key
        from unittest.mock import MagicMock
        entry,status=MagicMock(),MagicMock()
        entry.__getitem__.return_value="normal"
        self.assertEqual(paste_key(entry,status,lambda:"  demo-key-123\r\n"),"break")
        entry.delete.assert_called_once_with(0,"end")
        entry.insert.assert_called_once_with(0,"demo-key-123")
        self.assertNotIn("demo-key-123",str(status.config.call_args))
        paste_key(entry,status,lambda:"bad\x16key")
        paste_key(entry,status,lambda:"")
        entry.insert.assert_called_once()
        entry.delete.assert_called_once()

    def test_windows_paste_fallback(self):
        import home
        from unittest.mock import patch, Mock
        tk_read=Mock(return_value="test-third")
        with patch.object(home.sys,"platform","win32"), patch.object(home,"windows_clipboard") as native, patch.object(home,"powershell_clipboard") as ps:
            native.return_value="test-first"
            self.assertEqual(home.clipboard_text(tk_read),"test-first")
            ps.assert_not_called()
            native.side_effect=OSError()
            ps.return_value="test-second"
            self.assertEqual(home.clipboard_text(tk_read),"test-second")
            tk_read.assert_not_called()
            ps.return_value=""
            self.assertEqual(home.clipboard_text(tk_read),"test-third")
            tk_read.side_effect=RuntimeError()
            with self.assertRaises(OSError): home.clipboard_text(tk_read)

class BrowserTests(unittest.TestCase):
    def test_windows_default_browser(self):
        import home
        from unittest.mock import patch
        with patch.object(home.sys,"platform","win32"), patch.object(home.os,"startfile",create=True) as launch:
            self.assertTrue(home.open_dashboard())
            launch.assert_called_once_with("http://127.0.0.1:8787/")
            launch.side_effect=PermissionError()
            self.assertFalse(home.open_dashboard())

class KeyStorageTests(unittest.TestCase):
    def test_windows_save_reload_forget(self):
        import sys, tempfile, subprocess, vault
        from pathlib import Path
        if sys.platform!="win32": self.skipTest("Requires Windows DPAPI")
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"sample.dpapi"
            self.assertIsNone(vault.load(path))
            vault.save("test-dummy-key",path)
            self.assertNotIn(b"test-dummy-key",path.read_bytes())
            subprocess.run([sys.executable,"-c","import vault,sys,pathlib; assert vault.load(pathlib.Path(sys.argv[1]))=='test-dummy-key'",str(path)],check=True)
            with self.assertRaises(ValueError): vault.save("bad key",path)
            self.assertEqual(vault.load(path),"test-dummy-key")
            vault.forget(path)
            self.assertIsNone(vault.load(path))

    def test_existing_collector(self):
        import home
        from unittest.mock import patch
        with patch.object(home,"running_live",return_value=True), patch.object(home,"open_dashboard",return_value=True) as launch, patch.object(home.vault,"load") as read:
            home.run()
            launch.assert_called_once()
            read.assert_not_called()
