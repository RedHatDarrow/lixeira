# Diário técnico consolidado do projeto — Omarchy 4.6 → CachyOS + Hyprland

**Consolidação integral:** 22/12/2026  
**Período coberto:** 05/12/2026–22/12/2026  
**Repositório:** RedHatDarrow/lixeira  
**Projeto:** setup/  
**Branch de referência:** main  
**HEAD auditado:** f7a5abd1704ecfa9ef41348b6ae071020ade9039  
**Fontes absorvidas:** todos os 72 registros existentes em docs/stats, de 001 a 072, sem lacunas.

A versão-base deste arquivo, criada em 20/12, consolidava 23 registros iniciais e preservava a fotografia funcional conhecida até 19/12. Esta revisão integra a evolução completa dos 72 arquivos numerados 001–072 existentes em 22/12, mantendo os detalhes técnicos da base e incorporando decisões, implementações, falhas, testes, CI, evidências host e continuidade. A pasta docs/stats passa a conter somente este diário vivo. Os commits anteriores preservam os arquivos 002–072 para auditoria histórica; eles deixam de ser documentos ativos separados.

---

## 1. Como interpretar o histórico

O histórico consultado era incremental e incluía propostas, prompts, diagnósticos, saídas de comandos, revisões, dry-runs, instalações e auditorias. Esta síntese elimina a necessidade de manter esses fragmentos como documentos independentes na árvore atual.

Esta síntese aplica as seguintes regras:

1. Uma proposta antiga não é tratada como estado instalado.
2. Um dry-run ou teste simulado não prova instalação no host.
3. Uma etapa só é considerada aplicada quando há evidência de execução real e, preferencialmente, auditoria posterior.
4. Decisões posteriores substituem decisões anteriores sobre o mesmo assunto.
5. O estado funcional instalado e auditado está consolidado nas seções 4 a 9; decisões preliminares superadas não devem ser tratadas como política vigente.
6. A arquitetura Python, o contrato do instalador, as validações e os requisitos transacionais estão consolidados nas seções 10 a 13.
7. O código atual do checkout deve ser inspecionado antes de qualquer modificação: esta síntese representa o estado conhecido em 20/12/2026, não uma promessa de que nenhum commit posterior alterou o projeto.

A numeração dos arquivos de origem, inclusive prefixos duplicados, pertence ao histórico de organização e não representa a estrutura atual. Os arquivos originais foram removidos da árvore de trabalho; não existe subpasta old/ necessária para a continuidade.

---

## 2. Objetivo e escopo permanente

O projeto porta seletivamente para CachyOS com Hyprland/UWSM melhorias de gerenciamento de memória e responsividade inspiradas no Omarchy 4.6. A meta é manter o shell e as ferramentas cotidianas responsivos sob contenção de memória, CPU e I/O, sem proteger indiscriminadamente qualquer processo iniciado por um launcher.

A estratégia combina:

- cgroups v2 e slices systemd;
- MemoryLow como proteção flexível;
- prioridades relativas de CPU e I/O;
- zram e sysctl adaptados ao hardware;
- systemd-oomd com monitoramento agregado de pressão de memória;
- classificação de aplicativos por unidades systemd;
- scripts reproduzíveis, idempotentes, verificáveis e reversíveis;
- execução coordenada de etapas somente após chamada manual do runner pelo usuário.

Fora do escopo, salvo decisão posterior expressa:

- gerenciador dinâmico de swap do BigLinux;
- criação/crescimento/remoção automática de swapfiles;
- importação cega de configurações Omarchy;
- troca do UWSM ou reescrita da inicialização do Hyprland;
- limites rígidos de memória indiscriminados;
- alteração do scheduler NVMe ou ativação de IOCost nesta versão;
- renomeação das slices nesta versão;
- modificações desnecessárias na árvore Lua já concluída.

O script dangerous/03_btrfs_swapfile.sh é uma operação Btrfs sensível, separada e manual. Não deve ser executado pelo runner automático. Os registros não comprovam que o swapfile está atualmente instalado; não presumir sua existência.

---

## 3. Contexto conhecido do host

O relatório de 19/12/2026 registrou:

| Item | Estado observado |
|---|---|
| Distribuição | CachyOS Linux |
| Sessão | Hyprland com UWSM |
| UID da sessão | 1000 |
| Kernel | 7.3.9-1-cachyos |
| systemd | 262.2-1-arch |
| Python | 3.14.10 |
| cgroups | v2 unificado |
| systemd user manager | running |
| systemd-oomd | active |
| Memória total observada pelo oomd | aproximadamente 58,7 GiB |
| Armazenamento | Btrfs sobre NVMe |

Convenção permanente: todas as chamadas systemctl devem usar --no-pager, inclusive no user manager. Não registrar o ambiente completo da sessão em logs.

Os dados de hardware e estado são fotografias de diagnóstico, não dados contínuos. Para decisões operacionais que dependam do estado atual, revalidar por --status e consultas de leitura apropriadas.

---

## 4. Arquitetura funcional aprovada

A arquitetura separa a infraestrutura da sessão dos aplicativos. Os launchers continuam usando seus mecanismos originais; o systemd classifica as unidades .service e .scope que eles criam. Drop-ins não interceptam fork() nem movem automaticamente filhos arbitrários que permanecem no cgroup do processo pai.

### 4.1 Hierarquia MemoryLow instalada

| Gerenciador | Unidade | MemoryLow | Função |
|---|---|---:|---|
| system | user.slice | 4 GiB | ancestral da árvore do usuário |
| system | user-1000.slice | 4 GiB | ancestral do UID |
| system | user@1000.service | 4 GiB | raiz do user manager |
| user | session.slice | 1 GiB | infraestrutura da sessão |
| user | session-graphical.slice | 1 GiB | shell e gráficos essenciais |
| user | app.slice | 2 GiB | ancestral das aplicações e fronteira OOMD |
| user | app-graphical.slice | 1 GiB | aplicações comuns |
| user | app-interactive.slice | 1 GiB | aplicativos prioritários |

A topologia é hierárquica: session-graphical.slice é filha de session.slice; app-graphical.slice e app-interactive.slice são filhas de app.slice. Os valores não são reservas físicas independentes e não devem ser somados como se fossem memória reservada.

MemoryLow é proteção flexível best-effort, não MemoryMax, não limite de consumo e não garantia de que todo o valor será sempre satisfeito. A eficácia depende dos ancestrais e da disponibilidade global de memória.

### 4.2 Proteção da sessão

Em session.slice foram instalados:

- MemorySwapMax=0;
- CPUWeight=500;
- MemoryLow=1 GiB, além dos 4 GiB dos ancestrais.

Hyprland/UWSM, PipeWire, WirePlumber, D-Bus, portais e serviços essenciais permanecem nessa árvore. Noctalia e Quickshell pertencem a session-graphical.slice.

CPUWeight é uma proporção relativa sob contenção, não prioridade em tempo real nem reserva de núcleos. MemorySwapMax=0 impede que essa árvore utilize swap. Por isso, não mover terminais ou workloads pesados para a sessão essencial sem considerar os processos filhos que herdam o cgroup.

### 4.3 Aplicativos prioritários e comuns

app-interactive.slice possui:

- MemoryLow=1 GiB;
- CPUWeight=300;
- IOWeight=300.

Aplicativos prioritários acordados:
- Kando;
- Rofi;
- Dolphin;
- Ghostty;
- Kitty.

As unidades individuais registradas recebem ManagedOOMPreference=avoid. avoid é uma preferência contra seleção como vítima, não imunidade absoluta. Não é uma propriedade que se deve presumir como recursiva para qualquer scope ou filho.

app-graphical.slice é a categoria comum, com MemoryLow=1 GiB. Firefox, Vivaldi, Qimgv e outros aplicativos comuns permanecem nesse grupo. Os navegadores não foram colocados na categoria prioritária devido ao seu perfil de consumo.

### 4.4 Nomenclatura

- session-graphical.slice significa componentes gráficos essenciais da sessão.
- app-graphical.slice significa aplicativos comuns.
- app-interactive.slice significa aplicativos de prioridade elevada para interação cotidiana.

Foi considerada uma renomeação futura para app-standard/app-priority, mas ela foi explicitamente adiada. Não renomear slices nesta versão.

---

## 5. ZRAM e sysctl — fases 04 e 05

As fases 04 e 05 foram registradas como instaladas e verificadas após reboot.

### 5.1 ZRAM

| Parâmetro | Valor aprovado |
|---|---|
| tamanho máximo | 8 GiB |
| algoritmo | lzo-rle |
| prioridade | 100 |
| discard | pages |

