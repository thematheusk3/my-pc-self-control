# Changelog

## 0.8.1 — 2026-12-07
- Frota: `[fleet] name` dá o nome do PC na central. Num dual boot, o mesmo `name` no Linux e no Windows faz a central
  mostrar um cartão só (com o sistema que está ligado). O batimento também chegou ao Windows (0.21.0-win).

## 0.8.0 — 2026-12-07
- **Frota: batimento para um servidor central.** Com `[fleet]` no `config.toml` (`server`, `token`, `interval`), o painel
  manda a cada 15 s (mínimo 5) um resumo do PC para `POST {server}/api/fleet/heartbeat` com `Authorization: Bearer`:
  CPU (uso e temperatura), memória, GPU dedicada (uso e temperatura), jogo e FPS, música tocando, alertas não lidos e
  tempo ligado. Não saem processos, janela em foco, logs nem IPs. Se a central não responder, tenta de novo com espera
  crescente (até 5 min) e registra o erro uma vez só. Primeiro uso: a tela da parede MultiCentral. Ver FROTA.md.

## 0.7.0 — 2026-11-15
Equalizado com a versão Windows (0.14.1-win a 0.20.2-win):
- **Atualizar agora** na aba Atualização: com versão nova, dois toques instalam a versão do GitHub pelo próprio painel; a
  página acompanha e recarrega sozinha na versão nova. Só acontece quando você clica. Quem instala é a unidade
  `self-monitoring-update.service` (como root), que baixa o GitHub numa cópia que só o root altera
  (`/var/lib/self-monitoring/repo`) e roda o `install.sh` dela, mantendo o serviço como estava (root ou usuário). O PC mostra
  o andamento nas notificações. Com o serviço no seu usuário, o polkit deixa o painel iniciar só essa unidade. Para ativar,
  rode o `install.sh` (ou o `atualizar.sh`) uma vez. Desligar: `[update] allow_apply = false`.
- **Mural**: layouts **Aura** (padrão), **Duo**, **Cinema**, **Painel** e **Clássico** (escolha na aba ou pelo botão da
  barra; o Mural fecha pelo X); **letra sincronizada** da música (LRCLIB; desligue em Mural > Letra sincronizada);
  **aleatório, repetir e ±10 s**; e o **volume só do app que está tocando** (o fluxo dele no PipeWire). O relógio do Mural
  não espera mais a configuração chegar do PC.
- **Controles > Áudio**: aleatório e repetir nos players que permitem (`Shuffle`/`LoopStatus` do MPRIS).
- **Controles > Tela > Monitores**: escolher o principal e ligar/desligar cada monitor (`kscreen-doctor`), com a mesma
  confirmação de 20 s da resolução (sem confirmar, volta como estava). Nunca desliga o último.
- **Logs**: opção "Mais recentes primeiro" (ligada de fábrica, lembrada em cada aparelho).
- A página não congela mais com NaN/infinito numa leitura: o servidor troca por `null` e o navegador ignora uma
  atualização inválida.
- Instalador: instala também o `git` e o `iproute2` se faltarem; README com a seção **Requisitos**.

## 0.6.3 — 2026-11-10
- Aba MangoHud: instrução para mostrar o HUD em **todos os jogos** (`MANGOHUD=1` em `~/.config/environment.d/mangohud.conf`),
  sem precisar de `mangohud %command%` em cada jogo. O painel detecta quando já está ligado (environment.d, `/etc/environment`,
  env do Plasma, `/etc/profile.d`) e mostra de qual arquivo vem. O aviso de "jogo sem MangoHud" aponta para essa instrução.

## 0.6.2 — 2026-11-08
- Sensores/Ventoinha: a dica de "nenhuma ventoinha" mandava a BC-250 (ASRock) carregar o `nct6775`, que não atende o chip
  dela. Agora reconhece a BC-250 (Nuvoton NCT6686D → driver `nct6687`), diz se o módulo existe para o kernel em uso ou se
  falta o `nct6687d-dkms-git`, e dá o comando pronto para carregar no boot (`/etc/modules-load.d/nct6687.conf`).

