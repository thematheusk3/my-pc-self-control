#!/usr/bin/env bash
# Atualização pedida pelo painel (botão "Atualizar agora" na aba Atualização). Não roda sozinha.
#
# Roda pela unidade self-monitoring-update.service, como root, a partir da cópia em
# /usr/local/lib/self-monitoring/atualizar-painel (só o root altera). Baixa a versão do GitHub numa cópia também
# protegida (/var/lib/self-monitoring/repo) e roda o install.sh dela, do mesmo jeito que o serviço já está (como root
# ou como o usuário). O clone do usuário (de onde se roda o install.sh) não é usado: qualquer programa da conta dele
# consegue alterar aquela pasta, e o que roda aqui roda como root.
# O andamento fica em data/update-status.json (o painel mostra), aparece nas notificações da área de trabalho e a
# saída completa fica no journal: journalctl -u self-monitoring-update
#
#   atualizar-painel              atualiza se houver versão nova
#   atualizar-painel --forcar     reinstala mesmo já estando na versão mais nova
#   atualizar-painel --sem-instalar   teste: baixa e compara, sem instalar
set -uo pipefail

FORCE=0
NO_INSTALL=0
for a in "$@"; do
  case "$a" in
    --forcar) FORCE=1 ;;
    --sem-instalar) NO_INSTALL=1 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $a (use --help)"; exit 1 ;;
  esac
done

# o install.sh troca este arquivo no meio da atualização: roda de uma cópia temporária
if [[ -z "${SM_UPD_COPY:-}" ]]; then
  tmp="$(mktemp -t sm-atualizar.XXXXXX)" && cp "$0" "$tmp" && SM_UPD_COPY="$tmp" exec bash "$tmp" "$@"
  echo "Não foi possível preparar a atualização (mktemp)."; exit 1
fi
trap 'rm -f "$SM_UPD_COPY"' EXIT

DEST="${SM_DEST:-/opt/applications/self-monitoring}"
CLONE="${SM_UPDATE_CLONE:-/var/lib/self-monitoring/repo}"
BRANCH="main"
STATUS="$DEST/data/update-status.json"

version() { sed -n 's/^__version__ = "\(.*\)"/\1/p' "$1/sm/__init__.py" 2>/dev/null; }
FROM="$(version "$DEST")"

# ---------- notificações na área de trabalho (como o dono da sessão gráfica) ----------
SVC_USER="$(systemctl show self-monitoring -p User --value 2>/dev/null)"
DESK_USER="$SVC_USER"
if [[ -z "$DESK_USER" || "$DESK_USER" == root ]]; then
  DESK_USER="$(systemctl show self-monitoring -p Environment --value 2>/dev/null | tr ' ' '\n' | sed -n 's/^SM_DESKTOP_USER=//p')"
fi
NID=""
notify() {   # notify "título" "texto" [urgência]
  [[ -n "$DESK_USER" ]] && command -v notify-send >/dev/null || return 0
  local uid; uid="$(id -u "$DESK_USER" 2>/dev/null)" || return 0
  [[ -S "/run/user/$uid/bus" ]] || return 0
  local args=(-a "Self Monitoring" -i system-software-update -u "${3:-normal}" -p)
  [[ -n "$NID" ]] && args+=(-r "$NID")
  local out
  out="$(runuser -u "$DESK_USER" -- env DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
         timeout 5 notify-send "${args[@]}" "$1" "$2" 2>/dev/null)" && [[ "$out" =~ ^[0-9]+$ ]] && NID="$out"
  return 0
}

set_status() {   # set_status estado "mensagem" [versão nova]
  echo "[$1] $2"
  python3 - "$STATUS" "$1" "$2" "$FROM" "${3:-}" <<'PY' || true
import json, sys, time
path, state, msg, frm, to = sys.argv[1:]
with open(path, "w", encoding="utf-8") as f:     # "w" mantém o dono do arquivo, se já existir
    json.dump({"state": state, "message": msg, "from": frm or None, "to": to or None, "ts": int(time.time())}, f)
PY
  # o painel (usuário do serviço) precisa conseguir regravar o arquivo na próxima vez
  chown --reference="$DEST/data" "$STATUS" 2>/dev/null || true
  case "$1" in
    error) notify "Atualização do painel falhou" "$2" critical ;;
    done|current) notify "Self Monitoring" "$2" ;;
    *) notify "Atualizando o Self Monitoring" "$2" ;;
  esac
}

