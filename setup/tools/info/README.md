# Coletores de informações do host

Coletores numerados, de escopo mínimo e somente leitura em relação à configuração do sistema.

- Scripts numerados sequencialmente: `001_`, `002_`, `003_`...
- Relatórios gerados exclusivamente em `setup/log/info/`, com prefixo numérico e timestamp. Cada execução cria novo arquivo.
- Executar como usuário normal; usar allowlist, stdin fechado, timeouts, vetores de argumentos e ambiente mínimo.
- Não registrar nome/UID/GID, hostname, caminhos pessoais, ambiente, processos/argumentos, identificadores da máquina, conteúdo arbitrário de arquivos ou credenciais.
- Efeitos adicionais dos componentes chamados em modo diagnóstico devem ser limitados e documentados.
- Na dúvida sobre privacidade, não coletar.

## Coletores

- `001_estado_fase02.py`: classificação dos cinco drop-ins aprovados e valores MemoryLow efetivos. Grava em `log/info/`.
- `002_hyprland_setup_autostart.py`: busca em allowlist por referências ao autostart legado; symlinks são ignorados. Grava em `log/info/`.
- `003_validar_fase01_session_slice.py`: propriedades session.slice, drop-in sanitizado e valores cgroup; executa testes, compilação em memória e somente status/dry-run das fases 01/02. Não instala, reverte, recarrega/reinicia unidades nem usa set-property. Grava em `log/info/`.
- `004_inspectar_fase01_runtime_user_control.py`: primeira inspeção dos `DropInPaths` de `session.slice`, comparando raízes `user.control` com XDG paths do processo coletor. O relatório revelou três caminhos não classificados; não usar seus zeros nas raízes conhecidas como prova de ausência de overrides.
- `005_validar_fase01_user_control_paths.py`: inspeciona todos os `DropInPaths` que contenham `user.control`, inclusive origens fora dos XDG paths esperados. Valida tipo, tamanho e symlinks, sem imprimir caminhos ou conteúdo; não altera arquivos, propriedades ou unidades. Grava em `log/info/`.

