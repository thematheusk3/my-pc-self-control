"""Identidade da máquina e formato de envio para o futuro servidor central (várias máquinas).

Cada instalação tem um `machine` estável (derivado do /etc/machine-id, sem expor o valor original) e o painel monta
"pacotes" com o que mudou no banco (store.changes). Com [fleet] configurado, uma thread manda o **batimento** (resumo do
estado agora) para o servidor central; o envio dos pacotes ainda não existe. Desenho em FROTA.md.
"""
from __future__ import annotations

import hashlib
import json
import logging
import platform
import socket
import threading
import time
import urllib.error
import urllib.request

from . import __version__

log = logging.getLogger(__name__)
SCHEMA = 1          # versão do formato do pacote; o servidor recusa o que não conhece
_ID: str | None = None


def machine_id() -> str:
    """16 hex estáveis por instalação do sistema. Hash com prefixo: não dá para voltar ao machine-id."""
    global _ID
    if _ID is None:
        raw = ""
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                with open(p) as fh:
                    raw = fh.read().strip()
                if raw:
                    break
            except OSError:
                continue
        if not raw:
            raw = f"{socket.gethostname()}-{platform.machine()}"
        _ID = hashlib.sha256(f"self-monitoring:{raw}".encode()).hexdigest()[:16]
    return _ID


def identity() -> dict:
    return {"machine": machine_id(), "hostname": socket.gethostname(), "os": "linux",
            "kernel": platform.release(), "arch": platform.machine(), "version": __version__}


def package(store, since: int, limit: int = 1000) -> dict:
    """Pacote no formato que um agente mandaria ao servidor central (POST /api/fleet/ingest, futuro)."""
    return {"schema": SCHEMA, "sent": time.time(), "identity": identity(), **store.changes(since, limit)}


def _num(v, nd: int = 1):
    return round(v, nd) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def heartbeat(ctx) -> dict:
    """Resumo do estado agora, o que uma tela central mostra. Sem processos, janela em foco, logs ou IPs."""
    d = ctx.data
    cpu, mem = d.get("cpu") or {}, d.get("memory") or {}
    gpus = (d.get("gpu") or {}).get("gpus") or []
    gpu = next((g for g in gpus if not g.get("integrated")), gpus[0] if gpus else {})
    game = d.get("game") or {}
    media = (d.get("media") or {}).get("current") or {}
    return {
        "schema": SCHEMA, "sent": time.time(), "identity": identity(),
        "name": ctx.config.fleet_name or None,  # a central junta no mesmo cartão o que vier com o mesmo nome
        "interval": ctx.config.fleet_interval,
        "uptime": _num((d.get("system") or {}).get("uptime"), 0),
        "cpu": {"usage": _num(cpu.get("total")), "temp": _num(cpu.get("temp"))},
        "memory": {"usage": _num(mem.get("percent"))},
        "gpu": {"name": gpu.get("name"), "usage": _num(gpu.get("busy")), "temp": _num(gpu.get("temp"))} if gpu else None,
        "game": {"name": (game.get("game") or {}).get("name"), "fps": _num(game.get("fps"), 0)} if game.get("game") else None,
        "media": {"title": media.get("title"), "artist": media.get("artist"), "status": media.get("status")}
                 if media.get("title") else None,
        "alerts_unread": ctx.alerts.unread() if getattr(ctx, "alerts", None) else 0,
    }


class Sender:
    """Manda o batimento a cada `fleet_interval` s para POST {server}/api/fleet/heartbeat (token no cabeçalho).
    Falhou: tenta de novo com espera crescente (até 5 min), sem acumular nada: o próximo batimento já é o estado novo."""

    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self.url = ctx.config.fleet_server.rstrip("/") + "/api/fleet/heartbeat"
        self._stop = threading.Event()
        self.last_error: str | None = None

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True, name="fleet").start()

    def stop(self) -> None:
        self._stop.set()

    def send(self) -> None:
        req = urllib.request.Request(self.url, json.dumps(heartbeat(self.ctx)).encode(),
                                     {"Content-Type": "application/json",
                                      "Authorization": f"Bearer {self.ctx.config.fleet_token}"})
        urllib.request.urlopen(req, timeout=10).close()

    def _loop(self) -> None:
        interval, wait = self.ctx.config.fleet_interval, 0.0
        while not self._stop.wait(wait):
            try:
                self.send()
                if self.last_error:
                    log.info("central de frota voltou a responder")
                self.last_error, wait = None, interval
            except (OSError, ValueError) as e:
                if str(e) != self.last_error:  # loga só a primeira vez de cada erro
                    log.warning("batimento para a central falhou: %s", e)
                self.last_error, wait = str(e), min(300.0, max(interval, wait * 2))