A estratégia busca oferecer uma camada de swap comprimida e prioritária. O usuário considera 8 GiB de zram junto a aproximadamente 58,7 GiB de RAM física suficiente para quase todo uso normal de desktop, com esgotamento muito raro. ZRAM, porém, consome parte da própria RAM física; não equivale a memória física adicional.

O relatório host de 19/12 mostra aproximadamente 7,9 GiB de swap total, compatível com o dispositivo zram de 8 GiB. Não há evidência confiável nos registros de que o swapfile Btrfs separado esteja ativo.

### 5.2 Parâmetros sysctl

A configuração persistente e validada registra:

| Parâmetro | Valor |
|---|---:|
| vm.swappiness | 1 |
| vm.page-cluster | 0 |
| vm.watermark_boost_factor | 0 |
| vm.watermark_scale_factor | 125 |
| vm.dirty_background_bytes | 67.108.864 (64 MiB) |
| vm.dirty_bytes | 268.435.456 (256 MiB) |
| vm.dirty_writeback_centisecs | 1500 (15 s) |
| vm.vfs_cache_pressure | 50, valor existente preservado |

A fase 05 mantém seus arquivos em /etc/sysctl.d/ e /etc/udev/rules.d/, sem editar os arquivos vendor. Não alterar esses valores apenas para migrar a implementação para Python.

---

## 6. systemd-oomd — fase 06 instalada

A fase 06 foi instalada em 09/12 e novamente validada por status/dry-run em 19/12. É uma política aprovada que não deve ser reinstalada ou modificada sem necessidade funcional demonstrada.

### 6.1 Três drop-ins gerenciados

**Baseline geral das slices do user manager**

Caminho: ~/.config/systemd/user/slice.d/20-desktop-oomd-baseline.conf

Conteúdo:
- seção [Slice];
- ManagedOOMSwap=auto;
- ManagedOOMMemoryPressure=auto.

**Monitor agregado de aplicações**

Caminho: ~/.config/systemd/user/app.slice.d/30-desktop-oomd-monitor.conf

Conteúdo:
- seção [Slice];
- ManagedOOMSwap=auto;
- ManagedOOMMemoryPressure=kill;
- ManagedOOMMemoryPressureLimit=60%;
- ManagedOOMMemoryPressureDurationSec=10s.

**Baseline genérico de scopes**

Caminho: ~/.config/systemd/user/app-.scope.d/10-desktop-oomd-defaults.conf

Conteúdo:
- seção [Scope];
- ManagedOOMSwap=auto;
- ManagedOOMMemoryPressure=auto.

### 6.2 Invariantes confirmados

- Ancestrais no system manager: raiz, user.slice, user-1000.slice e user@1000.service em auto/auto. A fase 06 não os altera.
- Root do user manager em auto/auto.
- app.slice é o único monitor de pressão de memória na árvore do UID 1000.
- app.slice usa limite de 60% durante 10 segundos.
- Nenhum monitor de swap existe na árvore do usuário 1000.
- Os scopes app-*.scope não são monitores independentes.
- A duração global do OOMD continua 30 segundos; o override local de 10 segundos vale para app.slice.
- A fase não modifica MemoryLow, CPUWeight, IOWeight, arquivos vendor nem a configuração global oomd.conf.

A política usa PSI de pressão real, não a ocupação da swap como gatilho de encerramento. Essa decisão foi tomada para evitar encerramentos indevidos apenas porque a zram está cheia.

### 6.3 UID legado não associado

O dump global do oomd ainda mostrou caminhos sob user-<UID legado>, mas a coleta de 19/12 não encontrou usuário local, unidade carregada, cgroup real ou sessão loginctl para esse UID. São referências órfãs fora da árvore do UID 1000. Não reiniciar oomd nem alterar políticas para limpar essa listagem sem novas evidências.

---

## 7. Catálogo central e fase 08

Na fotografia de 20/12, a sincronização de catálogo então existente já havia sido aplicada e os nove drop-ins esperados foram verificados. Isso descreve a política preexistente do host naquela data; não comprova que a nova integração identity-v3 dos registros 070–072 foi instalada ou validada no host. No HEAD auditado em 22/12, a ferramenta especializada continua sendo src/08_app_policy.py e a nova integração ainda aguarda CI aprovada.

O catálogo foi validado com 10 aplicações e 3 grupos:

| Aplicação | Grupo | Unidade/família registrada |
|---|---|---|
| Dolphin | interactive | app-Hyprland-dolphin@.service |
| Firefox | graphical | regra padrão app-*.service; scopes alternativos pendentes de revisão |
| Ghostty | interactive | app-Hyprland-ghostty@.service |
| Kando | interactive | app-Hyprland-kando@.service e app-menu.kando.Kando-.scope |
| Kitty | interactive | app-Hyprland-kitty@.service |
| Noctalia | session_graphical | app-Hyprland-noctalia@.service |
| Qimgv | graphical | app-qimgv@.service |
| Quickshell | session_graphical | app-Hyprland-qs@.service |
| Rofi | interactive | app-Hyprland-rofi@.service |
| Vivaldi | graphical | regra padrão app-*.service; scopes alternativos pendentes de revisão |

### 7.1 Resultado da sincronização

A sincronização criou e registrou nove drop-ins:
- um default genérico para app-*.service;
- sete políticas específicas de serviço;
- uma política para o scope do Kando.

A sincronização removeu de forma transacional o drop-in legado que colocava o scope do Kando em session-graphical.slice. O manifesto indica transação committed. O sync --status posterior encontrou os nove arquivos íntegros e os classificou como KEEP/OK.

A política de grupo interactive define Slice=app-interactive.slice e ManagedOOMPreference=avoid. session_graphical define Slice=session-graphical.slice e preferência none. graphical é o grupo padrão de aplicativos.

### 7.2 Rofi e Kando

Rofi foi integrado sem substituir seu mecanismo de execução. Os dois atalhos SUPER+S e SUPER+SHIFT+S foram testados e criaram serviços app-Hyprland-rofi@…service em app-interactive.slice com preference avoid.

Kando é um aplicativo prioritário, não infraestrutura da sessão. Serviço auxiliar e scope Electron foram incluídos no catálogo para app-interactive.slice. O script legado 12_configurar-kando-session-slice.sh foi desativado/manual para evitar que volte a instalar a classificação antiga.

### 7.3 Auditoria de scopes ainda pendente

A auditoria funcional confirmou serviços principais em suas slices esperadas. Mas identificou:
- scope filho do Kitty em app-interactive.slice com preference none, enquanto o serviço principal está em avoid;
- scopes de Vivaldi e Chromium em app.slice, preference none;
- outros scopes podem surgir conforme o mecanismo de lançamento.

Isso não invalida a fase 08, mas precisa ser tratado em revisão futura de cobertura de scopes. Não presumir que classificar um serviço principal também classifica todos os processos filhos e scopes independentes.

---

## 8. I/O e Dolphin: configuração versus enforcement

Dolphin está incluído em app-interactive.slice. A auditoria confirmou CPUWeight=300, IOWeight=300, cpu.weight=300 e io.weight=300 no cgroup.

Entretanto, o NVMe que contém / e /home estava com scheduler none. BFQ estava disponível mas não ativo; IOCost estava compilado porém não configurado para o dispositivo. Portanto, o peso foi escrito no cgroup, mas a eficácia de distribuição proporcional no NVMe atual não foi demonstrada.

A decisão é manter IOWeight=300 como política portátil para hardware compatível futuro. Não trocar scheduler nem ativar IOCost nesta etapa. Uma investigação futura pode confirmar se os workers KIO que executam transferências estão no cgroup esperado; não assumir que apenas o processo da interface Dolphin representa todo o trabalho.

---

## 9. Diagnósticos históricos que não devem ser interpretados incorretamente

### 9.1 Skwd-wall

Um consumo de 28,2 GiB atribuído a skwd-walld.service foi investigado. A maior parte era file/inactive_file page cache; anon era aproximadamente 7,46 MiB e RSS/PSS do processo cerca de 21/18 MiB. Não era evidência de 28 GiB de heap privado nem de vazamento do processo. Não limitar ou mover o serviço apenas pelo MemoryCurrent agregado.

### 9.2 Terminais e processos filhos

Um terminal é interativo, mas processos iniciados por ele podem herdar o mesmo cgroup. Não tratar automaticamente todos os trabalhos de desenvolvimento como cargas prioritárias protegidas apenas porque foram iniciados em Kitty/Ghostty.

### 9.3 Preferência OOM

ManagedOOMPreference=avoid reduz a preferência de seleção como vítima; não significa imune. Não confundir auto/avoid/omit e não presumir herança recursiva sem validar a unidade efetiva.

