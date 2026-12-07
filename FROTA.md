# Frota: vários computadores num servidor central

Objetivo: cada PC continua rodando o self-monitoring sozinho (painel próprio, funciona sem rede) e, se configurado,
**envia** o que importa para um servidor central, que mostra todas as máquinas: estado, incidentes, histórico de
métricas e de hardware.

## O que já está pronto (0.6.0)

- **Identidade da máquina** (`sm/fleet.py`): `machine` = 16 hex do SHA-256 de `self-monitoring:` + `/etc/machine-id`.
  É estável entre reinícios e reinstalações do painel, e não expõe o machine-id original. Aparece em `GET /api/info`
  (`machine`) e `GET /api/fleet`.
- **Banco com o formato do servidor** (`sm/store.py`, `data/store.db`): toda linha de `events`, `incidents`, `metrics`
  e `hardware` leva `machine` e um `seq` global crescente, atualizado também quando a linha muda (ex.: incidente
  resolvido). O servidor pode usar o mesmo esquema com várias máquinas na mesma tabela.
- **Pacote de envio**: `GET /api/fleet/export?since=<seq>&limit=1000` devolve

  ```json
  {"schema": 1, "sent": 1794177451.0, "identity": {"machine": "...", "hostname": "...", "os": "linux", "version": "0.6.0"},
   "events": [...], "incidents": [...], "hardware": [...], "metrics": [...], "next": 1234, "more": false}
  ```

  `next` é o `seq` a usar no próximo pedido; `more = true` indica que há mais páginas.

- **Batimento (0.8.0)**: com `[fleet]` configurado, `fleet.Sender` manda `fleet.heartbeat(ctx)` a cada `interval` s
  (padrão 15, mínimo 5) para `POST {server}/api/fleet/heartbeat` com `Authorization: Bearer <token>`:

  ```json
  {"schema": 1, "sent": 1796672000.0, "identity": {...}, "interval": 15, "uptime": 3600,
   "cpu": {"usage": 12.3, "temp": 55.0}, "memory": {"usage": 43.2},
   "gpu": {"name": "...", "usage": 97.5, "temp": 71.0},          // a dedicada; null sem GPU
   "game": {"name": "Hades", "fps": 144},                        // null sem jogo
   "media": {"title": "...", "artist": "...", "status": "playing"}, // null sem música
   "alerts_unread": 2}
  ```

  O servidor considera a máquina desligada depois de 3 batimentos perdidos. Em erro, o agente tenta de novo com espera
  crescente (até 5 min) e não acumula nada: o próximo batimento já é o estado novo. Primeiro servidor: a tela da parede
  MultiCentral (`/opt/applications/MultiCentral/hub`), que mostra o cartão do PC.

  ```toml
  [fleet]
  server = "http://192.168.31.122:8094"
  token = "..."          # gerado no servidor
  interval = 15
  ```

## O que falta

### No agente (este painel)

1. ~~Configuração~~ e ~~batimento~~: prontos (0.8.0).
2. Uma thread que guarda `fleet_sent_seq` na tabela `meta`, chama `fleet.package(store, since)` e faz
   `POST {server}/api/fleet/ingest` com `Authorization: Bearer <token>`. Em erro, tenta de novo com espera crescente;
   como o envio é por `seq`, nada se perde se o servidor ficar fora do ar (o banco local guarda os dias configurados).
4. Opcional: o servidor responde com comandos pendentes (ex.: "investigar momento X"), sempre limitados ao que
   `[security]` desta máquina permite.

### No servidor central (projeto separado ou modo `--server` deste)

- `POST /api/fleet/ingest`: valida o token da máquina e o `schema`, faz upsert por `(machine, id)` em `events`,
  `incidents`, `hardware` e por `(machine, res, key, ts)` em `metrics`. Idempotente: reenviar o mesmo pacote não
  duplica nada.
- Telas: lista de máquinas (online/offline pelo último batimento, incidentes abertos, temperatura), incidentes de
  todas as máquinas, comparação de hardware/versões entre máquinas e histórico de métricas.
- Retenção própria, maior que a de cada PC.

## Decisões

- **Empurrar, não puxar**: o PC é quem conecta no servidor (funciona atrás de NAT, sem abrir portas nos PCs).
- **HTTPS** para servidor central fora da rede local; na LAN/VPN, HTTP é aceito (como o próprio painel). O token nunca
  vai na URL, e o token da frota só serve para mandar batimento.
- **Privacidade**: o pacote não leva linhas de comando completas nem logs inteiros por padrão; incidentes levam o
  relatório (que pode ter trechos de log). Uma opção `[fleet] send_logs = false` deve cortar `logs` e `cmdline`.
