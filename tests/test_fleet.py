import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace as NS

from tests.helpers import Ctx

from sm import config, fleet


def ctx_with(data: dict, unread: int = 2):
    c = Ctx(fleet_server="http://127.0.0.1:1", fleet_token="t" * 20, fleet_interval=15.0)
    c.data, c.alerts = data, NS(unread=lambda: unread)
    return c


class HeartbeatTest(unittest.TestCase):
    def test_summary(self):
        hb = fleet.heartbeat(ctx_with({
            "system": {"uptime": 3600.4},
            "cpu": {"total": 12.34, "temp": 55.0, "per_core": [1, 2]},
            "memory": {"percent": 43.2, "total": 8e9},
            "gpu": {"gpus": [{"name": "iGPU", "integrated": True, "busy": 1, "temp": None},
                             {"name": "RX 6700", "integrated": False, "busy": 97.5, "temp": 71.0}]},
            "game": {"game": {"name": "Hades", "appid": 1145360}, "fps": 143.6, "live": True},
            "media": {"current": {"title": "Song", "artist": "Band", "status": "playing", "player": "spotify"}},
            "processes": {"top_cpu": [{"name": "secreto"}]},
            "focus": {"window": "banco - senha"},
        }))
        self.assertEqual(hb["schema"], fleet.SCHEMA)
        self.assertEqual((hb["interval"], hb["uptime"], hb["alerts_unread"], hb["name"]), (15.0, 3600, 2, None))
        self.assertEqual(hb["cpu"], {"usage": 12.3, "temp": 55.0})
        self.assertEqual(hb["memory"], {"usage": 43.2})
        self.assertEqual(hb["gpu"], {"name": "RX 6700", "usage": 97.5, "temp": 71.0})  # a dedicada, não a integrada
        self.assertEqual(hb["game"], {"name": "Hades", "fps": 144})
        self.assertEqual(hb["media"], {"title": "Song", "artist": "Band", "status": "playing"})
        self.assertNotIn("secreto", json.dumps(hb))  # processos e janela em foco não saem do PC
        self.assertNotIn("senha", json.dumps(hb))

    def test_missing_collectors(self):
        hb = fleet.heartbeat(ctx_with({"cpu": {"error": "x"}, "gpu": {"gpus": []}}))
        self.assertEqual((hb["cpu"], hb["gpu"], hb["game"], hb["media"], hb["uptime"]),
                         ({"usage": None, "temp": None}, None, None, None, None))
        json.dumps(hb)


class ConfigTest(unittest.TestCase):
    def load(self, text: str):
        p = Path(tempfile.mkdtemp()) / "config.toml"
        p.write_text(text)
        return config.load(p)

    def test_defaults_off(self):
        self.assertEqual(self.load("").fleet_server, "")

    def test_valid_and_minimum_interval(self):
        c = self.load('[fleet]\nserver = "http://192.168.31.122:8097"\ntoken = "abcdefghijklmnop_-1"\ninterval = 1\n')
        self.assertEqual((c.fleet_server, c.fleet_interval), ("http://192.168.31.122:8097", 5.0))

    def test_name(self):
        c = self.load('[fleet]\nserver = "http://x:8097"\ntoken = "abcdefghijklmnop"\nname = " PC do Matheus "\n')
        self.assertEqual(c.fleet_name, "PC do Matheus")
        hb = fleet.heartbeat(NS(config=c, data={}, alerts=None))
        self.assertEqual(hb["name"], "PC do Matheus")

    def test_rejects_bad(self):
        for text in ('[fleet]\nserver = "ftp://x"\ntoken = "abcdefghijklmnop"\n',
                     '[fleet]\nserver = "http://x/\\"><"\ntoken = "abcdefghijklmnop"\n',
                     '[fleet]\nserver = "http://x:8097"\n',                       # sem token
                     '[fleet]\nserver = "http://x:8097"\ntoken = "curto"\n',
                     '[fleet]\nserver = "http://x:8097"\ntoken = "abc def ghi jkl mnop"\n',
                     '[fleet]\nname = "x\\ny"\n', '[fleet]\nname = "%s"\n' % ("a" * 41)):
            with self.assertRaises(ValueError, msg=text):
                self.load(text)


class SenderTest(unittest.TestCase):
    def test_posts_with_token(self):
        got = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, self.headers["Authorization"],
                            json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.handle_request, daemon=True).start()
        c = ctx_with({})
        c.config.fleet_server = f"http://127.0.0.1:{srv.server_port}/"
        fleet.Sender(c).send()
        srv.server_close()
        path, auth, body = got[0]
        self.assertEqual((path, auth), ("/api/fleet/heartbeat", "Bearer " + "t" * 20))
        self.assertEqual(body["identity"]["machine"], fleet.machine_id())

    def test_failure_raises_oserror_for_retry(self):
        with self.assertRaises(OSError):
            fleet.Sender(ctx_with({})).send()  # porta 1: ninguém escuta


if __name__ == "__main__":
    unittest.main()
