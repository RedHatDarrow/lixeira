# Relatórios de informações do host

Pasta destinada exclusivamente aos relatórios sanitizados gerados por `setup/tools/info/`.

Cada execução cria um arquivo novo, numerado e com timestamp. Não editar relatórios para alterar conclusões. Os relatórios devem omitir identificadores, caminhos pessoais, conteúdo arbitrário de arquivos, processos/argumentos, variáveis de ambiente e credenciais.

São evidências temporais, não especificações e não substituem `docs/stats/`.
O coletor 006 gera `004_fase04_validacao_somente_leitura_<timestamp>.txt`, com estados de compilação, testes e modos somente leitura da fase 04. O relatório não contém os textos completos de stdout/stderr.

O coletor 007 gera `005_fase05_validacao_somente_leitura_<timestamp>.txt`, contendo somente estados, códigos de saída e contagens. stdout/stderr completos não são preservados.

O coletor 008 gera `006_fase05_diagnostico_somente_leitura_<timestamp>.txt`, contendo apenas os identificadores estáticos de testes, classes de exceção e códigos de causa allowlisted. Mensagens e tracebacks brutos são descartados. Também registra uma categoria estrutural do journal root, sem conteúdo, valores, hashes ou metadados brutos.

O coletor 009 gera `007_fase07_auditoria_somente_leitura_<timestamp>.txt`: testes, compilação, sintaxe do stub Bash, catálogo Kando, manifestos legado/Python, drop-ins, propriedades systemd, valores cgroup e pré-condições OOMD. Executa somente `07_app_memory_slices.py --status` e `--dry-run`; compara snapshots de metadados antes/depois para atestar que os caminhos privados e de configuração não foram alterados. O relatório não contém caminhos do host nem saída bruta e registra os estados dos dois comandos e a integridade do snapshot.


Relatórios da auditoria da fase 07 (`007_fase07_auditoria_somente_leitura_*.txt`) podem incluir `python_runtime`, `unittest_issue_count` e até 12 linhas `unittest_issue_NN` com identificador estático do teste e classe de exceção. Classes qualificadas por módulo são reduzidas ao nome final da classe. A saída não contém mensagens, tracebacks, nomes de usuário, caminhos locais ou stdout/stderr brutos. Falhas não reconhecidas são marcadas como `UNCLASSIFIED`.
O coletor 010 gera `010_fase08_auditoria_somente_leitura_<timestamp>.txt`: compilação em memória, unittest, preflight privado, `sync --status` e `sync --dry-run`, com snapshots antes/depois. O relatório de 2026-12-22 registrou 61 fontes, 319 testes e snapshots PASS, mas bloqueou os dois comandos porque o diretório privado não passou o preflight de ownership/modo; nenhuma alteração persistente foi tentada. A versão diagnóstica seguinte separa as classes de owner/modo e usa `NOT_RUN` quando os comandos não são iniciados.


A segunda coleta da fase 08 (`010_fase08_auditoria_somente_leitura_20261222T201643_332196Z.txt`) separou owner e modo: owner `EXPECTED`, modo `OTHER`, ancestry e snapshot `PASS`. O gate bloqueou status/dry-run (`NOT_RUN`). O coletor 011 gera `011_fase08_metadados_privados_<timestamp>.txt` e classifica, apenas por `lstat`, os metadados do manifesto e dos journals, sem ler conteúdo ou alterar permissões.


A manutenção pontual `tools/maintenance/001_reparar_modo_diretorio_fase08.py` pode criar `012_fase08_modo_privado_<timestamp>.txt`. O relatório registra apenas as classes allowlisted dos metadados, a ação aplicada/dispensada e as verificações de identidade e preservação. A ferramenta nunca registra owner numérico, grupo, caminhos do host, conteúdo ou hashes.

O coletor 010 também reconhece `OK` como marcador estático de drop-in íntegro no caminho de status legado e o normaliza como `EXACT`. Caminhos, conteúdos e demais mensagens continuam descartados.


O relatório 014_fase08_migracao_identity_20261222T231718_452563608Z.txt registra a primeira tentativa host de migração legacy→identity-v3: exit code 1, status/dry-run NOT_RUN, catálogo/drop-ins não alterados e nenhuma ação de systemd/install/rollback/Polkit/sudo. A saída de erro da CLI não foi preservada, portanto não identifica a causa histórica.

O coletor tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py gera 015_fase08_diagnostico_falha_migracao_<timestamp>.txt. Ele classifica o estado legado atual e o plano de migração sem aplicar transações; executa apenas status/dry-run, descarta mensagens e saída bruta e compara snapshots antes/depois. Um preflight PASS não prova a causa histórica nem autoriza repetir a migração.


A primeira execução do coletor 013 foi interrompida antes de executar comandos da fase 08 por uma chamada a uma função auxiliar inexistente; por isso não gerou relatório. Após a correção e aprovação da CI #115 (365 testes em cada versão), o coletor 013 volta a gerar `015_fase08_diagnostico_falha_migracao_<timestamp>.txt` com somente classificações allowlisted. A função local de inspeção usa `lstat`; conteúdo e mensagens de erro não são registrados.


O relatório 015 da coleta corrigida confirmou todos os pré-requisitos como PASS, mas registrou `current_migration_preflight: BLOCKED` por erro no agregador: o schema válido `EXACT_LEGACY_SCHEMA` era comparado com o literal `PASS`. A classificação foi corrigida e protegida por testes; a próxima execução cria relatório `016_fase08_diagnostico_falha_migracao_<timestamp>.txt`. O relatório 015 permanece como evidência imutável e não autorizou migração.


