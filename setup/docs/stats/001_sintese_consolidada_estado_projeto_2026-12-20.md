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

### 10.3 Fase 06 migrada

src/06_oomd_tuning.py é a primeira etapa legada migrada para Python. Mantém os três drop-ins e a política OOMD aprovada. Não reinstalar essa política só para provar a migração de linguagem.

### 10.4 Runner

src/setup.py é o runner Python e o único orquestrador aprovado. Usa allowlist explícita, estado, locks, logs e fingerprints; não descobre scripts no filesystem. Ao ser chamado manualmente, sem argumentos ou com --install, percorre as etapas registradas em sequência e pede confirmação individual antes de cada uma. A instalação exige stdin e stdout em terminal interativo. Enter/n pula; q interrompe. O runner pode executar scripts Bash ainda não migrados e componentes Python, sempre com argumentos fixos por etapa e sem shell=True.

O registry contém: 01_session_slice.sh; 02_session_memory_low.sh --install; 04_zram_memory_tuning.sh; 05_memory_sysctl.sh install; 06_oomd_tuning.py --install; 07_app_memory_slices.sh --install; e 08_app_policy.py sync --install. Para status/dry-run, só são chamadas fases que oferecem o respectivo modo read-only; 01 e 04 não são executadas nesses modos. O registro de conclusão não suprime a confirmação em chamadas futuras. Uma fase que falha interrompe a sequência e bloqueia a continuação. A fase 06 é executada somente pela implementação Python; a antiga implementação Bash duplicada fica fora do registry. A operação dangerous/03_btrfs_swapfile.sh e ferramentas/coletores também ficam fora. O runner não aceita --auto-install nem rollback global; o rollback continua sendo por componente até existir um journal coordenado.

src/setup.sh, o runner Bash antigo versionado, continua como stub inofensivo: não descobre, executa ou marca scripts como concluídos. Porém, esse stub não substitui uma cópia antiga instalada em ~/.config/hypr/setup/setup.sh. A chamada histórica ainda precisa ser investigada; tools/info/002_hyprland_setup_autostart.py e NEXT.sh foram adicionados para localizar referências no host. O coletor ainda aguarda execução e revisão.

08_app_policy.py mantém seu CLI especializado de catálogo e CRUD. O runner invoca exclusivamente sync --install para aplicar o catálogo aprovado.

---

## 11. Evidência de validação Python e host real

Os três relatórios estão em log/migration/ e foram produzidos em 19/12/2026.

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

Os coletores 001–003 são diagnósticos; alguns modos status/dry-run atualizam logs e locks locais, mas não devem instalar, corrigir, reiniciar serviços ou executar daemon-reload.

---

## 12. Estado exato da fase 02 — próxima implementação

**Próxima implementação após concluir o saneamento do runner/autostart:** portar 02_session_memory_low.sh para Python com uma transação coordenada entre o system manager e o user manager. Antes disso, executar e revisar a validação manual pendente descrita em NEXT.sh, incluindo o relatório sanitizado das referências de inicialização.

A política já está instalada. A tarefa é substituir com segurança o mecanismo instalador legado, não reaplicar os arquivos.

### 12.1 Cinco destinos

Três drop-ins system-owned:

1. /etc/systemd/system/user.slice.d/30-desktop-memory-low-4g-test.conf — seção [Slice], MemoryLow=4G.
2. /etc/systemd/system/user-UID.slice.d/30-desktop-memory-low-4g-test.conf — seção [Slice], MemoryLow=4G.
3. /etc/systemd/system/user@UID.service.d/30-desktop-memory-low-4g-test.conf — seção [Service], MemoryLow=4G.

Dois drop-ins user-owned:

4. ~/.config/systemd/user/session.slice.d/30-desktop-memory-low-4g-test.conf — seção [Slice], MemoryLow=1G.
5. ~/.config/systemd/user/session-graphical.slice.d/30-desktop-memory-low-4g-test.conf — seção [Slice], MemoryLow=1G.

Os diretórios devem ser verificados e criados apenas quando necessário. UID deve ser validado em runtime para formar os caminhos dependentes do usuário. O helper privilegiado deve aceitar somente os três destinos de sistema permitidos, não paths arbitrários.

### 12.2 Desenho transacional

Um único manifesto da fase02, guardado no estado privado do usuário, deve registrar snapshots e estado dos cinco destinos. Não executar todo o instalador como root e não criar manifesto/log root-owned em ~/.local/state.

Sequência:
1. Preflight de todos os cinco caminhos, diretórios-pai, symlinks, tipos, permissões, conteúdo e propriedades efetivas.
2. Classificar cada arquivo como CREATE ou KEEP; divergência desconhecida significa abortar sem sobrescrever.
3. Capturar conteúdo, presença/ausência, modo, UID/GID e diretórios gerenciados.
4. Gravar manifesto PREPARED antes de qualquer efeito.
5. Aplicar os dois arquivos locais e o lote privilegiado dos três arquivos de sistema.
6. Fazer daemon-reload somente nos managers cujos drop-ins mudaram.
7. Validar MemoryLow em systemctl show e nos cinco arquivos memory.low reais dos cgroups.
8. Marcar COMMITTED só após todas as verificações.
9. Em qualquer falha após o primeiro efeito, reverter ambos os grupos em ordem inversa, recarregar managers afetados e verificar o estado anterior.
10. Se o rollback for parcial/incompleto, manter rollback_failed e snapshots; nunca declarar sucesso.