- `006_validar_fase04_readonly.py`: compila os fontes Python em memória, executa a suíte completa e os modos `--status`/`--dry-run` da fase 04. Descarta stdout/stderr; registra apenas estados sanitizados em `log/info/`. Pode criar logs/locks locais e diretórios temporários; não chama pkexec, install, rollback, daemon-reload, reboot ou comandos de controle do zram.
- `007_validar_fase05_readonly.py`: compila fontes, testes e ferramentas Python em memória, executa a suíte completa e somente `05_memory_sysctl.py --status`/`--dry-run`. Descarta stdout/stderr e gera relatório sanitizado em `log/info/`; não chama Polkit, install, rollback, sysctl de escrita, Udev reload/trigger ou controles do zram.
- `008_diagnosticar_fase05.py`: repete a suíte e os dois modos somente leitura da fase 05; extrai apenas identificadores estáticos de testes, classes de exceção e códigos de causa conhecidos. Não preserva mensagens ou tracebacks; não instala, reverte, chama Polkit, escreve sysctl, recarrega/dispara Udev ou controla zram. Faz também uma classificação estrutural do journal root com leitura limitada, sem registrar conteúdo, hash, valores ou metadados.
- `009_auditar_fase07_readonly.py`: audita a fase 07 Python sem instalar nem reverter: compila em memória, executa a suíte, valida `bash -n` do stub Bash, lê o catálogo Kando, inspeciona os três drop-ins, os manifestos Bash/Python, consulta propriedades systemd e compara `memory.low`/`io.weight` nos cgroups ativos. Executa `07_app_memory_slices.py --status` e `--dry-run` com stdin fechado e ambiente mínimo; não invoca o Bash legado em modo de execução. Inspeciona os caminhos privados e compara snapshots de metadados antes/depois para confirmar que estado, logs, locks, manifestos, diretórios e drop-ins não foram criados/modificados. Descarta mensagens e tracebacks; no máximo 12 falhas unittest são resumidas por identificador estático do teste e classe de exceção. Classes qualificadas por módulo e linhas indentadas também são reconhecidas, mas somente o nome final da classe é gravado. O relatório registra a versão numérica do Python, o status, o dry-run e os estados dos manifestos, sem saída bruta. O ambiente mínimo define explicitamente `XDG_RUNTIME_DIR` e `DBUS_SESSION_BUS_ADDRESS`, sem herdar nem registrar o ambiente gráfico completo.
- `010_auditar_fase08_readonly.py`: compila em memória, executa a suíte completa e somente `08_app_policy.py sync --status`/`--dry-run`; verifica o diretório privado e a ancestry sem seguir symlinks, captura snapshots antes/depois de catálogo, manifesto, journal, diretórios e drop-ins. O relatório separa a classificação de owner e modo do diretório privado e marca `NOT_RUN` quando o preflight impede a invocação. Descarta toda saída bruta e grava apenas estados, contagens, IDs estáticos de testes e tipos de exceção em `log/info/`; não instala, reverte, chama systemctl, Polkit ou sudo.
- `011_inspecionar_metadados_fase08_readonly.py`: inspeciona somente metadados de manifesto e journals privados da fase 08; não lê conteúdo nem modifica permissões.
- `012_auditar_scopes_transitorios_readonly.py`: audita famílias allowlisted e reconhece scopes app-* restantes como generic_scope; compara regras explícitas com DEFAULT_SCOPE/DEFAULT_SERVICE, sem nomes, IDs, PIDs, caminhos ou saída bruta. Dolphin/Ghostty/Kando/Kitty continuam exceções interativas; unidades fora de app- sem regra permanecem não declaradas. Não altera unidades, cgroups, catálogo ou drop-ins.
- `014_preflight_catalogo_scopes_readonly.py`: valida as quatro exceções explícitas Dolphin/Ghostty/Kando/Kitty, o default app-.scope.d graphical/none, AppManager/Chromium/Vivaldi via fallback e status/dry-run com snapshots. Exige 12 aplicações, quatro regras de scope, 13 drop-ins desejados e plano CREATE=1/KEEP=12/UPDATE=1/REMOVE=2. Relatório 018_; nunca instala ou recarrega unidades.
- `013_diagnosticar_falha_migracao_legacy_readonly.py`: classifica o estado legacy e o plano KEEP/UPDATE/REMOVE; no handoff, recebe somente o código de saída de sync --migrate-legacy e faz pós-verificação read-only. Usa lstat para tipo, owner, group, modo, hardlinks e tamanho dos três arquivos privados, sem abrir conteúdos; a captura de produção verifica UID/GID e identidades. Executa somente sync --status e sync --dry-run. O relatório 017_fase08_migracao_identity_<timestamp>.txt registra exit code, estado do manifesto/journal, status/dry-run e snapshot; não armazena stdout/stderr, mensagens/tracebacks ou paths. Não chama apply, migração, instalação, rollback, recovery, TTY, systemd, Polkit ou sudo.
- `015_instalar_catalogo_scopes.py`: handoff incremental da fase 09; repete preflight, status/dry-run, plano e snapshot e exige 12 aplicações, quatro exceções de scope, 13 drop-ins e CREATE=1/KEEP=12/UPDATE=1/REMOVE=2. Só após todos os gates executa uma vez sync --install; exige usuário normal, terminal interativo, XDG_RUNTIME_DIR seguro e user manager conectado. Pós-verificação read-only; não chama rollback, recovery ou migração.
- 015_instalar_catalogo_scopes.py: correção da chamada do gate para encaminhar manager_connection_state; teste de fluxo cobre o bloqueio antes de sync --install quando a consulta do user manager falha.
A correção do coletor 015 agora encaminha manager_connection_state ao gate em collect(). O teste de regressão comprova que uma consulta do user manager em FAIL resulta em gate BLOCKED e não chama sync --install. CI #142 aprovada com 403 testes em Python 3.12 e 3.14.

A instalação inicial do coletor 015 foi concluída com PASS, journal COMMITTED e 13 drop-ins EXACT. A auditoria host de 28/12 encontrou cinco scopes Ghostty transitórios; a atualização incremental eleva o catálogo para seis regras de scope e 14 drop-ins desejados. Seu handoff exige preflight atualizado e reabertura do Ghostty antes da pós-auditoria. Firefox não teve unidade allowlisted observada e permanece sem regra.