O relatório 017_fase08_migracao_identity_<timestamp>.txt registra o código de saída da tentativa interativa sync --migrate-legacy, classificações do manifesto/journal identity-v3 e a pós-verificação sync --status/sync --dry-run com snapshot. A saída e os códigos de causa da CLI ficam somente no terminal; o relatório não grava mensagens, tracebacks ou paths. Se o journal estiver PREPARED/ROLLBACK_FAILED ou os checks divergirem, não há recover/rollback automático.


A revisão do coletor de scopes acrescenta distribuições de variantes usando somente códigos enumerados: quatro formas de scope Chromium, duas de Firefox e dois templates de serviço Firefox. O relatório não preserva nomes de unidades nem identificadores dinâmicos; valores inesperados ficam no bucket `UNCLASSIFIED`. A coleta continua limitada a unidades systemd allowlisted e não enumera processos KIO.


O coletor `014_preflight_catalogo_scopes_readonly.py` gera `018_fase09_preflight_catalogo_scopes_<timestamp>.txt`. Ele valida os quatro padrões de scope pelo matcher real, executa somente `sync --status`/`sync --dry-run`, registra contagens agregadas das ações e compara snapshots de catálogo, manifesto, journal, drop-ins e diretórios envolvidos. Saída bruta, nomes de arquivos/unidades, caminhos, hashes e identificadores são descartados. Não executa install, rollback, recovery ou daemon-reload.

O coletor 015_instalar_catalogo_scopes.py gera 019_fase09_instalacao_catalogo_scopes_<timestamp>.txt. Repete o preflight 014 imediatamente antes de instalar e só permite uma chamada sync --install quando catálogo, journal, plano, snapshot, terminal, XDG_RUNTIME_DIR e consulta show-environment do user manager passam. Depois verifica somente sync --status, journal COMMITTED, treze drop-ins EXACT e snapshot. O relatório não grava paths, nomes de unidade, conteúdo, hashes, IDs dinâmicos, PIDs nem saída bruta. A saída da instalação pode aparecer no terminal. Não executa rollback, recovery ou migração.

A primeira tentativa do handoff de instalação 015 terminou com TypeError antes do bloco que invoca sync --install: collect() omitia o argumento obrigatório manager_connection_state na chamada de install_gate_state(). Nenhum relatório 019 foi criado e o código demonstra que não houve instalação nem daemon-reload. O coletor recebeu a correção e um teste de regressão; não repetir o handoff antigo. A nova tentativa depende de CI aprovada e novo NEXT.sh.
A correção do coletor 015 passou na CI #142 (403 testes por versão). O teste de fluxo simula user manager indisponível e garante que o gate bloqueie a instalação antes de qualquer chamada sync --install. O NEXT.sh antigo foi removido após a falha. O handoff corrigido foi publicado em commit separado e executado com sucesso: o relatório `019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt` registra gate READY, instalação única com exit code 0, daemon-reload confirmado, journal COMMITTED, 13 drop-ins EXACT, nenhum ausente/alterado, snapshots PASS e resultado global PASS. O contador de avisos de reinício foi zero. O NEXT.sh corrigido também foi removido após a revisão; nenhuma ação host adicional está pendente.

O coletor 016 gera `020_auditar_runtime_politica_apps_<timestamp>.txt`. Além das propriedades de OOMD e das slices de aplicativos, verifica MemoryLow=4 GiB em `user.slice`, `user-UID.slice` e `user@UID.service`, e 1 GiB em `session.slice` e `session-graphical.slice`. Agrega memória, swap, CPU, I/O, PSI, `memory.events.low` e contadores de reclaim/refault de `memory.stat` nas slices e nos ancestrais amostrados. CPU/I/O, eventos e contadores de `memory.stat` são cumulativos e têm deltas; memory.current, swap e médias PSI são fotografias. Para unidades allowlisted, os estados de leitura de `memory.current`, `cpu.stat` e `io.stat` são agregados separadamente por grupo em buckets fixos PASS, MISSING, UNAVAILABLE, INVALID, UNSAFE e OTHER. O relatório não contém nomes de unidade, identificadores dinâmicos, PIDs, caminhos, IDs de dispositivos, conteúdo bruto ou ambiente. Não executa install, rollback, recovery, status/dry-run, daemon-reload ou controle de unidades.

A coleta ampliada de 2026-12-23 gerou `020_auditar_runtime_politica_apps_20261223T135454_224563Z.txt`. O resultado global foi PASS para propriedades e topologia. Nas 14 unidades ativas, `memory.current` e `cpu.stat` passaram em 14/14, enquanto `io.stat` retornou MISSING em 14/14; `cgroup_read_failed=14` corresponde a essa ausência e não comprova ausência de I/O. CPU PSI e memory.stat foram lidos nas slices/ancestrais; `memory.events.low` e os contadores de reclaim/refault não aumentaram na janela de 3,01 s. Um scope permaneceu não classificado. Nenhuma política ou configuração foi alterada. O `NEXT.sh` usado foi consumido e removido no commit de registro do status 048.