## 0.6.1 — 2026-11-08
- Sistema > Sessão: "Desbloquear" não ativava logo depois de ligar o PC com "entrar pelo celular". Com o bloqueio ao iniciar
  (`LockOnStart`) o KDE bloqueia a tela sem avisar o logind (`LockedHint=no`), e o painel achava que a sessão estava
  desbloqueada. Agora o estado também vem do bloqueador do KDE (`org.freedesktop.ScreenSaver.GetActive`) e o botão
  Desbloquear fica sempre disponível quando há sessão.

## 0.6.0 — 2026-11-08
- **Incidentes**: vigia do journal (avisos e piores + kernel, retomando do último cursor) com regras para GPU travada/reiniciada,
  page fault da GPU, core dump, OOM, serviço que falhou, erro de disco, MCE/PCIe, falha do kernel e temperatura crítica.
  Gatilhos próximos viram um incidente só; o relatório traz linha do tempo (eventos, ações do painel, arquivos de overlay
  alterados, pacotes), métricas antes/no momento/pico, processos e jogo no momento, pilha do core dump, mudanças recentes de
  software e hardware, hipóteses com confiança e evidências (por regras, sem IA) e "Copiar para IA" (Markdown). Também detecta
  desligamento inesperado do boot anterior e investiga qualquer momento escolhido. Alerta "Incidente detectado".
- **Serviços**: unidades do systemd do sistema e do usuário com estado, memória, CPU, tarefas e reinícios ao vivo; detalhes,
  últimas linhas do log, iniciar/parar/reiniciar (`security.allow_services`; os do sistema dependem do polkit).
- **Logs**: busca no journal por texto/regex, prioridade, unidade, kernel e boot (inclusive anteriores), ao vivo, "ver ao redor"
  e "investigar este momento" (`security.allow_logs`).
- **Histórico persistente** (`data/store.db`, `[history]`): eventos classificados, incidentes, métricas por minuto e por hora
  (`/api/history/metrics`) e inventário de hardware/software gravado quando muda (`/api/history/hardware`).
- **Preparação para vários computadores**: identidade estável da máquina e pacote de envio por `seq`
  (`/api/fleet`, `/api/fleet/export`); desenho do servidor central em [FROTA.md](FROTA.md).
- Novas séries no histórico: memória da GPU (VRAM/GTT em %), consumo e clock da GPU (quando o driver informa) e swap.

## 0.5.2 — 2026-11-08
- Jogo atual: corrigido o "App 35931" de atalhos não-Steam. O comando dos processos vem cortado em 300 caracteres e o corte
  partia o AppId ao meio; agora o AppId é lido do `/proc/<pid>/cmdline` completo.
- O GOverlay reescreve o `MangoHud.conf` inteiro ao abrir/salvar e apagava o bloco da leitura de FPS: o painel confere o
  arquivo a cada 10 s e recoloca o bloco. A aba MangoHud avisa quando o GOverlay está aberto (ele sobrescreve o que for
  mudado pela página) e esconde o botão de abri-lo.

## 0.5.1 — 2026-11-08
- **Aba MangoHud**: ajusta o `MangoHud.conf` (o mesmo arquivo do GOverlay) pelo celular e o HUD do jogo aberto muda na hora
  (o MangoHud recarrega o arquivo sozinho). Posição, fonte, opacidade, cores, colunas, métricas, limite de FPS, VSync,
  atalhos, esconder o HUD, desfazer, editor do arquivo inteiro, configs por jogo (`wine-<exe>.conf`) e botão para abrir o
  GOverlay no PC. O bloco da leitura de FPS do painel é preservado e linhas `exec` (rodam comandos) não podem ser alteradas.
- Jogo atual: atalhos de **jogos não-Steam** (ex.: launcher do Seamless Coop do Elden Ring) não aparecem mais como
  "App 3593100922". Se o executável está na pasta de um jogo da Steam instalado, vira esse jogo (nome e arte do Mural);
  senão, usa o nome do atalho (`shortcuts.vdf`) ou do executável. O caminho completo vem do `/proc/<pid>/cmdline`.