- `016_auditar_runtime_politica_apps_readonly.py`: auditoria read-only do runtime da política. Consulta a hierarquia MemoryLow, slices, cgroup v2, OOMD e unidades do catálogo; serviços/scopes app-* sem override explícito usam o grupo padrão, classificados como DEFAULT_SERVICE/DEFAULT_SCOPE. Agrega memória, swap, CPU, I/O e PSI por slice e estados por unidade em buckets fixos, sem nomes/IDs/PIDs/caminhos/dispositivos/saída bruta. A janela é configurável por `--duration-seconds`, com padrão de 300 segundos e limites de 60 a 1800 segundos; registra alvo (`sample_target_seconds`), duração efetiva (`sample_window_ms`) e envelope das varreduras por unidade (`unit_sample_window_ms`). Deltas cumulativos, inclusive `total_delta_usec` de PSI, são calculados entre os extremos; memória corrente, swap e médias PSI são fotografias. A consulta de unidades e OOMD ocorre depois da janela. Não é benchmark nem monitoramento contínuo. Não chama instaladores/status/dry-run, daemon-reload, Polkit ou comandos de controle. Gera `020_auditar_runtime_politica_apps_<timestamp>.txt`.

- `017_diagnosticar_io_controller_readonly.py`: diagnóstico read-only da propagação do controlador IO. Lê somente `cgroup.controllers` e `cgroup.subtree_control` em uma hierarquia fixa, com descritores nofollow e limite de tamanho. Consulta scopes/serviços somente pelo user manager e pelo matcher de produção da fase 08; valida o pai imediato no `ControlGroup` e preserva apenas contagens por categoria fixa. Não grava nomes, IDs/PIDs, caminhos, dispositivos, conteúdo bruto ou ambiente. Não escreve/ativa controladores, não muda IOWeight, não altera cgroups/unidades/políticas e não inicia workloads. Gera `021_diagnosticar_io_controller_<timestamp>.txt`.


O relatório
`log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt` foi revisado e o handoff 017 foi encerrado; o `NEXT.sh`
consumido foi removido. As leituras de `cgroup.controllers` e
`cgroup.subtree_control` passaram em nove destinos. O resultado identificou
`io` habilitado até `app.slice`, mas não propagado por
`app-graphical.slice` e `app-interactive.slice`; no ramo session a
propagação é interrompida em `session.slice`. As 13 unidades ativas
tiveram seus pais verificados. Nenhum controlador, IOWeight, unidade,
cgroup, catálogo ou política foi alterado. A avaliação de `IOAccounting=`
pelo systemd fica como próxima etapa separada; não escrever diretamente em
`cgroup.subtree_control`.


- `018_diagnosticar_capacidade_io_readonly.py`: examina read-only os
  dispositivos de backing de filesystems montados. Usa mountinfo, sysfs,
  configuração allowlisted do kernel, scheduler ativo e `io.cost.qos`;
  resolve partições e dispositivos empilhados e exige enumeração completa
  dos dispositivos Btrfs montados. Em topologia incompleta (incluindo
  loop/file-backed não resolvido) retorna UNKNOWN, sem inferir suporte.
  Distingue SUPPORTED, AVAILABLE_INACTIVE, UNSUPPORTED, UNKNOWN e PARTIAL.
  Não grava nomes arbitrários de filesystem; somente buckets fixos da
  allowlist aparecem como contadores. Não grava nomes de dispositivos,
  IDs major/minor, paths, UUIDs, labels, conteúdo bruto ou saída Btrfs; não troca scheduler, habilita IOCost, escreve cgroups
  ou altera políticas. Gera
  `022_capacidade_controle_io_<timestamp>.txt`.


O coletor 018 está aprovado na CI #51372319615 (456 testes em Python
3.12 e 456 em Python 3.14, compileall e sintaxe Bash PASS). O
`NEXT.sh` da raiz executa exclusivamente
`018_diagnosticar_capacidade_io_readonly.py`, como usuário normal e sem
sudo. O relatório esperado é
`022_capacidade_controle_io_<timestamp>.txt`; não executar se o
`PROJETO` da raiz não resolver para `setup/`.


A primeira coleta 022 retornou topologia INCOMPLETE e capacidade UNKNOWN.
A revisão identificou que overlay/FUSE sem dispositivo de bloco direto
podiam ser tratados como mounts locais não mapeados e que o relatório
era unido com separador literal. A versão corrigida conta montagens
lógicas separadamente, mantém mounts locais desconhecidos como
incompletos e adiciona buckets sanitizados de falhas. O resultado precisa
ser coletado novamente antes de concluir o suporte de I/O.


A versão corrigida do coletor 018 foi aprovada na CI #51378464753
(456 testes em Python 3.12 e 456 em Python 3.14, compileall e sintaxe
Bash PASS). O novo `NEXT.sh` executa apenas o coletor 018; o segundo
relatório `022_capacidade_controle_io_<timestamp>.txt` incluirá contagens
sanitizadas de mounts lógicos, mounts não resolvidos, inventário Btrfs e
falhas sysfs/partição/slaves/loop. Execute como usuário normal, sem sudo.