O coletor 012 gerou
`013_auditar_scopes_transitorios_20261223T140614_249192Z.txt`. A fotografia
registrou quatro scopes reconhecidos (Kitty 2, Vivaldi 1, Kando 1), três
serviços reconhecidos e alinhados (Kitty, Vivaldi, Kando) e dois scopes
não classificados. As identidades destes últimos foram descartadas; o
relatório não permite atribuí-los a aplicativos. A coleta passou e não
alterou configuração, unidades, propriedades ou cgroups.


O coletor 017 gera `021_diagnosticar_io_controller_<timestamp>.txt`. O
relatório compara, por categorias fixas, a disponibilidade de controladores
(`cgroup.controllers`) e os habilitados para os filhos imediatos
(`cgroup.subtree_control`) na hierarquia de cgroups do usuário. Inclui
contagens agregadas dos pais das unidades ativas catalogadas. Não registra
nomes de unidades, IDs/PIDs, caminhos, dispositivos, conteúdo bruto ou
ambiente e não altera qualquer controlador, peso, unidade, cgroup ou política.


O coletor 017 gerou `log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt` em 23/12/2026 às 11:27:53
(America/Sao_Paulo). As leituras de `cgroup.controllers` e
`cgroup.subtree_control` passaram nos nove destinos. O controlador IO
estava disponível/habilitado nos ancestrais até `user@UID.service` e em
`app.slice`. A propagação para os filhos estava desabilitada em
`session.slice`, `app-graphical.slice` e `app-interactive.slice`;
consequentemente, 13 unidades ativas não recebiam interfaces IO próprias.
Quatro scopes e nove serviços ativos tiveram seus pais imediatos verificados,
sem falhas de consulta. O resultado global PASS significa coleta completa,
não que IO esteja habilitado em todos os níveis. Nenhum estado de cgroup,
unidade, peso, configuração ou política foi alterado. O handoff NEXT.sh foi
consumido e removido após revisão. CI do commit de sincronização:
[#51356118627](https://github.com/RedHatDarrow/lixeira/actions/runs/51356118627).


O coletor 018 está preparado para gerar
`022_capacidade_controle_io_<timestamp>.txt`. Ele avalia capacidade de
controle proporcional nos dispositivos de backing, não a propagação do
controlador até cada unidade. A saída contém somente estados e contagens.
Topologia não resolvida, incluindo Btrfs multidispositivo sem enumeração
completa ou loop/file-backed sem resolução, resulta em UNKNOWN. O coletor
não modifica scheduler, IOCost, controladores, cgroups, unidades ou
políticas. O handoff host será registrado em status próprio após CI.


O coletor 018 foi aprovado na CI #51372319615 (456 testes nas duas
versões Python, compileall e Bash syntax PASS). O handoff `NEXT.sh`
executa somente o diagnóstico read-only de capacidade de I/O. A execução
host ainda está pendente; o resultado será um novo relatório
`022_capacidade_controle_io_<timestamp>.txt`, sanitizado e agregado.


A primeira coleta do coletor 018 foi sincronizada em
`022_capacidade_controle_io_20261223T160442_332023Z.txt`. Ela teve
leitura PASS dos pré-requisitos, um dispositivo mapeado, BFQ/IOCost
disponíveis porém inativos, topologia INCOMPLETE e capacidade UNKNOWN.
A revisão identificou classificação excessivamente estrita de mounts
lógicos overlay/FUSE e um bug de newline no relatório; a próxima versão
adiciona contagens sanitizadas para explicar a incompletude e corrige a
formatação. Nenhuma configuração de hardware foi alterada.


A versão corrigida do coletor 018 passou na CI #51378464753 (456 testes
por versão Python, compileall e sintaxe Bash PASS). Está publicado um
segundo handoff somente leitura. O novo relatório 022 terá contadores
sanitizados para montagens lógicas e falhas de mapeamento, além dos
estados de capacidade. A coleta host ainda está pendente.

A revisão diagnóstica seguinte do coletor 018 acrescenta contadores de motivo
com nomes fixos para falhas de resolução de mountinfo (entrada sysfs ausente,
permissão negada, caminho fora da raiz sysfs, metadado ausente/inválido ou
identidade divergente) e para validação do inventário Btrfs (caminho ausente,
acesso negado, componente não-diretório, erro de stat ou alvo que não é
dispositivo de bloco). O relatório continua sem nomes de filesystem,
caminhos, UUIDs, labels, major/minor ou saída bruta; topologia incompleta
continua resultando em UNKNOWN.