---

## 10. Arquitetura Python atual

Em 19/12 foi criada a base Python compartilhada:

- setup_core/cli.py — contrato de modos e parsing;
- setup_core/app.py — fluxo reutilizável de execução;
- setup_core/errors.py — exceções específicas;
- setup_core/process.py — subprocess por vetor, shell=False, captura de saída, timeout e stdin fechado quando apropriado;
- setup_core/privilege.py — broker de elevação;
- setup_core/filesystem.py — snapshots e escrita/restauração segura;
- setup_core/locking.py — locks com fcntl;
- setup_core/logging_config.py — logs e apresentação por modo;
- setup_core/manifest.py — manifestos;
- setup_core/systemd.py — helpers systemctl/oomctl;
- setup_core/transaction.py — plano, journal, commit, rollback e recuperação.

A fundação usa a biblioteca padrão do Python. Não introduzir dependências externas sem necessidade demonstrada.

### 10.1 Contrato CLI

- Sem argumento: --dry-run.
- --dry-run: plano e validações sem alteração de configuração.
- --status: somente leitura; divergências precisam ser reportadas claramente.
- --install: instalação interativa, com apresentação e autenticação Polkit quando aplicável.
- --auto-install: mesma lógica da instalação, mas sem input, credenciais ou saída de progresso na tela; se precisar de privilégio e não houver contexto já autorizado, falhar antes de qualquer efeito.
- --rollback: reverter somente a transação do próprio componente, com snapshots e verificação.

A diferença entre install e auto-install é a interação/apresentação, não o rigor da política. Auto-install nunca deve invocar pkexec. Esse modo permanece no contrato de alguns componentes, mas não é exposto nem despachado pelo runner central.

### 10.2 Transações compartilhadas

O núcleo atual oferece CREATE/KEEP/UPDATE/REMOVE, snapshots anteriores, manifesto PREPARED/COMMITTED/rollback_failed, escrita atômica, validação após ativação, rollback automático e preservação de alterações externas. Não declarar rollback bem-sucedido se não for possível comprovar a restauração.

A limitação importante: FileTransaction opera no contexto de permissões do processo chamador. Não basta chamá-la diretamente para gravar em /etc como usuário comum. Além disso, snapshots de arquivo novo refletem o UID/GID do processo atual; drop-ins de sistema exigem root:root 0644, enquanto drop-ins do user manager devem continuar pertencendo ao usuário.

### 10.3 Migrações de fases para Python

A base de 20/12 registrava as fases 06, 02 e 01 migradas. A evolução posterior migrou também as fases 04 (ZRAM), 05 (sysctl/Udev) e 07 (app slices) para Python. As fases 04/05/07 receberam CI e coletas host somente leitura aprovadas no escopo dos relatórios descritos adiante. Essas migrações preservaram as políticas aplicadas; não houve reinstalação de política durante esses trabalhos.

### 10.4 Runner

src/setup.py é o runner Python e o único orquestrador aprovado. Usa allowlist explícita, estado, locks, logs e fingerprints; não descobre scripts no filesystem. Ao ser chamado manualmente, sem argumentos ou com --install, percorre as etapas registradas em sequência e pede confirmação individual antes de cada uma. A instalação exige stdin e stdout em terminal interativo. Enter/n pula; q interrompe. O runner pode executar scripts Bash ainda não migrados e componentes Python, sempre com argumentos fixos por etapa e sem shell=True.

O registry contém: 01_session_slice.py --install; 02_session_memory_low.py --install; 04_zram_memory_tuning.sh; 05_memory_sysctl.sh install; 06_oomd_tuning.py --install; 07_app_memory_slices.sh --install; e 08_app_policy.py sync --install. O helper 02_session_memory_low_helper.py é suporte fingerprintado da fase 02, não uma fase independente. Para status/dry-run, só são chamadas fases que oferecem o respectivo modo read-only; 04 continua fora desses modos, enquanto 01 agora os implementa em Python. O registro de conclusão não suprime a confirmação em chamadas futuras. Uma fase que falha interrompe a sequência e bloqueia a continuação. As fases 01, 02 e 06 são executadas por implementações Python; as versões Bash antigas das fases 01 e 02 ficam fora do registry (ambas agora são stubs; a 06 segue legado duplicado). A operação dangerous/03_btrfs_swapfile.sh e ferramentas/coletores também ficam fora. O runner não aceita --auto-install nem rollback global; o rollback continua sendo por componente até existir um journal coordenado.

src/setup.sh, src/01_session_slice.sh e src/02_session_memory_low.sh estão como stubs não-executáveis. O coletor de autostart encontrou zero referências no escopo examinado, mas ignorou ~/.config/hypr porque esse caminho é symlink; portanto, a coleta não prova ausência de chamada. O usuário decidiu retirar manualmente o call-site local. A configuração externa não será editada por este projeto nem declarada removida sem confirmação.

08_app_policy.py mantém seu CLI especializado de catálogo e CRUD. O runner invoca exclusivamente sync --install para aplicar o catálogo aprovado.

---

## 11. Evidência de validação Python e host real

Os relatórios 001–004 são evidências anteriores da configuração funcional; os relatórios 005–006 foram produzidos em 20/12/2026 durante o saneamento do runner.

### 11.1 Fase 06 no host

CachyOS, UID1000, Python3.14.10, kernel 7.3.9, systemd262.2. O system manager e o user manager estavam running; oomd active. Os três drop-ins estavam exact. --status e --dry-run retornaram 0 e a topologia app.slice sole monitor / zero user swap monitor foi confirmada.

Uma versão anterior do coletor despejou o ambiente do user manager nos logs por usar show-environment. Isso foi removido do código e o relatório histórico foi redigido em commits posteriores. Não reintroduzir consultas que registrem o ambiente completo.

### 11.2 Base de testes

No relatório 002:
- 21 arquivos Python compilados em memória;
- 32 testes unittest aprovados;
- CLIs help de setup.py e fase06 com exit 0;
- fase06 --status e --dry-run com exit 0;
- sem vazamento do ambiente nos logs.

### 11.3 Runner no host

No relatório 003:
- setup.py --status exit 0;
- setup.py --dry-run exit 0;
- uma única etapa registrada, 06 manual;
- nenhum --install ou --auto-install executado;
- os drop-ins continuaram exact/KEEP;
- nenhuma configuração do sistema foi modificada.

Os coletores e validadores podem atualizar somente logs/locks privados; não devem instalar, corrigir, reiniciar serviços ou executar daemon-reload. O relatório 006 confirma 40 testes e compileall aprovados para o estado do runner anterior à migração da fase 02; não é evidência de que os novos testes da fase 02 tenham passado.

---

## 12. Estado exato da fase 02 — migração Python e validação de recuperação aprovadas

A fase 02 já possui implementação Python e helper privilegiado no branch main. A política funcional anterior continua instalada; a migração não executou --install nem alterou seus valores.

### 12.1 Cinco destinos mantidos

Três drop-ins system-owned:
1. /etc/systemd/system/user.slice.d/30-desktop-memory-low-4g-test.conf — MemoryLow=4G.
2. /etc/systemd/system/user-UID.slice.d/30-desktop-memory-low-4g-test.conf — MemoryLow=4G.
3. /etc/systemd/system/user@UID.service.d/30-desktop-memory-low-4g-test.conf — MemoryLow=4G.

Dois drop-ins user-owned:
4. ~/.config/systemd/user/session.slice.d/30-desktop-memory-low-4g-test.conf — MemoryLow=1G.
5. ~/.config/systemd/user/session-graphical.slice.d/30-desktop-memory-low-4g-test.conf — MemoryLow=1G.

O relatório 004_estado_fase02.txt confirmou os cinco arquivos exact e os valores efetivos 4 GiB/1 GiB. Não renomear arquivos nem alterar conteúdo.

### 12.2 Implementação e journals