A classificação das montagens locais não resolvidas usa somente buckets
fixos. A classe `fuseblk` possui contador próprio e continua sendo tratada
como filesystem local: sua entrada de dispositivo em sysfs precisa ser
resolvida e validada. Isso é distinto de `fuse`/`fuse.*` lógicos, que
podem ser ignorados quando não têm dispositivo de bloco direto. Classes
desconhecidas continuam em `other`; nenhum nome dinâmico é escrito.

A revisão que acrescenta o bucket fixo `fuseblk` passou na CI #189:
467 testes em Python 3.12 e 467 em Python 3.14, compileall e sintaxe Bash
PASS. O handoff anterior foi consumido e removido; a quarta coleta do
diagnóstico 018 será publicada por um novo `NEXT.sh` isolado, como último
commit antes da execução host. Executar como usuário normal, sem sudo.

O coletor 018 também lê `/proc/filesystems` para identificar os
filesystems registrados pelo kernel com a marca `nodev`. A lista é
validada e usada somente em memória; o relatório contém apenas o estado
da leitura, a contagem de entradas nodev e o número de mounts ignorados
por essa classificação. Isso evita tratar um filesystem virtual ainda
não listado no conjunto estático como dispositivo local ausente.
`fuseblk` continua sujeito à resolução sysfs se o kernel não o marcar
como nodev. Se a leitura ou validação do catálogo falhar, o agregado
permanece UNKNOWN.

A revisão do coletor 018 que consulta `/proc/filesystems` foi aprovada
na CI #194: 470 testes em Python 3.12 e 470 em Python 3.14,
`compileall` e sintaxe Bash PASS. A CI #193 havia apontado apenas uma
fixture de teste com separadores de linha escapados incorretamente; a
fixture agora monta linhas reais e tem teste para a contagem delas.
O próximo `NEXT.sh` executará somente o coletor 018, como usuário normal,
sem sudo. Não alterará scheduler, IOCost, IOAccounting, controladores,
cgroups, unidades, IOWeight ou políticas.

A janela ampliada do coletor 016 foi aprovada na CI #200 (`51626649142`): 471 testes em Python 3.12 e 471 em Python 3.14, `compileall` e sintaxe Bash PASS. O próximo handoff executará somente a auditoria runtime 016 com janela-alvo de 60 segundos. A coleta host ainda está pendente.

A coleta do coletor 016 com janela de 60 segundos foi sincronizada em
`020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt`:
alvo 60 s, janela efetiva 60.014 ms e resultado global PASS. Propriedades,
slices e OOMD permaneceram alinhados. O relatório registrou uma scope FAILED
e duas não classificadas, sem identidade; não há base para atribuí-las.
`memory.current` e `cpu.stat` passaram nas 18 unidades ativas;
`io.stat` ficou MISSING em 18/18, coerente com a propagação IO já conhecida.
Houve eventos low/reclaim/refault, sem eventos high/max/OOM/oom_kill.
A coleta não alterou o host. CI #203 passou com 471 testes por versão,
compileall e Bash syntax. NEXT.sh foi consumido e removido.

- `019_auditar_kio_dolphin_readonly.py`: observa, por janela-alvo de 60 s
  (intervalo de 1 s), somente processos do usuário atual com `comm` exato
  `dolphin` ou `kioworker`. Lê `/proc/PID/comm`, `stat`, `cgroup` e
  `io`, classifica cgroup/unidade em buckets fixos e agrega processos,
  leituras e deltas de I/O por papel. Não lê `cmdline`, executável,
  ambiente, caminhos de transferência ou conteúdo bruto; PIDs/PPIDs/
  starttimes existem apenas em memória. Não controla processos nem invoca
  systemd. KIO local `file://` pode executar no próprio Dolphin. Os
  contadores pai/filho podem se sobrepor e não devem ser somados. Gera
  `023_auditar_kio_dolphin_<timestamp>.txt`.

A documentação da auditoria KIO/Dolphin passou na CI #208
(`51635307981`): 486 testes em Python 3.12 e 486 em Python 3.14,
`compileall` e sintaxe Bash PASS. Nenhuma coleta foi feita no host.
O handoff seguinte executará somente o coletor 019 e deverá ocorrer durante
transferência real já iniciada pelo usuário.