## 0.5.0 — 2026-11-07
Trazido da versão Windows (0.6.0-win a 0.11.1-win), na ordem do [PARIDADE.md](PARIDADE.md):
- **Interface repaginada**: tema "placa do PC", faixa de estado ("Tudo normal" ou o que precisa de atenção) com o uso de cada
  thread, barra lateral no PC e barra inferior com "Mais" no celular, ícones SVG (Phosphor) e fonte própria (Archivo).
  Mesmas funções e mesma API. A interface antiga fica na marca `ui-classica-0.4.7` (ver [ATUALIZAR.md](ATUALIZAR.md)).
- **Aparência**: três estilos (Placa, Vidro, Osciloscópio) e seis cores (verde, azul, vermelha, roxa, preta, amarela), no tema
  escuro e no claro; a escolha fica salva em cada aparelho. A aba Ventoinha, só do Linux, funciona nos três estilos.
- **Aba Atualização**: versão instalada × GitHub, changelog, comando para atualizar e "Nova" na navegação quando há versão maior.
  Só lê dois arquivos públicos do repositório, no máximo a cada 6 h; desliga com `[update] check = false`.
- **Mural**: tela cheia com relógio, clima (Open-Meteo), jogo (arte da Steam ou sua, FPS do MangoHud, CPU, GPU, temperaturas) e
  música, com cores vivas tiradas da arte, motor de eventos (avisos no canto, críticos em tela cheia), seis fundos para o Início
  e dock. Abre também direto em `/#mural:abrir`.
- **Notificações por webhook**: `POST /api/webhook/notify` com token (só o hash fica salvo), limites por minuto e por IP; aparece
  no painel, no Mural, na tela do PC e no ntfy (ou só no painel, com `silent`).
- **Apps que não são jogos**: marque em Mural > Apps que não são jogos (Steam ou MangoHud) e eles somem do jogo atual e do FPS.
- Servidor aceita rajadas de pedidos (`request_queue_size = 128`): a página nova pede vários arquivos de uma vez.
- Notificações de webhook na tela do PC sem o "⚠" quando não são críticas.

## 0.4.7 — 2026-11-07
Trazido da versão Windows (tudo da seção 1 do [PARIDADE.md](PARIDADE.md) que se aplica ao Linux):
- Controles > Tela: cada monitor aparece com o **nome real** (EDID, ex.: "LG ULTRAGEAR (DP-4)"), o **tipo de conexão**
  (DisplayPort, HDMI, tela embutida), a **escala em %** e o chip **principal**.
- Visão geral > GPU: **uso por engine** (3D, compute, vídeo, cópia), somando os processos (fdinfo do DRM) ou, na
  NVIDIA, pelo driver.
- NVIDIA lida pelo **NVML** (`libnvidia-ml.so.1`, via ctypes) em vez de abrir o `nvidia-smi` a cada segundo;
  sem a biblioteca, continua usando o `nvidia-smi`. Inclui uso do codificador/decodificador de vídeo.
- Processos > **Finalizar** agora fecha as janelas do processo como clicar no X (script de uma vez só no KWin; no X11
  com `wmctrl`): o app pode perguntar se quer salvar. Sem janela, SIGTERM como antes. "Forçar" continua SIGKILL.
- **Processos essenciais** (systemd, logind, D-Bus, KWin, Xwayland, plasmashell, PipeWire, WirePlumber, SDDM/plasmalogin,
  NetworkManager...): aviso do que acontece se pararem e confirmação extra (`confirm_critical`); não é bloqueio total.
- Histórico de processos: **PID reaproveitado** é detectado (horário de início diferente) e o processo antigo vai
  para os encerrados em vez de ser confundido com o novo.
