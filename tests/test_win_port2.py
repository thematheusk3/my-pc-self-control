"""Recursos trazidos da versão Windows (0.14.1-win a 0.20.2-win) para a 0.7.0: JSON sem NaN, letra sincronizada,
aleatório/repetir/volume do app no MPRIS, monitores pelo kscreen-doctor e "Atualizar agora" pelo systemd."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests.helpers  # noqa: F401  (ajusta o sys.path)

from sm import media, selfupdate, topology
from sm.display import DisplayError
from sm.selfupdate import SelfUpdate


class NonFiniteTest(unittest.TestCase):
    """NaN/infinito no JSON congelava a página inteira (o navegador recusa e para de atualizar)."""

    def test_dumps_never_emits_nan(self):
        from sm.server import dumps
        out = dumps({"a": float("inf"), "b": [float("nan"), 1.5], "c": {"d": -float("inf")}})
        self.assertEqual(json.loads(out), {"a": None, "b": [None, 1.5], "c": {"d": None}})
        self.assertNotIn("Infinity", out)


class LyricsTest(unittest.TestCase):
    def test_parse_lrc(self):
        from sm.lyrics import parse_lrc
        out = parse_lrc("[ar: x]\n[00:12.50]Verso dois\n[00:01.00][01:00.25]Refrão\n[00:20.00]\nsem tempo")
        self.assertEqual(out, [[1.0, "Refrão"], [12.5, "Verso dois"], [20.0, ""], [60.25, "Refrão"]])

    def test_pick_by_duration(self):
        from sm.lyrics import RX_EXTRA, _pick
        items = [{"id": 1, "duration": 200, "syncedLyrics": "[00:01.00]a"}, {"id": 2, "duration": 296, "syncedLyrics": "[00:01.00]b"},
                 {"id": 3, "duration": 297, "syncedLyrics": None}]
        self.assertEqual(_pick(items, 297)["id"], 2)
        self.assertIsNone(_pick(items, 100))
        self.assertEqual(RX_EXTRA.sub("", "Bohemian Rhapsody - Remastered 2011"), "Bohemian Rhapsody")


class MprisExtrasTest(unittest.TestCase):
    def test_shuffle_and_repeat_are_read(self):
        p = media.parse_player("org.mpris.MediaPlayer2.spotify", {"Identity": "Spotify"},
                               {"PlaybackStatus": "Playing", "Shuffle": True, "LoopStatus": "Track", "CanControl": True,
                                "Metadata": {"xesam:title": "x"}})
        self.assertEqual((p["shuffle"], p["repeat"]), (True, "track"))
        self.assertTrue(p["can"]["shuffle"] and p["can"]["repeat"])

    def test_players_without_the_properties_hide_the_buttons(self):
        p = media.parse_player("org.mpris.MediaPlayer2.firefox.instance_1_23", {}, {"PlaybackStatus": "Playing"})
        self.assertIsNone(p["shuffle"])
        self.assertFalse(p["can"]["shuffle"] or p["can"]["repeat"])

    def test_toggle_sends_the_next_mode(self):
        m = media.Media()
        m.players = [{"id": "spotify", "shuffle": False, "repeat": "list", "can": {"shuffle": True, "repeat": True}}]
        ok = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(media, "_busctl", return_value=ok) as bc, mock.patch.object(m, "collect", return_value={}), \
                mock.patch.object(media.time, "sleep"):
            m.control("spotify", "repeat")
            self.assertEqual(bc.call_args[0][-3:], ("LoopStatus", "s", "Track"))     # playlist -> faixa
            m.control("spotify", "shuffle")
            self.assertEqual(bc.call_args[0][-3:], ("Shuffle", "b", "true"))
            self.assertEqual(bc.call_args[0][0], "set-property")

    def test_match_session(self):
        apps = [{"index": 1, "binary": "spotify", "pid": 50, "app": "Spotify", "volume": 80, "mute": False, "corked": True},
                {"index": 2, "binary": "spotify", "pid": 51, "app": "Spotify", "volume": 60, "mute": False, "corked": False},
                {"index": 3, "binary": "firefox", "pid": 70, "app": "Firefox", "volume": 100, "mute": True, "corked": False},
                {"index": 4, "binary": "chrome", "pid": 90, "app": "Google Chrome", "volume": 40, "mute": False, "corked": False},
                {"index": 5, "binary": None, "pid": None, "app": "Sons do sistema", "volume": 100, "mute": False, "corked": False}]
        spot = {"id": "spotify", "app": "Spotify", "desktop": "spotify"}
        self.assertEqual(media.match_session(spot, None, apps)["index"], 2)              # o que está tocando
        self.assertEqual(media.match_session(spot, 50, apps)["index"], 1)                # pelo PID do D-Bus
        ff = {"id": "firefox.instance_1_23", "app": "Mozilla Firefox", "desktop": "firefox"}
        self.assertTrue(media.match_session(ff, None, apps)["mute"])
        gc = {"id": "chromium.instance9", "app": "Google Chrome", "desktop": "google-chrome"}
        self.assertEqual(media.match_session(gc, None, apps)["index"], 4)
        self.assertIsNone(media.match_session({"id": "vlc", "app": "VLC", "desktop": "vlc"}, None, apps))


KS = {"outputs": [
    {"name": "DP-5", "connected": True, "enabled": True, "priority": 1, "pos": {"x": 0, "y": 0},
     "size": {"width": 3440, "height": 1440}, "currentModeId": "7", "type": 14, "replicationSource": 0},
    {"name": "DP-4", "connected": True, "enabled": True, "priority": 2, "pos": {"x": 3440, "y": 0},
     "size": {"width": 1920, "height": 1080}, "currentModeId": "3", "type": 14, "replicationSource": 0},
    {"name": "HDMI-A-1", "connected": True, "enabled": False, "priority": 0, "pos": {"x": 0, "y": 0}, "type": 6},
    {"name": "DP-1", "connected": False, "enabled": False},
]}


class TopologyTest(unittest.TestCase):
    def test_screens(self):
        t = topology.parse_screens(KS, {"DP-5": "LG ULTRAGEAR"})
        self.assertEqual(t["mode"], "extend")
        self.assertEqual([s["id"] for s in t["screens"]], ["DP-5", "DP-4", "HDMI-A-1"])   # desconectado some
        self.assertEqual(t["screens"][0]["name"], "LG ULTRAGEAR")
        self.assertTrue(t["screens"][0]["primary"])
        self.assertFalse(t["screens"][2]["active"])
        self.assertEqual(t["screens"][1]["size"], (1920, 1080))

    def test_change_args(self):
        self.assertEqual(topology.change_args("primary", "DP-4", KS), ["output.DP-4.priority.1"])
        self.assertEqual(topology.change_args("enable", "HDMI-A-1", KS), ["output.HDMI-A-1.enable"])
        # desligar o principal passa a prioridade para o que sobra
        self.assertEqual(topology.change_args("disable", "DP-5", KS), ["output.DP-4.priority.1", "output.DP-5.disable"])
        with self.assertRaises(DisplayError):
            topology.change_args("primary", "HDMI-A-1", KS)            # desligado
        with self.assertRaises(DisplayError):
            topology.change_args("disable", "DP-4;rm", KS)             # nome inválido
        single = {"outputs": [KS["outputs"][0], KS["outputs"][2]]}
        with self.assertRaises(DisplayError):
            topology.change_args("disable", "DP-5", single)            # nunca o último

    def test_snapshot_restores_everything(self):
        args = topology.snapshot_args(KS)
        self.assertEqual(args[-1], "output.HDMI-A-1.disable")          # desliga por último
        for a in ("output.DP-5.mode.7", "output.DP-4.position.3440,0", "output.DP-5.priority.1"):
            self.assertIn(a, args)

    def test_revert_after_timeout(self):
        ch = topology.TopologyChanger()
        calls = []
        with mock.patch.object(topology, "_kscreen", side_effect=lambda *a, **k: KS if k.get("json_out") else calls.append(a)), \
                mock.patch.object(topology, "edid_names", return_value={}), \
                mock.patch.object(topology.threading, "Timer"):
            st = ch.apply("disable", "DP-4")
            self.assertEqual(st["label"], "Monitor desligado: DP-4")
            with self.assertRaises(DisplayError):
                ch.apply("enable", "HDMI-A-1")                           # há mudança pendente
            ch._timeout(ch.pending)
        self.assertEqual(calls[0], ("output.DP-4.disable",))
        self.assertIn("output.DP-4.enable", calls[1])
        self.assertIsNone(ch.status())


class ApplyTest(unittest.TestCase):
    """Atualizar agora: só inicia a unidade quando pedido; não inicia duas vezes; reconhece atualização travada."""

    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self._orig = selfupdate.APPLY_STATUS, selfupdate.APPLY_UNIT_FILE
        selfupdate.APPLY_STATUS, selfupdate.APPLY_UNIT_FILE = d / "update-status.json", str(d / "unit.service")
        Path(selfupdate.APPLY_UNIT_FILE).write_text("[Service]\n")
        self.now = [1000.0]
        self.u = SelfUpdate("dono/repo", enabled=False, now=lambda: self.now[0])

    def tearDown(self):
        selfupdate.APPLY_STATUS, selfupdate.APPLY_UNIT_FILE = self._orig

    def test_apply_starts_the_unit_once(self):
        ok = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(selfupdate.subprocess, "run", return_value=ok) as run:
            st = self.u.apply()
            self.assertEqual(run.call_args[0][0], ["systemctl", "start", "--no-block", "self-monitoring-update.service"])
            self.assertEqual(st["apply"]["state"], "starting")
            self.assertTrue(st["can_apply"])
            with self.assertRaises(RuntimeError):          # já em andamento
                self.u.apply()
            self.assertEqual(run.call_count, 1)

    def test_stale_run_becomes_error(self):
        selfupdate.APPLY_STATUS.write_text('{"state": "installing", "ts": 1000}', encoding="utf-8")
        self.now[0] = 1000 + selfupdate.APPLY_STALE + 1
        self.assertEqual(self.u.apply_status()["state"], "error")

    def test_without_unit_explains(self):
        Path(selfupdate.APPLY_UNIT_FILE).unlink()
        with self.assertRaises(RuntimeError) as e:
            self.u.apply()
        self.assertIn("install.sh", str(e.exception))
        self.assertFalse(selfupdate.APPLY_STATUS.exists())

    def test_systemd_refusal_cleans_status(self):
        bad = mock.Mock(returncode=1, stdout="", stderr="Access denied")
        with mock.patch.object(selfupdate.subprocess, "run", return_value=bad):
            with self.assertRaises(RuntimeError):
                self.u.apply()
        self.assertFalse(selfupdate.APPLY_STATUS.exists())


if __name__ == "__main__":
    unittest.main()