A coleta host do coletor 019 foi revisada em
`log/info/023_auditar_kio_dolphin_20261224T221033_089592Z.txt`.
Durante 60.003 ms, foram observados um Dolphin (61 amostras) e cinco
workers KIO externos (305 observações). O Dolphin foi classificado no
bucket de scope Dolphin e os workers no bucket de serviço Dolphin; ambos
ficaram em `app-interactive.slice` em todas as amostras. Os padrões
já presentes no catálogo cobrem essas unidades. A relação direta de PPID
não apareceu e não é usada como prova de vínculo; os contadores por papel
não devem ser somados. Os deltas de armazenamento foram reportados
separadamente. Nenhuma unidade, cgroup, política ou configuração foi
alterada. O handoff foi consumido; sem outra coleta host pendente,
`NEXT.sh` foi removido.



A revisão seguinte do coletor 016 adiciona deltas de CPU, I/O e memória
corrente por unidade em duas varreduras ao redor da janela runtime. O
pareamento exige a mesma identidade de execução (`InvocationID`) e o mesmo
`ControlGroup`; unidades novas, encerradas, recriadas e identidades não
verificadas têm contadores separados. O relatório inclui
`scope_baseline_scan`, `service_baseline_scan`, `scope_scan`,
`service_scan`, `unit_sample_window_ms` e `unit_metric_interval_state`. Leituras ausentes ou inválidas continuam
indisponíveis e não são convertidas em zero. Deltas hierárquicos por unidade
não devem ser somados às métricas de slices/ancestrais. A alteração não
muda qualquer configuração do host.

A validação host da melhoria de deltas foi concluída no relatório
`log/info/020_auditar_runtime_politica_apps_20261224T223252_443310Z.txt`:
janela efetiva de 60.011 ms e envelope das varreduras de unidade de
60.262 ms. As varreduras de início/fim e `unit_metric_interval_state`
passaram; 16 unidades ativas foram pareadas pela mesma identidade e pelo
mesmo ControlGroup, sem entradas/saídas/recriações não pareadas. `memory.current`
e uso de CPU tiveram deltas em 16/16; `io.stat` foi legível em 4/16 e
MISSING em 12/16, sem transformar ausência em zero. Não houve resets nem
alteração da configuração host. As CI #214 (handoff) e #215 (sincronização
do relatório) passaram. O handoff foi consumido e `NEXT.sh` foi removido
no commit de encerramento.

A coleta do coletor 016 com alvo de 300 segundos foi revisada em
`log/info/020_auditar_runtime_politica_apps_20261225T002219_012050Z.txt`.
A janela efetiva foi 300.011 ms e o envelope das varreduras de unidades
300.292 ms; `RESULTADO_GLOBAL: PASS`. As seis slices e os três
ancestrais do system manager ficaram alinhados; OOMD permaneceu EXPECTED,
com um monitor de memória e nenhum de swap. O user manager registrou
+2.309 em `memory.events.low` hierárquico, sem incrementos de
`high`, `max`, `oom` ou `oom_kill`. `pgscan` avançou 5.141.764
páginas, `pgsteal` 5.045.527 e `workingset_refault_file` 3.366.292;
são contadores de páginas, não bytes. As médias PSI de memória terminaram
em 0,0; PSI CPU `some.avg300` foi 0,14 no user manager e 0,10 em
`app.slice`, sem PSI `full.avg300` observado. Esses dados indicam
atividade de reclaim/refault, mas não medem latência nem demonstram
lentidão percebida.

As varreduras baseline/final passaram; 17 unidades foram pareadas por
`InvocationID` e `ControlGroup`, uma unidade service nova surgiu no
bucket graphical e quatro scopes continuaram não classificados. As
leituras de `memory.current` e `cpu.stat` passaram em 18/18 unidades
ativas; `io.stat` permaneceu MISSING em 18/18 e não foi interpretado
como zero. Nenhuma configuração ou política foi alterada. O handoff foi
consumido, `NEXT.sh` foi removido e não há coleta host pendente.



- 020_observar_responsividade_readonly.py: observação contínua e somente
  leitura das seis categorias fixas de slice do user manager. Padrão de
  15 minutos com intervalo de 10 segundos; duração de 300–1800 segundos e
  intervalo de 5–30 segundos. Lê gauges de memória/swap, eventos de memória,
  reclaim/refault, PSI de CPU/memória/I/O, CPU e I/O. Usa a leitura cgroup
  nofollow do coletor 016 e não enumera processos nem unidades dinâmicas.
  O usuário pode registrar marcadores numéricos 0–3 no terminal ou encerrar
  com q; texto livre não é preservado. Gera
  024_observar_responsividade_<timestamp>.txt. Nenhuma configuração,
  unidade, propriedade, cgroup, controlador, peso ou política é alterado.


