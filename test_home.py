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