### 12.3 Helper privilegiado fixo

O helper Polkit deve fazer somente a aplicação/restauração do lote dos três drop-ins de sistema. Deve:
- validar UID e allowlist de caminhos;
- recusar symlinks no destino e em todos os diretórios-pai;
- verificar snapshot atual antes de cada operação, detectando concorrência;
- criar somente diretórios necessários;
- usar temporários no mesmo filesystem, fsync e substituição atômica;
- garantir root:root e modo 0644;
- recarregar o system manager somente se houve mudança;
- restaurar o lote inteiro e verificar se qualquer escrita/reload falhar;
- retornar erro inequívoco e preservar evidências em falha de restauração.

O processo principal continua coordenando manifesto, logs, lock, arquivos do user manager e validação global. Não transformar PrivilegeBroker.run_pkexec em executor genérico de comandos arbitrários.

### 12.4 Modos e segurança

- Default/--dry-run: plano sem autenticação ou escrita.
- --status: read-only; divergência deve gerar exit code diferente de zero.
- --install: pode pedir Polkit através do helper específico após apresentar o plano.
- --auto-install: nunca chamar pkexec. Se houver alteração necessária em /etc e não existir contexto privilegiado já autorizado, falhar no preflight antes de qualquer efeito. Se tudo já estiver exato, apenas validar.
- --rollback: restaurar snapshots próprios pela mesma fronteira privilegiada e manter manifesto/backups até comprovar restauração.

### 12.5 Testes obrigatórios

Antes de usar no host:
- CREATE, KEEP e metadados corretos;
- conflito com arquivo desconhecido/alterado externamente;
- symlink no destino e nos pais;
- falha de escrita local e rollback;
- falha no helper e rollback do lote inteiro;
- falha em daemon-reload de cada manager;
- falha de verificação efetiva depois do reload;
- falha durante rollback e retenção rollback_failed;
- recuperação de PREPARED interrompido;
- confirmar que auto-install nunca invoca pkexec;
- status/dry-run sem mudanças;
- helper testado em diretório temporário, sem gravação real em /etc.

Depois dos testes, executar no CachyOS somente --status e --dry-run e comparar com os valores instalados. Não executar --install para provar a migração.

---

## 13. Roadmap depois da fase 02

1. Implementar e testar a fronteira transacional privilegiada da fase02.
2. Migrar 02_session_memory_low.sh para 02_session_memory_low.py, sem alterar políticas.
3. Migrar gradualmente 01, 04, 05 e 07 para Python, uma fase por vez.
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
18. Antes de declarar removida toda inicialização automática, revisar o relatório de tools/info/002_hyprland_setup_autostart.py; o stub versionado src/setup.sh não substitui cópias antigas na instalação local.

---

## 15. Resumo executivo de continuidade

**Concluído e aplicado:** fases 01, 02, 04, 05, 06, 07 e 08, conforme as evidências funcionais de 09–12/12 e revalidação da fase06 em 19/12. Hierarquia MemoryLow 4G/1G; zram 8G lzo-rle; sysctl aprovado; OOMD agregado em app.slice 60%/10s; app-interactive com pesos 300; catálogo de 10 apps/3 grupos e 9 drop-ins; Rofi e Kando integrados; políticas principais auditadas.

**Fundação Python:** setup_core, fase06 Python, setup.py e testes criados. Em 19/12, 32 testes passaram e os modos somente leitura da fase06 e do runner passaram no host. Em 20/12, foi corrigida a semântica do runner: ele não deve ser chamado no autostart, mas uma chamada manual de setup.py (sem argumentos ou com --install) inicia a sequência completa de fases registradas, com confirmação por etapa. O registry foi expandido para as fases 01, 02, 04, 05, 06 Python, 07 e sync da fase 08. A fase perigosa 03, a implementação Bash duplicada da 06 e as ferramentas permanecem excluídas. src/setup.sh segue stub sem execução. A nova sequência ainda precisa passar pelos testes e validação no checkout local; nenhuma política foi reinstalada durante essa alteração.

**Limitações ainda conhecidas:** IOWeight está configurado, mas seu enforcement proporcional no NVMe atual não foi provado; scopes filhos de Kitty e scopes de navegadores precisam de revisão futura; referências oomd para UID60578 são órfãs e não justificam intervenção.

**Próximo passo:** executar `bash NEXT.sh`, revisar os resultados dos testes e o relatório sanitizado de autostart; identificar e remover somente a chamada comprovada do setup no login/session startup. Em seguida, revisar qualquer falha do novo runner antes de utilizá-lo para instalação real. Após confirmar o autostart manual, retomar a migração Python da fase 02, sem reinstalar os valores atuais apenas para testar a migração.