A revisão 2.18 do coletor 018 cruza o inventário de caminhos de
\`btrfs filesystem show\` com a interface read-only do kernel em
\`/sys/fs/btrfs/<UUID>/devices\` e \`devinfo/<DEVID>\`. Os links só são aceitos
quando apontam para dentro de \`/sys/devices\`, têm atributo \`dev\` coerente,
a quantidade de links e de registros devinfo coincide com o total declarado,
\`in_fs_metadata\` é 1 e nenhum dispositivo está marcado como missing. A
enumeração por sysfs só substitui caminhos de userspace não resolvidos quando
todos esses gates passam. Classes de filesystem de mountinfo são contadas por
allowlist; valores não reconhecidos caem em OTHER. Nenhum UUID, path ou nome
de dispositivo é incluído no relatório.

A terceira coleta 022, `022_capacidade_controle_io_20261223T190623_034756Z.txt`,
confirmou o inventário Btrfs completo por sysfs (um link válido, um registro
devinfo coerente, zero dispositivos missing e uma recuperação). O caminho
Btrfs informado por userspace permaneceu PATH_MISSING, mas foi recuperado
de forma consistente pela interface do kernel. Uma montagem local não Btrfs
continuou sem resolução: DEVICE_ENTRY_MISSING=1 e classe fixa OTHER=1.
Assim, a topologia permaneceu INCOMPLETE e a capacidade UNKNOWN; a coleta
não permite saber qual filesystem foi agrupado em OTHER. A próxima revisão
inclui um bucket fixo separado para fuseblk, sem assumir que esse seja o
filesystem observado e sem ignorar a necessidade de resolver seu dispositivo.

A revisão 2.21 do coletor 018 passou na CI #189
(`51416919723`): 467 testes em Python 3.12, 467 em Python 3.14,
`compileall` e sintaxe Bash PASS. O teste específico para `fuseblk`
confirma que a classe é identificada por bucket fixo, mas continua exigindo
resolução do dispositivo de bloco; a topologia permanece UNKNOWN diante
de qualquer montagem local não resolvida. O próximo handoff executará
somente o coletor 018, após publicação de novo `NEXT.sh` como commit final
isolado.

A quinta coleta 022 (`022_capacidade_controle_io_20261223T192646_320684Z.txt`)
manteve a topologia INCOMPLETE: o inventário Btrfs foi recuperado por sysfs,
mas uma montagem local adicional ficou em `DEVICE_ENTRY_MISSING=1` e
`mountinfo_unresolved_fs_other_total=1`; `fuseblk=0`. O relatório não
permite identificar o tipo da montagem. A próxima revisão consulta
`/proc/filesystems` e trata as entradas marcadas `nodev` como filesystems
sem backing de bloco. Apenas contagens e estado da leitura serão gravados;
se o catálogo não puder ser validado, o resultado seguirá UNKNOWN.

A validação inicial da revisão 2.23 falhou na CI #193
(`51421152165`) por uma fixture do parser nodev que continha separadores
`\\n` literais duplicados, em vez de linhas reais. A falha ocorreu em
Python 3.12 e 3.14; `compileall` e sintaxe Bash passaram. O código do
coletor não precisou de alteração. O teste foi corrigido para construir
cinco linhas e verificar sua contagem. A CI #194
(`51421600987`) passou com 470 testes em Python 3.12 e 470 em Python 3.14,
`compileall` e Bash PASS. O handoff seguinte consultará somente o coletor
018 por meio de novo `NEXT.sh` isolado.

A quinta coleta do coletor 018 gerou
`022_capacidade_controle_io_20261223T195905_484795Z.txt`. O catálogo
nodev foi validado, uma montagem foi classificada sem backing de bloco,
a topologia passou a COMPLETE e o mapeamento identificou um dispositivo.
BFQ e IOCost estavam disponíveis/inativos; o agregado foi
AVAILABLE_INACTIVE. O resultado global PASS significa coleta estrutural
completa, não enforcement. A auditoria anterior também mostrou que o
controlador io não estava habilitado para os filhos de
session.slice, app-graphical.slice e app-interactive.slice. Nenhum
mecanismo ou configuração foi ativado/alterado. O handoff foi consumido
e o NEXT.sh removido.

O commit documental `4e08c2a6bc485deb59d3db83c7e6187ef2e3de10`
foi aprovado pela CI #198 (`51426534467`): 470 testes em Python 3.12,
470 em Python 3.14, `compileall` e verificações de sintaxe Bash PASS.
O `NEXT.sh` foi removido após o quinto handoff e permanece ausente;
nenhuma nova ação host está pendente.

A próxima versão do coletor runtime 016 usa janela-alvo de 60 segundos
entre snapshots cgroup. O relatório registra `sample_target_seconds` e
`sample_window_ms`. Deltas de CPU/I/O/eventos/reclaim/refault cobrem os
extremos; memória corrente, swap e médias PSI são fotografias. Unidades e
OOMD são consultados depois da janela. Executar durante uso representativo
normal, sem carga artificial. A mudança é somente leitura e a coleta host
ainda depende de CI e handoff.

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

O relatório `023_auditar_kio_dolphin_<timestamp>.txt` pertence ao
coletor read-only 019. Ele observa processos Dolphin e workers KIO externos
allowlisted durante uma janela-alvo de 60 segundos. Somente buckets fixos,
contagens e deltas de I/O são preservados. PIDs, PPIDs, nomes, paths,
unidades, ambiente, command lines e conteúdo bruto de /proc não são escritos.
A ausência de um worker externo não exclui trabalho KIO local `file://`.
Os contadores Dolphin/worker podem se sobrepor e não devem ser somados.

A documentação da auditoria KIO/Dolphin passou na CI #208
(`51635307981`): 486 testes em Python 3.12 e 486 em Python 3.14,
`compileall` e sintaxe Bash PASS. Nenhuma coleta foi feita no host.
O handoff seguinte executará somente o coletor 019 e deverá ocorrer durante
transferência real já iniciada pelo usuário.

O relatório
`023_auditar_kio_dolphin_20261224T221033_089592Z.txt` registra a auditoria
read-only Dolphin/KIO de 60.003 ms. Um processo Dolphin esteve presente em
61/61 amostras e cinco workers externos totalizaram 305 observações. Ambos
foram classificados em `app-interactive.slice`; o Dolphin ficou no bucket
de scope e os workers no bucket do template de serviço Dolphin já cadastrado.
Os deltas de armazenamento foram 7.875.588.096 bytes lidos e
7.867.625.472 bytes escritos para Dolphin, e zero para os workers nessa
janela. A relação direta de PPID ficou em 0/305; isso não prova ausência de
relação funcional. Os contadores pai/filho não devem ser somados. O resultado
não comprova enforcement de IOWeight e nenhuma configuração foi alterada.



