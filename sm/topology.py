"""Monitores: tela principal e ligar/desligar cada monitor (o mesmo que Configurações do sistema > Telas, no KDE).

Usa o `kscreen-doctor` (a mesma ferramenta da troca de resolução, em display.py):
- Principal: `output.X.priority.1` no Plasma 6 (`output.X.primary` no Plasma 5).
- Desligar: `output.X.disable` (o KDE deixa de usar o monitor; ele continua na tomada). Nunca desliga o último.
- Ligar: `output.X.enable`, e o KDE escolhe modo e posição.
- Estender/duplicar não estão aqui (iguais à versão Windows, que os removeu na 0.20.1-win); a leitura informa se a
  tela está estendida ou duplicada (`replicationSource`).

Toda mudança guarda a configuração anterior (ligado, posição, modo e prioridade de cada saída) e volta sozinha em
REVERT_AFTER segundos se não for confirmada: se a tela ficar preta, não é preciso fazer nada.
"""
from __future__ import annotations

import re
import threading
import time

from .display import REVERT_AFTER, DisplayError, _kscreen, connector_label, edid_names

RX_ID = re.compile(r"[\w.-]{1,40}")


def _plasma6(outs: list[dict]) -> bool:
    return any("priority" in o for o in outs)


def _is_primary(o: dict, p6: bool) -> bool:
    return o.get("priority") == 1 if p6 else bool(o.get("primary"))


def parse_screens(data: dict, names: dict[str, str] | None = None) -> dict:
    """JSON do `kscreen-doctor -j` -> {"mode": extend|clone|single, "screens": [...]} (mesmo formato do Windows)."""
    names = names or {}
    outs = [o for o in data.get("outputs", []) if o.get("connected")]
    p6 = _plasma6(outs)
    screens = []
    for o in outs:
        on = bool(o.get("enabled"))
        size = o.get("size") or {}
        pos = o.get("pos") or {}
        screens.append({
            "id": o["name"], "name": names.get(o["name"]) or "Monitor", "connector": connector_label(o["name"], o.get("type")),
            "active": on, "primary": on and _is_primary(o, p6), "display": o["name"],
            "position": (pos.get("x", 0), pos.get("y", 0)) if on else None,
            "size": (size.get("width"), size.get("height")) if on and size.get("width") else None,
        })
    act = [o for o in outs if o.get("enabled")]
    clone = any(o.get("replicationSource") for o in act)
    mode = "single" if len(act) <= 1 else "clone" if clone else "extend"
    screens.sort(key=lambda s: (not s["active"], (s["position"] or (1 << 30, 0))[0], s["name"]))
    return {"mode": mode, "screens": screens}


def screens() -> dict:
    """Monitores conectados (ligados ou não), qual é o principal e o jeito atual: estendido, duplicado ou um só."""
    return parse_screens(_kscreen(json_out=True), edid_names())


# ---------- mudanças ----------
def snapshot_args(data: dict) -> list[str]:
    """Argumentos do kscreen-doctor que recriam a configuração atual (para desfazer)."""
    outs = [o for o in data.get("outputs", []) if o.get("connected")]
    p6 = _plasma6(outs)
    args = []
    # liga primeiro e desliga por último: nunca passa por um instante sem nenhum monitor
    for o in sorted(outs, key=lambda o: not o.get("enabled")):
        n = o["name"]
        if not RX_ID.fullmatch(n):
            continue
        if not o.get("enabled"):
            args.append(f"output.{n}.disable")
            continue
        args.append(f"output.{n}.enable")
        if o.get("currentModeId"):
            args.append(f"output.{n}.mode.{o['currentModeId']}")
        pos = o.get("pos") or {}
        args.append(f"output.{n}.position.{int(pos.get('x', 0))},{int(pos.get('y', 0))}")
        if p6 and o.get("priority"):
            args.append(f"output.{n}.priority.{int(o['priority'])}")
        elif not p6 and o.get("primary"):
            args.append(f"output.{n}.primary")
    return args