- src/02_session_memory_low.py é o processo principal, executado como usuário normal; valida ownership/tipo/permissões dos diretórios HOME/.config/systemd antes de planejar os drop-ins locais.
- src/02_session_memory_low_helper.py é um helper de escopo fixo: recebe somente apply/rollback, deriva UID por PKEXEC_UID e gerencia os três destinos de sistema. Verifica cadeia de diretórios root-owned e não graváveis do próprio helper, ancestrais system/state, journals e locks sem symlink/hardlinks inesperados.
- src/02_session_memory_low.sh é agora um stub não-executável.
- O helper é instalado em /usr/libexec/hypr-setup/02_session_memory_low_helper.py apenas quando algum arquivo system-manager precisa de CREATE. Ele é root:root 0755; um helper root-owned existente com código diferente não é sobrescrito automaticamente.
- O processo principal usa FileTransaction para os dois arquivos locais e coordena a operação em ~/.local/state/hypr-setup/transactions/02_session_memory_low_coordinator.json. O coordenador registra separadamente a conclusão do rollback system/user para permitir retomada após falha parcial.
- O manifesto dos arquivos de usuário fica em ~/.local/state/hypr-setup/transactions/02_session_memory_low_user.json.
- O helper mantém seu próprio journal root-owned em /var/lib/hypr-setup/phase02/<UID>.json. Não grava logs nem manifestos root-owned em ~/.local/state.
- O helper faz systemctl --no-pager daemon-reload somente quando arquivos system-manager mudam; o processo normal recarrega o user manager somente quando os dois arquivos locais mudam.
- O runner usa 02_session_memory_low.py e inclui o helper no fingerprint da fase 02.

O rollback é limitado à propriedade demonstrada pelos journals: arquivos exact preexistentes (herdados do Bash antigo) não são reivindicados nem removidos pelo novo componente. Se não existir coordenador Python, --rollback preserva a política legada preexistente.

### 12.3 Modos

- --dry-run e --status são somente leitura quanto às políticas; podem atualizar logs/locks privados do usuário.
- --status retorna erro se algum arquivo ou valor efetivo divergir.
- --install é interativo e só instala o helper via Polkit quando for necessário criar arquivos system-manager.
- --auto-install nunca chama Polkit e recusa CREATE antes de qualquer escrita; se todos os destinos já estiverem exact, limita-se a validar.
- --rollback reverte somente a transação coordenada própria. Se um manifesto local existir sem o coordenador, aborta por não conseguir provar a ownership do estado; sem ambos os journals, preserva os drop-ins legados.

**Não executar --install neste host.** A política já está instalada e validada; a migração deve ser comprovada sem reinstalação.

### 12.4 Testes presentes e lacunas

Foi adicionado tests/test_phase02.py com cenários de preflight CREATE sem escrita, criação/rollback em diretório temporário, KEEP de arquivos preexistentes, conflito, diretório-pai symlink, preservação de edição externa com journal rollback_failed, recusa de recriação de um alvo removido depois de commit, retomada de rollback coordenado sem repetir a etapa concluída, rejeição de caminho inseguro para o helper root e recusa de auto-install em presença de CREATE. O helper também valida ownership, tipo, permissões e link count de diretórios/journals root-owned. tests/test_runner.py verifica a fase Python, fingerprint do helper e stub Bash.

A primeira execução de validação completa está registrada em log/migration/007_validacao_fase02_python_20261221T002132Z.txt. Foram descobertos 61 testes: 45 passaram e 16 terminaram em erro antes de exercitar o comportamento do helper. Todos os 16 erros tinham a mesma causa no harness: tests/test_phase02.py tratava ROOT_HELPER_MODULE (um objeto ModuleType) como dicionário. A compilação (compileall), o --status e o --dry-run da fase 02 terminaram com exit 0; o resultado global foi FAIL exclusivamente por causa dos erros nos testes.

A referência do harness foi corrigida no commit 459b72177d0c8e6d8f7f5041ebf22d28caa471e3, usando vars(ROOT_HELPER_MODULE) para expor o namespace do módulo aos acessos por chave já existentes nos testes. Essa alteração afeta somente tests/test_phase02.py; não modifica a implementação nem as políticas instaladas.

A revalidação está registrada em log/migration/007_validacao_fase02_python_20261221T003156Z.txt: os 61 testes passaram (unittest exit 0), compileall terminou com exit 0, --status terminou com exit 0 e --dry-run terminou com exit 0. O resultado global foi RESULT=PASS. A suíte inclui 16 testes de helper que antes nem chegavam a executar; agora passaram.

A suíte foi ampliada em tests/test_phase02.py com cinco novos métodos de teste:
- falha do system-manager daemon-reload durante apply, verificando remoção dos drop-ins criados, retry do reload e limpeza do journal;
- falha do system-manager apply após o commit local, verificando rollback coordenado dos dois managers na ordem prevista;
- falha da verificação efetiva após apply, verificando a mesma recuperação coordenada;
- falha do user-manager daemon-reload durante rollback, com persistência do coordenador e retomada após recarregá-lo do disco sem repetir a etapa system-manager já concluída;
- falha da verificação efetiva pós-rollback, com retenção do coordenador e retry sem repetir operações já concluídas;
- inconsistência entre o coordenador e o manifesto local, recusada tanto em --status quanto em --rollback antes de prompt ou helper privilegiado.

A suíte ampliada acrescentou cinco métodos de teste e passou a executar 23 testes focados na fase 02. A execução registrada em 008 confirmou 23/23 testes focados e 66/66 testes na suíte completa. Permanecem lacunas de injeção exaustiva em cada escrita/fsync e estágio interno do helper root-owned, interrupção abrupta em todos os limites de staging/promoção, matriz completa dos códigos de saída do CLI e execução real do caminho Polkit/root em instalação limpa.

### 12.5 Validação de recuperação aprovada

O relatório `log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt` registra a validação final no CachyOS:
- 23 testes específicos de `tests/test_phase02.py`: todos aprovados;
- 66 testes na suíte completa: todos aprovados;
- `compileall`: exit 0;
- `src/02_session_memory_low.py --status`: exit 0; os cinco drop-ins foram classificados como KEEP e os valores efetivos MemoryLow foram confirmados em 4 GiB nos três ancestrais system-manager e 1 GiB nas duas slices da sessão;
- `src/02_session_memory_low.py --dry-run`: exit 0; nenhum arquivo, manifesto, helper ou estado do systemd foi alterado;
- resultado global: `RESULT=PASS`.

A validação não executou `--install`, `--auto-install` ou `--rollback`. O relatório sanitiza HOME e UID. Os tracebacks presentes no log decorrem de falhas injetadas intencionalmente nos testes de recuperação; os casos correspondentes terminaram em `ok` e as duas suítes terminaram em `OK`.

Os cinco novos métodos cobrem falha de `daemon-reload` no system-manager após apply; falha de reload do user-manager durante rollback e retomada do coordenador persistido; falha de verificação efetiva pós-rollback sem repetir etapas concluídas; falha após commit local com rollback coordenado dos dois managers; e divergência entre coordenador e manifesto local recusada em `--status` e `--rollback`. A cobertura exercita a lógica com diretórios temporários, mocks e falhas simuladas. A retomada a partir do coordenador recarregado no teste não equivale a uma interrupção real do processo ou do host.

Permanecem lacunas: injeção exaustiva em cada escrita/fsync e estágio do journal root-owned; interrupção abrupta em todos os limites de staging/promoção do helper; matriz completa de códigos de saída do CLI para divergências; e execução real do caminho Polkit/root numa instalação limpa. Não tentar fechar essas lacunas executando `--install` ou `--rollback` no host atual, cuja política já está instalada.

O NEXT.sh da validação 008 foi removido após sua conclusão. Um novo NEXT.sh está temporariamente presente na raiz para validar a migração da fase 01 somente com testes, compilação, --status e --dry-run. Ele não executa --install nem --rollback e deverá ser removido depois que a validação no host for revisada, antes do commit de encerramento dessa etapa.

## 13. Roadmap histórico da base de 20/12

O plano que acompanhava a primeira síntese era uma fotografia de 20/12 e foi superado pelos passos 010–072. A sequência atual de continuidade está na seção 17 deste diário. Permanecem válidas as decisões de preservar a fase 03 Btrfs em dangerous/, não alterar políticas durante migrações, não incluir fases não aprovadas no runner e não criar rollback global sem journal coordenado.

1. [x] Executar e revisar o relatório 008: 23 testes focados, 66 testes totais, compileall, --status e --dry-run aprovados (RESULT=PASS). Nenhum modo de instalação ou rollback foi executado.
2. [x] Remover NEXT.sh após a validação; não há comandos locais pendentes desta etapa.
3. [ ] Executar NEXT.sh no host para validar a fase 01 por testes, compilação, --status e --dry-run; não executar --install nem --rollback. Depois, migrar 04, 05 e 07 para Python, uma fase por vez, preservando as políticas e validando paridade.
4. Rever integração de 08_app_policy.py com o contrato comum sem quebrar suas funções de catálogo.
5. Revisar scopes de Kitty, Vivaldi, Chromium e outras unidades transitórias, especialmente a diferença de preference entre o serviço Kitty e seu scope filho.
6. Retomar as fases funcionais 09/10 somente após reexaminar o código atual e especificar claramente o que ainda falta; os registros antigos as destinavam a scopes especiais e integração/validação final dos launchers.
7. Manter a fase 03 Btrfs em dangerous/ e fora do runner.
8. Manter no registry somente fases de instalação aprovadas e revisadas. O runner não deve ser chamado no autostart; quando o usuário inicia setup.py manualmente, ele percorre a allowlist em sequência e pede confirmação individual. Não haverá despacho de --auto-install pelo runner.
9. Não introduzir rollback global sem journal coordenado de todas as etapas.
10. Atualizar docs/SPEC.md quando uma decisão normativa mudar e atualizar este único arquivo 001_* quando o estado ou a evidência mudar de forma material. Manter um único documento de status em docs/stats/; o histórico das versões anteriores é preservado pelos commits do Git, não por novos registros incrementais.