A versão atualizada do coletor 016 preserva os campos cumulativos anteriores
e acrescenta deltas por unidade entre duas varreduras. O pareamento requer
nome interno igual, `ControlGroup` igual e `InvocationID` igual; unidades
novas, encerradas ou recriadas e identidades não verificadas recebem buckets
numéricos separados. O relatório registra também os estados das varreduras
de início/fim e a duração-envelope `unit_sample_window_ms`. As ausências
de `io.stat` permanecem MISSING/indisponíveis; o valor delta não é escrito
como zero quando a leitura falha. Não somar deltas de unidade com deltas de
slices ou ancestrais, pois cgroups pais podem incluir descendentes.

A coleta seguinte do coletor 016 foi sincronizada em
`020_auditar_runtime_politica_apps_20261224T223252_443310Z.txt`:
janela-alvo de 60 s, duração efetiva de 60.011 ms e envelope das varreduras
por unidade de 60.262 ms. `scope_baseline_scan`, `service_baseline_scan`,
`scope_scan`, `service_scan` e `unit_metric_interval_state` retornaram PASS.
Dezesseis unidades ativas (quatro scopes e doze serviços) foram pareadas;
não houve unidade nova, encerrada, recriada, com mudança de grupo ou
identidade não verificada. `memory.current` e uso de CPU tiveram deltas em
16/16 unidades. `io.stat` esteve disponível em 4/16 e MISSING em 12/16;
throttling de CPU esteve disponível em 4/16 e indisponível em 12/16. Ausências
não foram convertidas em zero e não houve resets. O resultado global foi
PASS, com políticas alinhadas e OOMD EXPECTED. O relatório preservou a
privacidade: nomes/IDs dinâmicos, processos, caminhos, dispositivos e
conteúdo bruto não foram escritos. Nenhuma configuração host foi alterada.
As CI #214 (handoff) e #215 (sincronização do relatório) passaram; `NEXT.sh`
foi removido no commit de encerramento. Os nomes reais dos campos de
varredura são os listados acima; os prefixos alternativos citados em
descrições anteriores não correspondem ao schema emitido pelo coletor.



O coletor 020 gera 024_observar_responsividade_<timestamp>.txt. A série
temporal usa uma linha por amostra e por grupo fixo (user manager, session,
app, app-graphical, app-interactive e session-graphical). Registra estados
de leitura, fotografias memory.current/swap, médias PSI e deltas entre
amostras de PSI total, memory.events, memory.stat, cpu.stat e io.stat.
io.pressure, io.stat e demais métricas indisponíveis permanecem
MISSING/UNAVAILABLE/INVALID, nunca zero implícito.

Marcadores 0–3 são categorias numéricas voluntárias de percepção (normal,
pequeno atraso, lentidão perceptível, travamento severo). O relatório
registra somente código, tempo transcorrido e índice de amostra; não grava
texto livre nem captura teclas fora do terminal do coletor. q encerra a
janela, deixando-a identificada como parcial. O relatório não mede latência
objetiva, FPS ou frame time e não permite inferir causalidade entre pressão
e lentidão percebida. A coleta não altera a configuração do host.


A implementação e os testes do coletor 020 foram aprovados na CI #224:
501 testes em Python 3.12 e 501 em Python 3.14, compileall e sintaxe Bash
PASS. Nenhum relatório 024 foi coletado nesta etapa; a validação host ainda
depende do handoff isolado e de execução pelo usuário.


O handoff do coletor 020 foi publicado em NEXT.sh, com janela-alvo de
900 segundos e intervalo de 10 segundos, sem privilégios elevados e com
terminal interativo. O relatório esperado é
024_observar_responsividade_<timestamp>.txt. A execução host ainda está
pendente; não há relatório 024 disponível. Aguardar sincronização,
execução e envio do relatório antes de novas alterações no repositório.


O coletor 021 gera 025_diagnosticar_psi_io_unidades_<timestamp>.txt.
Compara PSI global de CPU/memória/I/O, PSI I/O das seis slices e PSI I/O
de cgroups de unidades ativas catalogadas. A série global/slices tem uma
linha por recurso/grupo; a série de unidades agrega distribuições por
SERVICE/SCOPE e grupo fixo (GRAPHICAL/INTERACTIVE/SESSION_GRAPHICAL/OTHER).
Nomes dinâmicos, IDs, InvocationID e ControlGroup não são gravados.
Cgroups duplicados por aliases são deduplicados por tipo; conflitos de
classificação recebem bucket OTHER. Não somar PSI entre pais/filhos ou
cgroups sobrepostos.

A coleta padrão dura 600 segundos, em intervalos de 10 segundos. Os
marcadores 0–3 são voluntários; q encerra cedo. Texto livre não é salvo.
PSI full de CPU é NOT_APPLICABLE. O relatório preserva estados
MISSING/UNAVAILABLE/INVALID/UNSAFE/OTHER e não os converte em zero.
Não há identificação de processo/operação/dispositivo nem alteração host.