A implementação do coletor 020 foi aprovada na CI #224
(https://github.com/RedHatDarrow/lixeira/actions/runs/51707217349):
501 testes em Python 3.12 e 501 em Python 3.14, compileall e sintaxe Bash
PASS. Esta CI não representa coleta no host; o NEXT.sh permanece ausente
até o commit final de handoff.


Handoff da observação 020: NEXT.sh na raiz valida o symlink PROJETO e
executa somente o coletor como usuário comum, sem sudo, em terminal
interativo. A execução publicada usa 900 segundos e intervalo de 10
segundos. Marcadores 0–3 são opcionais e q encerra cedo; apenas categoria
numérica, tempo e amostra são preservados. O relatório esperado é
024_observar_responsividade_<timestamp>.txt. NEXT.sh é o último commit
antes da execução; aguardar relatório antes de novas escritas no repositório.


- 021_diagnosticar_psi_io_unidades_readonly.py: compara PSI global em
  /proc/pressure/{cpu,memory,io}, PSI io.pressure nas seis slices e nos
  cgroups de unidades ativas reconhecidas pelo catálogo. Agrega por tipo
  SERVICE/SCOPE e grupo fixo, com mediana/P95/máximo e contagens. Nomes,
  InvocationID e ControlGroup são usados somente em memória; cgroups
  duplicados são deduplicados por tipo e conflitos de grupo vão para OTHER.
  Não lê processos/command lines, não identifica dispositivos nem grava
  caminhos. Janela padrão 600 s, intervalo 10 s; só leitura e sem alteração
  de política, configuração, unidades ou controladores. Gera
  025_diagnosticar_psi_io_unidades_<timestamp>.txt.



A CI #228 aprovou o coletor 021: 513 testes em Python 3.12, 513 em
Python 3.14, compileall e sintaxe Bash PASS. O handoff host foi executado e
o relatório `log/info/025_diagnosticar_psi_io_unidades_20261225T030655_381558Z.txt`
foi sincronizado no commit `121e73d621aee3248109c2a191689d40652a7f7e`. A CI #230 concluiu com sucesso
nos jobs Python 3.12 e 3.14.

A coleta terminou COMPLETE em 600.012 ms, com 61 ciclos e nenhum intervalo
perdido. A PSI global e a slice APP_INTERACTIVE mostraram pressão de I/O
elevada; a PSI de CPU/memória ficou baixa. Entre três cgroups SERVICE
INTERACTIVE amostrados, um apresentou full avg10 >=90% em todos os ciclos.
Uma quarta unidade SERVICE INTERACTIVE apareceu somente na verificação
final e não entrou na amostragem. Nomes/IDs continuam ausentes do relatório,
então o serviço responsável ainda não pode ser identificado. Não houve
marcadores subjetivos nem alterações de host. O handoff foi consumido e
NEXT.sh será removido no encerramento; sem ação host pendente, não publicar
outro NEXT.sh até que uma nova etapa esteja preparada e validada.

A primeira CI do contrato incremental Ghostty apontou uma única fixture de relatório 014 com valores históricos 4/9. A fixture e o texto de interpretação do coletor foram corrigidos para CREATE=1/KEEP=13/UPDATE=1/REMOVE=0; aguardar CI aprovada antes do handoff.

A revisão após a CI aprovada do preflight incremental detectou duas strings de interpretação do renderer 014 concatenadas por ausência de vírgulas. O renderer e o teste foram corrigidos para exigir linhas independentes; a sequência da pendência host também foi ordenada. Nova CI antes do handoff.


## Handoff incremental Ghostty — NEXT.sh

O handoff final na raiz executa o preflight 014 (somente leitura; contrato CREATE=1/KEEP=13/UPDATE=1/REMOVE=0), depois o instalador 015 (sync --install uma vez, apenas após todos os gates identity-v3) e, após confirmação humana de que Ghostty foi fechado/reaberto, o coletor 012 (somente leitura). Execute como usuário normal em terminal interativo que não seja o Ghostty, para manter a sessão enquanto o aplicativo é reaberto. Espera-se 018/019/013 em log/info. Firefox continua sem regra específica; nenhum padrão é inferido.


- `022_auditar_firefox_proc_cgroups_readonly.py`: fotografia read-only de /proc para processos do usuário atual com comm exato `firefox` ou `firefox-bin`; lê somente comm/stat/cgroup, confirma identidade PID+starttime, classifica cgroup v2 e emite relatório 026 com buckets fixos. Exibe os nomes de unidade somente no terminal local, sem PID ou caminho, e nunca os grava. Zero correspondências não prova ausência do Firefox. Não consulta cmdline, ambiente, executáveis, perfil ou histórico, nem controla processos/unidades/cgroups.


A auditoria Firefox por /proc foi executada em duas fotografias (relatórios 026), ambas PASS. Um processo allowlisted foi observado em cada uma, em APP_GRAPHICAL e no bucket FIREFOX_SERVICE. Esse bucket corresponde a um dos templates Firefox já conhecidos e cobertos pela regra genérica de serviços app-*.service no grupo graphical. Como o relatório não distingue a variante, nenhum identificador exato foi inferido. Não foi necessário alterar catálogo ou política; o handoff foi encerrado e NEXT.sh removido.


- `023_auditar_scopes_process_cgroups_readonly.py`: investiga scopes ativos sem identidade específica e faz correlação read-only com processos/cgroups. A família generic_scope do auditor 012 permanece candidata aqui: ela recebe a política graphical por prefixo, mas isso não identifica qual aplicativo criou a unidade. O coletor consulta Slice/OOM/ControlGroup e correlaciona processos do usuário sem persistir nomes, IDs, PIDs, caminhos, argv ou saída bruta. Scopes sem família explícita continuam candidatos; nenhuma unidade, processo, cgroup ou política é alterada.


O coletor 023 agora gera relatório autossuficiente por candidato: ordinal local, família/prefixo em categorias fixas, estado da consulta, Slice/OOM em buckets e contagem de processos. Não requer saída terminal e não lê `comm`. CI #296 e #297 aprovadas: 563 testes em Python 3.12 e 563 em Python 3.14, compileall e Bash PASS. CI documental #298 pendente; detalhes em `docs/stats/044_*` a `046_*`.


**Correção NEXT.sh (29/12/2026):** o symlink versionado `PROJETO` tem alvo `setup` (sem barra final). A validação usa `realpath -e` para comparar o caminho resolvido do link com o diretório canônico `setup/`; a comparação textual anterior com `setup/` era incorreta. A tentativa bloqueada não chegou a executar o coletor 023 e não alterou o host.

- `024_inspecionar_diretorios_probe_app_scope.py`: inspeciona somente leitura os quatro diretórios fixos da prova app-.scope e agrega diretórios dinâmicos no formato aleatório conhecido. Usa O_NOFOLLOW e valida identidade device/inode; registra estados/contagens e presença por metadados dos arquivos-alvo; não registra nomes, paths, conteúdo, UID, ambiente ou processos. Gera relatório sanitizado 029 e não altera o host.


A análise do relatório 027 coletado em 30/12/2026 01:32 UTC observou dois processos sob mountpoints AppImage, sem identificar o daemon pelo executável. O código upstream do AppManager confirmou que seu daemon usa a invocação exata `<programa> --background-update`; o coletor 023 foi ampliado para comparar somente esse sinal, sem persistir argv. A CI #305 revelou problemas nos fixtures NUL, no caso de processo sem argv[1] e na asserção de privacidade; a correção foi aprovada na CI #306: 570 testes em Python 3.12 e 570 em Python 3.14, compileall e sintaxe Bash PASS. Próximo passo: publicar NEXT.sh em commit isolado para nova coleta read-only. YES identifica o modo do daemon, não atividade de download/instalação.


A família AppManager foi acrescentada à auditoria 012 com o padrão de scope `app-com.github.AppManager-<identificador>.scope`. O relatório continua guardando somente contagem, Slice/OOM e alinhamento com o catálogo. Esse reconhecimento é específico do desktop ID `com.github.AppManager`; não inclui Desktop Plus nem os scopes auxiliares `uruntime-fuse-AppManager-*`.


## Auditoria 023 — próximo passo após a instalação genérica de scopes

A instalação genérica de `app-*.scope` foi concluída e a auditoria 012 confirmou dois scopes genéricos alinhados ao fallback graphical/none, além de outros dois scopes sem família identificada. Não confundir `generic_scope` (classificação de política) com identidade funcional do aplicativo. O coletor 023 deve investigar ambos os tipos de candidato, correlacionando ControlGroup com processos/cgroups do usuário; nenhuma inferência de identidade é feita pela auditoria 012.

O próximo handoff chama exclusivamente `023_auditar_scopes_process_cgroups_readonly.py`. A ferramenta é read-only, não altera TOML, manifesto, drop-ins, processos ou unidades e grava relatório agregado `027_auditar_scopes_process_cgroups_<timestamp>.txt`. O relatório pode identificar a assinatura minimizada do modo de inicialização do daemon AppManager, mas YES não demonstra download/instalação ativo. A instalação da fase 09 não deve ser repetida.


### Preparação do próximo handoff — coletor 023

A próxima coleta após a instalação phase09 será exclusivamente `023_auditar_scopes_process_cgroups_readonly.py`. O escopo inclui generic_scope (fallback de política, sem identidade funcional) e scopes cuja família permanece None. O coletor correlaciona ControlGroup com processos/cgroups do usuário e grava buckets fixos/ordinais em `027_auditar_scopes_process_cgroups_<timestamp>.txt`. Não altera catálogo, manifesto, drop-ins, processos, unidades ou configuração. A CI da preparação (52791723162) foi aprovada: 589 testes em cada runtime, compileall e Bash PASS. NEXT.sh foi publicado isoladamente e chama somente o coletor 023, sem install, daemon-reload ou controle de unidades. Execute-o como usuário normal em terminal interativo após sincronizar o commit; envie o relatório sanitizado 027. Não repetir instalação ou prova mutável 002 e não fazer commits até revisar o relatório.


## Resultado da auditoria 023 — 30/12/2026 16:36 UTC

O relatório `027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt` terminou PASS: 5 candidatos, 5 consultas systemd aprovadas, 9 associações processo/cgroup e zero falhas de estabilidade. Os dois candidatos app-* (DESKTOP_PLUS e APP_OTHER com o daemon AppManager background) estão em APP_GRAPHICAL/NONE. O sinal YES do candidato APP_OTHER comprova modo de inicialização do daemon, não atividade de atualização. O nome específico derivado do desktop ID AppManager não foi observado; o default generic app scope já atende à política. TMUX/SESSION e FUSE/APP permanecem fora do prefixo; o scope OTHER continua sem atribuição. Nenhuma regra TOML nova é necessária.

### Próxima etapa: avaliação prática de responsividade

O coletor existente `020_observar_responsividade_readonly.py` deverá ser executado em 900 s/10 s durante uso normal, sem workload artificial. O handoff será isolado e chamará somente essa ferramenta. Marcadores 0–3 são opcionais e refletem percepção global; não identificam uma aplicação nem são medida objetiva de frame time. A trilha de I/O permanece suspensa neste host.


## Handoff final — observação prática de responsividade pós-scopes

O NEXT.sh final executa exclusivamente `020_observar_responsividade_readonly.py --duration-seconds 900 --interval-seconds 10`, como usuário normal em terminal interativo. A ferramenta valida política/alinhamento antes e depois; observa PSI CPU/memória/I/O, memória/swap, eventos, reclaim/refault e contadores cgroup em grupos fixos. Use o desktop naturalmente, idealmente com o padrão habitual de aplicações comuns/interativas, sem carga artificial. Marcadores voluntários: 0 normal, 1 pequeno atraso, 2 lentidão perceptível, 3 travamento severo; `q` encerra cedo. Texto livre é descartado. Relatório esperado: `024_observar_responsividade_<timestamp>.txt`. Marcadores são percepção global e não identificam a aplicação causadora; não inferir causalidade nem usar I/O para ajustes enquanto não existir balanceamento proporcional ativo.


## Resultado do coletor 020 — responsividade após regra genérica de scopes

A coleta host de 30/12/2026 foi encerrada e sincronizada em `log/info/024_observar_responsividade_20261230T172848_535206Z.txt`: 900 s, 91 ciclos, seis grupos fixos, nenhum intervalo perdido e validação da política antes/depois aprovada. Não houve marcadores subjetivos. A PSI de CPU/memória e os contadores de eventos/reclaim/refault não apontaram pressão relevante durante a janela; PSI de I/O permaneceu elevada em APP e APP_INTERACTIVE. Os dados de I/O são observacionais, hierárquicos e não identificam processo causador; MISSING não é zero.

O coletor não alterou o host. Nenhuma mudança de memória, CPU, OOMD ou I/O é justificada apenas por essa fotografia. Não continuar a investigação de balanceamento de I/O neste host sem controlador proporcional ativo. O handoff foi encerrado; `NEXT.sh` removido conforme protocolo. A CI do commit do relatório (#355) passou em Python 3.12 e 3.14.