---

## 14. Regras permanentes para a próxima instância de IA

1. Ler este documento inteiro, depois docs/SPEC.md e docs/README-python-setup.md.
2. Inspecionar o checkout atual de src/, setup_core/, tests/, data/, tools/ e log/ antes de editar.
3. Não pedir novamente dados já documentados.
4. Preservar as políticas instaladas; não reinstalar fases só por conversão de linguagem.
5. Não alterar MemoryLow, OOMD, zram, sysctl, CPUWeight, IOWeight ou catálogo sem necessidade demonstrada e autorização.
6. Manter IOWeight=300 mesmo que o NVMe atual não demonstre enforcement proporcional.
7. Não usar shell=True em Python; subprocess sempre com vetor de argumentos, timeout e captura.
8. Incluir --no-pager em todas as chamadas systemctl.
9. Não despejar ambiente de sessão em logs.
10. Não sobrescrever configurações desconhecidas, vendor-owned ou modificadas externamente.
11. Não chamar Polkit em auto-install.
12. Não executar dangerous/03_btrfs_swapfile.sh automaticamente.
13. Não modificar desnecessariamente a árvore Lua concluída.
14. Preferir Python e biblioteca padrão para nova lógica de instalação e estado.
15. Manter logs, manifestos e locks sob ~/.local/state/hypr-setup, com ownership do usuário.
16. Atualizar SPEC.md quando a especificação mudar e atualizar este único documento de status quando houver mudança material no estado/evidência. Não criar uma sequência de registros incrementais por padrão.
17. O runner central nunca deve ser chamado pelo autostart; quando o usuário inicia src/setup.py manualmente, com ou sem --install, ele apresenta a sequência de fases e pede confirmação individual em terminal interativo.
18. A configuração externa de autostart não é editada pelo repositório. O usuário assumiu a remoção manual da chamada local; não afirmar que ela foi removida sem confirmação. O relatório do coletor ignorou ~/.config/hypr por ser symlink e não prova ausência de referência.

---



## 15. Resumo executivo atualizado

**Política funcional preservada:** MemoryLow 4 GiB nos ancestrais do user manager, 1 GiB em session.slice/session-graphical.slice e app-graphical/app-interactive; app.slice 2 GiB; session.slice MemorySwapMax=0 e CPUWeight=500; app-interactive CPUWeight=300/IOWeight=300; OOMD agregado em app.slice com 60%/10s; ZRAM min(ram/2,8192), lzo-rle, prioridade 100, discard=pages; sete sysctls.

**Fases migradas:** 01, 02, 04, 05, 06 e 07 têm implementações Python. Fases 04/05/07 receberam CI e coletas host somente leitura PASS no escopo dos relatórios. Fase 03 Btrfs permanece fora do runner.

**Catálogo:** dez aplicações e três grupos em data/app-policy.toml. Kando permanece interactive; Noctalia/Quickshell permanecem session_graphical. Scopes de Dolphin/KIO, Ghostty, Kitty, Vivaldi e Firefox ainda exigem revisão orientada por evidência.

**Fase 08:** catálogo/CLI preservados; integração identity-v3, legado estrito, reancoragem KEEP, gate Kando e preflight pending estão no código do HEAD. O núcleo identity-v3 foi aprovado isoladamente, mas a integração mais recente não passou na CI e não foi validada no host.

**Próxima etapa:** corrigir import os ausente em tests/test_phase08.py, obter CI PASS em Python 3.12/3.14, auditar estaticamente o caminho de sincronização e preparar somente status/dry-run sanitizados no host. Não executar install/rollback.

---

## 16. Cronologia consolidada dos registros 002–072

Esta seção integra a sequência de todos os registros separados. A ordem é preservada; tentativas que falharam também são registradas para explicar a evolução. Diferencie código, testes locais/mock, CI e validação host.

### 16.1 Registros 002–014: governança, fase 01 e ZRAM

- **002 — política de status incremental (20/12):** estabeleceu arquivos numerados por passo e leitura sequencial; esta consolidação altera essa política e volta a um diário único mais completo.
- **003 — auditoria da árvore/documentação (21/12):** confirmou PROJETO como alias para setup, corrigiu referências e registrou que o coletor não examinou ~/.config/hypr por ser symlink; ausência de autostart local não comprovada.
- **004 — coletor fase 01 e separação log/info (21/12):** centralizou coleta sanitizada em tools/info, separou log/info de log/migration e integrou NEXT.sh temporariamente como wrapper de coleta.
- **005 — correção índice stats (21/12):** corrigiu link ausente do registro 004.
- **006 — diagnóstico user.control (21/12):** iniciou análise sanitizada das origens de DropInPaths de session.slice.
- **007 — correção coletor user.control (21/12):** ampliou classificação das origens user.control sem revelar caminhos/conteúdo.
- **008 — correção contagem user.control (21/12):** corrigiu a contagem intermediária para duas raízes reconhecidas, não três.
- **009 — fechamento fase 01/auditoria fase 04 (21/12):** relatório 003 encontrou seis DropInPaths fora de user.control e zero dentro no instante consultado; nenhum override foi removido. Auditoria fase 04 encontrou riscos no estado privado/helper privilegiado.
- **010 — migração fase 04 Python/ZRAM (21/12):** implementou Python e helper root restrito/transacional, preservando a política.
- **011 — CI fase 04 (21/12):** workflow 50729445891 aprovou compileall e 100 testes.
- **012 — preparação host fase 04 (21/12):** coletor sanitizado e NEXT.sh somente leitura para testes, status e dry-run.
- **013 — CI coletor 006 (21/12):** workflow 509199514 aprovou 106 testes, compileall e Bash.
- **014 — fechamento fase 04/auditoria fase 05 (21/12):** duas coletas host fase 04 passaram com 41 fontes e 106 testes; status/dry-run PASS. NEXT.sh removido. Auditoria fase 05 preservou sete sysctls e vm.vfs_cache_pressure=50 fora do escopo.

### 16.2 Registros 015–031: fase 05 e journal legado

- **015 — migração fase 05 Python (21/12):** sysctl/Udev em Python, helper root fixo/autenticado, journal por identidade e restauração runtime condicional.
- **016 — primeira CI fase 05 (21/12):** compileall passou, nove testes falharam por parser e asserção de comentário; correção preparada.
- **017 — CI fase 05 aprovada (21/12):** workflow 50738595416 aprovou 121 testes.
- **018 — preparação host fase 05 (21/12):** coletor 007 e NEXT.sh read-only.
- **019 — correção NEXT.sh (21/12):** quoting corrigido e bash -n incluído na CI.
- **020 — CI syntax/NEXT (21/12):** bash -n, compileall e 128 testes aprovados.
- **021 — diagnóstico falha host (21/12):** relatório host com 46 fontes compiladas, mas 128 testes e status/dry-run falharam; nenhuma política foi alterada.
- **022 — CI coletor diagnóstico (21/12):** workflow 50921551198 aprovou 134 testes.
- **023 — correção NameError/guard symlink (21/12):** corrigiu gravação do relatório e adicionou regressão.
- **024 — CI correção coletor 008 (21/12):** workflow 50924272791 aprovou 138 testes.
- **025 — diagnóstico formato journal root (21/12):** identificou journal Bash FORMAT=2 enquanto parser Python esperava JSON.
- **026 — correção escapes coletor 008 (21/12):** corrigiu escapes/newlines e fixtures.
- **027 — CI diagnóstico journal (21/12):** workflow 50926540226 aprovou 143 testes.
- **028 — compatibilidade journal legado fase 05 (21/12):** leitura FORMAT=2 estrita; status/dry-run/install no-op só quando exato; rollback legado bloqueado sem inode; sem conversão.
- **029 — correção testes compatibilidade journal (21/12):** corrigiu import logging e fixtures; produção/política não alteradas.
- **030 — CI compatibilidade journal (21/12):** workflow 50928730271 aprovou 153 testes.
- **031 — fechamento host fase 05/auditoria fase 07 (21/12):** coleta final fase 05, 23:56:44 UTC, 153 testes e status/dry-run PASS; coleta anterior tinha 14 erros. Auditoria fase 07 encontrou manifesto content-only, rollback vulnerável à substituição e side effects em leitura.