O handoff de PSI global/slices/unidades foi executado. O relatório
`025_diagnosticar_psi_io_unidades_20261225T030655_381558Z.txt` registra
coleta COMPLETE (600.012 ms, 61 ciclos, zero intervalos perdidos), pré e
pós-política ALIGNED e OOMD EXPECTED. PSI global de I/O teve medianas
`some avg10=77,37%` e `full avg10=70,18%`; CPU/memória tiveram pressão
baixa. Em `app-interactive.slice`, as medianas foram 94,03% some e
93,46% full. Um de três cgroups SERVICE INTERACTIVE apresentou full avg10
>=90% em todos os ciclos. Uma quarta unidade INTERACTIVE apareceu apenas
na varredura final e não foi amostrada na janela. O relatório não guarda
identidades; não permite atribuir o cgroup à IA local informada pelo usuário
nem identificar dispositivo/operação. Nenhum marcador subjetivo foi
registrado e nenhuma configuração/política host foi alterada. A CI #230
foi concluída com sucesso. A análise e os limites estão em
`docs/stats/011_analise_025_pressao_io_durante_carregamento_ia_local.md`;
o NEXT.sh consumido é removido no encerramento.


A auditoria sanitizada de scopes/serviços de 28/12/2026 às 21:42:02 (America/Sao_Paulo), equivalente a 29/12/2026T00:42:02Z, foi registrada em `013_auditar_scopes_transitorios_20261229T004202_830468Z.txt`. O user manager e o catálogo passaram; enumerações de scope/service PASS e zero falhas de consulta. Foram observados cinco scopes Ghostty ativos, todos no bucket APP e preferência OOM NONE, ainda não declarados no catálogo. O prefixo fixo reconhecido foi `app-ghostty-surface-transient-`, sem preservar identificadores. Kitty (3 scopes, 1 serviço), Vivaldi (1 scope, 1 serviço), Chromium (1 scope) e Kando (1 scope) permaneceram alinhados; Dolphin teve zero scope e um serviço alinhado. Firefox teve zero scopes e zero serviços allowlisted; isso representa somente ausência de match na fotografia. Cinco scopes não classificados foram descartados individualmente e não podem ser atribuídos ao Firefox. A coleta não modificou host ou política.


O coletor 022 gera `026_auditar_firefox_proc_cgroups_<timestamp>.txt`. O relatório agrega apenas contagens e buckets fixos de processos Firefox reconhecidos e sua distribuição por slice/unidade. Não grava nomes de unidade, nomes de processo, PIDs/PPIDs/starttimes, caminhos, cmdline, ambiente ou executáveis. O nome exato da unidade é exibido apenas no terminal local durante a execução; nenhum nome é persistido. A coleta é somente leitura de comm/stat/cgroup em /proc e não altera o host.


As duas execuções do coletor 022 geraram `026_auditar_firefox_proc_cgroups_20261229T021753_655831Z.txt` e `026_auditar_firefox_proc_cgroups_20261229T021834_732908Z.txt`. Ambas retornaram PASS, com um processo Firefox em `APP_GRAPHICAL` e unidade classificada como `FIREFOX_SERVICE`, sem falhas de leitura/parse/identidade. A família de serviço já é coberta pelo drop-in genérico `app-.service.d` do grupo `graphical`; nenhum mapeamento novo foi adicionado. Os relatórios não distinguem qual dos dois templates Firefox conhecidos ocorreu e não persistem nome de unidade. Nenhuma configuração ou política host foi alterada.


O coletor read-only 024 gera `029_inspecionar_diretorios_probe_app_scope_<timestamp>.txt`. Usa O_NOFOLLOW e registra somente estados/contagens e presença por metadados dos arquivos-alvo; não grava nomes, paths ou conteúdos e não altera o host. PASS significa inspeção concluída, não diretórios vazios.


A prova temporária `002_validar_dropin_app_scope.py` aceita em `app-.scope.d` somente o drop-in OOMD legítimo da fase 06 (`10-desktop-oomd-defaults.conf`) quando o conteúdo coincide byte a byte com `SCOPE_CONTENT`. Identidade/metadados/hash ficam apenas em memória e são revalidados após reloads e limpeza. O relatório 029 não identificou a entrada não vazia; a nova validação não presume sua identidade. CI #52606206096 aprovada com 556 testes em Python 3.12 e 556 em Python 3.14. Registro 038.


A execução 028 de 2026-12-29T21:04:58Z foi bloqueada em preflight por `EXISTING_APP_SCOPE_WOULD_CHANGE`, antes de qualquer mutação. A revisão seguinte mostra nomes dos scopes bloqueadores e suas propriedades `Slice`/`ManagedOOMPreference` somente no terminal local para orientar a revisão manual; esses valores não são persistidos. O relatório permanece sanitizado e conserva a major de `systemctl --version` mesmo quando o bloqueio ocorre numa etapa posterior.

A revisão da prova 002 foi aprovada na CI #284 (execução 52615184592): Python 3.12 e Python 3.14, 558 testes aprovados em cada runtime; `compileall`, sintaxe Bash e validação do NEXT passaram. A prova host continua pendente e o `NEXT.sh` será publicado em commit isolado após o registro desta aprovação.


A revisão do relatório `027_auditar_scopes_process_cgroups_<timestamp>.txt` também agrega a origem executável dos processos associados por buckets fixos. O coletor lê duas vezes apenas o alvo do symlink `/proc/PID/exe` para verificar estabilidade e classificar AppImage update tool (basename allowlisted), mountpoint AppManager/AppImage, arquivo `.AppImage`, OTHER, UNAVAILABLE, UNVERIFIED ou INVALID. Nenhum alvo, caminho ou basename é persistido. As categorias de mount indicam origem de execução, não prova de atualização em andamento. O relatório mantém ordinais por candidato e não requer saída de terminal.