def change_args(op: str, tid: str, data: dict) -> list[str]:
    """Argumentos do kscreen-doctor para a mudança pedida, conferindo antes (último monitor, já ligado...)."""
    if not RX_ID.fullmatch(tid or ""):
        raise DisplayError("Monitor inválido.")
    outs = [o for o in data.get("outputs", []) if o.get("connected")]
    o = next((o for o in outs if o["name"] == tid), None)
    if o is None:
        raise DisplayError("Monitor não encontrado.", 404)
    act = [x for x in outs if x.get("enabled")]
    p6 = _plasma6(outs)
    if op == "primary":
        if not o.get("enabled"):
            raise DisplayError("Esse monitor está desligado: ligue-o antes de torná-lo principal.", 409)
        if any(x.get("replicationSource") for x in act):
            raise DisplayError("Com a tela duplicada todos mostram a mesma imagem: estenda a tela para escolher o principal.", 409)
        return [f"output.{tid}.priority.1" if p6 else f"output.{tid}.primary"]
    if op == "disable":
        if not o.get("enabled"):
            raise DisplayError("Esse monitor já está desligado.", 409)
        if len(act) <= 1:
            raise DisplayError("Este é o único monitor ligado: desligá-lo deixaria o PC sem imagem.", 409)
        args = [f"output.{tid}.disable"]
        # se era o principal, o mais à esquerda dos que sobram passa a ser
        if _is_primary(o, p6):
            rest = min((x for x in act if x is not o), key=lambda x: ((x.get("pos") or {}).get("x", 0), (x.get("pos") or {}).get("y", 0)))
            args.insert(0, f"output.{rest['name']}.priority.1" if p6 else f"output.{rest['name']}.primary")
        return args
    if op == "enable":
        if o.get("enabled"):
            raise DisplayError("Esse monitor já está ligado.", 409)
        return [f"output.{tid}.enable"]
    raise DisplayError("Operação inválida.")


LABELS = {"primary": "Novo monitor principal", "disable": "Monitor desligado", "enable": "Monitor ligado"}


class TopologyChanger:
    """Aplica e volta à configuração anterior se não for confirmada a tempo (como a troca de resolução)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.pending: dict | None = None
        self._saved: list[str] | None = None

    def status(self) -> dict | None:
        with self.lock:
            if not self.pending:
                return None
            return {**self.pending, "seconds_left": max(0, round(self.pending["deadline"] - time.time()))}

    def apply(self, op: str, tid: str | None = None, other_pending: bool = False) -> dict:
        if op not in LABELS:
            raise DisplayError("Operação inválida.")
        if other_pending:
            raise DisplayError("Confirme ou desfaça a mudança de resolução primeiro.", 409)
        data = _kscreen(json_out=True)
        args = change_args(op, tid or "", data)
        names = edid_names()
        with self.lock:
            if self.pending:
                raise DisplayError("Confirme ou desfaça a mudança anterior primeiro.", 409)
            saved = snapshot_args(data)
            _kscreen(*args)
            self._saved = saved
            self.pending = {"op": op, "target": tid, "label": f"{LABELS[op]}: {names.get(tid) or tid}",
                            "deadline": time.time() + REVERT_AFTER}
            token = self.pending
        threading.Timer(REVERT_AFTER, self._timeout, args=(token,)).start()
        return self.status()

    def confirm(self) -> None:
        with self.lock:
            self.pending, self._saved = None, None

    def revert(self) -> None:
        with self.lock:
            saved, self.pending, self._saved = self._saved, None, None
        if saved:
            _kscreen(*saved)

    def _timeout(self, token: dict) -> None:
        with self.lock:
            if self.pending is not token:
                return
        try:
            self.revert()
        except DisplayError:
            pass            # a configuração salva não vale mais (ex.: um monitor foi desconectado no meio)


TOPOLOGY = TopologyChanger()