### 16.3 Registros 032–054: coletor 009, fase 07 e identidade

- **032 — CI coletor 009 fase 07 (22/12):** aprovação inicial com 172 testes.
- **033 — correção ambiente systemd (22/12):** passou XDG_RUNTIME_DIR e barramento D-Bus mínimos ao coletor.
- **034 — CI e preparação host fase 07 (22/12):** workflow 50938440608 aprovou 173 testes.
- **035 — diagnóstico host fase 07 (22/12):** preflight/runtime PASS, mas 173 testes falharam no Python do host; três drop-ins exact; journal FORMAT=2 sem inode; override Kando ausente. Coletor passou a identificar classes de teste sem tracebacks sensíveis.
- **036 — correção escapes diagnóstico coletor (22/12):** corrigiu regex e fixtures.
- **037 — CI diagnóstico coletor (22/12):** workflow 50941895734 aprovou 176 testes.
- **038 — diagnóstico Python 3.14/fase 01 (22/12):** quatro falhas de testes no host; política, drops, runtime, OOMD e cgroups passaram; CI ampliada para Python 3.12/3.14.
- **039 — correção regex (22/12):** corrigiu escapes duplicados.
- **040 — matriz Python 3.12/3.14 (22/12):** workflow 50943498883 aprovou 176 testes nos dois ambientes.
- **041 — CI documentação/preparação host (22/12):** documentação e matriz aprovadas; coleta final preparada.
- **042 — fixtures umask restritivo (22/12):** modos dos fixtures passaram a ser explícitos sob ummask 077.
- **043 — CI restritiva (22/12):** workflow 50945429959 aprovou 176 testes sob ummask 077 em Python 3.12/3.14.
- **044 — validação host fase 07 (22/12):** relatório com 176 testes PASS, três drop-ins exact, Kando interactive, runtime/OOMD/cgroups PASS; sem install/rollback/reload.
- **045 — transação CREATE/KEEP por identidade (22/12):** iniciou IdentityFileTransaction, journal device/inode, hard-link no-replace e rollback identity-safe.
- **046 — endurecimento identidade (22/12):** verificou payload COMMITTED e modo efetivo dos diretórios.
- **047 — manifesto/hardlinks (22/12):** leitura no-follow, link count e detecção de hardlinks externos.
- **048 — correção KEEP (22/12):** substituiu FileSnapshot por ObjectIdentity no teste.
- **049 — activation_pending (22/12):** persistiu ativação systemd pendente para retry no rollback.
- **050 — inferência de ativação (22/12):** derivou activation_required dos callbacks.
- **051 — migração fase 07 Python (22/12):** IdentityFileTransaction CREATE/KEEP, manifesto identity-aware, legado FORMAT=2 estrito, rollback legado recusado e status/dry-run sem escrita privada.
- **052 — coletor fase 07 Python (22/12):** atualizou status/dry-run e snapshots antes/depois.
- **053 — CI fase 07 (22/12):** workflow 50966482678 aprovou 209 testes em Python 3.12 e 209 em Python 3.14.
- **054 — fechamento host fase 07/auditoria fase 08 (22/12):** relatório host 007 às 03:54:53 UTC: 54 fontes, 209 testes PASS, status/dry-run e snapshots inalterados, três drop-ins exact, journal legado válido, OOMD/cgroups PASS; sem install/rollback. Auditoria fase 08 abriu requisitos transacionais/identity-safe.

### 16.4 Registros 055–072: fase 08 e transactor identity-v3

- **055 — suíte inicial fase 08:** testes TOML, grupos, unidades, precedência, geração, pending apps, traversal, symlink e Kando legado.
- **056 — correção fixtures prefixo:** padrões de teste passaram a incluir o sufixo .service.
- **057 — CI inicial fase 08:** workflow 50970112841 aprovou 228 testes em Python 3.12/3.14.
- **058 — modos read-only sem estado:** flock compartilhado/exclusivo no diretório catálogo; sem state/lock persistente em status/dry-run/validate.
- **059 — correção import patch:** corrigiu harness por import unittest.mock.patch ausente; sem alteração de produção.
- **060 — CI read-only:** workflow 50972022290 aprovou 232 testes em Python 3.12/3.14.
- **061 — decisão arquitetural:** especificou IdentityMutationTransaction separada para CREATE/KEEP/UPDATE/REMOVE, dirfd/no-follow, stage/backup, journal, recovery e legado estrito.
- **062 — primitivas fd-relative:** DirectoryChain, captura de identidade, staging, hard-link no-replace e renameat2 exchange/no-replace; 14 testes.
- **063 — fixture umask:** modo 0644 explicitado sob ummask 077.
- **064 — restauração módulo na árvore Git:** corrigiu omissão de identity_mutation.py que gerou ModuleNotFoundError.
- **065 — CI primitivas:** workflow 50975055713 aprovou 246 testes em Python 3.12/3.14.
- **066 — primeiro transactor:** journal v1 CREATE/KEEP/UPDATE/REMOVE, rollback/recovery e callbacks; 34 testes locais em harness de primitivas substituídas.
- **067 — ciclo diretórios:** journal v2 com stages ocultos, identidade persistida, promoção no-replace, rollback apenas dos diretórios criados/vazios; 47 testes locais e workflow 50989733333 aprovado.
- **068 — rotação gerações:** journal v3 generation_id/previous_generation, handoff, cleanup identity-safe de backups após novo COMMITTED, recovery idempotente, 53 testes; um rollback point ativo.
- **069 — CI handoff v3:** workflow 50990943808 aprovado em Python 3.12/3.14, compileall, Bash e suíte completa.
- **070 — integração fase 08:** drop-ins e manifesto no mesmo transactor identity-v3; journal identity-transaction.json; legado apenas no-op exato e rollback legado recusado; CI pendente.
- **071 — reancoragem KEEP:** após rollback, reancora objetos anteriores usando before-identities; exclui CREATE e Kando externo; KEEP-only rollback é no-op.
- **072 — gate Kando:** remove override legado somente com caminho/payload exatos e regra substituta no TOML; aplica gate a dry-run/install e preflight de apps pendentes antes de criar state.

---

## 17. Estado atual e plano de continuidade

### 17.1 CI da correção do harness da fase 08

Commit validado: 94cedd533ed2bcd5307ec0c82933630c42bdd0e8. Workflow #80 (51144945374) passou nos dois jobs. Python 3.12 executou 307 testes em 0.993 s; Python 3.14 executou 307 testes em 1.780 s. Em ambos passaram a verificação de sintaxe do NEXT.sh quando presente, sintaxe Bash da fase 07, compileall e a suíte completa com umask restritivo. A falha anterior do workflow #79, causada pelo import os ausente no harness, está resolvida pela entrada 1.58. A fase 08 está aprovada na CI, mas ainda não houve coleta/validação no host.

The correction was committed as d9a06cb8331f6c9aad1561abc965fcf6fa85e398. GitHub Actions workflow #82 (51147113070) passed both jobs: Python 3.12 ran 308 tests in 1.454 s and Python 3.14 ran 308 tests in 1.044 s. The regression for an identical-content replacement of manifest.json passed in both environments; NEXT syntax validation when present, phase-07 Bash syntax, and compileall also passed. The documentation-only commit 4971332f4a8be01ac088666575371200e2e36702 also passed workflow #83 (51147525524): 308 tests in Python 3.12 and 308 in Python 3.14.

### 17.2 Salvaguardas

- Sync novo usa IdentityMutationTransaction, journal identity-transaction.json e marcador transaction_kind=identity-mutation-v3.
- Manifesto e drop-ins participam da mesma transação; last-transaction.json é somente leitura para compatibilidade legada.
- Arquivo preexistente sem identidade no journal nunca é adotado pelo conteúdo.
- Legacy content-only só permite install no-op quando tudo é exato; drift bloqueia e rollback legado é recusado.
- Status/dry-run/validate usam flock no diretório existente e não criam state/lock persistente em leitura.
- Rollback persiste a geração KEEP-alvo no journal antes de reverter objetos; recovery promove a âncora após a restauração identity-safe. CREATE e Kando externo ficam excluídos.
- Override Kando só é removível se caminho/payload históricos são exatos e o catálogo gera a regra substituta. Se ausente, não é criado.
- Pending apps em grupos não padrão sem unidade mapeada bloqueiam install antes de criar state.