Relatório 027 (30/12/2026 01:32:38 UTC): PASS, 9 scopes enumerados, quatro candidatos desconhecidos com consulta/política disponíveis e cinco associações de processos sem falhas de leitura/identidade/cgroup. DESKTOP_PLUS/APP em Slice OTHER e APP_OTHER/APP em app.slice tinham um processo cada, ambos APPIMAGE_MOUNT e OOM NONE. APP_MANAGER_FUSE_RUNTIME em app.slice tinha um processo OTHER. Distribuição global: APPIMAGE_MOUNT=2, OTHER=2, UNAVAILABLE=1; APPIMAGE_UPDATE_TOOL=0 e APPMANAGER_APPIMAGE_MOUNT=0. Dois scopes app-* continuam fora de app-graphical.slice; não há fundamento para ativar a regra genérica.

O código upstream do AppManager confirma o daemon persistente com invocação exata <programa> --background-update. O coletor 023 será ampliado para comparar somente essa assinatura, por leitura minimizada e dupla de cmdline, sem persistir linha de comando, argv, caminhos ou argumentos. YES identifica o modo do daemon, não download/instalação em andamento. Nenhum TOML/drop-in/política foi alterado; a prova app-.scope permanece suspensa.


A CI #305 (commit fe2d20c) falhou nos jobs Python 3.12 e 3.14: três asserções na extensão AppManager. A causa foi escaping duplo de NUL nos fixtures de cmdline, tratamento de cmdline válido com somente argv[0] como INVALID, e asserção de privacidade que encontrou o token fixo na explicação do relatório. A correção torna o fixture NUL válido, classifica a ausência de argv[1] como NO, conserva INVALID para conteúdo truncado e omite o token literal do relatório. Sintaxe Bash e compileall haviam passado nos dois jobs; a suíte registrou 570 testes com 3 falhas. CI de reteste pendente. Nenhum host foi coletado e NEXT.sh permanece ausente.


A CI #306 (execução 52657336763, commit eb902cfe) aprovou a extensão do coletor 023 nos dois runtimes: 570 testes em Python 3.12 e 570 em Python 3.14, compileall e sintaxe Bash PASS. A leitura de cmdline trata processo com apenas argv[0] como NO, mantém inválido o conteúdo truncado/malformado e grava somente buckets; nem caminhos nem argumentos brutos entram no relatório. Nenhuma coleta host ou alteração de política ocorreu. Handoff read-only pendente de NEXT.sh isolado.


Relatório 027 de 30/12/2026 02:05:30 UTC: PASS; 9 scopes enumerados, 4 candidatos desconhecidos, 4 consultas aprovadas e 5 associações estáveis. O candidato 02 (APP_OTHER) continha um processo com origem APPIMAGE_MOUNT e assinatura appmanager_background_update_mode=YES; Slice APP e OOM NONE. Candidato 01 (DESKTOP_PLUS) e candidato 04 (APP_MANAGER_FUSE_RUNTIME) tiveram modo NO. TMUX teve NO/INVALID nas duas associações. Distribuição global do modo: YES=1, NO=3, UNAVAILABLE=0, UNVERIFIED=0, INVALID=1.

O upstream do AppManager cria o autostart `com.github.AppManager.desktop`; a convenção XDG do systemd gera scopes no formato `app-<AppID>-<RANDOM>.scope`. O catálogo registra somente `app-com.github.AppManager-.scope` no grupo graphical. A regra não inclui Desktop Plus, TMUX ou `uruntime-fuse-AppManager-*`; `app-.scope` permanece suspensa. Instalação e pós-auditoria via transação identity-v3 estão no próximo handoff.


A CI #310 (commit f351731) falhou nos dois runtimes com duas falhas: o fixture de propriedades do novo teste AppManager usava escapes duplos para as quebras de linha e o preflight 014 ainda esperava 11 aplicações, 6 regras de scope e 14 drop-ins. Sintaxe Bash e compileall passaram; 571 testes executados. Correção: fixture com separadores de linha corretos e expectativas atualizadas para 12 aplicações, 7 scopes e 15 drop-ins. Nenhum comando ou configuração host foi executado/alterado. CI de reteste pendente.


A CI #311 (execução 52661405596, commit 2fbf0da) aprovou a inclusão do scope específico AppManager: 571 testes em Python 3.12 e 571 em Python 3.14, compileall e sintaxe Bash PASS. As falhas da CI #310 eram apenas fixture de propriedades e expectativas antigas dos totais do catálogo; ambas foram corrigidas. Nenhum host foi alterado. Próximo handoff: `sync --dry-run` como gate, `sync --install` via identity-v3 se passar, auditoria read-only 012 (relatório 013). Não reiniciar AppManager; `app-.scope` global permanece inativa.


A revisão da prova genérica app-.scope cria guards temporários exatos para os scopes app-* ativos cuja política difere de graphical/none. O relatório 028 registra somente a quantidade de guards (existing_app_scope_guard_count); nomes de unidades, slices, preferências OOM e caminhos continuam fora do relatório. Os guards são removidos por identidade device/inode; DropInPaths e a política efetiva dos scopes são revalidados após o reload e a limpeza. A regra produtiva não é instalada pela prova.