- Sistema > Atualizações: aviso de que o **PC precisa reiniciar** (kernel novo instalado com o antigo rodando;
  `/run/reboot-required` no Debian/Ubuntu; `needs-restarting -r` no Fedora). API: campo `reboot` em `GET /api/updates`.
- Instalador: sem `ufw`/`firewalld`, avisa se um firewall `nftables`/`iptables` bloqueia a entrada e a porta do
  painel não está liberada (o celular não conseguiria abrir), com o comando para liberar.
- Processos > Analisar: confere se o executável **ainda é igual ao que o pacote instalou** (SHA-256 do banco do
  `pacman`, `md5sums` do `dpkg` ou `rpm --dump`); se foi alterado, vira sinal **alto** com o comando para reinstalar.
  É o equivalente Linux à verificação de assinatura digital do Windows.

## 0.4.6 — 2026-11-02
- `./atualizar.sh`: baixa a versão nova do GitHub, lista o que mudou e reinstala do mesmo jeito que o serviço já
  está (root ou seu usuário); `--verificar` só consulta, `--forcar` reinstala mesmo sem versão nova. Funciona também
  pela cópia instalada (`/opt/applications/self-monitoring/atualizar.sh`): o instalador anota a pasta de origem.
- [ATUALIZAR.md](ATUALIZAR.md): como atualizar, conferir a versão, resolver problemas e voltar à versão anterior.

## 0.4.5 — 2026-11-02
Trazido da versão Windows (0.5.2-win e 0.5.3-win):
- Sistema > **Quem está acessando**: sessões abertas com aparelho, IP, origem (este PC, rede local, VPN, internet),
  nome na rede (DNS reverso) e MAC (tabela ARP do kernel), última atividade e botão para encerrar a sessão de outro
  aparelho (ou todas as outras). Histórico dos últimos acessos: logins, saídas, senhas erradas, bloqueios, sessões
  encerradas (`data/access-log.json`).
- **Todo login no painel mostra uma notificação na tela do PC** (e todo IP bloqueado por senha errada), sempre,
  independente dos alertas. O alerta "Novo acesso ao painel" continua indo para o painel/ntfy e não duplica no PC.
- Sistema > **Ações feitas pelo painel**: registro de tudo que muda algo no PC ou no painel (processos, energia,
  sessão, apps, áudio, mídia, tela, captura, ventoinha, FPS, senha, sessões, alertas), com aparelho, IP, sessão, hora
  e resultado, inclusive tentativas recusadas. Ajustes seguidos (arrastar volume, brilho, velocidade da ventoinha)
  viram uma linha. Filtros por categoria e por aparelho; "Ver ações" em cada sessão (`data/audit-log.json`).
- API: `GET /api/auth/sessions`, `POST /api/auth/sessions/end`, `GET /api/audit`.

## 0.4.4 — 2026-11-02
- **Serviço como root** (`install.sh --root`): sessão, áudio, tela, captura, mídia, janela em foco e abrir apps
  não funcionavam ("Ninguém está logado", "Servidor de áudio indisponível", `kscreen-doctor: -6`), porque o painel
  procurava a sessão do próprio root. Agora esses comandos rodam como o dono da área de trabalho (gravado pelo
  instalador em `SM_DESKTOP_USER`; senão o do login automático ou da sessão aberta).
- Instalador: rodado de um terminal já como root (`su -`) sem `--root`, usa o dono da sessão gráfica em vez de
  instalar como root sem avisar; nova opção `--user NOME`. O `login-pelo-celular.sh` recusa o mesmo engano.
- Sistema > Sessão: se há sessão aberta de outra conta, avisa que o painel está ligado à conta errada e como corrigir.
- Sensores/Ventoinha: sem nenhuma ventoinha encontrada, mostra qual driver falta para a placa-mãe (ex.: MSI →
  NCT6687D, Gigabyte → it87) e como carregá-lo.
- `tools/diagnostico.sh`: coleta, sem mudar nada, o que é preciso para entender sessão, áudio, tela e ventoinhas.
- `PARIDADE.md`: o que dá para levar entre as versões Linux e Windows (mesmo arquivo nos dois repositórios).