### 17.3 Próximas etapas

1. Auditar setup/src/08_app_policy.py: helpers Path-based, _ensure_private_state_directory, ancestry/TOCTOU, manifesto-journal consistency, callbacks, recovery/cleanup e preservação de objetos externos.
2. Acrescentar testes isolados para qualquer lacuna confirmada, sem alterar a política do catálogo nem adotar arquivos preexistentes.
3. Preparar coletor host sanitizado que execute apenas sync --status e sync --dry-run, capturando snapshots antes/depois.
4. Revisar o relatório antes de discutir qualquer install. sync --install e sync --rollback não devem ser usados para testar.

### 17.4 Ações proibidas

Não rodar sync --install ou sync --rollback; não chamar Polkit/pkexec/sudo; não executar daemon-reload, set-property, Udev trigger, sysctl --system ou manipular zram; não alterar TOML para forçar teste Kando; não alterar políticas; não criar NEXT.sh enquanto não houver coletor read-only revisado.

---

## 18. Manutenção do diário único

- docs/stats deve conter somente este arquivo 001.
- Toda mudança material recebe entrada datada neste mesmo arquivo, com branch/HEAD, objetivo, alterações, testes, CI, evidência host, falhas, limitações, estado e próximo passo.
- Não criar novos arquivos stats 002, 003 ou seguintes.
- Não apagar fatos antigos; acrescentar entradas posteriores que expliquem mudanças.
- O histórico Git preserva versões anteriores e commits dos registros removidos 002–072.
- Atualizar SPEC no mesmo commit quando a mudança for normativa.
- Distinguir teste local/mock, CI, coleta host e instalação real.

**Fim da consolidação integral — 22/12/2026.**

---

## 1.58 — Correção do harness de testes da fase 08 (22/12/2026)

- **Base:** branch `main`, parent HEAD `ee06789086fbb8f3544897cfab820ace65d50436`.
- **Evidência anterior:** GitHub Actions workflow #79 (`51132829011`) executou 307 testes em Python 3.12 e 3.14; ambos os jobs falharam com dois erros `NameError: name 'os' is not defined` nos testes de migração do manifesto legado. Compilação Python e sintaxe Bash passaram.
- **Correção:** adicionado somente `import os` ao bloco de imports de `tests/test_phase08.py`, necessário aos dois usos existentes de `os.chmod()`. Nenhum teste, fixture ou código de produção foi reescrito.
- **Documentação:** `docs/README-python-setup.md` e o estado/plano de continuidade desta consolidação distinguem a CI anterior reprovada da matriz acionada pela correção, ainda pendente neste registro.
- **Escopo:** `src/`, `data/` e `docs/SPEC.md` não foram alterados; não houve instalação, rollback, Polkit, sudo, daemon-reload, coleta ou execução no host. `NEXT.sh` permanece ausente.
- **Validação:** a suíte completa não foi executada neste ambiente de desenvolvimento; a validação automatizada definitiva será a matriz GitHub Actions Python 3.12/3.14 acionada pelo commit. Não declarar a fase 08 aprovada antes dos dois resultados PASS.
- **Próximo passo:** verificar a nova execução da CI; somente após ambos os jobs passarem, prosseguir com a auditoria estática dos helpers path-based e preparar a coleta host sanitizada de `sync --status`/ `sync --dry-run`. `sync --install` e `sync --rollback` continuam proibidos como testes.


---

## 1.59 — CI da correção do harness da fase 08 aprovada (22/12/2026)

- **Commit validado:** `94cedd533ed2bcd5307ec0c82933630c42bdd0e8`, branch `main`.
- **GitHub Actions:** workflow #80 (`51144945374`) concluído com sucesso nos dois jobs.
- **Python 3.12:** 307 testes aprovados (0.993 s); `NEXT.sh` syntax check quando presente, `bash -n` da fase 07 e `compileall` também passaram.
- **Python 3.14:** 307 testes aprovados (1.780 s); as mesmas verificações passaram.
- **Resultado:** a falha do workflow #79 foi isolada ao import `os` ausente no harness e está corrigida. A fase 08 possui aprovação automatizada nos dois ambientes.
- **Limite da evidência:** CI não valida o estado real do CachyOS. Nenhuma coleta host, instalação, rollback, chamada Polkit, reload ou alteração de configuração foi realizada; `NEXT.sh` continua ausente.
- **Próximo passo:** auditoria estática dos helpers path-based, ancestry/TOCTOU, consistência manifesto/journal, callbacks e recuperação da fase 08. Depois, preparar somente a coleta host sanitizada de `sync --status` e `sync --dry-run`, com snapshots antes/depois.

## 1.60 — Auditoria estática: identidade do manifesto no status (22/12/2026)

- **Base:** branch `main`, HEAD `881f6f78c306c12b4429d38ae8aaef6c492ac64b`.
- **Achado:** `_assert_identity_manifest_consistency()` validava o tipo do manifesto, a geração e o conjunto de caminhos, mas não comparava o objeto atual `manifest.json` com a identidade registrada no journal identity-v3.
- **Impacto:** uma substituição do manifesto por outro inode com bytes, tamanho e modo idênticos podia passar pela verificação `sync --status`, que reportaria os drop-ins como `EXACT`. Os caminhos de dry-run/install já faziam a checagem de identidade posteriormente em `_requests_for_identity_sync()`; a lacuna era específica ao gate compartilhado de consistência antes do retorno antecipado do status.
- **Correção:** o gate agora abre o diretório do estado com `DirectoryChain`, captura `manifest.json` por `capture_object_at()` e exige igualdade com a identidade efetiva do manifesto no journal. Substituições de inode, symlinks e hardlinks não reconhecidos falham fechadas.
- **Regressão:** novo teste instala uma geração temporária, substitui o manifesto por um novo inode com conteúdo e modo idênticos e exige que `sync --status` recuse o estado.
- **Validação:** commit de código/teste/documentação preparado para CI; resultado da matriz ainda pendente neste registro. Nenhum comando foi executado no host, nenhum install/rollback, systemctl, Polkit ou alteração de política ocorreu. `NEXT.sh` continua ausente; `SPEC.md` não foi alterada porque a correção reforça o contrato já estabelecido.
- **Próximo passo:** verificar CI Python 3.12/3.14; concluir a auditoria de callbacks/recuperação e helpers path-based antes de preparar o coletor host estritamente read-only de `sync --status` e `sync --dry-run`.

## 1.61 — CI da verificação de identidade do manifesto aprovada (22/12/2026)

- **Commit:** `d9a06cb8331f6c9aad1561abc965fcf6fa85e398`, branch `main`.
- **Workflow:** GitHub Actions #82 (`51147113070`) concluído com sucesso nos dois jobs.
- **Python 3.12:** 308 testes aprovados em 1.454 s.
- **Python 3.14:** 308 testes aprovados em 1.044 s.
- **Regressão específica:** `test_status_detects_replaced_manifest_inode_even_with_same_bytes` passou nas duas versões; substituição por inode novo com conteúdo idêntico agora é recusada pelo `sync --status`.
- **Demais verificações:** validação de sintaxe do `NEXT.sh` quando presente, sintaxe Bash da fase 07 e `compileall` passaram em ambos os jobs.
- **Limite:** aprovação é de CI em fixtures temporárias; a fase 08 continua sem coleta/validação host. Nenhum install/rollback, systemctl, Polkit ou alteração de política foi executado. `NEXT.sh` continua ausente e `SPEC.md` permanece inalterada.
- **Próximo passo:** concluir a auditoria estática de callbacks, recuperação e caminhos auxiliares antes de preparar o coletor host somente leitura para `sync --status` e `sync --dry-run`.

## 1.62 — Reancoragem KEEP recuperável após interrupção do rollback (22/12/2026)