fail() { set_status error "A atualização falhou: $1"; exit 1; }

[[ $EUID -eq 0 ]] || { echo "Rode como root (pela unidade self-monitoring-update)."; exit 1; }
[[ -d "$DEST/data" ]] || { echo "Painel não instalado em $DEST."; exit 1; }
command -v git >/dev/null || fail "o Git não está instalado (ex.: sudo pacman -S git)."

set_status running "Baixando a versão nova do GitHub..."

# repositório: o mesmo que a aba Atualização consulta ([update] repo no config.toml)
REPO="$(python3 -c "import tomllib,sys; print(tomllib.load(open(sys.argv[1],'rb')).get('update',{}).get('repo',''))" \
        "$DEST/config.toml" 2>/dev/null)"
[[ "$REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || REPO="thematheusk3/my-pc-self-control"

if [[ -d "$CLONE/.git" ]] && [[ "$(git -C "$CLONE" remote get-url origin 2>/dev/null)" == "https://github.com/$REPO.git" ]]; then
  git -C "$CLONE" fetch --quiet --depth 1 origin "$BRANCH" || fail "não foi possível falar com o GitHub. Verifique a internet do PC."
  # cópia só do painel: descarta qualquer diferença e fica igual ao GitHub
  git -C "$CLONE" reset --quiet --hard "origin/$BRANCH" || fail "falha ao preparar a cópia do GitHub (git reset)."
else
  rm -rf "$CLONE"
  mkdir -p "$(dirname "$CLONE")" && chmod 755 "$(dirname "$CLONE")"
  git clone --quiet --depth 1 --branch "$BRANCH" "https://github.com/$REPO.git" "$CLONE" \
    || fail "não foi possível baixar do GitHub ($REPO). Verifique a internet do PC."
fi

TO="$(version "$CLONE")"
[[ -n "$TO" ]] || fail "a cópia baixada não tem a versão do painel (sm/__init__.py)."
if [[ "$TO" == "$FROM" && $FORCE -eq 0 ]]; then
  set_status current "Já está na versão mais recente ($TO)." "$TO"
  exit 0
fi
if [[ $NO_INSTALL -eq 1 ]]; then
  set_status current "Teste: a versão $TO foi baixada e não foi instalada." "$TO"
  exit 0
fi

set_status installing "Instalando a versão $TO. O painel fica fora do ar por cerca de 1 minuto." "$TO"
# reinstala do mesmo jeito: serviço como root continua root; como usuário, continua no mesmo usuário.
# SM_OWNER mantém o dono atual dos arquivos e SM_KEEP_ORIGEM mantém o .origem apontando para o clone do usuário
# (o atualizar.sh continua achando o clone dele).
ARGS=(--root)
[[ -n "$SVC_USER" && "$SVC_USER" != root ]] && ARGS=(--user "$SVC_USER")
SM_DEST="$DEST" SM_OWNER="$(stat -c %U "$DEST")" SM_KEEP_ORIGEM=1 bash "$CLONE/install.sh" "${ARGS[@]}" </dev/null \
  || fail "o instalador terminou com erro. Veja: journalctl -u self-monitoring-update"

AFTER="$(version "$DEST")"
[[ "$AFTER" == "$TO" ]] || fail "a instalação não terminou (instalada: ${AFTER:-?})."

# confere se o painel voltou a responder
PORT="$(python3 -c "import tomllib,sys; print(tomllib.load(open(sys.argv[1],'rb')).get('server',{}).get('port',8765))" \
        "$DEST/config.toml" 2>/dev/null || echo 8765)"
ok=0
for _ in $(seq 40); do
  if python3 - "$PORT" 2>/dev/null <<'PY'
import sys, urllib.error, urllib.request
try:
    urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/login", timeout=2)
except urllib.error.HTTPError:
    pass                      # respondeu (com qualquer código): está no ar
PY
  then
    ok=1; break
  fi
  sleep 1
done
if [[ $ok -eq 1 ]]; then
  set_status done "Atualizado de ${FROM:-?} para $TO. O painel já está funcionando na versão nova." "$TO"
else
  set_status done "Atualizado de ${FROM:-?} para $TO, mas o painel ainda não respondeu. Veja: systemctl status self-monitoring" "$TO"
fi