## 0.4.3 — 2026-11-02
- Controles > Áudio: novo cartão **Mídia** no topo, com todos os players abertos (Spotify, navegador, VLC...):
  capa, faixa, progresso e ⏮ ⏯ ⏭, mais **voltar/avançar 10 s** quando o player permite.
- Controles > Áudio: no celular o menu de saída de cada app passava da borda da tela; agora desce para a linha de baixo.
- API: `POST /api/media` aceita `{"op": "seek", "offset": -10}` (segundos).
- README: seção "Sistemas suportados" (feito para o CachyOS; Windows talvez no futuro).

## 0.4.2 — 2026-11-02
- Captura de tela: ao capturar, a imagem abre na hora por cima do painel (com "Tamanho real" e "Baixar").

## 0.4.1 — 2026-11-02
- Correção: depois de tirar uma captura, a lista falhava com 501 `Unsupported method ('{}GET')` até dar F5.
  O servidor não lia o corpo de POSTs cujas rotas não o usam (captura, apagar captura, logout); com keep-alive
  o corpo ficava na conexão e corrompia o pedido seguinte. Agora o corpo é sempre lido antes da rota.

## 0.4.0 — 2026-11-02
- Topo: horário da última atualização; "Offline · HH:MM:SS há X" quando os dados param de chegar
  (e reconecta sozinho quando o celular acorda ou a conexão trava sem erro).
- Captura de tela: a imagem aparece na hora, sem F5 (o painel esperava só o arquivo existir e servia o PNG
  pela metade, que o navegador guardava em cache); a lista se atualiza sozinha.
- Visão geral > No PC agora: janela em foco (KWin/X11) e mídia tocando (MPRIS) com tocar/pausar/pular.
- Visão geral > Downloads Steam: progresso, velocidade e tempo restante de downloads e atualizações.
- Topo: abas rolam em telas médias em vez de sobrepor o nome do PC.

## 0.3.0 — 2026-11-01
- Jogo atual e FPS (MangoHud): FPS, 1% low, frametime; leitura liga/desliga (desligada não custa nada).
- Controles > Áudio: saída padrão (fone/HDMI...), volume e mudo por dispositivo, áudio por aplicativo
  (volume, mudo e por qual saída sai), microfone (mudo, volume, quem está usando).
- Controles > Tela: resolução/taxa com reversão automática em 20 s; brilho/contraste do monitor via DDC/CI;
  "apagar tela" (brilho e contraste em 0, monitor continua conectado); espera (DPMS).
- Controles > Captura de tela: sempre mostra um aviso na tela do PC antes de capturar.
- Energia: timer para desligar/reiniciar (sempre forçado, com avisos na tela do PC); "forçar" marcado por padrão.
- Alertas: regras configuráveis (temperatura, disco, memória, ventoinha, processo suspeito, porta nova,
  login no painel, senha errada, atualizações, FPS baixo); avisos no painel, na tela do PC e no celular (ntfy).
- Sistema: atualizações pendentes (pacman, AUR, flatpak, apt, dnf), destacando kernel e drivers.

## 0.2.0 — 2026-11-01
- Ventoinha: controle automático (curva com histerese), manual e devolução à placa; detecção automática do canal.
- Processos: histórico de encerrados, análise (pacote, hash, VirusTotal, cadeia de pais, conexões) e lista de suspeitos.
- Rede: conexões por programa, bytes enviados/recebidos, conexões encerradas e portas abertas.
- Apps: abrir aplicativos e jogos instalados pelo celular.
- Sessão: bloquear/desbloquear a tela pelo painel; login automático com a sessão bloqueada (`tools/login-pelo-celular.sh`).
- Energia: desligar e reiniciar com confirmação e opção de forçar.
- Instalador: instala dependências, cria `config.toml` a partir do exemplo, `--uninstall`/`--purge`.
- Testes automáticos e CI.

## 0.1.0
- Painel inicial: visão geral, processos, sensores, sistema; senha e sessões.