- **Base:** branch `main`, HEAD `4971332f4a8be01ac088666575371200e2e36702`.
- **Achado:** `run_rollback()` restaurava os objetos por identidade e só depois iniciava uma segunda transação para criar o journal KEEP. Uma interrupção entre `transaction.rollback()` e `transaction.apply(restored_state)` podia deixar o manifesto identity-v3 sem journal ativo; os arquivos restaurados eram preservados, mas a recuperação automática ficava incompleta.
- **Correção:** `IdentityMutationTransaction.rollback()` aceita agora requests de reancoragem KEEP derivados exclusivamente das identidades `before` de operações KEEP/UPDATE/REMOVE registradas no journal. Antes de qualquer reversão, persiste a geração KEEP como alvo `previous_generation` e marca o journal corrente como `rollback_failed`. Após restaurar e validar os objetos, promove esse alvo como journal ativo; se o processo for interrompido, `recover()` repete a reversão de modo idempotente e conclui a promoção.
- **Integração e teste:** `run_rollback()` entrega o alvo KEEP ao transactor, sem abrir uma segunda transação depois da remoção do journal antigo. Novo teste de integração interrompe a promoção depois que os arquivos já foram restaurados e confirma que a chamada seguinte de rollback/recovery termina com journal KEEP válido.
- **Especificação:** seção 8.13 e revisão 1.58 atualizadas para tornar explícita a persistência prévia e a recuperação da intenção de reancoragem.
- **Validação:** GitHub Actions workflow #84 (`51148893380`) aprovado: 309 testes em Python 3.12 e 309 em Python 3.14, incluindo a regressão de interrupção e recuperação da âncora KEEP. Testes usam somente fixtures temporárias; nenhum estado host foi acessado ou alterado. Não executar install/rollback no CachyOS; `NEXT.sh` permanece ausente.
- **Próximo passo:** aprovar CI Python 3.12/3.14; retomar a auditoria de helpers path-based e ancestry privada antes de preparar o coletor somente leitura.

## 1.63 — CI da reancoragem KEEP recuperável aprovada (22/12/2026)

- **Commit validado:** `963078ea1c2249a33478dbd1d62ee01dd0e4f2df`, branch `main`.
- **Workflow:** GitHub Actions #84 (`51148893380`) concluído com sucesso nos dois jobs.
- **Python 3.12:** 309 testes aprovados em 2.017 s.
- **Python 3.14:** 309 testes aprovados em 1.596 s.
- **Regressão específica:** `test_interrupted_rollback_recovers_the_persisted_keep_anchor` passou nas duas versões; a interrupção simulada após a restauração e antes da promoção do journal KEEP foi recuperada pela execução seguinte.
- **Demais verificações:** validação de sintaxe do `NEXT.sh` quando presente, sintaxe Bash da fase 07 e `compileall` passaram em ambos os jobs.
- **Limite:** CI usa fixtures temporárias e não representa validação do CachyOS. Nenhum install/rollback, systemctl, Polkit ou alteração de política foi executado. `NEXT.sh` continua ausente.
- **Próximo passo:** concluir a auditoria de helpers path-based e ancestry privada antes de preparar o coletor host somente leitura para `sync --status` e `sync --dry-run`.

## 1.64 — Auditoria estática final e coletor read-only da fase 08 (22/12/2026)

- **Base:** branch `main`, HEAD `8006d1d29848ef8a3a625a5b5d2f17170fdb91e9`.
- **CI de referência:** o commit documental anterior passou no workflow #85 (`51149647252`), com 309 testes em Python 3.12 e 309 em Python 3.14.
- **Auditoria:** confirmadas e corrigidas nas entradas 1.60/1.62 as duas lacunas ativas: identidade do objeto manifesto no status e durabilidade recuperável da reancoragem KEEP. Os fluxos identity-v3 de sync/rollback operam por transação fd-relative; `restore_transaction()` não possui call-site e os helpers path-based `atomic_write()`/`catalogue_backup()` são usados pelo CRUD explícito do catálogo, fora dos modos sync de leitura e do rollback identity-v3. `_ensure_private_state_directory(create=True)` é chamado somente por install; status/dry-run não criam state.
- **Coletor:** adicionado `tools/info/010_auditar_fase08_readonly.py`, com testes próprios, para compilar em memória, executar unittest completo e invocar somente `sync --status`/ `sync --dry-run`. Verifica ancestry privada, metadados do estado e snapshots antes/depois do catálogo, journal, manifesto, diretórios e drop-ins. Saída bruta é descartada; relatório contém apenas estados e identificadores allowlisted.
- **Salvaguardas:** usuário normal obrigatório, stdin fechado, shell desativado, ambiente mínimo; nenhum install/rollback, systemctl, daemon-reload, Polkit, sudo ou runner central. O dry-run pode imprimir conteúdo gerado, mas essa saída fica somente em memória e não entra no relatório.
- **Especificação:** seção 8.15 e revisão 1.59 registram o contrato do coletor. `NEXT.sh` permanece ausente até a CI do coletor e a revisão final.
- **Validação:** GitHub Actions workflow #86 (`51150931196`) passou nos dois jobs: 319 testes em Python 3.12 e 319 em Python 3.14. Coleta host ainda não foi executada.
- **Próximo passo:** aprovar matriz Python 3.12/3.14; somente depois criar `NEXT.sh` como último commit e solicitar uma execução host estritamente read-only.

## 1.65 — CI do coletor read-only da fase 08 aprovada (22/12/2026)

- **Commit validado:** `05db23ab16e220098389d1059fca71205b2ee1e2`, branch `main`.
- **Workflow:** GitHub Actions #86 (`51150931196`) concluído com sucesso nos dois jobs.
- **Python 3.12:** 319 testes aprovados em 1.802 s.
- **Python 3.14:** 319 testes aprovados em 1.932 s.
- **Testes do coletor:** comandos limitados a status/dry-run, isolamento do ambiente, validação de ancestry, metadados do estado privado, snapshots e sanitização do relatório.
- **Demais verificações:** compileall, sintaxe Bash da fase 07 e validação de sintaxe do `NEXT.sh` quando presente passaram.
- **Limite:** o coletor ainda não foi executado no CachyOS. Nenhum install/rollback, systemctl, Polkit ou sudo foi chamado. `NEXT.sh` continua ausente.
- **Próximo passo:** após a CI documental, criar `NEXT.sh` como último commit e solicitar a execução da coleta somente leitura.

## 1.66 — Preparar a coleta host read-only da fase 08 (22/12/2026)

- **Base documental:** commit `39bfe750bbf884043c71dca53d5358dd4d50fd8f`; workflow #87 (`51151588909`) passou com 319 testes em Python 3.12 e 319 em Python 3.14.
- **Coletor aprovado:** `setup/tools/info/010_auditar_fase08_readonly.py`, CI #86 aprovada (319 testes em cada versão).
- **Último commit antes da execução:** inclui o `NEXT.sh` da raiz, com modo executável. O script muda para `setup/` e chama somente `python3 tools/info/010_auditar_fase08_readonly.py`.
- **Execução solicitada:** no diretório raiz do repositório, como usuário normal, executar `./NEXT.sh`. O coletor compila fontes em memória, executa unittest e chama apenas `08_app_policy.py sync --status` e `sync --dry-run`; cria relatório sanitizado em `setup/log/info/`.
- **Limites:** não executa install/rollback, systemctl, daemon-reload, Polkit, sudo ou o runner central. A coleta ainda não ocorreu. Nenhum dado do host foi presumido.
- **Protocolo:** este é o último commit antes de solicitar a execução. Não haverá commits posteriores enquanto o resultado da coleta estiver pendente.

## 1.67 — Primeira coleta host da fase 08 bloqueada pelo diretório privado (22/12/2026)

- **Execução:** relatório `log/info/010_fase08_auditoria_somente_leitura_20261222T195741_327622Z.txt`, commit do relatório `5aab3e32d89583c3e3d630e20b16f30fc29324d3`, filho direto do commit de handoff `3a9cfbc332b587614ec2a4e47e8ba24138c4ee66`.
- **Código e testes:** 61 fontes Python compiladas, zero falhas de compilação, 319 testes PASS no Python 3.14.10.
- **Preflight host:** ancestry privada PASS; diretório `~/.local/state/hypr-setup/app-policy` classificado como `UNSAFE_METADATA`. O contrato do código de produção exige owner do usuário atual e modo exato 0700. A evidência atual não distingue qual dos dois atributos divergiu.
- **Comandos:** `sync --status` e `sync --dry-run` não foram invocados porque o coletor os bloqueou no preflight; o relatório inicial os classificou como ERROR, o que foi identificado como deficiência de diagnóstico, não falha dos comandos.
- **Snapshot e segurança:** snapshots antes/depois PASS; nenhum arquivo de configuração persistente foi alterado, nenhum daemon foi recarregado, nenhum install/rollback, Polkit ou sudo foi executado.
- **Correção de diagnóstico preparada:** coletor separa classes sanitizadas de owner e modo, registra `NOT_RUN` quando o subprocesso não iniciou e inclui testes para owner divergente, modo divergente e ambos. Nenhuma permissão/ownership do host é alterada.
- **Protocolo:** `NEXT.sh` é removido neste commit preparatório. Após CI, o último commit antes da nova coleta adicionará novamente o entrypoint. Não instalar nem executar rollback.
- **Próximo passo:** aprovar CI Python 3.12/3.14; depois executar o coletor atualizado para identificar a divergência de metadados.