A prova temporária 002 enumera scopes com systemctl --user list-units --no-pager. A opção evita paginação em execução automatizada; nenhuma saída bruta do comando é gravada no relatório.

A enumeração dos scopes ativos usa systemctl --user list-units --type=scope --state=active --full --no-pager --plain --no-legend. --full evita abreviar nomes longos e --no-pager evita paginação. O conteúdo bruto não é gravado no relatório.


## Fase 09 — instalação genérica de app-*.scope (30/12/2026)

- `018_fase09_preflight_catalogo_scopes_20261230T161929_471056Z.txt`: preflight PASS; plano CREATE=1/KEEP=12/UPDATE=1/REMOVE=2; nenhuma mutação.
- `019_fase09_instalacao_catalogo_scopes_20261230T161930_326339Z.txt`: instalação PASS, exit 0, daemon-reload confirmado, journal COMMITTED e 13 drop-ins EXACT; zero avisos de reinício para unidades carregadas.
- `013_auditar_scopes_transitorios_20261230T161930_469197Z.txt`: auditoria PASS; dois generic_scope alinhados em graphical/none e dois outros scopes sem família identificada. O relatório preserva somente buckets/contagens, sem nomes dinâmicos.
- Próxima coleta: `027_auditar_scopes_process_cgroups_<timestamp>.txt`, pelo coletor read-only 023, para correlacionar scopes candidatos a processos/cgroups sem alterar configuração.


### Próxima coleta preparada

O próximo relatório esperado é `027_auditar_scopes_process_cgroups_<timestamp>.txt`, gerado pelo coletor read-only 023. A investigação inclui dois generic_scope e dois scopes sem família, sem pressupor que pertençam ao mesmo grupo. O relatório correlaciona unidades/cgroups e processos do usuário por categorias fixas; não grava nomes dinâmicos, PIDs, caminhos ou argv. A preparação não executou o coletor e não alterou o host. A instalação da Fase 09 não deve ser repetida.


### Handoff final do coletor 023

A CI da preparação (execução 52791723162) passou em Python 3.12/3.14, com 589 testes em cada runtime, compileall e verificações Bash. NEXT.sh foi publicado como último commit e chama exclusivamente o coletor read-only 023. Relatório esperado: `027_auditar_scopes_process_cgroups_<timestamp>.txt`. A coleta não altera processos, unidades, cgroups ou política. Não fazer novos commits até a análise do relatório.


### Auditoria de identidade de scopes — 30/12/2026 16:36 UTC

`027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt`: PASS; cinco candidatos consultados, nove associações de processos/cgroups, zero falhas. Os dois scopes APP genéricos estão em APP_GRAPHICAL/NONE: DESKTOP_PLUS e APP_OTHER (este último contém a assinatura do daemon AppManager background). O padrão específico app-com.github.AppManager não foi observado; o default genérico já é suficiente. TMUX permanece em SESSION, runtime FUSE em APP e um candidato OTHER em APP continua sem identidade. Nenhuma mudança de host/política foi realizada durante a coleta.

Próxima coleta preparada: `024_observar_responsividade_<timestamp>.txt`, pelo coletor 020, 900 s/10 s, uso habitual e marcadores numéricos voluntários. Não produzir carga artificial nem retomar mudanças de I/O sem suporte proporcional ativo.


### Próxima coleta — responsividade após a regra genérica de scopes

Relatório esperado: `024_observar_responsividade_<timestamp>.txt`, pelo coletor 020, janela 900 s/intervalo 10 s. A coleta registra série temporal de PSI CPU/memória/I/O, memória/swap, eventos e reclaim/refault para grupos fixos; marcadores 0–3 são percepção global do usuário. Executar em uso habitual, sem workload artificial. A política é verificada antes/depois; nenhuma configuração é alterada. CI de preparação #52794360358 aprovada; NEXT.sh é o último commit e deve aguardar o relatório 024 antes de novas escritas.


## Encerramento da observação de responsividade pós-scopes — 30/12/2026

O relatório `024_observar_responsividade_20261230T172848_535206Z.txt` concluiu a janela de 900 s: 91 ciclos, seis grupos fixos amostrados, nenhum intervalo perdido e resultado COMPLETE. As verificações de política/alinhamento passaram antes e depois da coleta.

A série mostrou PSI de CPU e memória baixa ou nula nos grupos observados, sem incrementos em `memory.events`, reclaim/refault ou throttling de CPU. Em contraste, a PSI de I/O permaneceu elevada em `app.slice` e principalmente em `app-interactive.slice`; a hierarquia pai/filho representa pressão sobreposta e não deve ser somada nem usada para atribuir causa. O grupo `session-graphical` não disponibilizou `io.stat` em parte da coleta: MISSING não significa zero.

Nenhum marcador subjetivo foi registrado. Portanto, a coleta não permite afirmar se houve atraso perceptível nem relacionar a PSI observada à experiência do usuário. Também não identifica um aplicativo causador. A persistência da PSI de I/O não autoriza ajuste de IOWeight nem mudança de controlador neste host; essa trilha continua observacional/condicional à existência de balanceamento proporcional efetivo.

A coleta não alterou política, configuração, processos, unidades, cgroups ou controladores. O handoff 078 foi consumido e `NEXT.sh` foi removido antes do commit seguinte, pois não resta comando host pendente. CI do commit que sincronizou o relatório: #355, jobs Python 3.12 e 3.14 PASS.
