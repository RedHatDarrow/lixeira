# Síntese consolidada do projeto — Omarchy 4.6 → CachyOS + Hyprland

**Consolidação:** 20/12/2026  
**Período dos registros:** 05/12/2026–19/12/2026  
**Repositório:** RedHatDarrow/lixeira  
**Projeto:** setup/  
**Branch de referência:** main

Este documento consolida, para fins de continuidade, o conteúdo relevante dos 23 registros incrementais consultados durante a organização do projeto. A pasta docs/stats/ contém intencionalmente somente este arquivo. Os registros individuais originais e a antiga subpasta old/ não fazem parte da árvore atual; quando for necessária auditoria literal da evolução, consulte o histórico de commits do Git. Esta síntese é a referência única de retomada do estado do projeto.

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

### 6.3 UID 60578

O dump global do oomd ainda mostrou caminhos sob user-60578, mas a coleta de 19/12 não encontrou usuário local, unidade carregada, cgroup real ou sessão loginctl para esse UID. São referências órfãs fora da árvore do UID 1000. Não reiniciar oomd nem alterar políticas para limpar essa listagem sem novas evidências.

---

## 7. Catálogo central e fase 08

A fase 08 está instalada e funcional. A fonte da verdade é data/app-policy.toml; a ferramenta especializada é src/08_app_policy.py.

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

src/06_oomd_tuning.py foi a primeira etapa legada migrada para Python; src/02_session_memory_low.py foi a segunda. A fase 02 mantém os cinco drop-ins e os valores MemoryLow aprovados; os testes ampliados e a validação somente leitura no host foram aprovados no relatório 008. A fase 01 foi agora migrada para src/01_session_slice.py: mantém o drop-in e os valores MemorySwapMax=0 e CPUWeight=500, usa FileTransaction e verifica os valores efetivos no systemd e em memory.swap.max/cpu.weight. Foram preparados 12 testes específicos. A validação no host ainda está pendente; NEXT.sh executa somente testes, compilação, --status e --dry-run. Nenhuma instalação ou reversão de política foi executada para esta migração.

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

## 13. Roadmap depois da fase 02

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

## 15. Resumo executivo de continuidade

**Concluído e aplicado:** fases 01, 02, 04, 05, 06, 07 e 08, conforme as evidências funcionais de 09–12/12 e revalidação da fase06 em 19/12. Hierarquia MemoryLow 4G/1G; zram 8G lzo-rle; sysctl aprovado; OOMD agregado em app.slice 60%/10s; app-interactive com pesos 300; catálogo de 10 apps/3 grupos e 9 drop-ins; Rofi e Kando integrados; políticas principais auditadas.

**Fundação Python:** setup_core, fases 06, 02 e 01 Python, setup.py e testes criados. A fase 01 possui implementação transacional e testes específicos, mas aguarda validação somente leitura no host; nenhuma política foi reinstalada. Em 19/12, 32 testes passaram na base inicial. Em 20/12, o runner foi corrigido para que uma chamada manual sem argumentos ou com --install execute a sequência de fases registrada com confirmação individual; ele não deve ser chamado no autostart. O relatório 006 confirmou 40 testes e compileall aprovados antes da migração da fase 02. A fase 02 foi migrada com um helper privilegiado restrito e journals separados para user/system managers; o antigo script Bash é stub. O registry contém a fase 01 em Python, a fase 02 em Python, as fases 04/05/07 ainda em Bash, a fase 06 em Python e o sync 08. A fase perigosa 03, as ferramentas e a antiga implementação Bash da fase 06 permanecem fora do registry. A primeira execução encontrou 16 erros no acesso do harness ao namespace do módulo helper; a correção foi commitada em 459b72177d0c8e6d8f7f5041ebf22d28caa471e3. A revalidação 007 aprovou os 61 testes, compileall, --status e --dry-run. A cobertura foi então ampliada com cinco novos métodos e validada pelo relatório 008: 23 testes focados da fase 02 e 66 testes totais passaram; compileall, --status e --dry-run também passaram. Nenhuma política foi reinstalada durante a migração.

**Limitações ainda conhecidas:** IOWeight está configurado, mas seu enforcement proporcional no NVMe atual não foi provado; scopes filhos de Kitty e scopes de navegadores precisam de revisão futura; referências oomd para UID60578 são órfãs e não justificam intervenção.

**Próximo passo:** executar NEXT.sh no host para validar a migração da fase 01 sem instalar ou reverter políticas. Depois iniciar a migração gradual das fases Bash restantes (04, 05 e 07), uma por vez, usando testes de paridade e preservando os valores já instalados. A fase 02 está validada sem reinstalação de política. A remoção da chamada externa ao autostart continua sob responsabilidade do usuário.

