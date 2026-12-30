# Especificação mestre — projeto setup

**Versão:** 3.02  
**Data:** 30/12/2026  
**Escopo:** especificação funcional, arquitetura, estrutura, contratos de implementação, segurança, estado atual e continuidade do projeto.  
**Repositório:** RedHatDarrow/lixeira, diretório canônico **setup/**.  
**Idioma de trabalho e documentação:** português brasileiro.

> Este é o documento normativo de referência para qualquer nova instância de IA, pessoa desenvolvedora ou manutenção futura do projeto. Leia-o integralmente antes de propor ou alterar código. A pasta `docs/stats/` segue um **ciclo periódico de compactação do histórico**: `001_estado_consolidado_setup.md` é a consolidação-base do ciclo atual e os arquivos `002+` registram, em ordem numérica, as etapas materiais ocorridas depois dela. **Leia o 001 e todos os incrementais presentes; nunca sobrescreva um registro incremental anterior.**

---

## 1. Propósito do projeto

O projeto **setup** reúne a configuração reproduzível do ambiente CachyOS + Hyprland/UWSM e a migração gradual de melhorias de responsividade e gerenciamento de memória inspiradas no Omarchy 4.6.

O objetivo funcional principal não é simplesmente reduzir o uso de RAM. É manter o desktop responsivo durante contenção de CPU, memória e I/O, preservando a infraestrutura essencial da sessão e dando prioridade relativa aos aplicativos usados continuamente, sem conceder proteção indevida a navegadores ou workloads pesados.

O projeto deve:

1. Organizar aplicações e serviços em cgroups v2 e systemd slices coerentes com sua função.
2. Preservar a responsividade do compositor e dos serviços essenciais da sessão.
3. Dar prioridade relativa de memória, CPU e I/O às aplicações interativas de uso cotidiano.
4. Permitir que o systemd-oomd trate aplicações comuns quando houver pressão real de memória.
5. Manter configurações persistentes e reproduzíveis após reinstalação/formatação.
6. Ser idempotente, auditável, conservador diante de configurações desconhecidas e reversível.
7. Migrar gradualmente a implementação antiga Bash para uma fundação Python compartilhada, sem reescrever tudo de uma vez nem alterar políticas funcionais já aprovadas.

A implementação deve portar seletivamente conceitos do Omarchy para o comportamento efetivo do CachyOS, kernel, systemd, UWSM e hardware instalados. Não se deve copiar arquivos ou valores do Omarchy sem compreender a finalidade, as dependências e os efeitos no sistema de destino.

## 2. Escopo e exclusões

### 2.1 Dentro do escopo

- cgroups v2 unificado;
- systemd slices e resource control;
- MemoryLow, MemorySwapMax, CPUWeight e IOWeight;
- classificação de serviços e scopes de aplicações;
- systemd-oomd, ManagedOOMPreference e PSI;
- zram-generator e sysctl relacionados à recuperação de memória;
- configuração persistente e segura pós-formatação;
- diagnóstico, testes, logging, manifestos, transações e rollback;
- migração dos scripts Bash existentes para componentes Python, um por vez.

### 2.2 Fora do escopo ou explicitamente adiados

- **Gerenciador dinâmico de swap do BigLinux:** não instalar, portar ou reproduzir.
- Crescimento/redução dinâmica de swapfiles: fora do escopo.
- Trocar UWSM, Hyprland ou o mecanismo geral de inicialização da sessão: não faz parte deste projeto.
- Limites rígidos de RAM para todos os aplicativos: não aplicar sem decisão específica e análise dos workloads.
- Alterar indiscriminadamente arquivos de fornecedor em /usr/lib: proibido.
- Renomear slices nesta versão: manter app-interactive.slice e app-graphical.slice. Uma eventual renomeação exige migração coordenada.
- Alterar scheduler NVMe ou habilitar IOCost/BFQ: estudo separado, não modificar sem nova especificação.
- Mover aplicativos para slices por um launcher paralelo que substitua o mecanismo nativo: não fazer. O systemd deve classificar as unidades que os launchers já criam.
- Aplicar políticas OOM em ancestrais do gerenciador system sem uma necessidade expressamente aprovada.
- Executar automaticamente o swapfile Btrfs da fase 03.

### 2.3 Swapfile Btrfs: operação opcional e perigosa

Existe o script isolado:

~~~text
setup/src/dangerous/03_btrfs_swapfile.sh
~~~

Ele foi concebido para uma operação explícita e manual: criar um subvolume Btrfs @swap, montar em /swap, criar um swapfile nativo Btrfs de 8 GiB, acrescentar entradas em /etc/fstab e ativar o swapfile com prioridade 0. Não configura hibernação/resume e não altera intencionalmente o zram existente.

O script exige terminal interativo e a confirmação literal EU_ACEITO antes de chamar pkexec. Algumas operações Btrfs não possuem dry-run verdadeiro; o script usa pré-condições fortes e validação posterior, mas não simula criação de subvolume ou swapfile. A operação também impõe requisitos de filesystem e espaço livre, cria backup de fstab e imprime instruções de recuperação.

**Estado vigente:** operação adiada e fora do fluxo normal do setup. Não executar, não incluir na descoberta automática e não presumir que o swapfile esteja instalado. Um subvolume separado no mesmo filesystem não elimina as restrições Btrfs do swapfile; não fazer snapshots de @swap com swap ativo e revisar a documentação Btrfs antes de operações de manutenção.

## 3. Caminhos, nomes e organização

### 3.1 Repositório

A raiz canônica do projeto dentro do repositório é:

~~~text
setup/
~~~

O link simbólico PROJETO, quando presente na raiz do repositório, é somente um alias que aponta para setup/. Não é uma segunda cópia nem uma raiz independente. Em scripts, documentação e commits, tratar setup/ como o caminho canônico. A raiz do repositório também contém `.github/workflows/validate-setup.yml`, que executa `compileall` e a suíte `unittest` em pushes relevantes para `main`; a descoberta usa `PYTHONPATH=setup/src`.

### 3.2 Instalação local

O diretório conhecido de instalação do usuário permanece:

~~~text
~/.config/hypr/setup/
~~~

O nome local continua sendo setup; não renomear para PROJETO. O layout versionado atual separa os componentes em src/, e os diretórios data/, docs/, log/, tests/ e tools/ ficam ao lado de src/.

A configuração Lua/autostart e os arquivos do checkout local de ~/.config/hypr não estão versionados integralmente neste repositório. Registros históricos mostram o uso de bash "$HOME/.config/hypr/setup/setup.sh". Os stubs versionados em src/setup.sh e src/02_session_memory_low.sh não substituem cópias antigas fora desses caminhos. O coletor sanitizado tools/info/002_hyprland_setup_autostart.py não conseguiu examinar o diretório ~/.config/hypr porque ele é symlink; portanto, seu resultado vazio não prova ausência de chamada. O usuário decidiu remover manualmente a chamada local; o repositório não editará essa configuração externa nem presumirá que já foi removida. Não renomear a pasta local.

### 3.3 Estrutura atual versionada

~~~text
setup/
├── data/
│   └── app-policy.toml
├── docs/
│   ├── README.md
│   ├── README-python-setup.md
│   ├── SPEC.md
│   └── stats/
│       ├── 001_estado_consolidado_setup.md (consolidação-base do ciclo atual)
│       └── 002+_*.md (registros incrementais das etapas posteriores, em sequência numérica)
├── log/
│   ├── info/
│   │   └── README.md
│   └── migration/
│       ├── 001_estado_cachyos_fase06.txt
│       ├── 002_validacao_base_python_e_oomd.txt
│       ├── 003_runner_setup_real.txt
│       ├── 004_estado_fase02.txt
│       ├── 005_hyprland_setup_autostart.txt
│       ├── 005_hyprland_setup_autostart_20261220T234032Z.txt
│       ├── 006_validacao_runner_manual_20261220T225313Z.txt
│       ├── 006_validacao_runner_manual_20261220T234032Z.txt
│       ├── 007_validacao_fase02_python_20261221T002132Z.txt
│       ├── 007_validacao_fase02_python_20261221T003156Z.txt
│       └── 008_validacao_fase02_recovery_20261221T021721Z.txt
├── src/
│   ├── 01_session_slice.py
│   ├── 01_session_slice.sh
│   ├── 02_session_memory_low.py
│   ├── 02_session_memory_low_helper.py
│   ├── 02_session_memory_low.sh
│   ├── 04_zram_memory_tuning.py
│   ├── 04_zram_memory_tuning_helper.py
│   ├── 04_zram_memory_tuning.sh (stub)
│   ├── 05_memory_sysctl.py
│   ├── 05_memory_sysctl_helper.py
│   ├── 05_memory_sysctl.sh (stub)
│   ├── 06_oomd_tuning.py
│   ├── 06_oomd_tuning.sh
│   ├── 07_app_memory_slices.py
│   ├── 07_app_memory_slices.sh (stub)
│   ├── 08_app_policy.py
│   ├── setup.py
│   ├── setup.sh
│   ├── setup_core/
│   │   ├── __init__.py
│   │   ├── app.py
│   │   ├── cli.py
│   │   ├── errors.py
│   │   ├── filesystem.py
│   │   ├── locking.py
│   │   ├── logging_config.py
│   │   ├── manifest.py
│   │   ├── privilege.py
│   │   ├── process.py
│   │   ├── systemd.py
│   │   └── transaction.py
│   └── dangerous/
│       └── 03_btrfs_swapfile.sh
├── tests/
│   ├── test_core.py
│   ├── test_filesystem.py
│   ├── test_phase01.py
│   ├── test_phase06.py
│   ├── test_phase02.py
│   ├── test_phase04.py
│   ├── test_phase05.py
│   ├── test_process.py
│   ├── test_runner.py
│   ├── test_info_collector.py
│   ├── test_info_collector_005.py
│   ├── test_info_collector_006.py
│   ├── test_info_collector_007.py
│   ├── test_info_collector_008.py
│   ├── test_info_collector_009.py
│   ├── test_info_collector_010.py
│   ├── test_info_collector_011.py
│   ├── test_info_collector_012.py
│   ├── test_info_collector_013.py
│   ├── test_info_collector_014.py
│   ├── test_info_collector_015.py
│   ├── test_info_collector_016.py
│   ├── test_info_collector_017.py
│   └── test_info_collector_018.py
└── tools/
    ├── info/
    │   ├── 001_estado_fase02.py
    │   ├── 002_hyprland_setup_autostart.py
    │   ├── 003_validar_fase01_session_slice.py
    │   ├── 004_inspectar_fase01_runtime_user_control.py
    │   ├── 005_validar_fase01_user_control_paths.py
    │   ├── 006_validar_fase04_readonly.py
    │   ├── 007_validar_fase05_readonly.py
    │   ├── 008_diagnosticar_fase05.py
    │   ├── 009_auditar_fase07_readonly.py
    │   ├── 010_auditar_fase08_readonly.py
    │   ├── 011_inspecionar_metadados_fase08_readonly.py
    │   ├── 012_auditar_scopes_transitorios_readonly.py
    │   ├── 013_diagnosticar_falha_migracao_legacy_readonly.py
    │   ├── 014_preflight_catalogo_scopes_readonly.py
    │   ├── 015_instalar_catalogo_scopes.py
    │   ├── 016_auditar_runtime_politica_apps_readonly.py
    │   ├── 017_diagnosticar_io_controller_readonly.py
    │   ├── 018_diagnosticar_capacidade_io_readonly.py
    │   ├── 023_auditar_scopes_process_cgroups_readonly.py
    │   ├── 024_inspecionar_diretorios_probe_app_scope.py
    │   └── README.md
    ├── maintenance/
    │   ├── 001_reparar_modo_diretorio_fase08.py
    │   ├── 002_validar_dropin_app_scope.py
    │   └── README.md
    ├── 14_session_process_memory_v3.py
    ├── 15_io_weight_diagnostics.sh
    ├── 16_confirm-rofi-unit.sh
    ├── rofi_test.sh
    └── migration/
        ├── 001_coletar_estado_cachyos_fase06.py
        ├── 002_validar_base_python_e_oomd.py
        ├── 003_validar_runner_setup.py
        └── README.md
~~~

O diretório docs/ contém a especificação, o guia da implementação e um único estado consolidado em docs/stats/001_estado_consolidado_setup.md Esse arquivo é atualizado in-place em cada etapa material; o histórico de versões anteriores fica no Git. O diretório log/ contém relatórios gerados por ferramentas/scripts. O coletor 006 cria `log/info/004_fase04_validacao_somente_leitura_<timestamp>.txt` após executar compilação em memória, testes, `--status` e `--dry-run` da fase 04; ele omite stdout/stderr e dados pessoais. O diretório tools/ contém ferramentas de diagnóstico e coletores; suas ferramentas não são etapas de instalação. Coletores de informações do host ficam em tools/info/ e devem obedecer à regra estrita de privacidade descrita na seção 13. O diretório dangerous/ é uma fronteira explícita para operações potencialmente destrutivas.

### 3.4 Resolução de caminhos

- Componentes devem derivar caminhos de arquivos a partir de Path(__file__) ou de uma raiz do projeto calculada explicitamente; não depender do diretório de trabalho atual.
- A raiz setup/ contém src/, data/, docs/, log/, tests/ e tools/ como diretórios irmãos.
- A biblioteca do runner está em src/setup_core/.
- O catálogo está em data/app-policy.toml, fora de src/.
- As ferramentas em tools/migration/ escrevem relatórios operacionais em log/migration/.
- Os coletores de informações do host em tools/info/ escrevem exclusivamente relatórios sanitizados em log/info/.
- Os dois grupos preservam relatórios anteriores e resolvem os destinos relativamente ao próprio script.
- Não introduzir caminhos absolutos da máquina de desenvolvimento em código versionado.
- Não supor que o nome da raiz local e o nome da raiz no repo sempre serão intercambiáveis. Atualmente ambos são setup, mas o contrato deve continuar robusto a essa distinção.

## 4. Documentação, autoridade e manutenção desta SPEC

### 4.1 Papéis e autoridade dos documentos

Os documentos têm papéis complementares; nenhum deles elimina a obrigação de ler os demais.

1. **README.md da raiz do repositório** define o procedimento obrigatório de retomada: aponta para o projeto e determina a ordem de leitura. Em `docs/stats/`, exige ler primeiro a consolidação-base `001_estado_consolidado_setup.md` e depois todos os registros incrementais `002+` existentes, em ordem numérica.
2. **Este arquivo SPEC.md** define o contrato normativo vigente do projeto: objetivos, escopo, arquitetura aprovada, comportamento esperado, salvaguardas e contratos de implementação.
3. **data/app-policy.toml** é a fonte da verdade para o mapeamento das aplicações às categorias e unidades systemd.
4. **`docs/stats/001_estado_consolidado_setup.md`** é a consolidação-base do ciclo atual de compactação. Reúne o contexto duradouro necessário à continuidade: decisões vigentes, marcos relevantes, evidências importantes, limitações, riscos e pendências. Não é o único arquivo da pasta e não deve ser reescrito a cada etapa material.
5. **Registros incrementais `docs/stats/002_*.md`, `003_*.md` etc.** documentam cada etapa material posterior à consolidação, com mudanças, decisões, testes, resultados e próximos passos. São cumulativos dentro do ciclo e devem ser lidos após o 001, em ordem numérica.
6. **Os arquivos de código** descrevem o comportamento efetivamente implementado. Se o código divergir da SPEC ou dos registros de andamento, não assumir que o código está correto: identificar e documentar a divergência, investigar e propor correção.
7. **log/migration/** contém relatórios operacionais de migração/validação; **log/info/** contém relatórios sanitizados do host produzidos por tools/info/. Ambos são evidências situadas no tempo, não especificações; não devem ser editados para aparentar um estado diferente.

Em caso de aparente conflito: o README da raiz governa o procedimento de trabalho e leitura; a SPEC governa o contrato aprovado; o código mostra o que está efetivamente implementado; o 001 consolida o contexto de longo prazo do ciclo; os registros 002+ descrevem as etapas posteriores à consolidação; os logs comprovam apenas as execuções que realmente registraram. Uma divergência deve ser explicitada e resolvida, nunca escondida por uma síntese.

### 4.2 Natureza e organização obrigatória de docs/stats/

A pasta `docs/stats/` funciona por um **ciclo periódico de compactação do histórico**, e não como um diário único permanente.

- `001_estado_consolidado_setup.md` é a consolidação-base do ciclo atual. Registra o estado duradouro do projeto e incorpora as informações relevantes acumuladas até a compactação anterior. Ele permanece como ponto de partida para a continuidade, mas não é o único arquivo da pasta.
- Depois de uma consolidação, cada nova etapa material gera um registro incremental próprio: `002_nome.md`, `003_nome.md`, `004_nome.md` e assim sucessivamente. Use o próximo número disponível, sem lacunas intencionais.
- Os registros incrementais são preservados durante o ciclo. Não sobrescreva nem reescreva um registro anterior para incorporar acontecimentos posteriores; crie um novo arquivo para a nova etapa.
- Quando a quantidade, o tamanho ou a redundância dos registros tornar a retomada/contexto excessivamente onerosa, realize uma nova compactação periódica. Não há um limite numérico fixo: a decisão deve considerar a legibilidade e a utilidade do conjunto.
- Na compactação, atualize `001_estado_consolidado_setup.md` para incorporar o estado e todas as informações ainda relevantes do 001 anterior e dos incrementais existentes. Depois de conferir que decisões, evidências, limitações, riscos e pendências importantes foram preservados, remova da árvore atual os registros incrementais absorvidos. A numeração incremental recomeça em `002`.
- As versões antigas do 001 e os registros incrementais removidos continuam recuperáveis pelo histórico Git. Essa compactação não autoriza apagar ou reescrever relatórios operacionais de `log/migration/` ou `log/info/`.
- Não confunda os registros de andamento em `docs/stats/` com os relatórios originais datados em `log/`: cada conjunto tem finalidade própria.

### 4.3 Conteúdo mínimo dos registros

A consolidação `001` deve preservar, quando aplicável: objetivo e data de referência; branch/HEAD-base; arquitetura e decisões ainda vigentes; marcos que explicam o estado atual; evidências host e seus limites; testes/versões Python e CI relevantes; falhas cuja causa ou correção ainda importe; riscos, restrições, ações proibidas, estado resultante e próximo passo. Deve remover repetições e detalhes intermediários que já não ajudem a continuidade.

Cada registro incremental deve conter, na medida aplicável: data e objetivo da etapa; base/branch; arquivos e componentes afetados; decisões e motivos; comportamento alterado; testes e versões Python; CI; evidência host e seus limites; falhas/correções relevantes; riscos; estado resultante e próximo passo. Identifique claramente o que foi implementado, testado localmente, aprovado em CI, coletado no host ou efetivamente instalado. Não repetir blocos de contexto que já estejam cobertos pelo 001, salvo quando necessários para entender a etapa.

### 4.4 Regra obrigatória de leitura, registro e compactação

- Em toda retomada, leia integralmente o 001 e, em seguida, todos os registros incrementais 002+ presentes, em ordem numérica. Não pare no 001 quando houver arquivos posteriores.
- Após cada etapa material, crie o próximo registro incremental numerado; não atualize o 001 por rotina e não altere registros incrementais anteriores.
- Preserve nos registros incrementais fatos, decisões, resultados e limites necessários para uma futura compactação. Handoffs consumidos, tentativas superadas e CI repetida podem ser resumidos quando não tiverem mais valor explicativo.
- Faça uma nova compactação quando o volume ou a redundância justificar: integre no 001 tudo que continuar relevante, verifique a cobertura, remova os incrementais absorvidos da árvore atual e reinicie a numeração em 002.
- O histórico completo de arquivos e versões permanece no Git. A exclusão dos incrementais já absorvidos da árvore corrente faz parte da compactação; não é perda do histórico Git.
- Atualize SPEC e READMEs no mesmo commit quando a estrutura ou regra documental mudar.
- Relatórios em `log/` são imutáveis. Resultados novos divergentes recebem relatório novo e são referenciados no registro incremental correspondente.

### 4.5 Regra de atualização desta especificação

A SPEC deve ser atualizada sempre que houver mudança aprovada em:
- objetivos, escopo ou exclusões;
- hierarquia de slices, valores MemoryLow/CPUWeight/IOWeight ou política OOMD;
- classificação das aplicações;
- contratos CLI, transações, privilégios, logging ou runner;
- estrutura de diretórios e responsabilidades dos componentes;
- critérios de segurança, teste ou ordem de migração;
- procedimentos normativos de documentação, continuidade ou governança do projeto.

A atualização da SPEC deve fazer parte do mesmo commit da mudança que altera a especificação. Toda etapa material deve gerar um registro incremental em `docs/stats/`; a consolidação `001` só é atualizada durante uma nova compactação, conforme as seções 4.2–4.4. As versões antigas permanecem recuperáveis pelo Git.

Quando houver mudança normativa, incrementar a versão deste documento, atualizar a data e registrar brevemente a alteração no histórico de revisões ao final. Não registrar como concluído algo que tenha sido apenas proposto, preparado, simulado ou validado em ambiente temporário.

## 5. Ambiente de referência e compatibilidade

A máquina-alvo documentada usa:
- CachyOS Linux, distribuição rolling baseada em Arch;
- Hyprland iniciado por UWSM;
- systemd e cgroup v2 unificado;
- GPU AMD integrada Cezanne/Vega, com memória compartilhada;
- filesystem Btrfs;
- memória física reportada em torno de 58,7 GiB.

O relatório operacional de 19/12/2026 registrou kernel 7.3.9-1-cachyos, systemd 262.2 e Python 3.14.10. Esses números são uma fotografia da máquina na data da coleta, não requisitos universais imutáveis.

Requisitos e observações de compatibilidade:
- cgroup v2 unificado é requisito dos componentes que verificam memory.low, io.weight e controladores cgroup.
- A fase Python 06 exige systemd >=257 para ManagedOOMMemoryPressureDurationSec; a máquina observada usava systemd 262.
- Python 3.11+ é necessário para o catálogo 08, que usa tomllib da biblioteca padrão. A base Python usa recursos de linguagem contemporâneos; manter Python 3.11+ como baseline do projeto.
- Os controladores cpu, io e memory devem ser disponibilizados/delegados ao user manager quando uma fase precisar deles. Disponibilidade e habilitação são coisas distintas; systemd pode habilitar controladores durante a ativação de resource-control.
- Não presumir que pesos de I/O são aplicados proporcionalmente em todo dispositivo apenas porque systemd aceitou IOWeight.

Todos os comandos systemctl em scripts, diagnósticos, exemplos e instruções devem incluir --no-pager. Para o gerenciador do usuário, usar também --user. Chamadas oomctl devem usar --no-pager. Isso evita paginadores em autostart, subprocessos e coletores.

## 6. Arquitetura de gerenciamento de recursos

### 6.1 Princípio de separação

A arquitetura separa a infraestrutura da sessão gráfica dos aplicativos do usuário:

- A árvore session.slice contém o compositor e os serviços essenciais da sessão.
- A árvore app.slice contém aplicações e seus serviços/scopes.
- session-graphical.slice é subárvore da sessão essencial.
- app-interactive.slice e app-graphical.slice são filhas de app.slice.

Não mover um processo para a sessão apenas porque sua interface é interativa. Um terminal, por exemplo, pode iniciar compilações, modelos locais e processos de longa duração que herdariam a proteção da sessão. A classificação deve seguir a unidade systemd que contém o trabalho real, não apenas o nome da janela.

### 6.2 Hierarquia e valores aprovados

~~~text
system manager
└── user.slice                         MemoryLow=4 GiB
    └── user-<UID>.slice               MemoryLow=4 GiB
        └── user@<UID>.service         MemoryLow=4 GiB
            └── user manager
                ├── session.slice             MemoryLow=1 GiB
                │   MemorySwapMax=0
                │   CPUWeight=500
                │   └── session-graphical.slice  MemoryLow=1 GiB
                │       ├── Noctalia
                │       └── Quickshell
                └── app.slice                 MemoryLow=2 GiB
                    ├── app-graphical.slice    MemoryLow=1 GiB
                    │   ├── Firefox
                    │   ├── Vivaldi
                    │   ├── Qimgv
                    │   └── demais aplicações comuns
                    └── app-interactive.slice  MemoryLow=1 GiB
                        CPUWeight=300
                        IOWeight=300
                        ├── Kando
                        ├── Rofi
                        ├── Dolphin
                        ├── Ghostty
                        └── Kitty
~~~

Tabela normativa:

| Unidade | MemoryLow | Outras propriedades | Finalidade |
|---|---:|---|---|
| user.slice | 4 GiB | — | Ancestral de proteção do usuário |
| user-<UID>.slice | 4 GiB | — | Ancestral de proteção do usuário |
| user@<UID>.service | 4 GiB | — | Fronteira da sessão systemd do usuário |
| session.slice | 1 GiB | MemorySwapMax=0; CPUWeight=500 | Infraestrutura essencial da sessão |
| session-graphical.slice | 1 GiB | — | Shell e componentes gráficos essenciais |
| app.slice | 2 GiB | Monitor OOMD agregado | Pai das aplicações comuns e interativas |
| app-graphical.slice | 1 GiB | — | Aplicações comuns |
| app-interactive.slice | 1 GiB | CPUWeight=300; IOWeight=300 | Ferramentas interativas prioritárias |

Esses valores representam proteções MemoryLow best-effort em uma hierarquia, não reservas rígidas nem MemoryMax. Valores pai/filho não devem ser somados como reservas independentes. O ancestral user@<UID>.service recebe 4 GiB para evitar que a proteção dos ramos da sessão e dos aplicativos seja limitada pelo orçamento ancestral. O orçamento app.slice=2 GiB sustenta dois alvos filhos de 1 GiB.

MemoryLow protege memória de melhor esforço: o kernel tenta preservar as páginas protegidas durante reclaim, mas a garantia depende da memória disponível e dos ancestrais. Não é um limite de consumo e não torna os processos imunes ao OOM.

### 6.3 Responsividade de CPU e memória

- session.slice mantém CPUWeight=500 e MemorySwapMax=0.
- app-interactive.slice mantém CPUWeight=300.
- Os pesos são relativos aos grupos irmãos quando existe contenção, não prioridade real-time, reserva de núcleo nem garantia de latência.
- Não aplicar CPUQuota ou limitar arbitrariamente a CPU de navegadores sem uma proposta específica.
- Não elevar aplicativos comuns a session.slice.

### 6.4 I/O e Dolphin

`app-interactive.slice` mantém `IOWeight=300`. Esse valor é a intenção
portátil da política e deve permanecer no projeto mesmo quando o
equipamento de referência não oferecer enforcement proporcional efetivo.
A propriedade configurada pelo systemd, ou a presença de `io.weight`, não
comprova que o dispositivo esteja aplicando o peso.

A eficácia do peso depende do mecanismo ativo em cada dispositivo de
armazenamento. Dois caminhos documentados para cgroup v2 são:
- **BFQ:** precisa ser o scheduler ativo no dispositivo e ter suporte
  hierárquico a cgroups (`CONFIG_BFQ_GROUP_IOSCHED`). A implementação
  fornece compartilhamento proporcional e hierárquico.
- **IOCost:** requer suporte do kernel (`CONFIG_BLK_CGROUP_IOCOST`) e
  habilitação/configuração para o dispositivo em `io.cost.qos`
  (`enable=1`). O controlador IOCost é desabilitado por padrão.

Não trocar automaticamente o scheduler nem configurar IOCost. Mesmo que
um mecanismo esteja disponível no kernel, a sua seleção/ativação pode
mudar latência, throughput e uso de CPU; qualquer mudança exige estudo,
autorização e validação de workload.

No equipamento de referência, o estado observado foi scheduler `none`,
BFQ disponível mas não ativo e IOCost não configurado. O usuário confirmou
que esse hardware/caminho de armazenamento não dispõe atualmente de
controle efetivo de carga de I/O. Portanto, `IOWeight=300` permanece como
intenção portátil, mas não deve ser descrito como prioridade efetivamente
aplicada neste computador. Isso não limita a implementação em outros
equipamentos compatíveis.

Para Dolphin, identificar também os processos de transferência KIO e as
unidades/scopes que realmente executam cópia/movimentação de arquivos.
Priorizar apenas a interface Dolphin não garante que o worker de
transferência receba o mesmo peso. Manter a investigação específica de
KIO no plano de cobertura.

### 6.5 Contabilidade e detecção de capacidade de I/O

Contabilidade e controle de carga são capacidades distintas:
- `IOAccounting=yes` ativa contabilidade de bloco na hierarquia unificada.
  O kernel expõe estatísticas por dispositivo em `io.stat` quando o
  controlador está habilitado nos cgroups correspondentes. Essa leitura
  pode continuar sendo útil mesmo quando o dispositivo não oferece
  enforcement de `io.weight`.
- `IOWeight=` expressa uma participação relativa entre unidades irmãs.
  Não é um limite rígido e sua aplicação depende de um mecanismo de
  controle suportado e ativo no dispositivo.

O systemd habilita controladores automaticamente quando uma unidade tem
configuração de resource-control. `IOAccounting=` também tem propagação
implícita: ativá-lo em uma unidade liga accounting para as unidades
contidas na mesma slice, para as slices ancestrais e para as unidades
contidas nelas. Portanto, não deve ser tratado como uma opção isolada
apenas para uma unidade ou uma pequena subárvore; o alcance efetivo na
árvore do user manager e o conjunto de unidades afetadas precisam ser
validados antes de aplicar.

A detecção de suporte a `IOWeight` deve ser feita por dispositivo de
backing, não somente pela existência do controlador `io`, de
`io.weight` ou pela aceitação de `IOWeight=` pelo systemd. A futura
telemetria deve distinguir:
- `SUPPORTED`: mecanismo compatível efetivamente ativo no dispositivo;
- `AVAILABLE_INACTIVE`: mecanismo conhecido no kernel, mas não ativo/
  habilitado para o dispositivo;
- `UNSUPPORTED`: nenhum mecanismo de peso compatível identificado;
- `UNKNOWN`: não foi possível mapear com segurança o dispositivo de
  backing ou validar os dados;
- `PARTIAL`: agregado de vários dispositivos com resultados mistos.

A inspeção deve considerar dispositivos empilhados e filesystems
multidispositivo; se o mapeamento não for completo, usar `UNKNOWN`, nunca
declarar suporte global a partir de um único dispositivo. Relatórios
devem preservar apenas estados e contagens agregadas, sem nomes de
dispositivos, major/minor, caminhos ou conteúdo bruto.

`IOAccounting=` não foi habilitado nesta revisão. Seu alcance implícito
pode ampliar a contabilidade para toda a árvore de unidades do user
manager, e o overhead específico do host ainda não foi medido. A decisão
de aplicar accounting requer um teste controlado separado, leitura
sanitizada antes/depois e medição representativa. Nunca escrever
diretamente em `cgroup.subtree_control`; deixar a ativação ao systemd.

## 7. Política systemd-oomd

### 7.1 Objetivo

O OOMD deve reagir à pressão real e sustentada de memória da árvore de aplicativos, sem monitorar a árvore de sessão essencial nem usar o preenchimento de swap como gatilho de encerramento para o user manager.

OOMD envia SIGKILL a grupos selecionados; não há oportunidade normal para salvar documentos ou trabalhos. A política precisa ser conservadora e validada em ambos os gerenciadores systemd.

### 7.2 Política efetiva aprovada

**Ancestrais no gerenciador system:** as unidades -.slice, user.slice, user-<UID>.slice e user@<UID>.service devem permanecer com ManagedOOMSwap=auto e ManagedOOMMemoryPressure=auto. O setup do usuário não modifica essas unidades.

**Baseline no gerenciador user:** slices fora do monitor agregado devem ficar auto/auto, neutralizando os defaults per-slice do CachyOS.

**app.slice:** único monitor de pressão de memória dentro da árvore do usuário:
- ManagedOOMSwap=auto
- ManagedOOMMemoryPressure=kill
- ManagedOOMMemoryPressureLimit=60%
- ManagedOOMMemoryPressureDurationSec=10s

**Scopes app-*.scope:** ManagedOOMSwap=auto e ManagedOOMMemoryPressure=auto, para não criar monitores individuais concorrentes. Os scopes permanecem descendentes e podem continuar sendo candidatos do monitor app.slice, conforme a preferência OOM da unidade.

**Demais slices do user manager:** ManagedOOMSwap=auto e ManagedOOMMemoryPressure=auto. A topologia real deve confirmar que app.slice é o único monitor de pressão de memória dentro do cgroup root do usuário e que não há monitores de swap nessa árvore.

O limite/duração global exibido por oomctl pode continuar sendo 60%/30s; a duração local de app.slice é 10s. Não alterar o default global de systemd-oomd.conf como parte da fase 06.

### 7.3 Preferência de vítima

- Unidades interativas catalogadas recebem ManagedOOMPreference=avoid.
- Aplicativos comuns do grupo graphical usam none.
- Noctalia e Quickshell usam none, pois ficam fora da árvore app.slice monitorada.
- avoid reduz a preferência de seleção como vítima, mas não é imunidade absoluta. É aplicado às unidades concretas; não deve ser presumido como herança recursiva.
- ManagedOOMPreference=omit e ManagedOOMPreference=avoid têm semânticas distintas. Não usar omit nos aplicativos interativos se a intenção é permitir encerramento apenas como último recurso.
- A existência de avoid na unidade principal não prova que um scope filho ou auxiliar também esteja em avoid. Cada unidade deve ser inspecionada.

A árvore app.slice continua sujeita ao monitor OOMD mesmo com app-interactive.slice como filha. Portanto, o grupo interativo é prioritário/sacrificável sob pressão extrema, não absolutamente protegido. Isso é deliberado.

### 7.4 Limites de segurança do OOMD

- Não usar ManagedOOMSwap=kill para a árvore do usuário; o projeto opta por PSI/pressão de memória.
- Não alterar os ancestrais do gerenciador system a partir de um script de usuário.
- Não modificar /etc/systemd/oomd.conf, arquivos vendor ou políticas de outros UIDs.
- Não interpretar caminhos residuais de outros UIDs no oomctl como sessão ativa sem confirmar passwd, unidades, user manager e existência de cgroup.
- O relatório de 19/12/2026 identificou referências antigas ao UID 60578 no oomctl, sem usuário local, unidade correspondente nem cgroup existente. Não removê-las nem alterar seus ramos automaticamente.
- A fase 06 deve sempre validar properties com systemctl e a lista real de monitores em oomctl; não basta conferir a presença dos drop-ins.

## 8. Classificação de aplicações

### 8.1 Categorias aprovadas

| Grupo TOML | Slice | ManagedOOMPreference | Papel |
|---|---|---|---|
| session_graphical | session-graphical.slice | none | Componentes gráficos essenciais da sessão |
| interactive | app-interactive.slice | avoid | Aplicações prioritárias de uso diário, mas sacrificáveis em falta extrema de RAM |
| graphical | app-graphical.slice | none | Aplicações comuns; grupo padrão |

### 8.2 Mapeamento vigente do catálogo

O arquivo data/app-policy.toml é a fonte da verdade para os mapeamentos e exceções explícitas. Atualmente tem version=1, default_group=graphical e doze aplicações. A regra default não exige cadastrar individualmente cada app gráfico: qualquer unidade systemd app-* sem correspondência mais específica recebe graphical, independentemente do launcher. O catálogo mantém somente exceções interativas/session_graphical e padrões fora de app- que realmente precisam de mapeamento próprio.

| Aplicativo | Grupo | Unidade(s) conhecidas / tratamento |
|---|---|---|
| AppManager | graphical | scope app-com.github.AppManager-* coberto pelo padrão app-.scope |
| Chromium | graphical | scope app-org.chromium.Chromium-* coberto pelo padrão app-.scope |
| Dolphin | interactive | app-Hyprland-dolphin@.service; app-org.kde.dolphin-.scope |
| Firefox | graphical | unidades app-*.service e app-*.scope cobertas pelo default, salvo override |
| Ghostty | interactive | app-Hyprland-ghostty@.service; app-ghostty-surface-transient-.scope |
| Kando | interactive | app-Hyprland-kando@.service; app-menu.kando.Kando-.scope |
| Kitty | interactive | app-Hyprland-kitty@.service; kitty-.scope |
| Noctalia | session_graphical | app-Hyprland-noctalia@.service |
| Qimgv | graphical | app-qimgv@.service (grupo padrão) |
| Quickshell | session_graphical | app-Hyprland-qs@.service |
| Rofi | interactive | app-Hyprland-rofi@.service |
| Vivaldi | graphical | scope app-com.vivaldi.Vivaldi-* coberto pelo padrão app-.scope; serviço no grupo padrão |

As quatro exceções explícitas de scope são Dolphin, Ghostty, Kando e Kitty. AppManager, Chromium e Vivaldi não mantêm padrões gráficos próprios: suas unidades app-* usam a regra genérica. O catálogo continua validando IDs, grupos, nomes, padrões de service/scope, duplicidade e conflitos de precedência.

### 8.3 Regra genérica por família de unidade e geração de drop-ins

A classificação acompanha a família de nomes que o systemd cria pelos mecanismos normais de inicialização; não deve exigir cadastro aplicativo por aplicativo para reproduzir o destino graphical. O grupo default é graphical e cobre automaticamente unidades com prefixo app-, exceto quando um padrão específico do catálogo determina uma exceção.

- **app-*.service:** app-.service.d/10-cachyos-app-defaults.conf aplica app-graphical.slice e ManagedOOMPreference=none. A regra já era usada e validada anteriormente.
- **app-*.scope:** app-.scope.d/10-cachyos-app-defaults.conf aplica a mesma política graphical/none. A implementação genérica foi validada no user manager do host pelo relatório 028 de 30/12/2026 08:11 UTC, com systemd CLI 263. O resultado global foi PASS: o drop-in genérico foi carregado e aplicado a um scope app-*; o override de prefixo interativo prevaleceu com app-interactive.slice/avoid; nome fora de app- não recebeu o genérico; nome escapado foi tratado corretamente.
- **Exceções:** padrões mais específicos continuam vencendo a regra de prefixo. Dolphin, Ghostty e Kando recebem interactive/avoid; Kitty recebe interactive/avoid porque seu nome não começa com app-. Componentes essenciais session_graphical mantêm seus mapeamentos próprios quando aplicável.
- **Unidades fora de app-:** nomes como kitty-*.scope, uruntime-*.scope e tmux-spawn-*.scope não são capturados pela regra de scopes. Devem ser avaliados pela unidade real e pela relação com o processo pai; não criar associações por semelhança nominal.

A prova host também confirmou a preservação dos três scopes app-* que já estavam ativos antes do reload, incluindo o estado de Slice/OOM, e preservou o drop-in legítimo 10-desktop-oomd-defaults.conf da fase 06 em app-.scope.d. A limpeza por identidade, o segundo daemon-reload e a verificação pós-limpeza passaram. Esse arquivo da fase 06 é independente do drop-in genérico de produção e jamais deve ser removido, substituído ou incorporado ao manifesto da fase 08.

A fase 08 agora gera e valida os dois padrões genéricos. A auditoria 012 e a auditoria runtime 016 classificam serviços/scopes app-* sem override como DEFAULT_SERVICE/DEFAULT_SCOPE. O catálogo remove padrões gráficos redundantes de AppManager, Chromium e Vivaldi, mantendo somente as quatro exceções explícitas. A classificação generic_scope representa somente o fallback de política, não a identificação funcional de um aplicativo. Por isso, o coletor 023 continua investigando generic_scope como candidato sem identidade para correlacionar processos e cgroups; os dois coletores respondem perguntas diferentes. A validação host da busca por prefixo não instala, por si só, a configuração persistente: a instalação é uma etapa separada, submetida ao preflight 014, ao instalador guardado 015 e à pós-auditoria read-only 012. O plano esperado em relação ao manifesto host é CREATE=1, KEEP=12, UPDATE=1 e REMOVE=2. O registro específico de AppManager não estava no manifesto instalado e não é contado como remoção.

A implementação não move retroativamente processos de unidades já carregadas. A sincronização pode executar daemon-reload e configurar drop-ins para novas instâncias; um scope que já estava ativo pode conservar a slice anterior até ser criado novamente. A instalação deve manter esta distinção explícita nos avisos e na auditoria.

### 8.4 Limites e pendências de scopes

Drop-ins systemd classificam unidades systemd; não interceptam fork() nem movem processos filhos arbitrários. Processos que continuam dentro do cgroup do launcher herdam aquela localização. A política da janela principal, por si só, não prova que workers ou auxiliares estejam na mesma slice.

As exceções explícitas de scope mantidas no catálogo são:
- Dolphin: app-org.kde.dolphin-.scope → interactive/avoid;
- Ghostty: app-ghostty-surface-transient-.scope → interactive/avoid;
- Kando: app-menu.kando.Kando-.scope → interactive/avoid;
- Kitty: kitty-.scope → interactive/avoid.

A antiga regra manual do Kando que apontava para session-graphical.slice foi migrada pela fase 08. O drop-in 20-session-graphical.conf foi removido somente após conferência de conteúdo exato; o manifesto guarda seu conteúdo em legacy_removed para eventual rollback transacional. O drop-in gerenciado atual coloca o scope Kando em app-interactive.slice/avoid. Não recriar o arquivo antigo.

AppManager, Chromium, Vivaldi e Desktop Plus começam com app- e recebem graphical/none pela regra genérica; não cadastrar um override individual apenas para repetir o default. Os scopes uruntime-AppManager-* e uruntime-fuse-AppManager-* não começam com app- e continuam sem classificação nesta etapa. tmux-spawn-*.scope também fica fora da regra genérica e deve acompanhar a slice do servidor tmux/processo pai, conforme o mecanismo upstream. Não atribuir essas unidades a graphical/interactive sem evidência.

KIO permanece uma lacuna funcional distinta: operações locais file:// podem executar no próprio Dolphin, enquanto outros protocolos podem criar workers externos. A política do Dolphin cobre as unidades registradas, mas não prova que cada worker/thread ou operação de transferência esteja integralmente no cgroup esperado. Não concluir cobertura completa sem observar uma operação real e separar contadores hierárquicos que podem se sobrepor.

A auditoria runtime e a auditoria de scopes são fotografias das unidades carregadas; zero correspondências não prova ausência histórica. Valores de Slice/OOM divergentes em unidades ativas são evidências para revisão, não autorização para mover processos ou alterar políticas manualmente.


### 8.5 Launchers

Os launchers devem continuar usando seus mecanismos nativos. O systemd classifica serviços/scopes já criados por esses mecanismos; a fonte central da classificação permanece `data/app-policy.toml` + drop-ins gerados.

- Rofi: os atalhos SUPER+S e SUPER+SHIFT+S passam pelo executor `runapp`; preservar o comportamento de alternância abrir/fechar.
- Kando: serviço auxiliar e scope Electron estão registrados em `interactive`; a instalação fase 09 incluiu os drop-ins gerados pelo catálogo. Não recriar manualmente o override antigo.
- Dolphin/KIO: observar a unidade ou cgroup real do worker de transferência durante cópia/movimentação, para confirmar que a política interativa também alcança o trabalho.
- Ghostty: serviço criado pelo Hyprland e scope transitório criado pelo Rofi são caminhos distintos; verificar ambos em execução real.
- Kitty: pode criar scopes independentes ou manter filhos no cgroup principal; a regra `kitty-.scope` foi instalada, mas a atribuição runtime de cada processo deve continuar baseada em observação.
- Noctalia e Quickshell ficam na árvore de sessão por serem componentes essenciais do shell, não no grupo de aplicativos comuns.

Não reintroduzir classificadores duplicados em `programs_manager.lua` ou em outro gerenciador de aplicativos. Não alterar o comportamento dos launchers sem evidência de uma divergência concreta de unidade/cgroup.

**Resultado da etapa 10 (28/12/2026):** a revisão cruzada de evidências concluiu que os caminhos observados já estão cobertos pelo catálogo e pelos drop-ins gerados. Dolphin/KIO, Ghostty, Kitty, Kando, Vivaldi e Chromium tiveram suas unidades/processos observados nos grupos previstos; Firefox foi observado em serviço coberto pelo grupo padrão `graphical`. Rofi permanece explicitamente mapeado para `app-Hyprland-rofi@.service` em `interactive`; a própria entrada TOML registra confirmação anterior por execução real via `runapp`. A contagem zero nas fotografias recentes significa apenas que a unidade transitória não estava carregada naquele instante e não demonstra falha. Nenhum atalho, script de launcher, mecanismo nativo ou classificador foi alterado. O comportamento de alternância dos atalhos Rofi não foi medido nesta auditoria; permaneceu intocado. Detalhes e limites: `docs/stats/021_avaliacao_integracao_launchers.md`.
### 8.6 Auditoria inicial do contrato transacional da fase 08

A auditoria estática de 22/12/2026 confirmou que `src/08_app_policy.py` preserva um CLI especializado para gerir o catálogo e sincronizar drop-ins. A suíte dedicada `tests/test_phase08.py` foi criada como primeira camada de testes isolados. Ela cobre a leitura do catálogo versionado, padrões de unidades, validação/ambiguidade, precedência, geração das regras desejadas, aplicações pendentes, round-trip TOML, rejeição de symlink/traversal, conflitos de destinos existentes e a regra exata de migração do drop-in legado Kando. A primeira matriz CI encontrou dois erros de fixture: os padrões de prefixo dos testes estavam sem o sufixo obrigatório `.service`. A correção foi limitada aos dados de teste; nenhuma lógica de produção foi alterada. O ciclo completo de escrita, journal, recovery e rollback continua sem cobertura. A matriz CI `50970112841` aprovou 228 testes em Python 3.12 e 228 em Python 3.14, com `compileall` e sintaxe Bash PASS. As duas falhas da primeira execução foram exclusivamente fixtures sem sufixo `.service` e estão registradas em docs/stats/001_estado_consolidado_setup.md.

A revisão encontrou originalmente criação do diretório privado e do lock antes de despachar os modos de leitura. O registro 058 corrige esse comportamento: comandos de leitura usam flock compartilhado no diretório existente do catálogo, comandos de escrita usam flock exclusivo no mesmo diretório, e `sync --status`/`sync --dry-run` não criam diretório de estado nem lock file. O descritor de diretório é aberto com `O_DIRECTORY`/`O_NOFOLLOW`; a coordenação é advisory e cobre invocações que compartilham o mesmo diretório de catálogo. A matriz CI `50972022290` validou esse comportamento com 232 testes em Python 3.12 e 232 em Python 3.14, além de `compileall` e sintaxe Bash PASS. O histórico da primeira falha do harness e sua correção está em docs/stats/001_estado_consolidado_setup.md. A primeira CI `50971440033` compilou o código e aprovou o teste de serialização, mas três testes do CLI falharam por ausência do import `unittest.mock.patch`; o harness foi corrigido em docs/stats/001_estado_consolidado_setup.md, sem alteração de produção. O journal customizado guarda conteúdo anterior/gerado e o rollback compara bytes, sem uma identidade device/inode por objeto para CREATE/UPDATE/REMOVE. A leitura normal após um teste de symlink e a validação incompleta de ancestrais também precisam ser substituídas por uma fronteira uniforme no-follow e resistente a corridas.

A próxima integração deve preservar os comandos de catálogo e implementar suporte transacional completo a CREATE/KEEP/UPDATE/REMOVE, incluindo identidade, snapshots anteriores, rollback condicional e recuperação. `IdentityFileTransaction` sozinha não atende UPDATE/REMOVE. Nenhuma correção da fase 08 ou alteração de política/catalogue está autorizada apenas por esta auditoria. O relatório host 007 mais recente observou o override legado do scope Kando como ausente e os drop-ins service/scope gerados como exatos; não criar ou remover regras com base somente nessa observação.

### 8.7 Decisão de arquitetura para transação com identidade

A fase 08 requer CREATE/KEEP/UPDATE/REMOVE com recuperação e rollback por identidade de objeto. Nenhuma primitiva atual atende sozinha: `FileTransaction` não registra inode; `IdentityFileTransaction` é CREATE/KEEP-only. Não alterar esses contratos globais por conveniência da fase 08.

A implementação proposta é uma terceira abstração, `IdentityMutationTransaction`, em `setup_core/identity_mutation.py`. Captura identidade por descritor (device/inode, UID/GID, modo, tamanho, SHA-256 e link count), opera em caminhos relativos a dirfd com `O_DIRECTORY | O_NOFOLLOW`, e usa arquivos de stage/backup ocultos no mesmo diretório do destino.

- CREATE promove por hard link no-replace.
- KEEP apenas verifica objeto já gerenciado, sem adoção implícita.
- UPDATE usa `renameat2(RENAME_EXCHANGE)`; o stage passa a manter o objeto anterior como backup.
- REMOVE move o objeto para backup com `renameat2(RENAME_NOREPLACE)`.
- Rollback verifica identidades dos dois lados antes de exchange/restauração/remoção. Qualquer divergência preserva os objetos e deixa journal de recuperação.
- Journal versionado PREPARED/COMMITTED/rollback_failed é fsyncado antes de efeitos. Recovery examina identidades reais de destino/stage/backup, não confia só em flags de progresso. activation_pending permite retry do reload/validação.
- Backups da última sincronização permanecem disponíveis até rollback ou até a próxima sincronização estar totalmente confirmada.

O formato legado da fase 08 não contém inode: leitura/status pode reconhecê-lo estritamente, rollback é recusado e uma nova instalação só pode ser no-op após validação exata de todos os arquivos e do estado efetivo. UPDATE/REMOVE sobre estado legado falha fechado; nenhuma adoção/conversão automática.

A decisão detalhada e a matriz de aceitação estão em docs/stats/001_estado_consolidado_setup.md. `renameat2` foi testado somente como primitiva no ambiente Linux de desenvolvimento; nenhuma transação completa foi implementada ou executada no CachyOS. A fase 08 não deve ser instalada/revertida até que a suíte de crash/recovery/rollback esteja aprovada.

### 8.8 Primitivas de filesystem para a transação

A camada de baixo nível está em `src/setup_core/identity_mutation.py`: `DirectoryChain` abre e retém descritores da cadeia de diretórios com `O_DIRECTORY | O_NOFOLLOW`; `MutationObjectIdentity` e `capture_object_at()` registram device/inode, UID/GID, modo, tamanho e SHA-256; os helpers criam stages, promovem hard links no-replace, trocam objetos via `renameat2(RENAME_EXCHANGE)` e movem entradas via `RENAME_NOREPLACE`. A suíte `tests/test_identity_mutation.py` tem 14 casos isolados.

A sequência de CI dessa camada está encerrada: a primeira execução `50974173750` falhou apenas pela expectativa de modo do fixture sob `umask 077`, corrigida em docs/stats/001_estado_consolidado_setup.md. A execução `50974647916` encontrou a omissão de `identity_mutation.py` numa árvore intermediária, corrigida em docs/stats/001_estado_consolidado_setup.md. A CI final `50975055713` passou com 246 testes em Python 3.12 e 246 em Python 3.14, `compileall` e sintaxe Bash PASS, conforme docs/stats/001_estado_consolidado_setup.md. Isso valida as primitivas, não a transação de alto nível.

### 8.9 Primeiro núcleo file-level da transação identity mutation

Foi introduzido `src/setup_core/identity_mutation_transaction.py`, com `IdentityMutationRequest` e `IdentityMutationTransaction`, sem alterar `FileTransaction` ou `IdentityFileTransaction`. O núcleo implementa CREATE/KEEP/UPDATE/REMOVE por identidade de objeto e dirfd:
- CREATE usa stage e hard link no-replace;
- KEEP verifica a identidade explícita de um objeto pré-existente;
- UPDATE usa `renameat2(RENAME_EXCHANGE)` e mantém o objeto anterior como backup;
- REMOVE usa `renameat2(RENAME_NOREPLACE)` para guardar o objeto em backup.

O primeiro commit usava journal `identity-mutation-v1`. O commit seguinte confirmou a CI desse núcleo: Python 3.12 e 3.14, `compileall`, sintaxe Bash e suíte completa passaram no workflow `50987718803`. O registro 066 preserva a descrição da primeira implementação. A implementação corrente avança o journal para v2, descrito em 8.10; não migrar automaticamente um formato desconhecido ou anterior.

### 8.10 Ciclo de vida identity-safe dos diretórios-pai

O journal corrente usa `identity-mutation-v2` / schema 2 e possui uma tabela `directories`. Para cada diretório ausente usado por um CREATE, registra caminho, pai, identidade do pai, identidade capturada do diretório e nome temporário. A hierarquia permitida é percorrida componente a componente com `DirectoryChain`, `O_DIRECTORY | O_NOFOLLOW`, `lstat` e comparação de `fstat`. Symlinks e componentes que não sejam diretórios reais são recusados. KEEP/UPDATE/REMOVE não criam pais ausentes.

Diretórios novos não são criados diretamente no nome final. Um stage oculto e imprevisível `.identity-dir-<128-bit-hex>` é criado no próprio pai, aberto sem seguir symlinks, fixado em modo 0755 e sincronizado. A identidade é persistida enquanto o FD está aberto; a promoção ao nome final usa `renameat2(RENAME_NOREPLACE)`. O nome final é verificado contra o mesmo descritor. Antes de criar stages de arquivos, as operações CREATE recebem a identidade do diretório-pai criado e essa associação é persistida.

Rollback remove primeiro os objetos de arquivo e depois os diretórios em ordem inversa. Um stage/nome final só é removido por `rmdir` depois de confirmar identidade device/inode/owner/mode e somente se estiver vazio. Diretórios preexistentes não entram no journal e nunca são removidos. Se o diretório/stage existir sem identidade persistida, ou tiver sido substituído, o objeto é preservado e a transação fica `rollback_failed`. Verificações das identidades dos diretórios são repetidas antes e depois dos callbacks de ativação/validação e antes de COMMITTED.

A suíte tem 47 testes locais no harness temporário, ainda com a interface low-level substituída; a CI desta revisão com o módulo real está pendente. A implementação e suas fronteiras estão em docs/stats/001_estado_consolidado_setup.md. O formato v1 não é convertido automaticamente; a integração da fase 08 não deve ocorrer antes da CI e da conclusão da rotação de gerações/backups.

### 8.11 Handoff e rotação de gerações

O journal corrente usa `identity-mutation-v3` / schema 3 e registra `generation_id` e, temporariamente, `previous_generation`. Ao iniciar uma nova transação sobre uma geração COMMITTED, o journal PREPARED da nova geração inclui uma cópia validada da geração anterior. Os backups antigos permanecem intactos durante a preparação e a aplicação.

Se o novo sync for interrompido antes de COMMITTED, o recovery reverte suas mutações e restaura a geração anterior como journal ativo, preservando o rollback que existia antes do início. Após COMMITTED, a classe limpa os backups UPDATE/REMOVE da geração anterior. A limpeza usa identidade exata e é idempotente: backup ausente é aceito como cleanup parcial anterior; backup presente com outro inode/conteúdo é preservado e mantém `previous_generation` pendente no journal COMMITTED atual. `recover()` pode repetir a limpeza. Novos `apply()` e `rollback()` aguardam sua conclusão; `dry_run()` continua somente leitura e recusa uma geração com cleanup pendente.

Depois da limpeza, a geração atual mantém seus próprios backups e é o único ponto de rollback disponível. Reverter a geração atual restaura o estado anterior em arquivos, mas não reativa uma cadeia de gerações antigas já supersedidas. O schema v1/v2 não é convertido automaticamente.

Na limpeza de geração anterior, diretórios criados por ela não são removidos: podem ainda conter saídas utilizadas pela nova geração. Isso pode deixar diretórios vazios antigos, uma escolha conservadora para não remover diretórios ativos. O rollback da geração atual ainda remove, por identidade e apenas se vazios, os diretórios criados pela própria transação.

A implementação e a matriz de testes estão em docs/stats/001_estado_consolidado_setup.md. A CI do commit `527804c` passou no workflow `50990943808`, com jobs Python 3.12 e 3.14, compileall, Bash e suíte completa PASS; o registro de aprovação é docs/stats/001_estado_consolidado_setup.md. A CI v3 precisa passar em Python 3.12/3.14 antes da integração à fase 08. A compatibilidade legada e o fluxo `08_app_policy.py` continuam pendentes; não executar `sync --install` ou `sync --rollback`.


### 8.12 Integração da fase 08 ao transactor identity-v3

A sincronização da fase 08 agora usa `IdentityMutationTransaction` como fonte de identidade e rollback dos arquivos de política e do próprio manifesto. Cada drop-in desejado recebe CREATE, KEEP ou UPDATE conforme o objeto registrado na geração atual; os drop-ins anteriormente gerenciados que saíram do catálogo recebem REMOVE. O manifesto é um alvo adicional da mesma transação, portanto escrita do catálogo aplicado, promoção dos arquivos e ativação systemd compartilham o rollback identity-safe.

O fluxo novo grava `identity-transaction.json` e marca o manifesto com `transaction_kind=identity-mutation-v3`. O arquivo legado `last-transaction.json` não é mais criado. Os comandos do CLI e a geração a partir do TOML são preservados. O modo status é somente leitura; dry-run usa o planner do transactor sem criar estado privado. A primeira instalação cria o diretório de estado privado em modo 0700 e o transactor pode criar os diretórios de drop-in necessários por stages identity-safe.

Compatibilidade legada é deliberadamente estrita:
- manifesto/transação antigos sem a marca identity-v3 são reconhecidos apenas como estado legado;
- install só retorna no-op quando manifesto, catálogo, todos os drop-ins, transação COMMITTED e ausência do override legado Kando correspondem exatamente;
- divergência em estado legado bloqueia install/dry-run; nenhum arquivo é adotado, reescrito ou removido;
- rollback de estado legado é sempre recusado por falta de device/inode;
- manifesto identity-v3 sem journal correspondente, journal sem manifesto ou coexistência de journal novo e transação antiga são inconsistências e falham fechadas.

O único arquivo legado que pode ser removido na migração inicial é o override Kando com payload exato e caminho fixo previsto na especificação. Payload diferente é preservado e interrompe a sincronização. A ausência do override não cria esse arquivo. O catálogo TOML não foi modificado.

A CI desta integração ainda está pendente. A suíte específica adiciona cenários de primeira instalação, atualização/rollback, estado legado exato e divergente, recusa de adoção, migração Kando exata e dry-run sem escrita. Não executar `sync --install` ou `sync --rollback` no host antes da CI e de um coletor somente leitura.

O override Kando só é elegível à remoção quando o catálogo também gera a regra de scope substituta exata; o dry-run aplica a mesma condição. Um override sem regra substituta é preservado e bloqueia a operação.

### 8.13 Preservação recuperável do estado gerenciado após rollback da fase 08

O rollback de uma geração COMMITTED restaura os objetos anteriores por identidade. Antes de iniciar qualquer reversão, o CLI deriva uma geração-alvo somente com operações KEEP para os objetos do estado anterior cuja identidade `before` está registrada no journal revertido. O override Kando legado é excluído dessa reancoragem, pois era um objeto externo conhecido, não um arquivo gerenciado.

A intenção de reancoragem é persistida pelo transactor antes de alterar os arquivos: a geração KEEP validada é gravada como alvo de recuperação em `previous_generation` do journal corrente, cujo estado passa a `rollback_failed`. O rollback então restaura os objetos por identidade. Somente depois de todas as operações, callbacks e validações terminarem sem divergências o transactor promove atomicamente a geração KEEP como journal ativo. Se houver interrupção antes, durante ou depois da restauração dos arquivos, `recover()` retoma a reversão de modo idempotente e promove o mesmo alvo persistido. Assim não existe janela entre apagar o journal revertido e criar o journal KEEP.

Esse journal KEEP permite novas sincronizações sem adotar arquivos existentes. Se a geração ativa já contém somente KEEP e não possui diretórios criados, sync --rollback é um no-op e preserva o journal. O primeiro rollback da primeira instalação, composta de CREATE, não tem objetos anteriores para reancorar e remove manifesto, drop-ins e journal normalmente. A transação de ancoragem não ativa systemd nem altera os arquivos restaurados; a ativação/reload ocorreu no rollback anterior.
### 8.14 Estado da CI da integração

A correção do harness foi validada no workflow #80 (51144945374), com 307 testes em Python 3.12 e 3.14. A verificação de identidade do manifesto foi validada no workflow #82 (51147113070), com 308 testes em cada versão, e os commits documentais correspondentes passaram nos workflows #83 (51147525524) e #85 (51149647252), com 308 e 309 testes em cada versão, respectivamente. A correção de durabilidade da reancoragem descrita em 8.13 foi validada no workflow #84 (51148893380), com 309 testes em Python 3.12 e 309 em Python 3.14. O coletor da fase 08, seus testes e a documentação passaram no workflow #86 (51150931196), com 319 testes em Python 3.12 e 319 em Python 3.14. Nenhuma dessas execuções constitui validação host. Não executar install/rollback no CachyOS para testar.

A revisão de diagnóstico do coletor host — separação owner/mode e estado `NOT_RUN` para comandos bloqueados — passou no workflow #90 (`51156753406`), com 321 testes em Python 3.12 e 321 testes em Python 3.14. A coleta host aguarda nova execução; nenhuma permissão/ownership foi alterada e nenhuma instalação foi executada. A adoção da documentação de status numerados passou no workflow #91 (`51158280084`), com 321 testes em Python 3.12 e 321 em Python 3.14.

### 8.15 Coleta host somente leitura da fase 08

O coletor `tools/info/010_auditar_fase08_readonly.py` é executado como usuário normal e deve:
- compilar fontes Python em memória e executar a suíte unittest completa;
- chamar exclusivamente `08_app_policy.py sync --status` e `sync --dry-run`, com stdin fechado, shell desativado e ambiente mínimo;
- recusar ancestry privada com symlink, componentes que não sejam diretórios, owner inesperado ou permissões compartilhadas inseguras;
- exigir para o diretório privado de estado owner igual ao usuário atual e modo exato 0700; para manifesto/journals, exigir arquivo regular, owner atual, modo 0600 e link count 1;
- reportar separadamente as classes allowlisted do owner e do modo do diretório privado, sem valores numéricos;
- quando o diretório bloquear o preflight por modo, classificar independentemente os metadados de `manifest.json`, `identity-transaction.json` e `last-transaction.json` por `lstat`, sem abrir seu conteúdo;
- marcar os comandos como `NOT_RUN` quando o preflight bloquear a invocação; nunca representar como erro do subprocesso um comando que não foi iniciado;
- capturar snapshots antes/depois do catálogo, diretório privado, manifesto, journals, diretório systemd e caminhos de drop-ins gerenciados;
- preservar no relatório somente resultados, contagens, estados allowlisted, IDs estáticos de testes e nomes de classes de exceção;
- descartar stdout/stderr bruto e não registrar caminhos absolutos, nomes/UID/GID, hostname, conteúdo, hashes ou identificadores da máquina;
- gravar relatório novo em `log/info/` com modo privado.

A coleta não instala, reverte, recarrega/reinicia systemd, altera propriedades runtime, chama Polkit/pkexec/sudo nem executa o runner central. Um resultado PASS confirma somente que os modos de leitura e os snapshots permaneceram estáveis naquele momento; não autoriza instalação. A saída do dry-run contém conteúdo gerado e deve permanecer somente em memória, nunca no relatório.

### 8.16 Primeiro resultado host da fase 08

O relatório `log/info/010_fase08_auditoria_somente_leitura_20261222T195741_327622Z.txt` registrou: 61 fontes compiladas, 319 testes PASS, ancestry privada PASS e snapshots antes/depois PASS. O diretório privado da fase 08 foi classificado como `UNSAFE_METADATA`; a primeira versão do coletor não separava owner e modo. Por isso, o preflight bloqueou a execução dos dois subprocessos e os reportou incorretamente como ERROR. O status e dry-run reais não foram executados; contagens de drop-ins não foram coletadas. Nenhuma configuração persistente foi escrita, nenhum daemon foi recarregado e install/rollback não foram invocados.

A segunda coleta refinada está registrada em §8.17. Ela confirmou que o owner do diretório é o esperado e que somente a classe do modo diverge; os comandos permaneceram `NOT_RUN`.

### 8.17 Segundo resultado host da fase 08

O relatório `log/info/010_fase08_auditoria_somente_leitura_20261222T201643_332196Z.txt` registrou 61 fontes compiladas, 321 testes PASS no Python 3.14.10, ancestry PASS e snapshot antes/depois PASS. O owner do diretório privado foi classificado como `EXPECTED`, mas seu modo não corresponde ao contrato exato `0700`. O gate permaneceu `BLOCKED_PRIVATE_STATE`; `sync --status` e `sync --dry-run` ficaram corretamente em `NOT_RUN`. O manifesto existe, mas o coletor retornou antes de verificar os metadados dos arquivos privados. Nenhum comando de instalação/reversão, controle systemd, Polkit ou sudo foi executado e nenhuma configuração persistente foi alterada. O commit do relatório passou no workflow #93, com os jobs Python 3.12 e 3.14 aprovados.

### 8.18 Inspeção independente dos metadados privados da fase 08

O coletor `tools/info/011_inspecionar_metadados_fase08_readonly.py` complementa a auditoria 010 sem tentar contornar o gate. Ele inspeciona separadamente, por `lstat`, o tipo, owner, modo, link count e tamanho dos três registros privados conhecidos: manifesto identity-v3, journal identity-v3 e journal legado. A inspeção dos arquivos continua mesmo quando o modo do diretório pai não é `0700`, desde que a estrutura possa ser percorrida com segurança. Nenhum conteúdo, hash ou identificador é lido ou reportado.

O coletor também compila fontes em memória, executa a suíte completa, verifica a ancestry e compara snapshots de metadados antes/depois. O snapshot inicial deve ser capturado antes da compilação/testes e o final depois de todas as inspeções, abrangendo a janela completa; snapshots consecutivos sem operações intermediárias não constituem evidência válida. Seu relatório distingue a integridade da coleta da conformidade dos metadados privados. Ele não executa `sync --status`, `sync --dry-run`, install, rollback, systemctl ou Polkit; não altera owner/permissões e não autoriza correção automática. A decisão sobre qualquer ajuste depende do relatório e deve preservar manifesto, journals e objetos existentes.

### 8.19 Revisão da janela de snapshot do coletor 011

A revisão estática encontrou que a primeira implementação capturava os snapshots antes/depois em sequência, após as inspeções, sem envolver nenhuma operação. O coletor foi corrigido para capturar o estado inicial antes da compilação/testes e o estado final após as inspeções de ancestry e dos arquivos privados. Um teste de regressão verifica explicitamente essa ordem. A CI anterior do coletor 011, workflow #94 (`51161461603`), passou com 324 testes em Python 3.12 e 324 em Python 3.14; a correção e o novo teste dependem da CI deste commit.

### 8.20 Handoff da coleta de metadados privados da fase 08

A janela de snapshot do coletor 011 foi corrigida e validada no workflow #95 (`51162193457`): 325 testes PASS em Python 3.12 e 325 em Python 3.14, com compilação e verificações de sintaxe também aprovadas. O commit de handoff acrescenta o `NEXT.sh` raiz como último commit antes da coleta. Sua única ação é mudar para `setup/` e executar `tools/info/011_inspecionar_metadados_fase08_readonly.py` como usuário normal. O coletor usa `lstat` para classificar manifesto e journals, não lê seus conteúdos, não executa comandos da fase 08 e não altera owner/modo. Depois deste commit, não criar novos commits até a revisão do relatório enviado pelo usuário. Não executar `chmod`, `chown`, `sync --install`, `sync --rollback`, systemctl, Polkit, sudo ou o runner central.

### 8.21 Correção restrita do modo do diretório privado da fase 08

O relatório `log/info/011_fase08_metadados_privados_20261222T203420_419088Z.txt` concluiu a coleta com snapshot PASS, 63 fontes compiladas e 325 testes PASS. O diretório privado continuou com owner `EXPECTED` e modo `OTHER`; a ancestry passou. Os metadados de `manifest.json` e `last-transaction.json` foram classificados como PASS; `identity-transaction.json` estava ausente. Nenhum conteúdo foi lido.

Com essa evidência, a única divergência observada é o modo do diretório. A ferramenta pontual `tools/maintenance/001_reparar_modo_diretorio_fase08.py` pode aplicar `0700` somente se revalidar todas as pré-condições: usuário não-root, ancestry segura sem symlinks, owner esperado, modo como única divergência, manifesto e journal legado regulares/privados e journal identity-v3 ausente. A operação abre a cadeia com `DirectoryChain`/no-follow e usa `fchmod` apenas no FD do diretório. Exige preservação da identidade do diretório, owner/grupo e metadados dos três arquivos privados; falha fechada diante de qualquer divergência. É idempotente e grava somente um relatório sanitizado de manutenção.

A correção não é recursiva, não muda owner/grupo, não abre ou modifica o conteúdo dos arquivos, não toca nos drop-ins, não ativa systemd e não executa install/rollback. Depois da correção, `NEXT.sh` executará o coletor 010, que verificará `sync --status` e `sync --dry-run` sob o preflight normal. A CI da nova ferramenta é pré-requisito para o handoff.

### 8.22 Classificação de drop-ins no status legado da fase 08

A revisão da saída de `_legacy_status()` mostrou que cada drop-in legado íntegro é marcado como `OK`, enquanto o coletor 010 só contava `EXACT`, `AUSENTE` e `ALTERADO`. Isso poderia produzir `managed_file_health: UNCLASSIFIED` e `RESULTADO_GLOBAL: FAIL` mesmo com `sync --status` e `sync --dry-run` retornando zero no caminho legado. O parser agora normaliza o marcador estático `OK` para a contagem `EXACT`; continua descartando caminhos e textos arbitrários. Um teste dedicado cobre duas linhas `OK`, uma `AUSENTE` e metadados privados que não devem aparecer no relatório. Esta correção não altera o componente de produção, o catálogo ou o host.

### 8.23 Correção da fixture do teste de status legado

A CI #100 (`51166378563`) falhou nos dois jobs somente no teste novo que verifica o marcador `OK`: a fixture escreveu os caracteres de escape `\\n` literalmente, sem separar as linhas. O parser recebeu uma única linha e não contou os marcadores seguintes. A fixture foi corrigida para construir explicitamente quatro linhas com `chr(10).join()`; a lógica do coletor e o código de produção da fase 08 não foram alterados. A nova CI é necessária antes do handoff.

### 8.24 Handoff final da correção de modo e auditoria fase 08

As ferramentas de manutenção restrita e de auditoria 010 passaram na matriz: workflow #98 (`51165813202`), 329 testes em Python 3.12 e 329 em Python 3.14; workflow #101 (`51166763538`), 330 testes em ambas as versões após a correção da fixture de `OK` legado. A remoção do entrypoint da coleta anterior passou no workflow #99 (`51166036882`). O commit final adiciona o `NEXT.sh` como último commit antes da interação. Ele executa `tools/maintenance/001_reparar_modo_diretorio_fase08.py` como usuário normal e, somente se a ferramenta concluir com sucesso, chama `tools/info/010_auditar_fase08_readonly.py`. A manutenção só pode aplicar `fchmod(0700)` no diretório se owner, ancestry, manifesto, journal legado e ausência do journal identity-v3 continuarem exatamente como revalidados; caso contrário aborta sem corrigir. Depois, o coletor executa somente `sync --status` e `sync --dry-run`. Não executar sudo, chown, alterações recursivas, install, rollback, systemd ou o runner central. Nenhum commit posterior será feito enquanto o resultado host estiver pendente.

### 8.25 Resultado final da manutenção restrita e auditoria host da fase 08

A execução de `NEXT.sh` gerou dois relatórios sanitizados, ambos aprovados. O relatório `log/info/012_fase08_modo_privado_20261222T205649_128089Z.txt` confirmou que as pré-condições revisadas continuavam válidas: ancestry segura, owner esperado, manifesto e journal legado com metadados aprovados e journal identity-v3 ausente. A ferramenta aplicou somente `fchmod(0700)` ao descritor do diretório privado. O modo final ficou `EXACT_0700`; identidade do diretório e metadados dos arquivos privados foram preservados. Nenhum owner/grupo, conteúdo, drop-in, configuração/runtime do systemd ou outro caminho foi alterado.

Em seguida, `log/info/010_fase08_auditoria_somente_leitura_20261222T205650_352039Z.txt` registrou 65 fontes Python compiladas, 330 testes PASS no Python 3.14.10, zero falhas e snapshot antes/depois PASS. A ancestry e o estado privado passaram; `sync --status` e `sync --dry-run` foram executados e retornaram PASS. Os nove arquivos gerenciados foram classificados como EXACT, sem ausentes ou alterados.

**Interpretação do estado legado:** o journal `identity-transaction.json` permaneceu ausente e `last-transaction.json` continuou sendo o registro legado somente leitura. O estado exato passou pela rota de no-op compatível; a indicação `NO_MANAGED_STATE` no dry-run não significa que a política tenha sido instalada nessa execução nem que o legado tenha sido convertido para identity-v3. Não houve `sync --install`, `sync --rollback`, reload/start systemd, Polkit ou sudo. A CI #103 (workflow `51167949418`) passou nos jobs Python 3.12 e 3.14.

A validação read-only da fase 08 está concluída. O próximo item do plano é revisar scopes e unidades transitórias de aplicações usando evidência atual do host; o catálogo TOML só deve mudar quando o mapeamento real estiver comprovado.

### 8.26 Preparação da auditoria read-only de scopes transitórios

Os relatórios históricos registraram scopes transitórios de Dolphin, Ghostty, Kitty e Vivaldi, além de scopes desconhecidos que não devem ser atribuídos a esses aplicativos por semelhança de nome. A coleta nova deve confirmar apenas o estado atualmente carregado no gerenciador systemd do usuário.

O coletor `tools/info/012_auditar_scopes_transitorios_readonly.py`:
- consulta `systemctl --user list-units --all` separadamente para `.scope` e `.service`;
- filtra nomes em memória por padrões allowlisted para Dolphin, Ghostty, Kitty, Vivaldi, Chromium, Firefox, Kando e Rofi;
- consulta somente `Id`, `LoadState`, `ActiveState`, `Slice` e `ManagedOOMPreference` das unidades correspondentes;
- usa o matcher de padrões do componente `08_app_policy.py` para comparar o grupo esperado no TOML, sem duplicar a lógica de precedência;
- grava apenas contagens agregadas por família, buckets fixos de slice/preferência e estados de alinhamento;
- descarta os nomes dinâmicos, PIDs, descrições, caminhos de cgroup, argumentos de processos, variáveis de ambiente e nomes de unidades fora da allowlist. Scopes não classificados contribuem somente para uma contagem agregada;
- não executa status/dry-run da fase 08, não inicia/para/recarrega unidades e não altera catálogo, drop-ins, propriedades ou cgroups.

O coletor `tools/info/012_auditar_scopes_transitorios_readonly.py` passou na CI #105 (workflow `51172357858`) e a atualização documental passou na CI #106 (workflow `51173191661`); ambas aprovaram Python 3.12 e 3.14. O handoff host final está registrado em `docs/stats/001_estado_consolidado_setup.md`, com `NEXT.sh` como último commit antes da execução.

A partir da raiz do repositório, executar `./NEXT.sh` como usuário normal, na sessão gráfica habitual, sem sudo. O script muda para `setup/` e chama apenas o coletor 012. Ele grava o relatório sanitizado em `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`. Para Ghostty, observar o mesmo caminho via Rofi do registro histórico; não iniciar transferências nem carga artificial. Não alterar `data/app-policy.toml` antes de revisar o relatório 013.

### 8.27 Resultado da auditoria host de scopes transitórios

O relatório sanitizado `log/info/013_auditar_scopes_transitorios_20261222T215216_217743Z.txt` foi coletado em 22/12/2026 às 21:52:16 UTC. O ambiente do user manager e a validação do catálogo passaram; as enumerações de scopes e serviços também passaram, sem falhas nas consultas individuais. `RESULTADO_GLOBAL: PASS` significa que a coleta terminou com integridade, não que todas as unidades estejam alinhadas com a política.

**Scopes encontrados (6):**
- Kitty: 3 ativos em `app-interactive.slice`, todos com `ManagedOOMPreference=none`, sem padrão explícito no catálogo.
- Vivaldi: 1 ativo em `app.slice`, preferência `none`, sem regra explícita para scope. O serviço Vivaldi carregado estava alinhado com o grupo padrão graphical.
- Chromium: 1 ativo em `app.slice`, preferência `none`, sem regra explícita para scope. O coletor agrega quatro formas possíveis de nome da família Chromium e não registra qual delas correspondeu; o prefixo real precisa ser identificado antes de cadastrar uma regra restrita.
- Kando: 1 ativo em `app-interactive.slice`, preferência `avoid`, regra explícita e alinhamento PASS.

Quatro scopes fora da allowlist foram descartados individualmente e só contribuíram para `scope_unclassified_total=4`; seus nomes não foram preservados. Não atribuir esses scopes a nenhum aplicativo.

**Serviços encontrados (3):**
- Kitty: 1 ativo, grupo interactive, `avoid`, regra explícita e alinhamento PASS.
- Vivaldi: 1 ativo, grupo graphical, `none`, coberto pela regra genérica de serviços e alinhado.
- Kando: 1 ativo, grupo interactive, `avoid`, regra explícita e alinhamento PASS.

Não foram encontrados scopes ou serviços allowlisted de Dolphin, Ghostty ou Firefox nesta fotografia. Isso não contradiz as observações históricas dos scopes Dolphin/Ghostty; apenas indica que não estavam carregados no instante da coleta. O relatório não confirma um worker KIO de transferência.

**Candidatos de política, ainda não aplicados:** Kitty poderia receber um prefixo explícito `kitty-.scope` em interactive; Vivaldi, `app-com.vivaldi.Vivaldi-.scope` em graphical. Para Chromium, identificar primeiro qual variante allowlisted foi observada. Dolphin e Ghostty continuam apoiados apenas por evidência histórica; KIO permanece por confirmar. Não criar regra genérica para scopes nem inferir cobertura por nome semelhante.

**Bloqueio observado naquela fotografia, antes da transição (superado pela seção 8.31):** o relatório de scopes ainda mostrava o host no estado legado content-only: `last-transaction.json` existia e o journal identity-v3 estava ausente. Naquele momento, o caminho aceitava esse estado somente como no-op exato e recusava alterações no `app-policy.toml`, pois os arquivos legados não possuíam identidades inode históricas. A transição posterior foi executada e verificada conforme a seção 8.31. Isso não autoriza inferir cobertura de scopes nem alterar automaticamente o catálogo; a revisão de cada unidade continua dependente de evidência.

A auditoria não executou instalação, rollback, daemon-reload, start/stop/restart, set-property, Polkit ou sudo.

### 8.28 Transição explícita do estado legado content-only para identity-v3

A transição é uma ação especializada e opt-in. O estado legado não contém device/inode; portanto, mesmo um arquivo de conteúdo idêntico pode ter sido substituído desde a criação do journal antigo. O código não pode provar a identidade histórica. A transição só pode ancorar as identidades observadas no momento da execução depois que a pessoa aceitar explicitamente esse risco. Nunca inferir adoção a partir de conteúdo por conta própria.

A CLI adiciona `sync --migrate-legacy`, distinta de `--install`. Ela exige terminal interativo e a frase exata `REANCORAR FASE08 LEGADO`. Antes do prompt e novamente após a confirmação, verifica:
- manifesto e `last-transaction.json` presentes, privados (owner/group atuais, modo 0600, arquivo regular sem hardlinks), com schema reconhecido;
- estado legado content-only exato para o hash atual do catálogo, o conjunto completo dos caminhos gerenciados, os conteúdos/metadata e a ausência do override legado Kando;
- cada drop-in desejado com conteúdo exato, owner/group atuais, modo 0644, inode capturado por no-follow e link count 1;
- ausência do journal identity-v3 e diretório privado com owner atual e modo 0700.

A única transação permitida contém:
- `KEEP` para cada drop-in já existente; não reescreve nenhum drop-in;
- `UPDATE` somente do manifesto, adicionando `transaction_kind=identity-mutation-v3`;
- `REMOVE` somente do `last-transaction.json`, mantendo seu objeto em backup identity-v3 dentro do mesmo diretório privado.

O transactor registra as identidades atuais e usa backup/rename por inode. Não há daemon-reload, start/stop, set-property, Polkit, sudo, instalação da política ou mudança de slice/propriedade. O catálogo TOML não muda. O `--status` e o `--dry-run` reconhecem o registro REMOVE e verificam o backup privado, sem exibir seu nome dinâmico.

**Reversibilidade:** se a geração de migração ainda for a geração ativa, `sync --rollback` reconhece sua forma exata e desfaz a transição sem reancorar uma geração KEEP, restaurando o manifesto e `last-transaction.json` legados e removendo o journal identity-v3. Depois de uma geração normal subsequente ser COMMITTED, a retenção do transactor finaliza o backup da geração anterior; o rollback passa então a seguir o contrato identity-v3 normal.

A operação deve falhar fechada diante de drift, campos desconhecidos no manifesto, arquivos privados com metadados diferentes, hardlinks/symlinks, journal coexistente, backup ausente/substituído, paths inesperados, ou ausência de TTY/confirmação literal. O teste automatizado usa somente diretórios temporários. A implementação passou na CI #110 (workflow 51184140972), em Python 3.12 e 3.14. O relatório 014 preserva a primeira tentativa host malsucedida (exit code 1) sem a mensagem da CLI; sua causa histórica permanece desconhecida. O diagnóstico 016 confirmou o estado legado exato e a prontidão para nova revisão, mas não executou nem autorizou a migração. A execução posterior por `NEXT.sh` e seu resultado estão registrados na seção 8.31; a pendência descrita nesta seção é histórica e foi superada.


### 8.29 Diagnóstico read-only após falha da tentativa legacy→identity-v3

A primeira execução host do handoff 017 terminou com código 1. O relatório 014 preserva apenas códigos de saída e garantias negativas; não preserva a mensagem de erro da CLI. Portanto, não é possível atribuir a falha a TTY, frase de confirmação, metadados, drift ou transação sem nova evidência. Não repetir a operação mutável por tentativa e erro.

O coletor tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py foi criado para classificar o estado atual sem chamar --migrate-legacy, apply, install, rollback ou recover. Ele verifica a ancestry e os metadados privados, classifica o schema do manifesto sem imprimir campos/valores, valida o estado legado exato, tenta capturar as identidades atuais dos arquivos privados e dos drop-ins, executa somente IdentityMutationTransaction.dry_run() e compara o plano ao contrato fixo KEEP/manifest-UPDATE/journal-REMOVE. Também executa os modos somente leitura sync --status e sync --dry-run, com saída descartada, e compara snapshots antes/depois.

O relatório 015 contém somente códigos e estados allowlisted, contagem esperada de drop-ins e códigos de saída. Não contém conteúdo/hash de arquivos, caminhos do host, nomes/UID/GID, PIDs, ambiente, mensagens de exceção ou saída bruta. A coleta não solicita TTY nem frase, não faz transação, não tenta recuperação e não chama systemd, Polkit ou sudo.

Mesmo que o preflight atual passe, isso não reconstrói a causa da execução anterior e não autoriza nova migração. Nesse caso, o resultado significa apenas que o estado atual está pronto para revisão; uma nova execução mutável deverá ser objeto de handoff separado e de nova confirmação explícita.

O primeiro relatório 015, gerado depois da correção do `AttributeError`, mostrou todos os pré-requisitos legados, metadados, plano transacional, `sync --status`, `sync --dry-run` e snapshot como `PASS`, mas terminou com `current_migration_preflight: BLOCKED`. A revisão do agregador identificou um falso bloqueio: `manifest_schema` é uma classificação e o valor válido é `EXACT_LEGACY_SCHEMA`, não `PASS`; o código comparava todos os campos pelo literal `PASS`. O agregador foi separado em `classify_current_preflight()`, que aceita somente o schema legado exato e mantém os gates de metadados, dry-run, comandos read-only e snapshot. Quatro regressões cobrem o estado válido, identity-v3, schema desconhecido e falhas de cada gate. A próxima coleta gera relatório 016, distinguindo a classificação corrigida do relatório 015 sem sobrescrever a evidência anterior.

A primeira execução do coletor 013 foi interrompida por uma falha de integração: o código chamava `BASE.inspect_private_files()`, método inexistente no coletor 010. O `AttributeError` ocorreu antes de `sync --status` e `sync --dry-run`; a coleta não produziu relatório e não alterou arquivos do host. A correção implementa a classificação dos três arquivos privados no próprio coletor 013, usando exclusivamente `lstat` e validando tipo, owner, modo 0600, link count e tamanho, sem abrir conteúdo. Quatro testes de regressão cobrem arquivos ausentes, metadados, symlinks, hardlinks e o contrato do módulo auxiliar. A revisão de código passou na CI #115 (run 51201916606): compilação e 365 testes em Python 3.12 e 3.14. O handoff final recoloca `NEXT.sh` somente depois dessa aprovação.


### 8.30 Handoff interativo e verificação posterior da transição legacy→identity-v3

Depois da revisão do relatório 016, um novo handoff pode chamar uma única vez sync --migrate-legacy em terminal real. A CLI continua exigindo a frase literal REANCORAR FASE08 LEGADO depois de explicar que o journal content-only não preserva device/inode históricos. Não fornecer a frase automaticamente, não usar pipes/tee e não executar como root. A operação não instala políticas, não altera o TOML e não recarrega/controla systemd; seu contrato transacional é KEEP dos nove drop-ins, UPDATE do manifesto e REMOVE/backup do journal legado.

O wrapper preserva a saída da CLI apenas no terminal local e passa ao coletor somente seu código de saída. O coletor 013 gera 017_fase08_migracao_identity_<timestamp>.txt, contendo o exit code, classificação do manifesto/journal, status/dry-run e snapshot da fase somente leitura. Mensagens/tracebacks e paths da CLI não são armazenados. Falhas transacionais recebem um código de causa estático visível no terminal; causas não reconhecidas viram UNCLASSIFIED_TRANSACTION_FAILURE.

Se a migração for concluída, o resultado global exige manifesto identity-v3, journal COMMITTED, status/dry-run PASS e snapshot PASS. Se aparecer journal PREPARED/ROLLBACK_FAILED ou qualquer resultado inconsistente, a coleta para em REVIEW_REQUIRED. Não chamar recover, rollback ou repetir a migração automaticamente: o relatório deve ser revisado antes de qualquer ação corretiva. A reversibilidade especial permanece disponível na CLI, mas exige decisão e handoff próprios. O handoff descrito nesta seção foi executado; o resultado efetivo, inclusive as classificações `NOT_RUN`/`NOT_MEASURED`, está consolidado na seção 8.31.


### 8.31 Resultado do handoff executado — transição legacy→identity-v3

O relatório `log/info/017_fase08_migracao_identity_20261223T010732_858059Z.txt` foi gerado pelo coletor 013 chamado ao final do `NEXT.sh`. Portanto, é o relatório sanitizado do wrapper: recebe o código de saída da CLI `sync --migrate-legacy` e executa a pós-verificação read-only; não é uma captura de stdout/stderr da migração. O timestamp UTC `2026-12-23T01:07:32Z` corresponde a 22/12/2026 às 22:07:32 no fuso `America/Sao_Paulo`.

**Resultado confirmado pelo relatório:**
- `migration_command_invoked: YES` e `migration_command_exit_code: 0`;
- `manifest_schema: IDENTITY_V3` e `identity_journal_state: COMMITTED`;
- `legacy_journal_metadata: ABSENT`;
- catálogo, estado privado, ancestry, owner/modo do diretório e metadados privados classificados como `PASS`;
- `sync --status`, `sync --dry-run` e snapshot somente leitura em `PASS`;
- resultado global `MIGRATION_COMMITTED_AND_READONLY_VERIFIED`.

O relatório não autoriza ampliar essas conclusões. Ele registra `identity_dry_run_plan: NOT_RUN` e `private_identity_capture: NOT_RUN`; também registra como `NOT_MEASURED_BY_POSTCHECK` se o apply transacional foi tentado e se o journal/estado privado mudou durante a migração. A confirmação TTY também não foi medida pelo pós-coletor. Isso não contradiz os modos de CLI `sync --status` e `sync --dry-run`, que foram executados e passaram: são verificações distintas do campo `identity_dry_run_plan` do diagnóstico. A causa da falha histórica do relatório 014 permanece `NOT_RECONSTRUCTABLE_FROM_REPORT_014`.

**Decisão de continuidade:** a transição de schema está concluída conforme o resultado global do relatório 017; não repetir `sync --migrate-legacy`, não executar `recover`/rollback como confirmação e não presumir que a política de aplicações foi reinstalada. O relatório declara que catálogo e drop-ins não foram alterados pela migração, e não houve reload/controle systemd, install, rollback, Polkit ou sudo. `data/app-policy.toml` permanece sem alteração. A auditoria de scopes e a eventual atualização do catálogo continuam sendo trabalho separado, sujeito à evidência específica de cada unidade.

O handoff foi consumido e não há nova coleta ou comando de host pendente nesta etapa. Como não há necessidade de interação adicional com o computador, o arquivo raiz `NEXT.sh` foi removido antes do commit de consolidação.

### 8.32 Classificação sanitizada das variantes de scopes Chromium e Firefox

A revisão do coletor `tools/info/012_auditar_scopes_transitorios_readonly.py` corrige uma limitação da fotografia 013: a família Chromium aceitava quatro padrões de scope, mas o relatório agregava todos no mesmo bucket sem indicar qual padrão tinha sido observado. Agora cada unidade allowlisted recebe em memória um código fixo de variante, e o relatório preserva somente distribuições agregadas:

- scopes Chromium: `ORG_CHROMIUM_CAPITALIZED`, `ORG_CHROMIUM_LOWERCASE`, `GOOGLE_CHROME_APP_ID` e `SHORT_CHROMIUM_NAME`;
- scopes Firefox: `ORG_MOZILLA_FIREFOX` e `SHORT_FIREFOX_NAME`;
- serviços Firefox: `FIREFOX_SERVICE` e `FIREFOX_STABLE_SERVICE`.

O bucket `UNCLASSIFIED` contabiliza eventual divergência entre o conjunto de códigos e os padrões configurados. Famílias com um único padrão recebem internamente `SINGLE_PATTERN`, sem necessidade de expor esse código em distribuição. A separação da expressão de serviço Firefox em dois padrões preserva o mesmo conjunto de nomes anteriormente aceito.

Os códigos são enums definidos no código; não são derivados nem incluem PIDs, IDs, nomes dinâmicos, descrições, caminhos, argumentos de processos ou cgroups. O coletor continua consultando apenas `Id`, `LoadState`, `ActiveState`, `Slice` e `ManagedOOMPreference`, descartando a identidade retornada após verificar a igualdade com a unidade consultada. A validação das políticas usa o matcher de produção da fase 08.

**Limite sobre KIO:** esta auditoria enumera somente unidades `.scope`/`.service` allowlisted no gerenciador systemd do usuário. Não faz varredura de processos nem identifica workers KIO que não apareçam como unidade allowlisted. Portanto, KIO permanece não confirmado; não criar padrão de unidade ou regra de política a partir de suposição.

A revisão não muda `data/app-policy.toml`, drop-ins, slices, propriedades runtime ou unidades. O relatório 013 anterior continua sendo uma fotografia histórica e não identifica a variante Chromium. Uma nova coleta pelo coletor revisado é necessária antes de qualquer decisão de política; não gerar carga artificial nem iniciar aplicativos apenas para produzir evidência. O handoff host só deve ser publicado depois de CI aprovada.

### 8.33 Handoff final da auditoria revisada de scopes

A revisão do coletor 012 e seus testes foi aprovada na CI #127, workflow [51221687798](https://github.com/RedHatDarrow/lixeira/actions/runs/51221687798). Os jobs Python 3.12 e 3.14 concluíram com sucesso, cada um executando 378 testes; `compileall`, validação Bash do stub legado e verificação de sintaxe do entrypoint também passaram.

O commit de handoff adiciona o `NEXT.sh` raiz como último commit antes da execução no host. O script:
- recusa execução como root;
- deriva o caminho canônico `setup/` a partir da própria localização;
- executa somente `tools/info/012_auditar_scopes_transitorios_readonly.py` com `python3`;
- não chama status/dry-run da fase 08, install, rollback, recover, systemd de escrita, Polkit ou sudo.

Executar na raiz do repositório, em sessão gráfica do usuário e sem privilégios:
```bash
./NEXT.sh
```

O coletor grava um novo relatório sanitizado `setup/log/info/013_auditar_scopes_transitorios_<timestamp>.txt`, com agregados por família, estados de slice/OOM e distribuições dos códigos fixos de variante Chromium/Firefox. Nomes de unidades e identificadores dinâmicos não são preservados. O relatório continua limitado às unidades systemd allowlisted; não identifica processos ou workers KIO.

Não iniciar aplicativos, transferências ou cargas artificiais para produzir evidência. A coleta é apenas uma fotografia do que estiver carregado naturalmente no momento. Não alterar `data/app-policy.toml` com base no relatório antigo ou por inferência; revisar a nova fotografia antes de decidir qualquer regra. Após este commit, não publicar commits adicionais enquanto o handoff estiver pendente. Ao receber o relatório, revisá-lo e remover o `NEXT.sh` no commit de fechamento correspondente.

### 8.35 Correção de expectativa do teste do coletor de scopes

A primeira CI da atualização do catálogo, workflow #129 (run `51223422819`), compilou todas as fontes e passou as verificações Bash/entrypoint, mas falhou em um teste por versão. O teste `test_catalogue_expectation_uses_production_pattern_matcher` ainda esperava `UNDECLARED` para o scope Dolphin, embora o catálogo agora registre explicitamente esse prefixo como `interactive`. Não houve falha no matcher, na validação TOML ou nos testes dos quatro drop-ins adicionados. A correção substitui o caso histórico por exemplos sintéticos e verifica Dolphin, Kitty, Vivaldi, Chromium e Kando com suas classificações esperadas.

O relatório de auditoria já foi consumido. O `NEXT.sh` anterior, que apenas repetia a coleta de scopes, é removido neste commit. Nenhum novo comando de host está sendo solicitado neste passo; o próximo coletor read-only de `sync --status`/`sync --dry-run` ainda será preparado e validado antes de um novo handoff.



O relatório host `log/info/013_auditar_scopes_transitorios_20261223T015332_081454Z.txt` foi coletado em `2026-12-23T01:53:32Z` (22/12/2026 22:53:32 em America/Sao_Paulo). A coleta de scopes e serviços terminou com `PASS`, sem consultas individuais falhas, e registrou seis scopes allowlisted e cinco serviços. Três scopes fora da allowlist foram descartados sem preservar seus nomes.

**Decisões para o catálogo:**
| Família observada | Evidência de unidade | Grupo escolhido | Padrão registrado |
|---|---|---|---|
| Dolphin | 1 scope em `app.slice/none`; serviços em `app-interactive.slice/avoid` | interactive | `app-org.kde.dolphin-.scope` |
| Kitty | 2 scopes em `app-interactive.slice/none`; serviço alinhado em interactive/avoid | interactive | `kitty-.scope` |
| Vivaldi | 1 scope em `app.slice/none`; serviço alinhado ao padrão graphical | graphical | `app-com.vivaldi.Vivaldi-.scope` |
| Chromium | 1 scope `ORG_CHROMIUM_CAPITALIZED` em `app.slice/none` | graphical | `app-org.chromium.Chromium-.scope` |

O catálogo passou a conter onze aplicações e continua com três grupos. Chromium foi cadastrado no grupo padrão graphical; as outras três regras foram acrescentadas às entradas existentes. Testes validam os quatro padrões sintéticos com `select_matching_pattern()` e verificam que os quatro drop-ins esperados contêm o Slice e `ManagedOOMPreference` do grupo correto.

**Limites:** a fotografia não encontrou Ghostty nem Firefox; não se adicionaram regras para esses aplicativos. O coletor não enumera processos KIO; o worker de transferência continua não identificado. O scope Dolphin é mapeado ao mesmo grupo interactive dos serviços Dolphin, mas isso não prova que o worker KIO de transferência esteja abrangido.

**Estado de aplicação:** a alteração está somente na fonte de verdade versionada. O relatório foi coletado antes da edição do TOML; nenhum drop-in foi criado/alterado pelo coletor, e nenhum `sync --install` foi executado. Próxima etapa: CI; depois, um coletor read-only deve executar `sync --status` e `sync --dry-run`, registrar apenas o plano agregado e comparar o resultado com as quatro operações CREATE esperadas e a atualização do manifesto. A instalação identity-v3 será objeto de handoff próprio após revisão do dry-run.
 
### 8.36 Preflight read-only do novo catálogo de scopes

O coletor `tools/info/014_preflight_catalogo_scopes_readonly.py` prepara a validação host da alteração de catálogo registrada na seção 8.34. Ele:
- valida o TOML e os quatro padrões por meio de `select_matching_pattern()` e do gerador `build_desired()` da fase 08;
- executa exclusivamente `08_app_policy.py sync --status` e `sync --dry-run`, com stdin fechado, ambiente mínimo, timeout e saída capturada;
- reduz o plano a contagens fixas de CREATE/KEEP/UPDATE/REMOVE; o contrato esperado é 4 CREATE, 9 KEEP, 1 UPDATE do manifesto e nenhum REMOVE;
- captura antes/depois metadados e hashes em memória do TOML, manifesto, journal, drop-ins existentes/alvo e diretórios envolvidos; grava apenas o estado do snapshot;
- exige journal identity-v3 COMMITTED, ambos os comandos com exit code zero, plano exato e snapshot inalterado para produzir `RESULTADO_GLOBAL: PASS`.

O relatório `log/info/018_fase09_preflight_catalogo_scopes_<timestamp>.txt` não contém saída bruta, nomes/paths, conteúdos, hashes, geração do journal, IDs dinâmicos ou PIDs. O coletor não chama install, rollback, recover, daemon-reload, start/stop/restart, Polkit ou sudo. O relatório PASS é somente autorização para revisar o plano; a instalação deverá usar handoff separado.

### 8.37 Correção da contagem de drop-ins no teste do preflight

A primeira CI do coletor 014, workflow #131 (run `51224398248`), concluiu os passos de compilação e sintaxe, mas encontrou uma única falha de teste em Python 3.12 e 3.14: `test_repository_catalogue_has_the_four_audited_scope_mappings` esperava 14 arquivos em `build_desired()`, quando o resultado correto é 13.

A contagem correta é:
- nove drop-ins que já existem e devem permanecer em `KEEP`;
- quatro novos drop-ins de scope, que devem aparecer como `CREATE`;
- o manifesto identity-v3 é uma operação separada `UPDATE`, não integra o dicionário de drop-ins retornado por `build_desired()`.

Assim, o contrato agregado de `sync --dry-run` permanece `CREATE=4, KEEP=9, UPDATE=1, REMOVE=0`. O coletor e o código de produção não mudam; somente a asserção do teste passa de 14 para 13. Nenhum comando de host foi executado e `NEXT.sh` continua ausente. O reteste CI desta correção é obrigatório antes de publicar o handoff read-only.

### 8.38 CI aprovada do preflight de scopes

A revisão da contagem do plano passou na CI #132, workflow [51224769195](https://github.com/RedHatDarrow/lixeira/actions/runs/51224769195). Os dois jobs concluíram com sucesso: 391 testes em Python 3.12 e 391 em Python 3.14; compilação Python, sintaxe Bash e validação do entrypoint também passaram.

O teste confirma 13 arquivos de drop-in produzidos por `build_desired()`. A operação `UPDATE` do manifesto identity-v3 é separada; por isso, o contrato de plano continua `CREATE=4, KEEP=9, UPDATE=1, REMOVE=0`.

A preparação do handoff host está concluída. O próximo e último commit antes da intervenção adicionará `NEXT.sh`, que executará exclusivamente `tools/info/014_preflight_catalogo_scopes_readonly.py`. O coletor usa somente `sync --status` e `sync --dry-run`, compara snapshots e grava relatório agregado. Não instala nem recarrega systemd.

Após o commit com `NEXT.sh`, não publicar novos commits até receber e revisar o relatório host. A instalação identity-v3, caso o preflight retorne PASS e seu plano seja revisado, exigirá outro handoff explícito.


### 8.39 Instalação controlada do catálogo de scopes

O coletor tools/info/015_instalar_catalogo_scopes.py é o handoff dedicado de instalação após o relatório 018 PASS. Antes de qualquer alteração, ele repete:
- validação do TOML e dos quatro mapeamentos de scope pelo matcher de produção;
- validação da forma do catálogo: onze aplicações, cinco regras de scope, treze drop-ins desejados e nenhuma aplicação prioritária pendente;
- sync --status, com journal identity-v3 COMMITTED;
- sync --dry-run, exigindo CREATE=4, KEEP=9, UPDATE=1, REMOVE=0;
- snapshot inalterado entre as consultas somente leitura;
- execução como usuário normal, em terminal interativo, com XDG_RUNTIME_DIR real, privado e pertencente ao usuário e consulta read-only systemctl --user show-environment confirmando conexão com o user manager.

Somente quando todos os gates passam, o coletor chama uma única vez 08_app_policy.py sync --install, com stdin fechado e ambiente mínimo acrescido apenas do contexto necessário do user manager. A CLI da fase 08 preserva a transação identity-v3: valida identidade dos objetos, aplica os quatro novos drop-ins e o UPDATE do manifesto, solicita systemctl --user daemon-reload e valida as unidades carregadas. A saída da CLI pode ser exibida no terminal, mas não é gravada no relatório.

Depois da chamada, o coletor executa apenas sync --status, verifica journal COMMITTED, treze drop-ins registrados e treze estados EXACT, captura snapshot pós-instalação e grava relatório agregado log/info/019_fase09_instalacao_catalogo_scopes_<timestamp>.txt. Não grava paths, nomes de unidades, conteúdo, hashes, geração, PIDs ou saídas brutas. O coletor não chama rollback, recover, migrate-legacy ou comandos systemd diretamente. Se a fase 08 falhar, ela pode executar sua própria compensação transacional; o coletor não tenta recuperação automática.

Unidades carregadas antes da sincronização podem continuar com propriedades efetivas antigas, embora os drop-ins estejam instalados e o daemon-reload tenha concluído. A validação da fase 08 emite avisos agregados; reiniciar os aplicativos afetados é necessário para que novas instâncias recebam a política. Um relatório PASS não afirma que processos em execução foram movidos retroativamente.



### 8.40 CI aprovada do instalador controlado da fase 09

O coletor tools/info/015_instalar_catalogo_scopes.py e seus testes foram validados na CI #139 (run 51232385850). Os jobs Python 3.12 e Python 3.14 concluíram com sucesso, com 402 testes em cada versão, compileall, sintaxe Bash e validação do entrypoint.

A revisão adicionou uma consulta somente leitura systemctl --user --no-pager show-environment. O gate exige que o comando responda com sucesso, além de confirmar um XDG_RUNTIME_DIR real, privado e pertencente ao usuário. A saída do ambiente do user manager é descartada e nunca integra o relatório. Sem essa conexão, sem TTY ou diante de qualquer divergência do catálogo/plano/snapshot, o instalador não chama sync --install.

O estado desta revisão ainda é preparação: nenhum comando de instalação foi executado no host. O handoff raiz NEXT.sh permanece ausente até o commit final separado, depois da CI desta documentação.



### 8.41 Correção do gate antes da instalação

A primeira execução host do NEXT.sh do instalador 015 terminou com TypeError. A causa foi uma chamada incompleta a install_gate_state() em collect(): o resultado já obtido de user_manager_connection_state não era passado pelo argumento obrigatório manager_connection_state.

A chamada ocorria antes da condição if gate == READY e antes do bloco que invoca sync --install. Portanto, essa execução não chamou a instalação, não iniciou a transação identity-v3 e não executou daemon-reload. Nenhum relatório 019 foi criado. Não repetir o NEXT.sh antigo.

A correção passa manager_connection_state para o gate. O teste de regressão executa collect() com os pré-requisitos simulados e a consulta do user manager em FAIL; confirma installation_gate: BLOCKED, install_attempted: NO e que só as consultas sync --status e sync --dry-run foram chamadas. A CI desta correção precisa passar antes de publicar um novo handoff final.



### 8.42 CI aprovada da correção do gate do instalador 015

A correção do argumento manager_connection_state e o teste de regressão passaram na CI #142 (run 51237212095). Os jobs Python 3.12 e 3.14 concluíram com sucesso, com 403 testes em cada versão, além de compileall, sintaxe Bash e validação do entrypoint.

O teste exercita collect() com todos os pré-requisitos simulados e o user manager indisponível. Confirma que o gate fica BLOCKED, install_attempted permanece NO e apenas sync --status/sync --dry-run são chamados; sync --install não aparece na sequência. O erro do handoff anterior foi anterior ao bloco de instalação, portanto nenhuma aplicação de política ocorreu naquela tentativa.

A correção está validada, mas não se reutiliza o NEXT.sh anterior. O handoff atualizado será publicado em commit separado e será o último commit antes da nova execução host.


### 8.43 Resultado da instalação controlada do catálogo de scopes da fase 09

O handoff corrigido foi publicado no commit 29d0166ee588c757eaa8712d86bc28a60c66ea4b e executado no host. O relatório sanitizado `log/info/019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt` registra `RESULTADO_GLOBAL: PASS`.

O preflight imediato confirmou catálogo válido com 11 aplicações, cinco regras de scope, 13 drop-ins desejados e nenhuma aplicação pendente. O user manager respondeu, o terminal interativo estava pronto, o journal identity-v3 anterior estava COMMITTED e status/dry-run/snapshot passaram. O plano foi exatamente CREATE=4, KEEP=9, UPDATE=1 do manifesto e REMOVE=0.

A instalação foi tentada uma única vez e terminou com exit code 0. O daemon-reload foi confirmado. A pós-verificação confirmou status PASS, journal COMMITTED, 13 drop-ins registrados, EXACT=13, AUSENTE=0, ALTERADO=0 e snapshot PASS. O contador de avisos de reinício de unidades carregadas foi zero. A integridade persistente da instalação está confirmada.

O relatório não contém caminhos privados, nomes de unidades, conteúdo, hashes, identificadores dinâmicos, PIDs nem saída bruta. Nenhum comando explícito de rollback, recovery ou migração legacy foi invocado. O PASS valida o estado persistente e o journal; não significa que processos já em execução tenham sido movidos retroativamente. O relatório não sinaliza avisos de reinício, mas essa limitação conceitual continua válida.

Com o relatório revisado, não há outro comando de host pendente nesta etapa. O `NEXT.sh` consumido foi removido do repositório. KIO, Ghostty e Firefox continuam fora das inferências desta instalação.

### 8.44 Auditoria somente leitura do runtime da política de aplicativos

A instalação da fase 09 e seus 13 drop-ins foram confirmados no relatório 019.
Essa confirmação atesta persistência e journal, mas não mede a convergência
das unidades que já estavam carregadas nem o comportamento dos cgroups sob
carga. Antes de qualquer alteração no TOML ou no código, executar
`tools/info/016_auditar_runtime_politica_apps_readonly.py` pelo handoff
`NEXT.sh`.

O coletor consulta o system manager com `systemctl show` para verificar
MemoryLow de 4 GiB em `user.slice`, `user-UID.slice` e
`user@UID.service`; consulta o user manager para as slices de sessão
(`session.slice` e `session-graphical.slice`, 1 GiB cada) e a árvore de
aplicativos. Também consulta `oomctl dump` e arquivos de leitura do cgroup
v2. Compara slices e topologia OOMD com a política aprovada; usa o matcher
da fase 08 para verificar serviços/scopes catalogados; agrega memória, swap,
eventos/pressão, CPU/throttling e I/O por slice e grupo. A janela de
amostragem é configurável, com padrão atual de cinco minutos, permitindo
calcular deltas de contadores em observações mais longas. A coleta não executa
status/dry-run dos instaladores, install, rollback, recovery, daemon-reload,
Polkit, sudo ou controles de unidade.

O relatório `020_auditar_runtime_politica_apps_<timestamp>.txt` omite
nomes/unidades dinâmicas, PIDs, caminhos cgroup, IDs de dispositivos, conteúdo
bruto, argumentos e valores do ambiente. A telemetria por unidade agrega,
separadamente e por grupo, os estados de leitura de `memory.current`,
`cpu.stat` e `io.stat` nos buckets fixos PASS, MISSING, UNAVAILABLE,
INVALID, UNSAFE e OTHER; `cgroup_read_failed` permanece como total dos
resultados não PASS. Nenhum identificador dinâmico é necessário para essa
classificação.

A amostragem das slices e dos três ancestrais do system manager também expõe
CPU PSI (`cpu.pressure`), `memory.events.low` e deltas de contadores
allowlisted de reclaim/refault de `memory.stat` (`pgscan`, `pgsteal`,
variantes kswapd/direct e `workingset_refault_anon/file`). PSI/memória são
fotografias; eventos, CPU/I/O e contadores de `memory.stat` são cumulativos
e seus deltas só são calculados quando os dois pontos são válidos. Campos
ausentes ou não suportados aparecem como UNAVAILABLE, nunca como zero.

PASS significa apenas que as propriedades amostradas correspondem ao catálogo
e às slices esperadas; não prova desempenho sustentado nem ausência de workers
sem unidade allowlisted. A classificação global PASS não significa que todas
as métricas tenham sido lidas: as falhas de telemetria devem ser avaliadas
separadamente e não autorizam automaticamente alterações no catálogo.

### 8.45 Resultado da coleta da telemetria ampliada

O relatório `log/info/020_auditar_runtime_politica_apps_20261223T135454_224563Z.txt`
foi gerado em 23/12/2026 às 10:54:54 (America/Sao_Paulo), com janela de
amostragem de 3010 ms. Ambiente do user manager READY, catálogo PASS,
cgroup v2 READY, raiz do cgroup do usuário READY e resultado global PASS.

As seis slices e os três ancestrais do system manager ficaram alinhados com
as propriedades esperadas; topologia OOMD EXPECTED, um monitor de memória e
nenhum monitor de swap. As consultas de scopes e serviços passaram, sem
falhas de consulta nem divergências de política. A fotografia agregou quatro
scopes ativos reconhecidos e dez serviços ativos reconhecidos, com um scope
não classificado. A contagem anterior de dois scopes não classificados era
de outra fotografia; as quantidades são temporais e não identificam quais
unidades apareceram ou desapareceram.

A nova separação por arquivo mostrou, nas 14 unidades ativas catalogadas:
`memory.current` PASS em 14/14; `cpu.stat` PASS em 14/14; `io.stat`
MISSING em 14/14. Consequentemente, `cgroup_read_failed=14` corresponde
exatamente às leituras ausentes de `io.stat`; os agregados de I/O por
unidade não são utilizáveis e seus valores reportados como zero não provam
ausência de atividade. Nos snapshots de slice, `io.stat` estava disponível
em root, session, app, app-graphical e app-interactive; estava indisponível
em session-graphical.

CPU PSI e `memory.stat` foram lidos com estado PASS nas slices e nos
ancestrais amostrados. `memory.events.low` teve delta zero. Os contadores
allowlisted de pgscan/pgsteal e workingset refault não aumentaram na janela
curta. Os valores baixos de CPU PSI são apenas uma fotografia; não permitem
inferir responsividade sustentada.

Pela semântica do cgroup v2, a presença das interfaces de um controlador em
um cgroup filho depende de o controlador estar habilitado no
`cgroup.subtree_control` do pai. O padrão observado — `io.stat` disponível
em algumas slices, mas ausente em todas as unidades filhas amostradas — é
compatível com ausência de habilitação do controlador IO nos respectivos
pais imediatos, mas esta causa ainda não foi verificada diretamente. Uma
próxima coleta read-only deve comparar `cgroup.controllers` e
`cgroup.subtree_control` nos pais e não deve habilitar controladores nem
alterar pesos.

O relatório preserva as garantias de privacidade: nomes de unidades,
identificadores dinâmicos, PIDs, caminhos, dispositivos, conteúdos brutos e
valores de ambiente não foram escritos. Nenhuma política, propriedade,
unidade ou configuração persistente/runtime foi alterada. O NEXT.sh usado
para esta coleta foi consumido e será removido do repositório antes do commit
deste registro.

### 8.46 Resultado da auditoria sanitizada de scopes após o runtime

O relatório `log/info/013_auditar_scopes_transitorios_20261223T140614_249192Z.txt`
foi coletado em 23/12/2026 às 11:06:14 (America/Sao_Paulo). As pré-condições
do user manager e do catálogo passaram; as consultas de scopes e serviços
terminaram com PASS e o resultado global foi PASS.

A fotografia encontrou quatro scopes reconhecidos: dois Kitty, um Vivaldi
e um Kando. Todos os quatro estavam alinhados ao catálogo. Encontrou também
dois scopes não classificados, cujos nomes e identificadores foram
deliberadamente descartados. O coletor não permite atribuir finalidade ou
aplicativo a esses dois casos. A fotografia runtime anterior, coletada por
outro coletor, contou um scope não classificado; os números vêm de métodos
e instantes diferentes e não devem ser tratados como uma série comparável.

Foram reconhecidos três serviços: um Kitty, um Vivaldi e um Kando; todos
alinhados. Dolphin, Ghostty, Chromium e Firefox não tiveram unidades
correspondentes carregadas nesta fotografia. Isso não prova ausência de
processos, workers ou unidades fora dos padrões observados.

O relatório confirma que nomes de unidades, IDs dinâmicos, PIDs, descrições,
argumentos, caminhos, ambiente e saídas brutas não foram escritos. Nenhuma
configuração persistente, unidade, propriedade, cgroup ou estado runtime
foi alterado. A auditoria 012 foi consumida; seu `NEXT.sh` foi removido.
A contagem não autoriza regras genéricas nem alteração de
`data/app-policy.toml`.

### 8.47 Implementação do diagnóstico read-only do controlador IO

O coletor `tools/info/017_diagnosticar_io_controller_readonly.py` foi
preparado para investigar a ausência de `io.stat` observada nas 14 unidades
catalogadas da coleta runtime 016. O relatório de saída usa o prefixo
`021_diagnosticar_io_controller_<timestamp>.txt`.

A coleta lê somente `cgroup.controllers` e `cgroup.subtree_control`, por
descritores de diretório/arquivo read-only e sem seguir symlinks. Os destinos
são fixos: raiz cgroup v2, `user.slice`, slice do UID, `user@UID.service`
e as slices `session.slice`, `session-graphical.slice`, `app.slice`,
`app-graphical.slice` e `app-interactive.slice`. Caminhos e UID são
derivados localmente e nunca escritos no relatório.

O coletor consulta somente `systemctl --user list-units` e propriedades
allowlisted de scopes/serviços que correspondem ao catálogo pelo matcher
real da fase 08 (incluindo os serviços `app-` de grupo padrão). Valida se
o `ControlGroup` de cada unidade ativa corresponde a um filho direto da
slice informada por `Slice`. O relatório preserva apenas contagens por
tipo e por categoria fixa de slice, bem como falhas de consulta/verificação;
nomes, identificadores dinâmicos, PIDs, descrições, argumentos, caminhos,
dispositivos, conteúdo bruto e ambiente são descartados.

A distinção observada é importante: `cgroup.controllers` lista os
controladores disponíveis para habilitação naquele cgroup;
`cgroup.subtree_control` lista os controladores habilitados para controlar
a distribuição aos filhos imediatos. A presença de `io` em níveis
ancestrais e nos pais das unidades permite localizar onde a propagação
deixa de ocorrer. `PASS` significa que a fotografia foi lida e validada
integralmente; não significa que o controlador IO esteja habilitado.
A etapa é somente leitura: não escreve em `cgroup.subtree_control`, não
habilita/desabilita controladores, não altera IOWeight, unidades, slices,
drop-ins, catálogo ou qualquer política. O handoff de host só será publicado
após CI aprovada, em commit final separado.

### 8.48 CI e handoff host do diagnóstico IO

A implementação e os testes do coletor 017 passaram na CI
[#51355310052](https://github.com/RedHatDarrow/lixeira/actions/runs/51355310052):
439 testes em Python 3.12 e 439 em Python 3.14, além de compileall e
verificações de sintaxe Bash. O teste de importação usa a raiz do projeto
para localizar o coletor em `tools/info/`; a correção está
registrada no diário consolidado.

O handoff host final usa o `NEXT.sh` da raiz, que valida execução
como usuário normal, o symlink `PROJETO -> setup/`, a existência
segura do coletor e `python3`; depois executa somente
`tools/info/017_diagnosticar_io_controller_readonly.py`. O
relatório esperado é
`log/info/021_diagnosticar_io_controller_<timestamp>.txt`. Não
requer sudo, não inicia aplicativos/carga e não altera controladores,
pesos, unidades, cgroups, drop-ins, catálogo ou políticas. Este handoff é
o último commit antes da ação host; não publicar commits posteriores
enquanto o relatório não for sincronizado e revisado.

### 8.49 Resultado do diagnóstico read-only da propagação do controlador IO

O relatório `log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt` foi coletado em 23/12/2026 às
11:27:53 (America/Sao_Paulo). User manager READY, catálogo PASS, raiz
do user manager READY e cgroup v2 READY. As leituras de
`cgroup.controllers` e `cgroup.subtree_control`
passaram nos nove destinos fixos; as consultas de scopes/serviços e a
validação de seus pais imediatos também passaram. Resultado global PASS.

Na raiz cgroup v2, `user.slice`, slice do UID e
`user@UID.service`, o controlador `io` estava
disponível e habilitado para os filhos. O ramo de sessão diverge em
`session.slice`: `io` estava disponível, mas não
habilitado para os filhos. Consequentemente, em
`session-graphical.slice`, `io` já não estava
disponível e também não estava habilitado para seus filhos; dois scopes
ativos catalogados estavam nesse ramo.

No ramo de aplicativos, `app.slice` tinha
`io` disponível e habilitado para os filhos. Tanto
`app-graphical.slice` quanto
`app-interactive.slice` tinham o controlador disponível,
mas não o habilitavam para os próprios filhos. Havia seis unidades
catalogadas ativas no primeiro ramo e cinco no segundo. Portanto, os
13 cgroups de unidades ativas verificadas não recebiam interfaces do
controlador IO: dois pela interrupção em `session.slice` e
onze porque as duas slices de aplicativos não o repassavam às unidades.

A varredura encontrou quatro scopes correspondentes ao catálogo, todos
ativos e com pais verificados. Encontrou 14 serviços correspondentes,
dos quais nove ativos e cinco inativos; os nove ativos também tiveram
pais verificados. Não houve falhas de consulta nem pais não verificados.
A contagem de 13 unidades ativas difere da fotografia anterior de 14;
são instantes de coleta distintos e não demonstram, isoladamente, erro
ou tendência.

O achado explica estruturalmente por que `io.stat` estava
ausente nas unidades amostradas anteriormente. Não significa ausência
de atividade de I/O. A presença de `io` em
`app.slice` permite manter o controle de recursos entre as
slices filhas nesse nível; o `IOWeight` da slice interativa
não deve ser considerado automaticamente ineficaz. O que falta é a
propagação para dentro das slices e, portanto, a contabilidade/
observabilidade individual dos cgroups das unidades. A aplicação
proporcional do peso também depende do suporte do dispositivo/modelo
de controle do kernel.

O relatório confirma que nenhum nome, ID dinâmico, PID, caminho,
dispositivo, conteúdo bruto ou variável de ambiente foi escrito. Nenhum
controlador foi habilitado/desabilitado; nenhuma propriedade, unidade,
cgroup, política ou configuração persistente/runtime foi alterada.
O `NEXT.sh` do handoff foi consumido e removido no commit
de registro desta análise.

A documentação do kernel explica que `cgroup.controllers`
lista controladores disponíveis, enquanto
`cgroup.subtree_control` lista os habilitados para controlar
os filhos imediatos e criar as interfaces correspondentes. A
documentação systemd descreve `IOAccounting=` como a
configuração suportada para ativar contabilidade de I/O e propagar a
necessidade de accounting na hierarquia. Esse mecanismo fica como
candidato para uma avaliação separada, sem escrita direta em
`cgroup.subtree_control`; não foi aplicado nem testado
nesta etapa.


### 8.50 Revisão documental de IOAccounting e suporte portátil a IOWeight

A revisão documental foi concluída em 23/12/2026, sem alteração de código
funcional, política, configuração ou estado do host.

A documentação systemd registra que `IOAccounting=` controla o
controlador `io` na hierarquia unificada, ativa contabilidade de bloco e
existe desde systemd 230. O systemd habilita controladores quando unidades
têm configuração de resource-control e ativa os ancestrais/irmãos
necessários para respeitar a hierarquia. Há uma consequência relevante:
ligar `IOAccounting=` em uma unidade também o liga implicitamente nas
unidades contidas na mesma slice, nas slices ancestrais e nas unidades
contidas nelas. Isso pode tornar o accounting mais amplo que a unidade ou
slice indicada. A documentação não quantifica o overhead do accounting;
não presumir custo zero.

A documentação cgroup v2 separa:
- `io.stat`: contadores read-only de bytes e operações por dispositivo;
- `io.weight`: participação relativa de tempo de I/O entre cgroups irmãos;
- `io.cost.qos`: configuração do controlador IOCost, disponível na raiz
  cgroup e associado a `CONFIG_BLK_CGROUP_IOCOST`. O peso só é efetivo
  quando o controle do dispositivo é habilitado (`enable=1`); por padrão
  o mecanismo está desabilitado;
- BFQ: suporta cgroup v2 e compartilhamento proporcional, mas precisa
  ser o scheduler ativo no dispositivo e de `BFQ_GROUP_IOSCHED`.

O equipamento de referência não tem atualmente mecanismo efetivo de
controle proporcional de carga de I/O no caminho de armazenamento
utilizado. A política `IOWeight=300` permanece no projeto como intenção
portátil para hardware compatível; o valor configurado não deve ser
apresentado como enforcement comprovado no equipamento atual.

Decisões desta revisão:
1. Preservar `IOWeight=300` e não remover o recurso por causa da limitação
   do equipamento de referência.
2. Não trocar scheduler, ativar IOCost, habilitar accounting ou alterar
   unidades/cgroups nesta etapa.
3. A próxima implementação será um diagnóstico read-only e sanitizado de
   capacidade por dispositivo, distinguindo suporte ativo, mecanismo
   disponível porém inativo, ausência de suporte e resultado desconhecido.
   A agregação deve indicar `PARTIAL` quando os dispositivos de backing
   forem heterogêneos; jamais inferir suporte total de uma unidade isolada.
4. Avaliar separadamente um teste controlado de `IOAccounting=`, pois a
   propagação implícita pode envolver a árvore maior do user manager e o
   overhead local ainda é desconhecido.

Referências normativas:
- systemd resource control:
  https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html
- Linux cgroup v2:
  https://docs.kernel.org/admin-guide/cgroup-v2.html
- Linux BFQ:
  https://docs.kernel.org/block/bfq-iosched.html

Nenhuma coleta host foi solicitada ou executada. Nenhum arquivo de
configuração, scheduler, IOCost, controlador, peso, unidade, cgroup,
catálogo ou política instalada foi alterado.


### 8.51 Implementação do diagnóstico read-only de capacidade de I/O

O coletor `tools/info/018_diagnosticar_capacidade_io_readonly.py` foi
implementado para estimar se os dispositivos de backing dos filesystems
montados oferecem algum mecanismo de controle proporcional de I/O. Ele
não altera estado. Seu escopo é a capacidade do backend; não comprova que
`IOWeight` esteja propagado até uma unidade específica, pois isso depende
também da hierarquia cgroup já diagnosticada separadamente.

A descoberta combina:
- `/proc/self/mountinfo` para enumerar os filesystems visíveis e seus
  identificadores internos de dispositivo;
- `/sys/dev/block/` e a árvore `/sys/devices` para resolver partições e
  percorrer relações de dispositivos empilhados por `slaves`;
- `btrfs filesystem show --raw --mounted`, somente quando há Btrfs
  montado, para não assumir que um único dispositivo representa todo o
  filesystem multidispositivo;
- configuração do kernel, quando legível, para reconhecer
  `CONFIG_IOSCHED_BFQ`, `CONFIG_BFQ_GROUP_IOSCHED` e
  `CONFIG_BLK_CGROUP_IOCOST`;
- scheduler ativo por dispositivo e `io.cost.qos` na raiz cgroup v2.

O diagnóstico usa estados conservadores:
- `SUPPORTED`: BFQ está ativo com suporte hierárquico ou IOCost está
  habilitado para o dispositivo, e o controlador `io` está disponível;
- `AVAILABLE_INACTIVE`: mecanismo conhecido mas não ativo para aquele
  dispositivo, ou controlador `io` indisponível na raiz;
- `UNSUPPORTED`: as opções verificadas foram explicitamente desabilitadas
  ou não existem no dispositivo;
- `UNKNOWN`: leitura/configuração/topologia insuficiente, incluindo
  volumes loop/file-backed sem resolução completa;
- `PARTIAL`: dispositivos de backing com estados conhecidos diferentes.

O agregado será `UNKNOWN` se o mapeamento de qualquer parte relevante
estiver incompleto ou houver dispositivo com estado desconhecido. Não
inferir suporte completo de um dispositivo isolado. O relatório só grava
contagens e estados: não armazena nomes de dispositivos, major/minor,
fontes/mountpoints, UUIDs, labels, conteúdo de sysfs/configuração ou saída
bruta do Btrfs. O comando Btrfs é apenas `filesystem show`; não executa
balance, scrub, rescue nem qualquer operação de escrita.

O coletor 018 gera
`log/info/022_capacidade_controle_io_<timestamp>.txt`. A implementação e
os 456 testes em Python 3.12/3.14 passaram na CI #51372319615. O handoff
host será publicado em commit final separado contendo `NEXT.sh`; a coleta
ainda está pendente.

Uma particularidade do Btrfs foi tratada explicitamente: o major/minor
em mountinfo pode não identificar individualmente todos os dispositivos
membros. Quando há Btrfs montado, sua lista de dispositivos é obtida pela
consulta `btrfs filesystem show --raw --mounted`; se a contagem não
corresponder às entradas de dispositivos válidas, a topologia permanece
INCOMPLETE e a capacidade agregada é UNKNOWN. Os testes validam os links
`/sys/dev/block` de cada dispositivo final e a renderização real do
relatório sanitizado.

### 8.52 CI e handoff host do diagnóstico de capacidade de I/O

O coletor 018 e seus testes foram validados na CI #51372319615 em
23/12/2026. Python 3.12 e Python 3.14 passaram, cada um com 456 testes;
`compileall` e sintaxe Bash também passaram. A primeira CI #51371270642
falhou em dois fixtures sysfs incompletos; os links de dispositivos
finais foram corrigidos e os testes passaram na execução seguinte.

O commit de handoff contém o `NEXT.sh` da raiz como último commit antes da
execução host. Ele valida o symlink `PROJETO -> setup/` e executa somente
`tools/info/018_diagnosticar_capacidade_io_readonly.py` com Python 3,
como usuário normal. Não usar sudo. O coletor cria
`log/info/022_capacidade_controle_io_<timestamp>.txt`.

A coleta host ainda não foi executada. Não publicar commits adicionais
enquanto o usuário não executar o NEXT.sh e sincronizar o relatório para
revisão. O coletor não altera scheduler, IOCost, accounting, cgroups,
unidades, IOWeight, catálogo ou políticas.

### 8.53 Resultado da primeira coleta 022 e diagnóstico da incompletude

O relatório `log/info/022_capacidade_controle_io_20261223T160442_332023Z.txt`
foi sincronizado em 23/12/2026 às 13:04:42 locais. As leituras de
mountinfo, inventário Btrfs, configuração do kernel, controlador IO e
`io.cost.qos` passaram; havia um dispositivo de backing mapeado. O
relatório registrou BFQ e IOCost como disponíveis/inativos nesse
dispositivo, mas `backing_topology: INCOMPLETE` forçou a capacidade
agregada a `UNKNOWN` e o resultado global a REVIEW_REQUIRED. Portanto,
o relatório não constitui uma conclusão sobre suporte global do hardware.

A revisão de código identificou que `parse_mountinfo` tratava qualquer
filesystem não presente nas allowlists pseudo/remote como bloco local.
Isso torna montagens lógicas sem dispositivo de bloco direto (notadamente
`overlay` e `fuse.*`) um falso bloqueio mesmo quando seu armazenamento
real está em outro filesystem local já enumerado. A correção mantém
desconhecidos locais não mapeados como incompletos, mas reconhece e conta
separadamente overlay/FUSE lógicos; pseudo/remote também recebem contagem.

O relatório inicial também foi gravado em uma única linha porque a
renderização usava separador literal `\\n`, não newline. A versão
seguinte corrige para newline real e inclui buckets sanitizados para
mountinfo, inventário Btrfs e falhas de mapeamento sysfs/partições/slaves/
loops. Nenhum nome, caminho, major/minor, UUID, conteúdo bruto ou tipo
dinâmico será registrado.

A ausência de evidência completa permanece `UNKNOWN`; não inferir
`UNSUPPORTED` nem `SUPPORTED`. `IOAccounting`, scheduler, IOCost,
cgroups, unidades, IOWeight, catálogo e política não serão alterados.

### 8.54 CI da correção e segunda coleta do diagnóstico 018

A correção do coletor 018 foi validada pela CI #51378464753 em
23/12/2026:
- Python 3.12: 456 testes aprovados;
- Python 3.14: 456 testes aprovados;
- `compileall`: PASS;
- sintaxe Bash: PASS.

A versão 2.13 conta explicitamente montagens overlay/FUSE lógicas,
preserva desconhecidos locais como topologia incompleta, expõe somente
contagens sanitizadas de falhas em mountinfo/Btrfs/sysfs e gera relatório
com quebras de linha reais. Configuração IOCost ausente/desconhecida
produz UNKNOWN.

O novo `NEXT.sh` é publicado como último commit e executa exclusivamente
o coletor 018 read-only, como usuário normal e sem sudo. A segunda coleta
é necessária para verificar se a topologia pode ser fechada; se não,
os novos buckets identificam a classe da falha sem expor dispositivos,
paths ou mounts. Nenhuma configuração do host é alterada.

### 8.55 Terceira coleta 022 e classificação allowlist de mountinfo

O relatório `log/info/022_capacidade_controle_io_20261223T190623_034756Z.txt`
foi sincronizado no commit `937fb063cee334ca39ca1c7785724a83f05a691c`.
A coleta confirmou que o inventário Btrfs está completo: um filesystem,
um dispositivo declarado, um link sysfs válido, um registro `devinfo`
coerente e nenhum dispositivo marcado como ausente. O caminho reportado
pela ferramenta em userspace continuou sem validação
(`PATH_MISSING`), mas a interface sysfs permitiu recuperar a identidade
de forma completa e consistente.

Permaneceu uma montagem local não resolvida fora do inventário Btrfs:
`DEVICE_ENTRY_MISSING=1` e `mountinfo_unresolved_fs_other_total=1`.
Não houve falha de permissão, metadado inválido/divergente ou mountinfo
malformado. Como a coleta descarta o nome dinâmico do filesystem e a
origem/mountpoint, não é possível afirmar qual tipo foi agrupado em
`other`. Portanto, `backing_topology` continua INCOMPLETE,
`proportional_io_capacity` continua UNKNOWN e o resultado global é
REVIEW_REQUIRED. Os estados BFQ/IOCost observados no dispositivo Btrfs
mapeado não autorizam inferência sobre o dispositivo local não resolvido.

A próxima revisão amplia a allowlist fixa de classes de filesystem com
`fuseblk`, mantendo-o como filesystem local que requer resolução do
dispositivo em `/sys/dev/block`. Ele não é tratado como montagem lógica
`fuse`/`fuse.*` nem ignorado. Valores desconhecidos continuam no bucket
`other`; nenhum valor bruto, caminho, origem, nome de dispositivo ou
major/minor é registrado. A inclusão do bucket não pressupõe que a
montagem atual seja `fuseblk` e não torna a topologia completa quando a
resolução do dispositivo falha.

A revisão é exclusivamente diagnóstica. Não modifica scheduler,
IOCost, IOAccounting, controladores, cgroups, unidades, IOWeight,
catálogo ou política. A CI do ajuste de classificação e a próxima coleta
read-only ainda serão realizadas em handoffs separados.

### 8.56 CI #189 e preparação do quarto handoff de capacidade de I/O

A revisão 2.21 do coletor 018 foi aprovada pela CI #189
(`51416919723`), associada ao commit
`972fbc605acb1049bacfaa12f1ec2f962646be84`:
- Python 3.12: 467 testes aprovados;
- Python 3.14: 467 testes aprovados;
- `compileall`: PASS;
- sintaxe dos scripts Bash mantidos: PASS.

O teste novo confirma que `fuseblk` recebe contador allowlisted próprio,
permanece classificado como montagem local e não deixa de bloquear a
topologia quando a identidade em `/sys/dev/block` não pode ser resolvida.
As classes não reconhecidas continuam em `other`, sem qualquer relaxamento
da regra que mantém UNKNOWN diante de topologia incompleta.

O `NEXT.sh` usado na coleta anterior foi removido no commit da revisão.
O próximo handoff será adicionado em commit isolado final e executará
exclusivamente o coletor 018, como usuário normal e sem sudo. O relatório
seguinte continuará sendo sanitizado e gravado em
`log/info/022_capacidade_controle_io_<timestamp>.txt`.

O próximo comando host não altera scheduler, IOCost, IOAccounting,
controladores, cgroups, unidades, slices, IOWeight, catálogo ou políticas.
Após sincronizar o relatório, nenhuma alteração adicional será publicada
até sua revisão.
### 8.57 Catálogo kernel de filesystems sem dispositivo de bloco e quinta coleta 022

O quinto relatório,
`log/info/022_capacidade_controle_io_20261223T192646_320684Z.txt`,
foi sincronizado no commit `37804140097bac0dcd8dddc9e33cd50c88bbdbac`.
A topologia Btrfs continuou completa por sysfs (um link validado, um
registro devinfo coerente, nenhum dispositivo missing e uma recuperação).
O caminho userspace do Btrfs permaneceu PATH_MISSING, mas a recuperação
validada não dependeu desse alias.

Fora do Btrfs, continuou existindo uma montagem local sem resolução:
`DEVICE_ENTRY_MISSING=1`, `mountinfo_unresolved_fs_other_total=1`,
`mountinfo_unresolved_fs_fuseblk_total=0`. Não houve erro de permissão,
metadado inválido/divergente ou mountinfo malformado. O relatório mantém
`backing_topology: INCOMPLETE`, capacidade `UNKNOWN` e
`REVIEW_REQUIRED`. A coleta não permite identificar o tipo dinâmico dessa
montagem; não se deve inferir que seja fuseblk ou efivarfs.

A revisão 2.23 passa a ler `/proc/filesystems` em modo somente leitura.
Segundo `proc_filesystems(5)`, a marca `nodev` identifica filesystems que
não exigem dispositivo de bloco para serem montados. O coletor valida
estritamente a sintaxe e a unicidade da lista, usa os nomes somente em
memória e grava exclusivamente o estado da leitura, a quantidade de
entradas nodev e a quantidade de mounts classificados por essa lista.
Nomes de filesystem, origem, mountpoint, dispositivo e conteúdo bruto
continuam fora do relatório.

As listas estáticas atuais de pseudo/remote e logical continuam aplicadas.
Um filesystem registrado pelo kernel como nodev, mas ainda não presente
na lista estática, deixa de ser tratado como backing local. `fuseblk`
permanece fora desse tratamento quando não aparece com a marca nodev e
continua sujeito à resolução/validação de bloco no sysfs. Se
`/proc/filesystems` não puder ser lido ou tiver formato inválido, a coleta
é marcada como incompleta e a capacidade continua UNKNOWN; não há
fallback que permita uma conclusão positiva com o catálogo ausente.

A revisão é read-only e não altera scheduler, IOCost, IOAccounting,
controladores, cgroups, unidades, slices, IOWeight, catálogo de apps ou
políticas. CI e nova coleta host ainda pendentes.

Referências:
- https://man7.org/linux/man-pages/man5/proc_filesystems.5.html
- https://www.kernel.org/doc/html/latest/filesystems/efivarfs.html

### 8.58 Correção da fixture nodev e CI #194

A primeira validação da revisão 2.23 foi executada na CI #193
(`51421152165`). Compilação e sintaxe Bash passaram, mas a suíte Python
3.12 e 3.14 identificou a mesma falha no novo teste
`test_nodev_filesystem_catalog_parser_is_strict_and_does_not_classify_fuseblk`.
A fixture continha barras duplicadas antes de `n`, entregando ao parser
texto literal em vez de linhas separadas. Não foi identificada falha no
código de produção.

A fixture foi corrigida para construir cinco linhas reais e verificar
explicitamente `splitlines()`. O commit de correção é
`b21c01254b7b6c94212d506492e161650c7be930`. A CI #194
(`51421600987`) passou:
- Python 3.12: 470 testes;
- Python 3.14: 470 testes;
- `compileall`: PASS;
- sintaxe de todos os scripts Bash mantidos: PASS.

O `NEXT.sh` permanece ausente durante a etapa de implementação e
validação. O próximo handoff executará exclusivamente o coletor 018,
como usuário normal e sem sudo, para verificar se a montagem local não
resolvida na coleta anterior aparece no catálogo nodev. Se o catálogo
falhar na leitura ou validação, o relatório continuará REVIEW_REQUIRED/
UNKNOWN. Nenhuma política ou configuração do host será alterada.
### 8.59 Resultado da quinta coleta de capacidade de I/O e encerramento do handoff

A quinta coleta foi sincronizada no commit
`7dc0d07a5e4520ff88f52bc45fbc153bdeb08b5a`, com o relatório
`log/info/022_capacidade_controle_io_20261223T195905_484795Z.txt`.
A CI #197 (`51425183425`) passou em Python 3.12 e 3.14, com 470 testes
em cada runtime, `compileall` e verificações de sintaxe Bash/`NEXT.sh`.

O catálogo `/proc/filesystems` foi lido e validado (26 entradas). Uma
montagem foi classificada como `nodev`, removendo a única montagem local
não resolvida: `mountinfo_nodev_skipped_total=1`,
`mountinfo_unresolved_local_total=0`. Os demais contadores de falha de
resolução de mountinfo ficaram em zero e `backing_topology` passou a
`COMPLETE`.

O inventário Btrfs continuou estruturalmente completo. O caminho informado
pelo utilitário userspace permaneceu ausente, mas a recuperação por sysfs
validou um link de dispositivo, um registro devinfo e zero dispositivos
marcados como missing. O contador de erro do inventário registra essa
ausência do caminho userspace; a recuperação por sysfs passou todos os
gates. O mapeamento final identificou um dispositivo de backing, sem
falhas de mapeamento.

A capacidade agregada foi `AVAILABLE_INACTIVE`: BFQ ativo em zero
dispositivos e disponível/inativo em um; IOCost habilitado em zero e
disponível/inativo em um. O controlador `io` estava disponível na raiz
e a leitura de `io.cost.qos` passou. Nenhum mecanismo estava ativo para
o dispositivo. Essa classificação descreve os recursos reconhecidos
pelo kernel e seu estado observado; não prova, isoladamente, suporte
efetivo do caminho físico nem enforcement de `IOWeight`.

O `RESULTADO_GLOBAL: PASS` indica que a coleta ficou estruturalmente
completa, não que o controle proporcional esteja em operação. A auditoria
anterior do controlador (relatório 021) continua relevante: `io` não
estava habilitado para os filhos de `session.slice`,
`app-graphical.slice` e `app-interactive.slice`, que continham 13
unidades ativas catalogadas. A presença do controlador na raiz não
corrige essa propagação ausente.

A decisão do diário consolidado permanece: o equipamento/caminho de referência
não tem controle efetivo de carga de I/O em uso. Não ativar BFQ, não
configurar `io.cost.qos`, não habilitar `IOAccounting` ou controladores,
não alterar slices, unidades, cgroups, `IOWeight`, catálogo ou políticas.
O valor portátil `IOWeight=300` permanece como intenção para outros
equipamentos compatíveis. Nenhuma configuração host foi alterada nesta
coleta.

O quinto handoff foi consumido. Como não há nova ação host necessária
nesta etapa, `NEXT.sh` deve ficar ausente. Uma futura máquina/caminho
de armazenamento deve passar por uma nova coleta read-only antes de
qualquer conclusão específica; nenhum resultado desta máquina deve ser
generalizado para outros hardwares.

### 8.60 CI #198 do registro do resultado e encerramento definitivo do handoff

O commit documental `4e08c2a6bc485deb59d3db83c7e6187ef2e3de10`
registrou o resultado da quinta coleta, atualizou a SPEC para 2.25,
adicionou o diário consolidado e removeu o `NEXT.sh` consumido.

A CI #198 (`51426534467`) foi concluída com sucesso:
- Python 3.12: 470 testes aprovados;
- Python 3.14: 470 testes aprovados;
- `compileall`: PASS;
- sintaxe Bash mantida e validação do entrypoint quando presente: PASS.

A validação não executa comandos no host. O `NEXT.sh` permanece ausente,
não há coleta adicional pendente e nenhuma configuração de scheduler,
IOCost, accounting, controlador, cgroup, unidade, slice, peso ou política
foi alterada. O diagnóstico de capacidade de I/O desta máquina está
documentado e encerrado; a intenção portátil `IOWeight=300` é preservada
para avaliação em equipamentos compatíveis. Qualquer nova investigação
deve partir de uma necessidade distinta e permanecer read-only até que
uma decisão explícita autorize outra ação.

### 8.61 Janela ampliada de amostragem runtime do coletor 016

A auditoria runtime 016 deixa de usar a janela curta fixa de 3 segundos e
passa a aguardar 60 segundos entre os snapshots inicial e final dos arquivos
cgroup allowlisted. O relatório registra `sample_target_seconds` e a duração
efetiva `sample_window_ms`; a duração efetiva também inclui o tempo de leitura
dos snapshots. Quando a amostragem não é iniciada, o alvo reportado é zero.

A janela cobre deltas cumulativos de `cpu.stat`, `io.stat`,
`memory.events`, `memory.events.local` e os contadores allowlisted de
`memory.stat`. `memory.current`, swap corrente e médias PSI continuam sendo
fotografias nos dois extremos; deltas de gauges são diferenças entre os
snapshots, não séries temporais. O total PSI é cumulativo e pode ser comparado
entre os extremos.

O inventário de unidades/scopes e a consulta OOMD são executados depois da
janela e permanecem fotografias posteriores; não são monitoramento contínuo
durante os 60 segundos. A amostragem é observacional, não um benchmark, não
mede latência percebida e não prova desempenho sustentado. O usuário deve
executar o coletor durante uso normal e representativo do desktop, sem criar
workloads artificiais nem iniciar operações apenas para produzir atividade.

A alteração modifica somente o coletor read-only 016, testes e documentação.
Não altera catálogo, drop-ins, slices, controladores, pesos, unidades,
cgroups ou políticas. O resultado host desta janela ampliada ainda depende
de CI aprovada, handoff isolado via `NEXT.sh` e revisão do novo relatório.

### 8.62 CI #200 aprovada para a janela ampliada de runtime

A revisão do coletor 016 com janela-alvo de 60 segundos foi aprovada
pela CI #200 (`51626649142`), associada ao commit
`08b16d19e545dc4125709966ed3d45c232fffce8`:
- Python 3.12: 471 testes aprovados;
- Python 3.14: 471 testes aprovados;
- `compileall`: PASS;
- sintaxe dos scripts Bash mantidos e validação condicional do
  `NEXT.sh`: PASS.

A validação cobre a constante de 60 segundos e a presença do alvo e da
duração efetiva no relatório renderizado. Nenhuma coleta host foi executada.
O próximo handoff adicionará `NEXT.sh` em commit isolado para executar
somente o coletor 016 como usuário normal. Durante essa coleta, usar o
desktop normalmente; não iniciar workloads artificiais nem operações
somente para produzir métricas. A listagem de unidades e OOMD continua
sendo feita depois da janela de snapshots cgroup.

### 8.63 Resultado da janela runtime ampliada de 60 segundos

O relatório `log/info/020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt`
foi coletado em 24/12/2026 às 16:54:39 UTC. A janela-alvo foi 60 segundos
e a duração efetiva registrada foi 60.014 ms. User manager, catálogo,
cgroup v2 e raiz do cgroup do usuário passaram nas pré-condições; o resultado
global foi PASS. A CI #203 (`51629325760`) do commit que sincronizou o
relatório passou com 471 testes em Python 3.12 e 471 em Python 3.14,
`compileall` e verificações Bash.

As seis slices e os três ancestrais do system manager permaneceram alinhados
às propriedades esperadas; a topologia OOMD foi EXPECTED, com um monitor de
pressão de memória e nenhum monitor de swap. Não houve falhas nas consultas
das unidades nem divergências de política. A fotografia de scopes/serviços
contou quatro scopes ativos reconhecidos e uma scope em estado FAILED, além
de 14 serviços ativos reconhecidos e cinco inativos. Duas scopes continuaram
não classificadas. O relatório não permite identificar a scope falha ou as
duas não classificadas; não inferir sua identidade nem criar regras genéricas.

Durante a janela, `memory.current` e `cpu.stat` passaram em todas as
unidades ativas consultadas. `io.stat` ficou MISSING em todas as 18 unidades
ativas (quatro scopes e 14 serviços). Isso é compatível com a interrupção
conhecida de propagação do controlador IO até os filhos de
`session.slice`, `app-graphical.slice` e `app-interactive.slice`;
não significa ausência de I/O. Accounting disponível nas slices não prova
accounting individual em cada unidade nem enforcement de `IOWeight`.

Os contadores hierárquicos `memory.events.low` aumentaram em 117 no root,
39 em `session.slice` e 78 em `app.slice`; os valores de pais incluem
eventos de descendentes e não devem ser somados como eventos independentes.
O contador local `app-interactive.slice` registrou dez eventos. `high`,
`max`, `oom` e `oom_kill` não aumentaram. As médias de memória PSI
reportadas ficaram em zero; a média CPU PSI `some` em root/app foi baixa
(`avg10=0.19`, `avg60=0.05`). Houve incremento em `pgscan`/`pgsteal`
e em contadores de refault, sobretudo no ramo `app-graphical`. Esses valores
são contadores cumulativos de páginas; as contagens hierárquicas também se
sobrepõem entre pais e filhos. A ocorrência de `memory.events.low` é um
sinal de reclaim sob pressão apesar do limite low, não prova isolada de
configuração incorreta nem de perda de responsividade. Não ajustar MemoryLow
com base apenas nesta amostra.

O relatório preservou as garantias de privacidade e confirmou que não houve
alteração persistente/runtime, controle de unidades, daemon-reload,
instalação, rollback ou recovery. `RESULTADO_GLOBAL: PASS` atesta a coleta
e a correspondência das propriedades consultadas; não significa que todas
as interfaces opcionais estejam disponíveis, não substitui benchmark e não
prova desempenho sustentado.

O handoff foi consumido e `NEXT.sh` foi removido no commit que registra
este resultado. A próxima observação de cobertura é KIO/Dolphin durante
transferência real, somente leitura. O diagnóstico deverá contemplar que
KIO local `file://` pode executar dentro do processo Dolphin, enquanto
outros protocolos podem usar workers separados; ausência de worker externo
não será tratada como ausência de trabalho KIO. Nenhuma alteração de
catálogo, slices, controlador, IOWeight ou política está autorizada por
este resultado.

### 8.64 Coletor read-only de processos Dolphin/KIO

Foi implementado `tools/info/019_auditar_kio_dolphin_readonly.py` para
observar o processo Dolphin e eventuais workers externos KIO durante uma
transferência real, sem iniciar, pausar, sinalizar ou controlar processos.
O relatório sanitizado usa o prefixo
`023_auditar_kio_dolphin_<timestamp>.txt`.

A coleta:
- percorre somente diretórios numéricos de `/proc` pertencentes ao UID
  atual e reconhece apenas os nomes exatos de `comm` `dolphin` e
  `kioworker`;
- lê somente `comm`, `stat`, `cgroup` e `io` dos processos allowlisted;
  não lê `cmdline`, executável, ambiente, descrições nem caminhos de origem
  ou destino da transferência;
- usa internamente o par PID + `starttime` para distinguir reutilização
  de PID e só calcula deltas de I/O entre observações consecutivas da mesma
  identidade;
- classifica o cgroup e a unidade em buckets fixos, incluindo
  `APP_INTERACTIVE`, `APP_GRAPHICAL`, `SESSION_GRAPHICAL`,
  `DOLPHIN_SERVICE` e `DOLPHIN_SCOPE`, sem registrar caminho, nome de
  unidade, UID ou identificador;
- amostra por 60 segundos, com intervalo-alvo de um segundo, agregando
  quantidade de processos únicos, observações, pico concorrente, estados de
  leitura e deltas de `rchar`, `wchar`, `syscr`, `syscw`,
  `read_bytes`, `write_bytes` e `cancelled_write_bytes`, separadamente
  para Dolphin e workers externos;
- grava o relatório com modo 0600, sem conteúdo bruto de `/proc`.

Os contadores Dolphin e worker **não devem ser somados**: `/proc/PID/io`
pode incluir I/O de filhos pelos quais o processo já aguardou. `rchar` e
`wchar` representam bytes retornados por chamadas de leitura/escrita;
`read_bytes` e `write_bytes` representam bytes efetivamente trazidos do
armazenamento ou enviados a ele. Os deltas são agregados por papel, mas
podem se sobrepor.

KIO local `file://` pode executar dentro do próprio processo Dolphin;
portanto, ausência de `kioworker` externo não significa ausência de trabalho
KIO. A ferramenta não instrumenta threads nem separa o trabalho local do
restante do Dolphin. Outros protocolos podem criar workers externos. Os
resultados descrevem somente processos que tenham sido observados durante a
janela; zero não prova ausência histórica nem confirma que uma transferência
estava ativa.

`RESULTADO_GLOBAL: PASS` indica que a enumeração de `/proc` terminou
dentro dos limites estruturais. Falhas de leitura de processos-alvo e de
`io` são apresentadas em contadores próprios e precisam ser avaliadas
separadamente. PASS não significa que Dolphin/worker foi detectado nem que
houve I/O. A coleta deve ser iniciada pelo usuário durante uma transferência
normal já em andamento; não gerar carga artificial para produzir métricas.

A implementação, os testes e a documentação passaram na CI #207
(`51634990025`): 486 testes em Python 3.12 e 486 em Python 3.14,
`compileall` e sintaxe Bash PASS. Nenhuma coleta host foi executada nesta
etapa. O catálogo TOML, drop-ins, unidades, slices, controladores, IOWeight
e políticas permanecem inalterados. O handoff host será publicado em
commit isolado somente depois da CI documental.

### 8.65 CI #208 aprovada para a implementação KIO/Dolphin

A CI #208 (`51635307981`), associada ao commit documental
`728ee082558ce2803f0dbc3ab72ca2b235400278`, foi concluída com sucesso:
- Python 3.12: 486 testes aprovados;
- Python 3.14: 486 testes aprovados;
- `compileall`: PASS;
- sintaxe dos scripts Bash e validação condicional do `NEXT.sh`: PASS.

Esta CI valida a documentação da auditoria read-only 019; a CI #207 já
havia validado seu código e testes. Nenhuma coleta foi executada no host.
O handoff seguinte executará exclusivamente o coletor 019. Ele deve ser
iniciado pelo usuário durante uma transferência real já em andamento;
não iniciar nem controlar a transferência pelo script. `NEXT.sh` será
publicado em commit isolado depois deste status.

### 8.66 Janela configurável da auditoria runtime 016

A janela do coletor `tools/info/016_auditar_runtime_politica_apps_readonly.py`
deixa de ser fixa em 60 segundos. A interface aceita
`--duration-seconds SECONDS`, com padrão de 300 segundos e limites
inclusivos de 60 a 1800 segundos. A validação ocorre antes de consultar
o host; valores fora do intervalo, não inteiros ou booleanos fornecidos
diretamente à função são rejeitados. O handoff de validação usa
explicitamente `--duration-seconds 300`.

O relatório mantém três campos temporais:
- `sample_target_seconds`: duração solicitada; permanece zero se as
  pré-condições impedirem o início da janela;
- `sample_window_ms`: tempo efetivo entre os snapshots cgroup, incluindo
  o custo das leituras inicial e final;
- `unit_sample_window_ms`: envelope das varreduras inicial/final e das
  consultas por unidade, que não são simultâneas para todas as unidades.

A janela continua comparando apenas os dois extremos, sem coleta
periódica intermediária. Deltas cumulativos de CPU, I/O, eventos de
memória, reclaim/refault e PSI são calculados entre os snapshots válidos.
Os campos PSI `total_delta_usec` já são emitidos pelo coletor e representam
a diferença do contador cumulativo; médias PSI, memória corrente e swap
continuam sendo fotografias. Inventário de unidades e consulta OOMD
ocorrem depois da janela, não durante todo o intervalo.

A janela padrão de cinco minutos melhora a oportunidade de observar
atividade normal, mas não constitui benchmark, não mede latência percebida
e não prova desempenho sustentado. O usuário deve iniciar a coleta durante
uso habitual e representativo do desktop; não criar carga artificial nem
iniciar transferências ou aplicativos apenas para produzir métricas.
Estados MISSING/UNAVAILABLE/INVALID/UNSAFE/OTHER continuam distintos de
zero. Deltas por unidade só são aceitos para a mesma identidade
`InvocationID` e o mesmo `ControlGroup`.

A alteração modifica apenas o coletor read-only 016, seus testes e
documentação. Não altera catálogo, drop-ins, slices, controladores, pesos,
unidades, cgroups ou políticas. A CI #219 (`51692130094`) foi aprovada:
489 testes em Python 3.12 e 489 em Python 3.14, `compileall` e sintaxe Bash
PASS. A validação host foi concluída em 24/12/2026: a janela efetiva foi 300.011 ms e RESULTADO_GLOBAL retornou PASS, com políticas, slices e OOMD alinhados. O resultado está em docs/stats/004_resultado_coleta_runtime_5min_2026-12-24.md; nenhuma configuração do host foi alterada.
### 8.67 Observação contínua e anotada de responsividade

Foi implementado tools/info/020_observar_responsividade_readonly.py
para observar sinais de pressão ao longo do uso cotidiano, complementando
a comparação de dois extremos do coletor 016. A janela padrão é de
900 segundos, amostrada a cada 10 segundos; os limites aceitos são
300–1800 segundos para duração e 5–30 segundos para intervalo. A validação
dos argumentos ocorre antes das consultas ao host.

Cada ciclo amostra somente seis categorias de cgroup obtidas por
systemctl show: ROOT, SESSION, APP, APP_GRAPHICAL, APP_INTERACTIVE e
SESSION_GRAPHICAL. Os caminhos concretos são mantidos apenas em memória e
validados pelo leitor nofollow do coletor 016. A allowlist de arquivos inclui
memory.current, memory.swap.current, memory.events, memory.events.local,
memory.stat, memory.pressure, cpu.stat, cpu.pressure, io.pressure e io.stat.
O relatório contém séries temporais com categorias fixas, estados de leitura,
gauges, médias PSI e deltas entre amostras consecutivas. Leituras ausentes,
inválidas ou inseguras não são convertidas em zero.

O usuário pode inserir no terminal os marcadores numéricos 0–3: normal,
pequeno atraso, lentidão perceptível ou travamento severo. Cada registro
contém somente o código, tempo transcorrido e índice da última amostra.
Texto livre é descartado; não há captura global de teclado ou enumeração
de processos. A linha q encerra a janela e o relatório identifica a execução
como parcial. O relatório usa o prefixo
024_observar_responsividade_<timestamp>.txt e modo 0600.

O coletor verifica propriedades das slices, ancestrais MemoryLow e topologia
OOMD antes e depois da janela. A execução é somente leitura: não executa
install, rollback, recovery, daemon-reload, set-property, comandos de
controle, alteração de cgroup, controlador, peso, catálogo ou política.
O estado COMPLETE significa apenas que a amostragem e as verificações
estruturais terminaram. Não é benchmark, não mede latência objetiva, FPS
ou frame time, e não prova causalidade entre PSI/reclaim/refault e marcadores
subjetivos. A coleta deve ocorrer durante uso habitual e representativo,
sem carga artificial.

A allowlist cgroup do coletor 016 foi estendida para permitir a leitura
adicional de io.pressure; a coleta 016 existente não passa a ler esse
arquivo nem altera seu relatório. A CI #224 aprovou implementação e testes,
e a CI #225 aprovou a sincronização documental: 501 testes por versão,
compileall e sintaxe Bash PASS. Nenhuma coleta host ocorreu nesta etapa.
O handoff read-only está publicado em NEXT.sh, em commit isolado, como
último commit antes da execução pelo usuário.


### 8.68 Handoff host da observação de responsividade

O arquivo NEXT.sh na raiz do repositório é o único ponto de entrada para a
coleta host desta etapa. Ele valida que o symlink PROJETO resolve para
setup/ e executa somente
tools/info/020_observar_responsividade_readonly.py, como usuário comum,
sem sudo ou pkexec. O script exige terminal interativo e não redireciona
entrada/saída. A duração e o intervalo são fixados explicitamente em
900 segundos e 10 segundos para esta execução.

O usuário deve iniciar o handoff durante uma sessão gráfica normal e
representativa, mantendo o desktop em uso habitual por 15 minutos. Não
iniciar aplicativos, transferências, benchmarks ou carga artificial só
para produzir contadores. No terminal do coletor, pode inserir 0
(normal/responsivo), 1 (pequeno atraso), 2 (lentidão perceptível) ou 3
(travamento severo), cada um seguido de Enter; q encerra a janela cedo.
Apenas o código, tempo transcorrido e índice da última amostra são salvos.
Texto livre é descartado e não há captura global de teclado.

O relatório sanitizado esperado usa o prefixo
024_observar_responsividade_<timestamp>.txt em log/info/, com modo 0600.
Execução interrompida por q ou Ctrl+C é identificada como parcial. O usuário
deve sincronizar o commit antes de executar NEXT.sh e retornar o relatório
024. Enquanto esse handoff aguarda execução e relatório, não publicar novos
commits. A coleta não deve alterar unidades, propriedades, cgroups,
controladores, pesos, catálogo, drop-ins ou políticas.


### 8.69 Diagnóstico read-only de PSI de I/O global e por unidade

A coleta 024 registrou pressão de I/O persistentemente alta em
app-interactive.slice, session.slice, app.slice e na raiz do user manager,
enquanto app-graphical.slice e session-graphical.slice permaneceram próximas
de zero. CPU e memória PSI ficaram baixas, sem eventos high/max/OOM/OOM kill.
Nenhum marcador subjetivo foi inserido; portanto, a coleta não estabelece
que o usuário percebeu lentidão nem identifica uma causa.

Foi preparado
tools/info/021_diagnosticar_psi_io_unidades_readonly.py para comparar:
- PSI global do kernel em /proc/pressure/cpu, memory e io;
- PSI io.pressure nas seis categorias fixas de slice do user manager;
- PSI io.pressure nos cgroups de unidades ativas reconhecidas pelo matcher
  de produção e pelo catálogo TOML.

A varredura de unidades usa somente scopes e serviços ativos já allowlisted.
Nomes, InvocationID e ControlGroup permanecem em memória para pareamento e
validação nofollow; não são escritos. O relatório preserva distribuições
por tipo fixo (SERVICE/SCOPE) e grupo (GRAPHICAL/INTERACTIVE/
SESSION_GRAPHICAL/OTHER), contagens de leitura, mediana, P95, máximo e
contagem de unidades acima de limiares fixos. Se unidades diferentes
apontarem para o mesmo cgroup, ele é contado uma vez dentro do tipo; aliases
são contados. Conflitos de grupo tornam o destino OTHER, sem atribuição
forçada. Estatísticas entre cgroups sobrepostos não são somáveis nem
representam unidades independentes.

A coleta padrão dura 600 segundos com intervalo de 10 segundos; os limites
são 300–900 segundos e 5–30 segundos, respectivamente. O usuário pode
registrar voluntariamente 0–3 no terminal ou encerrar com q; somente o
código, tempo e índice de amostra são preservados. Texto livre é descartado.
PSI full de CPU é NOT_APPLICABLE, não indisponível.

O relatório esperado usa o prefixo
025_diagnosticar_psi_io_unidades_<timestamp>.txt. Os estados MISSING,
UNAVAILABLE, INVALID, UNSAFE e OTHER permanecem distintos. Esta é uma
coleta somente leitura: não altera configuração, política, unidades,
propriedades, cgroups, pesos, controladores, scheduler ou workloads. A CI
e o handoff host são etapas separadas; NEXT.sh permanece ausente durante
a preparação. O diagnóstico não identifica operações/processos nem prova
latência percebida ou causalidade entre PSI e interface.

### 8.70 Encerramento do handoff host do diagnóstico de PSI global e por unidade

O handoff publicado em NEXT.sh foi executado pelo usuário como usuário
normal, em terminal interativo, por 600 segundos e intervalo de 10 segundos.
O relatório `log/info/025_diagnosticar_psi_io_unidades_20261225T030655_381558Z.txt`
terminou COMPLETE: 600.012 ms, 61 ciclos e zero intervalos perdidos. As
pré/pós-condições permaneceram ALIGNED, a raiz cgroup estável e OOMD
EXPECTED (um monitor de memória, nenhum de swap).

O relatório foi sincronizado no commit `121e73d621aee3248109c2a191689d40652a7f7e`; a CI #230 concluiu
com sucesso em Python 3.12 e 3.14, incluindo a suíte, compileall e sintaxe.
O handoff está consumido. Como não há ação host pendente, NEXT.sh deve ficar
ausente após o commit de encerramento.

### 8.71 Análise da pressão de I/O durante a janela

A PSI global de I/O teve medianas `some avg10=77,37%` e
`full avg10=70,18%`; CPU teve `some avg10` máximo de 0,77% e PSI de
memória máximo de 0,08%. Nas seis slices, APP_INTERACTIVE apresentou
medianas `some/full avg10=94,03%/93,46%`; SESSION ficou em
91,03%/89,89%; APP em 65,24%/61,52%. APP_GRAPHICAL e
SESSION_GRAPHICAL ficaram em zero. Pais/filhos podem se sobrepor e não
devem ser somados.

Entre três cgroups SERVICE INTERACTIVE baseline, exatamente um apresentou
`full avg10 >=90%` em todos os 61 ciclos; os outros dois ficaram abaixo
de 50%. A distribuição do grupo teve P95 de `full avg10` com mediana
99,49%, P95 99,74% e máximo 99,81%. Os scopes INTERACTIVE e serviços
GRAPHICAL/SESSION_GRAPHICAL não apresentaram pressão comparável.

A varredura final encontrou uma quarta unidade SERVICE INTERACTIVE, ausente
do baseline e não amostrada durante a janela. O relatório não conserva nomes,
InvocationID ou ControlGroup, então não associa o cgroup quente a uma unidade
específica. O usuário informou que estava carregando uma IA local durante a
coleta; essa coincidência é contexto compatível com carga de armazenamento,
mas não prova que a IA gerou a pressão nem que a unidade nova é o cgroup
quente.

Nenhum marcador subjetivo 0–3 foi registrado. PSI mede tempo de tarefas
bloqueadas, não bytes, throughput, dispositivo, operação ou latência de
interface. Portanto, a coleta confirma pressão de I/O e sua concentração
em um cgroup interativo, mas não demonstra causalidade nem lentidão
percebida. Nenhuma configuração ou política foi alterada. Ver registro
incremental 011 para a análise completa e a proposta de próxima etapa.

### 8.72 Resultado da auditoria host Ghostty/Firefox e atualização incremental preparada

O relatório sanitizado `013_auditar_scopes_transitorios_20261229T004202_830468Z.txt` foi coletado em 28/12/2026 às 21:42:02 (America/Sao_Paulo), com equivalente UTC em 29/12/2026 às 00:42:02. O user manager, catálogo, enumerações de scopes/serviços e consultas individuais passaram; `RESULTADO_GLOBAL: PASS`.

Cinco scopes Ghostty ativos foram reconhecidos pelo prefixo fixo `app-ghostty-surface-transient-[0-9]+.scope`. Todos estavam em `app.slice`, com preferência OOM `none`, antes de existir regra específica no catálogo. O template de serviço Ghostty conhecido não teve instância carregada nesta fotografia. O prefixo systemd `app-ghostty-surface-transient-.scope` foi adicionado à aplicação Ghostty no grupo `interactive`, alinhando o scope com a política do serviço: `app-interactive.slice` e `ManagedOOMPreference=avoid`.

Firefox teve zero scopes e zero serviços allowlisted na fotografia. Isso não prova ausência do processo; os cinco scopes não classificados tiveram nomes/identificadores descartados e não podem ser atribuídos ao Firefox. Nenhum padrão Firefox foi adicionado.

O TOML passa a ter seis regras de scope contando Kando, e o gerador deve produzir 14 drop-ins. O preflight e instalador 015 foram ajustados para a atualização incremental identity-v3: um CREATE, treze KEEP, um UPDATE do manifesto e nenhum REMOVE. A instalação ainda depende da CI e de handoff separado. Os scopes Ghostty já carregados não serão movidos retroativamente; após a sincronização será necessário fechar/reabrir Ghostty e fazer nova auditoria read-only.

### 8.73 Correção do contrato de relatório do preflight incremental

A primeira execução da CI do commit de preparação do prefixo Ghostty executou os 513 testes em Python 3.12 e 3.14 e encontrou uma única falha: a fixture de `test_info_collector_014` ainda fornecia o plano histórico 4 CREATE/9 KEEP, apesar de o contrato atual já exigir 1 CREATE/13 KEEP. O coletor também mantinha duas frases interpretativas que descreviam o plano inicial. A correção atualiza a fixture e a interpretação para o contrato incremental; não altera matcher, TOML, gate identity-v3 nem qualquer estado do host. Nova CI é necessária antes do handoff de instalação.

### 8.74 Separação das linhas do relatório incremental e ordenação da pendência host

A CI do commit `193f3a02` passou nos jobs Python 3.12 e 3.14. A revisão posterior identificou que duas strings literais adjacentes no renderer do preflight 014 não tinham vírgula separadora; Python as concatenava em uma única linha, embora o conteúdo e as contagens permanecessem corretos. O renderer agora separa as linhas e o teste verifica cada item da interpretação individualmente. A pendência de instalação Ghostty na seção 16.1 foi movida para a posição sequencial 7, com as demais pendências renumeradas. Nenhuma política ou configuração do host foi alterada. A nova CI deste ajuste é necessária antes do handoff.

### 8.75 Handoff de sincronização incremental Ghostty no host

A CI #237 do commit `2e23d9c9` foi aprovada nos dois runtimes: 513 testes em Python 3.12 e 513 em Python 3.14, compilação Python e sintaxe Bash PASS. O handoff `NEXT.sh` executa, como usuário normal em terminal interativo diferente do Ghostty, o preflight read-only 014 e depois o instalador controlado 015. O preflight exige `CREATE=1/KEEP=13/UPDATE=1/REMOVE=0`; o instalador repete seus próprios gates identity-v3, executa no máximo uma chamada `sync --install` e verifica o journal/manifesto pós-instalação. Se qualquer etapa retornar falha, o script para.

Após instalação PASS, o usuário fecha e reabre manualmente todas as janelas do Ghostty pelo caminho habitual, mantendo aberto o terminal que executa NEXT.sh; então confirma para executar a auditoria read-only 012. Firefox pode permanecer aberto, mas continua sem regra específica enquanto sua unidade real não for comprovada. O script não inicia, encerra, reinicia ou move processos. Relatórios esperados: 018 (preflight), 019 (instalação), 013 (pós-auditoria). NEXT.sh é o último commit antes da execução host; não publicar outros commits até receber esses relatórios.

### 8.76 Encerramento do handoff Ghostty e preparação da auditoria Firefox por /proc

Os relatórios sincronizados em 29/12/2026 confirmam uma única instalação Ghostty concluída: preflight inicial PASS com plano CREATE=1/KEEP=13/UPDATE=1/REMOVE=0; instalação PASS, exit code 0, daemon-reload confirmado, journal COMMITTED e 14 drop-ins EXACT; auditoria pós-reabertura PASS com um scope Ghostty em app-interactive.slice e ManagedOOMPreference=avoid. Duas execuções extras do NEXT.sh produziram preflights REVIEW_REQUIRED porque o catálogo já estava sincronizado (CREATE=0/KEEP=15/UPDATE=0/REMOVE=0). Como o script usa set -e, ambas pararam antes do instalador. Não houve segunda instalação, rollback, reload ou mudança host nessas execuções. Os cinco relatórios originais permanecem imutáveis em log/info/. O NEXT.sh daquele handoff foi consumido e é removido neste encerramento.

A próxima investigação usa o coletor read-only 022 para localizar processos Firefox do usuário atual por comm exato (firefox/firefox-bin) e correlacioná-los ao cgroup v2. Ele lê somente comm, stat e cgroup sob /proc, sem cmdline, environ, executáveis, perfil, histórico ou conteúdo. O relatório 026 guarda apenas contagens e buckets fixos. Os componentes exatos de unidade encontrados podem aparecer temporariamente no terminal local (sem PID ou caminho completo), mas nunca são gravados no relatório ou em outro arquivo. Ausência de correspondência é somente ausência na fotografia e não prova ausência do Firefox. Nenhum padrão novo será cadastrado até a evidência ser revisada; nenhuma unidade, cgroup, configuração ou política é alterada.

### 8.77 Handoff read-only de processos Firefox e correlação com cgroup v2

O coletor `022_auditar_firefox_proc_cgroups_readonly.py` foi aprovado na CI #240 nos jobs Python 3.12 e 3.14. O teste novo valida a allowlist exata, parsers de `/proc`, correlação com cgroup, categorias de unidades conhecidas/desconhecidas, privacidade do relatório e separação entre saída local e persistida. O ajuste final exige `comm` exatamente `firefox` ou `firefox-bin`, sem normalização de maiúsculas/espaços.

O `NEXT.sh` desta etapa exige usuário normal e TTY, valida `PROJETO -> setup/` e executa somente o coletor 022. Abra Firefox pelo caminho habitual antes da execução e mantenha-o aberto. O coletor lê somente `/proc/PID/comm`, `stat` e `cgroup` de processos do UID atual; não usa sudo/Polkit, não inicia/encerra processos, não consulta cmdline/environ/executáveis/perfil/histórico e não executa comandos systemd. Os nomes de unidades correspondentes são apresentados apenas no terminal local, sem PID ou caminho completo; o relatório 026 grava exclusivamente contagens e buckets fixos, sem nomes, IDs ou caminhos. Zero correspondências significa apenas ausência de processo da allowlist nessa fotografia. Nenhum padrão de Firefox será cadastrado antes da revisão do relatório. Não realizar commits enquanto aguarda a coleta host.

### 8.78 Resultado da auditoria read-only Firefox por processo/cgroup

As duas fotografias do coletor 022, registradas em `026_auditar_firefox_proc_cgroups_20261229T021753_655831Z.txt` e `026_auditar_firefox_proc_cgroups_20261229T021834_732908Z.txt`, retornaram `RESULTADO_GLOBAL: PASS`. Cada fotografia encontrou exatamente um processo cujo `comm` era `firefox`; não houve falhas de leitura de /proc, parse de stat/cgroup ou mudança da identidade PID/starttime durante cada inspeção. Nas duas, a distribuição foi `APP_GRAPHICAL=1` e `FIREFOX_SERVICE=1`; `FIREFOX_SCOPE=0`, `OTHER_SERVICE=0`, `OTHER_SCOPE=0` e demais buckets zero. São fotografias separadas; como PID/starttime não são persistidos, não se afirma que o processo era o mesmo nas duas.

`FIREFOX_SERVICE` é emitido somente quando o componente de unidade no cgroup corresponde a um dos dois templates já reconhecidos pelo coletor 012: `app-Hyprland-firefox@…service` ou `app-Hyprland-firefox-stable@…service`. O relatório sanitizado não distingue qual variante apareceu; não inferir nem registrar um identificador exato a partir dos buckets.

O catálogo já mantém Firefox em `group=graphical`, sem regra explícita de serviço ou scope. A fase 08 gera o drop-in genérico `app-.service.d` para o `default_group=graphical`, cobrindo unidades `app-*.service`; ambos os templates Firefox pertencem a essa família. A presença do processo em `app-graphical.slice` confirma a localização cgroup prevista. Assim, não existe lacuna de mapeamento demonstrada: não alterar `app-policy.toml`, não adicionar serviço explícito e não criar padrão de scope.

A coleta 022 leu somente `comm`, `stat` e `cgroup`; não consultou propriedades systemd como `ManagedOOMPreference`. Portanto, a evidência confirma a slice atual, mas não constitui uma leitura direta dessa propriedade. Os relatórios afirmam que processos, unidades, cgroups, configuração e política não foram alterados. As duas execuções foram somente leitura; os relatórios originais permanecem imutáveis. O `NEXT.sh` foi consumido e é removido no commit de encerramento.

### 8.79 Preservação de scopes app-* ativos durante a prova genérica

A prova temporária 002 foi bloqueada em execuções anteriores por scopes app-* já ativos cuja política efetiva diferia do padrão graphical/none. O objetivo do bloqueio era impedir que o primeiro `daemon-reload` alterasse a política de unidades em execução. Não é necessário encerrar aplicativos persistentes para validar o comportamento do systemd.

A prova agora captura a identidade e as propriedades efetivas dos scopes app-* ativos. Para cada unidade cuja combinação `Slice`/`ManagedOOMPreference` difere de `app-graphical.slice`/`none`, cria um drop-in temporário na pasta exata da unidade, fixando os dois valores já observados. O nome do arquivo usa precedência superior à regra genérica e aos overrides de prefixo; o caminho exato deve aparecer em `DropInPaths` após o reload e desaparecer após a limpeza. Antes do reload, a prova reconsulta a identidade e os valores, e compara novamente a lista completa com o snapshot.

Os guards são temporários, limitados a no máximo 64 scopes, e não são adicionados ao catálogo nem ao manifesto de produção. A prova não encerra, reinicia, move ou modifica diretamente os processos/unidades reais. Arquivos são criados sem sobrescrita e removidos somente quando device/inode ainda correspondem aos objetos criados pela própria prova. Diretórios preexistentes não são removidos. Propriedades ausentes/inválidas, nomes de unidade ou slices inseguros, diretórios não confiáveis, colisões, mudanças de identidade ou divergência do snapshot bloqueiam/fazem falhar a prova.

O relatório 028 preserva somente a contagem de guards temporários; não registra nomes de unidades, paths, valores de Slice/OOM ou identidades dinâmicas. O drop-in OOMD legítimo da fase 06 em `app-.scope.d` continua protegido por comparação exata de conteúdo e identidade e nunca entra na lista de limpeza. A regra genérica de produção continua inativa até que a prova de prefixo, precedência, controles negativos, preservação e limpeza termine integralmente em PASS.

### 8.80 CI aprovada para diagnóstico de scopes bloqueadores

O commit `f9b86d60d4c5de35f1724edb352f46b6a09d85f1` foi validado pela CI #284, execução `52615184592`. Os jobs Python 3.12 e Python 3.14 concluíram com sucesso, cada um executando 558 testes; `compileall`, sintaxe dos scripts Bash mantidos e validação de sintaxe do `NEXT.sh` quando presente também passaram. Os testes novos cobrem a exibição efêmera dos scopes bloqueadores, a ausência desses nomes no relatório sanitizado e a preservação da major CLI em falhas posteriores do preflight.

O `NEXT.sh` permanece ausente durante a revisão e será recolocado somente em um commit final isolado, que executará a prova 002 corrigida. Nenhuma configuração do host foi alterada pela CI. A regra genérica `app-.scope.d` continua inativa até a prova no host retornar PASS em todos os cenários e nos gates de preservação/limpeza.

**Destino dos guards e cache de caminhos do manager:** o relatório 028 de 30/12/2026 mostrou que um guard gravado manualmente ao lado de um fragmento transient existia com identidade correta, mas não aparecia em `DropInPaths`. A revisão do código systemd v263 identificou que a descoberta de pastas específicas é filtrada por `unit_path_cache`; o escritor interno `unit_write_setting()` registra explicitamente no cache a pasta criada. Por isso, criar a pasta diretamente no filesystem não é suficiente, ainda que ela esteja no `search_path`. A prova agora usa `systemctl --user set-property --runtime UNIT ManagedOOMPreference=<valor atual>` para que o próprio manager escreva o seed drop-in e registre a pasta. Em unidades transitórias esse seed fica em `$XDG_RUNTIME_DIR/systemd/transient/<unit>.d`; em unidades não transitórias fica em `$XDG_RUNTIME_DIR/systemd/user.control/<unit>.d`. O guard temporário de alta precedência é escrito na mesma pasta e fixa tanto `Slice` quanto `ManagedOOMPreference`. A chamada só reaplica a preferência OOM já observada; não tenta alterar `Slice` em unidade ativa. Tanto o seed gerado quanto o guard são rastreados por device/inode; diretórios-pai só são removidos quando criados pela prova e vazios. O caminho exato precisa aparecer em `DropInPaths`; qualquer falha continua FAIL, sem relaxar o gate.

### 8.81 Prova isolada para nomes de unidade escapados

Antes de liberar a prova genérica, a ferramenta inicia um quarto scope de teste cujo ID contém a sequência literal escapada `\\x2d`. Ele começa com `Slice=app.slice` e `ManagedOOMPreference=avoid`. Antes de criar o guard exato, a prova chama `systemctl --user set-property --runtime` para reaplicar somente `ManagedOOMPreference=avoid`; isso faz o manager registrar a pasta no próprio cache e criar o seed `50-ManagedOOMPreference.conf`. O guard exato de alta precedência é criado ao lado do seed e fixa Slice/OOM. Após o drop-in genérico e o override, o gate exige que os caminhos exatos genérico e específico apareçam em `DropInPaths`, que a identidade dos arquivos corresponda aos objetos criados e que Slice/OOM permaneçam nos valores iniciais. O resultado agrega somente estados e contagens; nomes e caminhos não entram no relatório. Seed, guard e diretórios criados pelo teste são removidos apenas pelas identidades originais; nenhum fragmento transient é removido. Se qualquer condição falhar, a prova termina em FAIL e a regra genérica de produção continua inativa.

### 8.82 Correção de sintaxe da prova isolada

A CI #329 (execução `52694153878`) não chegou a executar a suíte: os dois jobs (Python 3.12 e Python 3.14) pararam no `compileall` porque uma linha `print` do novo bloco `try` ficou com indentação incompatível. A linha foi alinhada ao bloco. Uma revisão posterior corrigiu também o estado da variável de snapshot usada na criação do guard, conforme a seção 8.83. Esta correção não altera as políticas do host. O `NEXT.sh` permanece ausente até a CI completa voltar a PASS.

### 8.83 Restauração do snapshot do scope de controle

Na revisão do diff do commit `0f19de0f`, foi detectado que a variável `escaped_snapshot` havia sido removida embora ainda fosse consumida por `create_scope_preservation_guards()`. A declaração e a atribuição foram restauradas antes de qualquer handoff ou execução host. A nota anterior que descrevia essa variável como não utilizada estava incorreta; o snapshot é necessário para fixar `Slice=app.slice` e `ManagedOOMPreference=avoid` no guard do scope de controle. O gate de identidade e `DropInPaths` permanece inalterado.

### 8.84 CI #331 aprovada para o controle de nome escapado

O commit `2960611febb1ab2620617d68e5b80b49d6d70824` foi aprovado pela CI #331 (execução `52694909306`). Python 3.12 e Python 3.14 executaram 584 testes cada, ambos PASS; `compileall`, `bash -n NEXT.sh` e a verificação de sintaxe de todos os scripts Bash também passaram. A aprovação cobre compilação e regressões automatizadas, não o comportamento do manager systemd no host. A próxima ação ainda é um handoff isolado com `NEXT.sh`; não instalar a regra genérica de produção.

### 8.85 Registro explícito de pastas de drop-in no cache do manager

O relatório host `028_validar_dropin_generico_app_scope_20261230T063647_396812Z.txt` confirmou que o drop-in genérico foi carregado no scope escapado, enquanto o guard específico não apareceu em `DropInPaths`. Slice/OOM permaneceram intactos e a limpeza passou. A inspeção do systemd v263 mostrou que `unit_file_add_dir_if_exists()` filtra diretórios pelo `unit_path_cache`; `unit_write_setting()` registra a pasta nesse cache quando o próprio manager cria um drop-in. Uma pasta criada externamente pode estar no caminho de busca, mas continuar fora do cache do manager.

A ferramenta 002 deve, portanto, usar `systemctl --user set-property --runtime UNIT ManagedOOMPreference=<valor efetivo atual>` antes de criar um guard em diretório específico ainda não registrado. O valor reaplicado deve ser exatamente o que foi capturado e revalidado. Não usar `set-property` para `Slice` em unidade ativa: a implementação systemd recusa a alteração de Slice quando a unidade já está ativa. Para unidades transitórias, o seed usa `$XDG_RUNTIME_DIR/systemd/transient`; para unidades não transitórias, usa `$XDG_RUNTIME_DIR/systemd/user.control`. O seed `50-ManagedOOMPreference.conf` e o guard de precedência superior são registrados por identidade device/inode, e todos os diretórios criados pelo manager são capturados antes de cleanup. Se já houver um caminho listado em `DropInPaths`, o seed é dispensado. Uma pasta não registrada e não vazia, seed preexistente, caminho inseguro ou mudança de propriedade causa bloqueio/falha sem sobrescrita.

A prova continua removendo apenas objetos criados e identificados por ela, preservando arquivos preexistentes e o drop-in OOMD da fase 06. A CI precisa validar tanto o caminho `user.control` quanto o transient, inclusive a recusa de pasta não registrada com conteúdo desconhecido. Depois da CI, novo handoff isolado executará somente a prova 002. Nenhuma regra de produção é alterada nesta revisão.
### 8.86 Correção de sintaxe da regressão transient

A CI #334 (execução `52700225262`) falhou em ambos os runtimes durante `compileall`: a substituição do bloco de testes deixou uma declaração duplicada de `test_transient_scope_guard_rejects_unexpected_fragment_path`, seguida de uma declaração sem corpo. A duplicação foi removida. A mesma revisão corrigiu a fixture do ID escapado para conter uma única barra invertida literal antes de `x2d`, como o padrão de unidade systemd e o matcher realmente esperam. Nenhuma lógica de produção nem política foi alterada; a nova CI deve validar a suíte completa antes de recolocar `NEXT.sh`.

### 8.87 CI #337 aprovada — registro do cache de drop-ins

O commit `17ce204d8b28ae519bb42f360266132d5de28717` foi aprovado pela CI #337 (execução `52700631439`). Python 3.12 e Python 3.14 executaram 586 testes cada, ambos PASS; `compileall`, sintaxe dos scripts Bash, validação sintática de NEXT quando presente e verificação da ausência de NEXT nesta etapa também passaram. Os testes incluem registro da pasta runtime pelo writer de `ManagedOOMPreference`, seed e guard temporários, destino transient/user.control, recusa de diretório não registrado com conteúdo desconhecido, reaproveitamento de pasta já carregada e limpeza por device/inode. A CI valida o código e os mocks, não substitui a próxima prova real no user manager systemd do host. O handoff seguinte será isolado e chamará somente a ferramenta 002; a regra de produção permanece inativa.

## 9. zram e parâmetros de memória do kernel

### 9.1 zram

A configuração persistente aprovada pela fase 04 é:

~~~ini
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
~~~

O arquivo gerenciado está em /etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf. O tamanho é limitado a 8 GiB e também não ultrapassa metade da RAM, conforme a expressão do zram-generator. No host observado, com cerca de 58,7 GiB de RAM, o dispositivo resultante é aproximadamente 8 GiB.

zram é swap comprimido em RAM física; não representa 8 GiB de RAM física adicional. Não presumir que 8 GiB de zram ampliam fisicamente a memória em 8 GiB.

A fase 04 escreve configuração persistente para o próximo boot; não deve executar swapoff, reset, resize ou reinício do zram ativo. Não editar arquivos em /usr/lib. Instalação de override não significa que o dispositivo ativo já foi recriado; a ativação depende do reboot.

### 9.2 Sysctl e Udev

A fase 05 mantém a seguinte configuração persistente:

| Parâmetro | Valor |
|---|---:|
| vm.swappiness | 1 |
| vm.page-cluster | 0 |
| vm.watermark_boost_factor | 0 |
| vm.watermark_scale_factor | 125 |
| vm.dirty_background_bytes | 67.108.864 (64 MiB) |
| vm.dirty_bytes | 268.435.456 (256 MiB) |
| vm.dirty_writeback_centisecs | 1500 (15 s) |
| vm.vfs_cache_pressure | 50, preservado |

Arquivos gerenciados:
- /etc/sysctl.d/zz-cachyos-hypr-memory.conf
- /etc/udev/rules.d/zz-cachyos-hypr-zram-swappiness.rules

A regra Udev reaplica vm.swappiness=1 quando zram0 é inicializado, depois da regra do CachyOS que configura 150. Não substituir nem editar a regra de fornecedor /usr/lib/udev/rules.d/30-zram.rules.

A fase 05 instala configuração persistente para o próximo boot; a instalação não deve fingir que todos os parâmetros de runtime foram imediatamente alterados. O rollback só restaura valores runtime quando ainda correspondem aos valores gerenciados pelo script.

### 9.3 Política de swap

O zram configurado é a única camada de swap deliberadamente mantida no caminho normal. Não criar um swapfile automaticamente como overflow. A criação de um swapfile Btrfs está isolada na fase 03 e exige decisão separada. Não adotar o gerenciador dinâmico BigLinux.

## 10. Arquitetura do instalador Python

### 10.1 Princípios

A migração das fases do runner para Python foi concluída. Python é a única linguagem aceita para etapas de instalação registradas, incluindo lógica, estado, validação, transações, logging, manifesto, recuperação e integração com systemd. Bash permanece somente em ferramentas operacionais/diagnósticas independentes e na operação Btrfs isolada; esses scripts não são fases do runner.

O novo sistema usa:
- um núcleo compartilhado em src/setup_core/;
- um runner explícito em src/setup.py;
- componentes autônomos que usam contrato CLI comum;
- registro explícito de etapas e dependências;
- fingerprints de código/dados;
- transações com manifestos e rollback;
- privilégios mínimos e helpers fixos para operações administrativas.

Não usar descoberta dinâmica de scripts como arquitetura do runner. O registry enumera explicitamente somente arquivos Python aprovados; qualquer entrada `.sh` é inválida. O runner nunca inicia sozinho: ele só entra no fluxo de instalação quando o usuário o chama manualmente. Durante essa chamada, executa as etapas registradas em sequência, após confirmação explícita para cada uma.

### 10.2 Contrato CLI universal

Todo instalador migrado deve aceitar um único modo por execução:

| Modo | Comportamento |
|---|---|
| sem opção / --dry-run | padrão; preflight e plano, nenhuma configuração alterada |
| --status | estado gerenciado e estado efetivo, sem alterações |
| --install | instalação interativa, saída visível; pode usar Polkit por helper explícito |
| --auto-install | não interativo, silencioso no terminal, sem prompt/TTY/stdin e sem pkexec |
| --rollback | reverter somente a transação/arquivos gerenciados pelo componente |

As opções são mutuamente exclusivas. O modo default é dry-run. Para componentes individuais, a instalação só ocorre com --install ou --auto-install explícito, e este último só pode prosseguir quando todos os requisitos de privilégio e aprovação já estiverem satisfeitos sem interação.

O runner central src/setup.py não oferece --auto-install. Seu contrato é distinto do contrato de cada componente: sem argumentos, a chamada manual inicia a sequência interativa de instalação; --install é um alias explícito para o mesmo fluxo. O runner exige stdin e stdout conectados a um terminal e pede confirmação para cada etapa antes de executá-la. A opção --auto-install permanece disponível apenas no contrato de componentes que a implementem; o runner nunca a despacha.

Regras de auto-install:
- nunca chamar pkexec;
- nunca ler stdin;
- nunca solicitar confirmação;
- nunca depender de terminal;
- subprocessos recebem stdin DEVNULL;
- logs podem ser escritos em arquivo, sem saída no terminal;
- se uma mudança exigir privilégio indisponível, falhar durante o preflight, antes de qualquer efeito colateral.

Modos somente leitura também usam stdin fechado. Comandos externos devem ser chamados com vetor de argumentos e shell=False.

O contrato deve ser aplicado a cada componente Python. Não há exceções Bash para instalação: os antigos pontos de entrada shell foram neutralizados como stubs de compatibilidade, e o runner rejeita qualquer etapa que não seja `.py`.

### 10.3 Runner central: instalação manual e sequencial

Arquivo: src/setup.py.

O runner:
- é iniciado exclusivamente por uma chamada explícita do usuário; não deve ser adicionado ao autostart do Hyprland/UWSM;
- usa um registry allowlist explícito, sem varrer o filesystem nem executar arquivos por prefixo/extensão;
- aceita e executa exclusivamente etapas Python registradas, por meio de `sys.executable`, sempre com vetor argv e shell=False; arquivos `.sh` são rejeitados pela validação do registry;
- sem argumentos, inicia a sequência de instalação interativa; --install faz o mesmo;
- exige stdin e stdout em terminal interativo antes de qualquer etapa de instalação;
- apresenta uma confirmação individual para cada etapa; somente resposta afirmativa executa; Enter/n pula e q interrompe a sequência;
- passa argumentos fixos definidos no registry para cada fase; nenhum argumento é derivado de input não confiável;
- encaminha --status e --dry-run somente às etapas que implementam esses modos seguros; etapas sem suporte são informadas e ignoradas nesses modos;
- não aceita --auto-install nem rollback global;
- usa lock, diretório de estado por etapa e fingerprint/hash;
- registra a conclusão depois de saída bem-sucedida e fingerprint estável, mas um registro anterior não pula a confirmação nem impede uma execução solicitada pelo usuário.

Registry de instalação atual, na ordem de execução:

| Ordem | Script | Argumentos de instalação | Observação |
|---:|---|---|---|
| 1 | 01_session_slice.py | --install | fase Python transacional; também oferece --dry-run, --status e --rollback |
| 2 | 02_session_memory_low.py | --install | helper system-manager fixo; o helper auxiliar entra no fingerprint |
| 3 | 04_zram_memory_tuning.py | --install | fase Python; helper root fixo incluído no fingerprint; também oferece --dry-run/--status; não reinicia o zram ativo |
| 4 | 05_memory_sysctl.py | --install | fase Python; helper root fixo incluído no fingerprint; também oferece --dry-run/--status; depende da fase 04 |
| 5 | 06_oomd_tuning.py | --install | implementação Python migrada e validada |
| 6 | 07_app_memory_slices.py | --install | depende das fases 02 e 06; journal por identidade |
| 7 | 08_app_policy.py | sync --install | sincroniza apenas o catálogo já aprovado |

As fases 05, 07 e 08 têm dependências declaradas no registry. Uma fase que falha bloqueia as fases dependentes e interrompe a sequência para evitar efeitos adicionais em estado incerto. Uma fase que o usuário pula não é declarada concluída; o preflight da própria fase dependente ainda precisa comprovar as pré-condições reais.

O runner executa a fase 01 por src/01_session_slice.py, com modos explícitos de instalação, status e dry-run. O Bash src/01_session_slice.sh foi substituído por stub não-executável. A fase 01 usa o drop-in persistente como fonte da verdade, transação compartilhada e verificação de MemorySwapMax/CPUWeight também nos arquivos cgroup v2; não cria um override separado via set-property --runtime. O runner executa a fase 02 por src/02_session_memory_low.py e inclui src/02_session_memory_low_helper.py no fingerprint dessa etapa, sem registrar o helper como fase independente. O Bash src/02_session_memory_low.sh foi substituído por stub não-executável. A fase 04 é executada por src/04_zram_memory_tuning.py; seu helper root é incluído no fingerprint e o Bash antigo é stub. A fase 05 é executada por src/05_memory_sysctl.py; seu helper root fixo/autenticado é incluído no fingerprint, e src/05_memory_sysctl.sh é stub não-executável. A fase 06 é executada exclusivamente por src/06_oomd_tuning.py; src/06_oomd_tuning.sh agora é um stub fail-closed que retorna erro sem executar ações. A implementação Bash duplicada foi removida do working tree e permanece apenas no histórico Git. A operação perigosa dangerous/03_btrfs_swapfile.sh, o runner Bash antigo, ferramentas de diagnóstico, coletores, bibliotecas e helpers também ficam fora do registry. A fase 08 continua tendo seu CLI completo de catálogo/CRUD/sync/status/rollback; somente o subcomando sync --install é chamado pelo runner.

Comandos, a partir da raiz setup/:

~~~bash
python src/setup.py
python src/setup.py --install
python src/setup.py --status
python src/setup.py --dry-run
~~~

A execução sem argumentos e --install são interativas e pedem confirmação antes de cada fase. --status e --dry-run não instalam configurações; quando uma fase não oferece um modo somente leitura, o runner informa que ela não foi executada.

Não existe execução baseada em autostart, descoberta dinâmica ou flag automática de fase. A configuração de inicialização da máquina é externa a este repositório; sua remoção ficou sob responsabilidade do usuário. A exigência de TTY no runner é uma segunda barreira, mas não substitui a remoção do call-site externo.

O rollback global somente poderá ser implementado quando existir um coordenador/journal capaz de controlar todas as etapas registradas como uma transação coerente. Não oferecer um rollback global falso ou parcial.

### 10.4 Entradas Bash de instalação legadas: retiradas

Arquivo histórico principal: src/setup.sh.

O antigo runner Bash (versão 3) descobria dinamicamente arquivos .sh e .py, aplicava ordenação lexical, consultava marcadores manuais e mantinha stamps por machine-id/hash. Esse comportamento foi substituído pelo runner Python explícito da seção 10.3.

**Estado atual:** os caminhos src/setup.sh, src/01_session_slice.sh, src/02_session_memory_low.sh, src/04_zram_memory_tuning.sh, src/05_memory_sysctl.sh, src/06_oomd_tuning.sh e src/07_app_memory_slices.sh são stubs de compatibilidade, não instaladores. Eles permanecem nos caminhos antigos para que chamadas externas recebam uma orientação previsível, mas não instalam, removem, recarregam ou fazem rollback de configurações. O stub da fase 06 retorna código de erro também quando chamado sem argumentos ou com --install, evitando o falso sucesso do antigo modo default install.

Não mover esses stubs para uma pasta legacy: preservar os caminhos evita quebrar call-sites existentes. O histórico Git mantém as implementações anteriores; não é necessário manter cópias Bash executáveis no working tree. O runner Python rejeita entradas .sh e despacha somente scripts .py.

Os scripts Bash que continuam no projeto têm responsabilidades diferentes e não são fases de instalação:
- src/dangerous/03_btrfs_swapfile.sh: operação manual Btrfs, potencialmente destrutiva, isolada e fora do registry; não foi migrada nem deve ser chamada automaticamente.
- tools/15_io_weight_diagnostics.sh e tools/16_confirm-rofi-unit.sh: ferramentas de diagnóstico independentes.
- tools/rofi_test.sh: pequeno diagnóstico legado, mantido fora do runner até revisão específica de sua necessidade.

A chamada externa de autostart não é controlada pelo repositório; o usuário decidiu removê-la manualmente. O relatório do coletor não examinou o caminho symlink ~/.config/hypr, portanto não serve como prova de ausência de chamada.

### 10.5 Biblioteca compartilhada src/setup_core/

| Módulo | Responsabilidade |
|---|---|
| app.py | ciclo comum run_installer, dispatch de modos, supressão de saída em auto-install e tratamento de erros |
| cli.py | enum Mode, modos mutuamente exclusivos e dry-run padrão |
| errors.py | exceções do instalador, preflight, conflitos, locks, comandos e transações |
| filesystem.py | snapshots, metadados, proteção contra symlink, restauração atômica |
| locking.py | lock exclusivo por componente via fcntl |
| logging_config.py | logs por componente e setup.log em diretório privado |
| manifest.py | serialização/validação de manifesto e estados PREPARED/COMMITTED/rollback_failed |
| privilege.py | política de elevação; auto-install não usa pkexec |
| process.py | subprocessos por argv, shell=False, captura, timeout e stdin seguro |
| systemd.py | SystemdClient/OomdClient, systemctl/oomctl com --no-pager e parsing de propriedades |
| transaction.py | FileTransaction, snapshots antes/depois, manifesto, aplicação atômica, validação, rollback e recovery |
| identity_transaction.py | IdentityFileTransaction: CREATE/KEEP-only, manifesto privado validado, hard-link no-replace com link count controlado, journal por device/inode e rollback limitado à identidade de arquivos/diretórios criados |

O núcleo foi desenhado para trabalhar com arquivos regulares e raízes permitidas. FileTransaction exige que as raízes autorizadas existam antes de iniciar. A restauração preserva conteúdo e metadados capturados (modo, UID e GID) e recusa sobrescrever alterações externas.

A transação compartilhada FileTransaction continua operando com as permissões do processo principal. A fase 02 resolve a fronteira mista com um coordenador executado pelo usuário, um manifesto FileTransaction para os dois arquivos do user manager e um helper privilegiado específico para os três arquivos system-manager. O helper não recebe caminhos ou comandos arbitrários; deriva os três destinos a partir do PKEXEC_UID e aceita somente apply/rollback. Não executar todo o instalador como root.

### 10.6 Contrato de transação

Toda etapa que altera arquivos persistentes deve:
1. Fazer preflight completo antes da primeira alteração.
2. Validar todos os caminhos, objetos, diretórios, permissões e arquivos existentes.
3. Recusar symlinks, tipos inesperados, conflitos e arquivos não pertencentes ao componente.
4. Classificar cada destino como CREATE, KEEP, UPDATE ou REMOVE com ownership explícito.
5. Registrar estado PREPARED e snapshots necessários antes de aplicar.
6. Gravar em arquivo temporário no mesmo filesystem, fazer flush/fsync e rename atômico.
7. Aplicar/recarregar systemd apenas quando necessário.
8. Verificar propriedades efetivas e cgroups reais, não apenas a presença do arquivo.
9. Marcar COMMITTED somente depois de todas as verificações.
10. Em falha, restaurar em ordem inversa e verificar o estado anterior.
11. Se rollback não for seguro ou completo, preservar manifesto e snapshots em rollback_failed; nunca apagar evidência para esconder falha.
12. Em uma tentativa futura, recuperar transação PREPARED de maneira determinística e segura.

O rollback só pode remover ou restaurar aquilo que o manifesto prova pertencer ao componente e que ainda corresponda ao estado esperado. Se um arquivo foi modificado externamente depois da instalação, preservar o arquivo e interromper o rollback, mantendo manifesto para intervenção.

Os manifestos devem ser versionados. Mudanças futuras de formato exigem migração deliberada, preservando CREATE/KEEP e conteúdo preexistente. Não aceitar hashes inesperados por conveniência.

### 10.7 Privilegios e helper administrativo

- Não executar a aplicação inteira como root.
- O fluxo interativo --install pode usar Polkit, por meio de helper específico e fixo.
- O helper deve receber somente parâmetros estritamente validados; não aceitar shell arbitrário ou caminhos escolhidos livremente.
- O fluxo --auto-install não chama pkexec.
- Não criar regras Polkit permissivas para conceder root sem autenticação.
- Os logs privados do usuário não devem passar a pertencer a root.
- Arquivos em /etc devem terminar com proprietário e modo explícitos, normalmente root:root e 0644 para drop-ins de texto quando aplicável.
- O código deve validar novamente estado de arquivos e caminhos no helper privilegiado para evitar TOCTOU.
- Verificar symlinks em todos os componentes ancestrais de caminho, não apenas no arquivo final.

## 11. Inventário de componentes e estado de migração

A existência de um script não significa que o runner Python o execute. Também é necessário distinguir estado da configuração aplicada no computador de estado da migração do código.

| Componente | Implementação atual | Estado funcional documentado | Situação de migração |
|---|---|---|---|
| 01 — session responsiveness | src/01_session_slice.py (+ Bash stub) | instalado: MemorySwapMax=0, CPUWeight=500 | Python implementado; testes/compilação/status/dry-run validados no host; coletor 005 confirmou zero DropInPaths user.control no instante observado; nenhuma limpeza/reinstalação executada |
| 02 — MemoryLow da sessão | src/02_session_memory_low.py (+ helper) | política existente: 4 GiB nos ancestrais e 1 GiB nas slices da sessão | Python implementado e validado no host por status/dry-run e 66 testes totais; Bash antigo é stub |
| 03 — swapfile Btrfs | src/dangerous/03_btrfs_swapfile.sh | operação adiada; não presumir instalada | isolado/manual/perigoso |
| 04 — zram | src/04_zram_memory_tuning.py + src/04_zram_memory_tuning_helper.py (+ Bash stub) | configuração persistente de 8 GiB máx., LZO-RLE, prioridade 100, discard=pages; efeito no próximo boot | Python com helper root transacional, CLI status/dry-run/install/rollback, no-replace e journal por identidade; CI e validação somente leitura no CachyOS aprovadas (106 testes, status/dry-run PASS) |
| 05 — sysctl/Udev | src/05_memory_sysctl.py + src/05_memory_sysctl_helper.py (+ Bash stub) | 7 sysctls persistentes, regra Udev de swappiness no evento zram0, vm.vfs_cache_pressure=50 preservado | Python com helper root fixo/autenticado; journal Bash formato 2 reconhecido em leitura/instalação no-op, sem conversão; rollback legado bloqueado por ausência de identidade inode; CI e validação host somente leitura aprovadas |
| 06 — OOMD Bash | src/06_oomd_tuning.sh (stub fail-closed) | entrada antiga bloqueada; retorna erro sem alterar o host | implementação Bash removida do working tree; histórico preservado no Git |
| 06 — OOMD Python | src/06_oomd_tuning.py | política instalada e validada | primeiro componente migrado para setup_core; manual |
| 07 — slices de aplicativos | src/07_app_memory_slices.py (+ Bash stub) | app.slice=2 GiB; filhos 1 GiB; CPU/IO interativo=300 | Python com IdentityFileTransaction e legado FORMAT=2 estrito; CI e coleta host somente leitura aprovadas (209 testes, status/dry-run e snapshot PASS); rollback legado sem inode permanece bloqueado |
| 08 — catálogo de apps | src/08_app_policy.py | catálogo de 11 apps/3 grupos; seis regras de scope no TOML; manifesto identity-v3 ainda COMMITTED para a geração instalada de 13 drop-ins | CLI especializado; transação identity-v3; prefixo Ghostty adicional preparado para atualização controlada a 14 drop-ins |
| runner Python | src/setup.py | registry explícito das fases 01 Python, 02 Python, 04 Python, 05 Python, 06 Python, 07 e sync 08; confirmação por etapa | orquestrador atual |
| runner Bash | src/setup.sh | stub de compatibilidade; não executa etapas | desativado |
| 09 — sincronização de scopes | src/08_app_policy.py sync + tools/info/015_instalar_catalogo_scopes.py | instalação inicial de quatro padrões novos (13 drop-ins); regra Ghostty auditada adicionada ao TOML para atualização incremental | etapa inicial concluída; preflight/handoff próprios necessários para a nova geração identity-v3 de 14 drop-ins |
| 10 — integração/validação dos launchers | sem instalador ou launcher paralelo | caminhos observados alinhados ao catálogo TOML + drop-ins systemd | avaliação da integração de unidades/cgroups concluída sem lacuna que justifique mudança; atalhos nativos preservados |

### 11.1 Fase 01 — session.slice

O script cria o drop-in de usuário:

~~~ini
[Slice]
MemorySwapMax=0
CPUWeight=500
~~~

O estado funcional permanece instalado e verificado com MemorySwapMax=0 e CPUWeight=500. A implementação foi migrada para src/01_session_slice.py, que usa o contrato CLI comum, FileTransaction, manifesto próprio, lock e verificação dos valores em systemctl e nos arquivos cgroup v2 memory.swap.max/cpu.weight. O componente não usa Polkit. src/01_session_slice.sh foi substituído por stub não-executável. A migração de linguagem não autoriza reinstalar a política. O relatório sanitizado log/info/001_fase01_session_slice_20261221T033434_440441Z.txt validou no host os testes, compilação em memória, --status e --dry-run; não executou --install ou --rollback. O relatório 002 detectou três DropInPaths que o coletor 004 não classificou por comparar as origens com XDG paths do processo coletor. O relatório 003 (coletor 005, consulta bem-sucedida em 2026-12-21T04:06:33Z) registrou session.slice loaded/active, NeedDaemonReload=no, MemorySwapMax=0 e CPUWeight=500, com zero DropInPaths contendo user.control em todas as origens classificadas. Isso encerra a investigação da proveniência user.control para o estado observado naquele instante; não prova ausência histórica/futura nem examina o conteúdo dos seis outros DropInPaths. Nenhum override foi removido ou recriado, e nenhum --install ou --rollback foi executado. Sem manifesto Python, --rollback preserva o arquivo legado e não presume ownership retroativa.

### 11.2 Fase 02 — MemoryLow da sessão (Python)

Alvos mantidos, sem alteração de conteúdo ou nome:
- /etc/systemd/system/user.slice.d/30-desktop-memory-low-4g-test.conf
- /etc/systemd/system/user-<UID>.slice.d/30-desktop-memory-low-4g-test.conf
- /etc/systemd/system/user@<UID>.service.d/30-desktop-memory-low-4g-test.conf
- ~/.config/systemd/user/session.slice.d/30-desktop-memory-low-4g-test.conf
- ~/.config/systemd/user/session-graphical.slice.d/30-desktop-memory-low-4g-test.conf

Valores:
- user.slice, user-UID.slice e user@UID.service: MemoryLow=4G;
- session.slice e session-graphical.slice: MemoryLow=1G.

A configuração existente foi confirmada no relatório log/migration/004_estado_fase02.txt: os cinco arquivos estavam exact e as propriedades efetivas eram 4 GiB nos três ancestrais do sistema e 1 GiB nas duas slices da sessão. A implementação nova é src/02_session_memory_low.py. O Bash antigo fica como stub. A migração de linguagem não autoriza reinstalar esses valores.

### 11.3 Fase 04 — zram (Python)

A política persistente gerenciada permanece byte a byte equivalente à versão
aprovada do Bash: `zram-size = min(ram / 2, 8192)`,
`compression-algorithm = lzo-rle`, `swap-priority = 100` e
`options = discard=pages`, em
`/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf`.
A configuração tem efeito no próximo boot. A migração da implementação não
autoriza reiniciar, resetar, desativar, redimensionar ou executar `swapoff`
no zram ativo; não cria swapfile nem swap em disco.

- `src/04_zram_memory_tuning.py`: processo de usuário; oferece
  `--dry-run`, `--status`, `--install` e `--rollback`, aplica o contrato
  comum `run_installer`, protege os diretórios privados locais, adquire lock
  e registra logs. A validação lê o estado estável de `/dev/zram0` antes e
  depois, confirma que `lzo-rle` é suportado, verifica o merged config com
  `systemd-analyze cat-config` e executa o gerador real em uma raiz isolada
  com `ZRAM_GENERATOR_ROOT`, incluindo `/proc/meminfo`, `/proc/cmdline`
  e as raízes de configuração existentes.
- `src/04_zram_memory_tuning_helper.py`: helper root-only com ações fixas
  `apply` e `rollback`; não aceita caminhos nem conteúdo do chamador.
  Instalação do helper via Polkit usa payload codificado e SHA-256, staging
  root-owned e promoção no-replace. O helper protege os ancestrais dos
  destinos, cria o drop-in com hard-link atômico que falha em EEXIST e mantém
  journal root-owned com identidade de dispositivo/inode, owner, mode, size e
  SHA-256. A reversão remove somente o mesmo objeto criado pela transação;
  arquivo divergente, substituído ou alterado é preservado.
- `src/04_zram_memory_tuning.sh`: stub de compatibilidade que não executa
  instalação.
- `tests/test_phase04.py`: testa paridade byte a byte da política, parser de
  configuração, CREATE/KEEP, recusa de conteúdo divergente, rollback por
  identidade, rejeição de symlink, corrida de destino e recuperação de staging.

Um drop-in exato já existente sem journal é considerado estado prévio
(`KEEP_PREEXISTING`) e nunca é reivindicado ou removido pelo rollback Python.
Um destino divergente, symlink ou diretório inseguro provoca abort sem
sobrescrita. O helper root não recarrega o systemd nem toca no zram em
execução; a alteração persistente é consumida no próximo boot. O runner
registra a fase Python e inclui o helper no fingerprint, e a dependência da
fase 05 aponta para a nova fase 04.

A migração foi implementada e validada no CI e no host. O GitHub Actions
executou `python3 -m compileall -q setup/src setup/tests setup/tools` e a
suíte com `PYTHONPATH=setup/src`: 106 testes passaram, incluindo os 10 testes
da fase 04 e os seis do coletor 006. No CachyOS, os dois relatórios
`log/info/004_fase04_validacao_somente_leitura_20261221T044633_930997Z.txt`
e `log/info/004_fase04_validacao_somente_leitura_20261221T044833_912847Z.txt`
registraram 41 fontes compiladas em memória, 106 testes, `--status PASS`,
`--dry-run PASS` e resultado global `PASS`. São duas execuções equivalentes,
preservadas separadamente no histórico. Nenhum install, rollback, pkexec,
daemon-reload, controle runtime do zram ou alteração de configuração do
sistema foi executado. O coletor terminou e o `NEXT.sh` foi removido antes
do commit que encerra a coleta.

### 11.4 Fase 05 — sysctl e Udev (Python; CI e coleta host somente leitura aprovadas)

A política funcional deve permanecer idêntica:
- vm.swappiness=1;
- vm.page-cluster=0;
- vm.watermark_boost_factor=0;
- vm.watermark_scale_factor=125;
- vm.dirty_background_bytes=67108864;
- vm.dirty_bytes=268435456;
- vm.dirty_writeback_centisecs=1500;
- vm.vfs_cache_pressure=50 permanece pertencente à configuração CachyOS e não deve ser reescrito.

Os destinos fixos são /etc/sysctl.d/zz-cachyos-hypr-memory.conf e
/etc/udev/rules.d/zz-cachyos-hypr-zram-swappiness.rules. A regra Udev
reaplica apenas vm.swappiness=1 quando zram0 já está inicializado, depois
da regra CachyOS /usr/lib/udev/rules.d/30-zram.rules, que define 150.
Nunca editar o arquivo vendor, disparar eventos Udev artificialmente,
executar sysctl --system ou escrever sysctls no caminho de instalação.
A configuração persistente entra em vigor no boot; a regra Udev atua no
evento natural de inicialização do zram. A instalação pode recarregar a
configuração do daemon Udev com udevadm control --reload, mas não deve
executar udevadm trigger nem modificar o zram ativo. O rollback conserva
a semântica condicional legada: só restaura um sysctl runtime se seu valor
ainda for exatamente o valor que a transação gerenciava.

A auditoria do src/05_memory_sysctl.sh (911 linhas) encontrou estes
bloqueios para simplesmente convertê-lo linha a linha:

1. O helper root é escrito no diretório staging do usuário e executado
   diretamente por pkexec /usr/bin/bash. Os payloads sysctl/Udev têm hashes
   fixos, porém o próprio programa privilegiado não é instalado em caminho
   root-owned nem autenticado antes da execução. Essa fronteira não deve ser
   portada para Python.
2. O script cria/chmod ~/.local/state/hypr-setup e abre o log com tee antes
   de validar symlinks, owners, modos e todos os ancestrais. A migração deve
   fazer essa validação antes de qualquer log, lock ou diretório.
3. O helper valida o destino final de diretório, mas não faz uma validação
   homogênea de toda a cadeia de ancestrais, especialmente para os destinos
   fixos em /etc e /var/lib.
4. O journal formato 2 armazena hash e metadados owner/mode, mas não
   device/inode. Isso não prova que um arquivo com conteúdo idêntico é o
   mesmo objeto criado pela transação; rollback pode confundir substituição
   externa com ownership.
5. A instalação já tem uma boa barreira no-replace (hard-link), hashes
   fixos para os dois payloads, validação real com udevadm verify, inspeção
   da ordem e conflitos de sysctl/Udev, validação do merged config com
   systemd-analyze cat-config sysctl.d, snapshot dos sete sysctls e
   comparação da identidade de /dev/zram0. Esses checks devem ser
   preservados, não simplificados.

O novo componente deve usar run_installer e oferecer --dry-run, --status,
--install e --rollback. --auto-install deve ser recusado: uma mudança que
requer Polkit e confirmação não pode ser automatizada. O processo principal
executa como usuário normal; o helper root aceita somente ações e destinos
fixos e não recebe comandos arbitrários. A validação offline deve cobrir
CREATE/KEEP, conflito, symlinks/ancestrais, corrida no-replace, identidade
do journal, rollback com substituição externa, recuperação PREPARED e
restauração runtime condicional.

O modo install deve criar apenas arquivos persistentes, preservar os sete
valores runtime como estavam antes, verificar merged sysctl/Udev e
confirmar que a identidade estável do zram ativo não mudou. Não usar
sysctl -w, sysctl --system, udevadm trigger, swapoff, reset, restart, resize
ou reboot durante instalação/validação da migração. udevadm control --reload
é permitido somente na aplicação real/rollback quando a regra foi criada
ou removida; status e dry-run não recarregam o daemon.

**Compatibilidade de transição com o journal Bash legado:** o arquivo
`/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest` pode conter o formato
texto `FORMAT=2` criado pela implementação Bash anterior. O processo Python
sem privilégio reconhece esse formato somente após validar o conjunto exato
dos 20 campos, estado, flags CREATE/KEEP, sete snapshots numéricos, sete
targets aprovados e SHA-256 dos dois payloads atuais. Em seguida, exige que
ambos os arquivos gerenciados existam com conteúdo exato e metadados
root:root/0644. `--status` e `--dry-run` podem validar esse estado; uma
chamada `--install` retorna sem mudanças e sem converter/regravar o journal.
Um estado legado PREPARED ou qualquer divergência falha fechado.

O formato Bash não registra device/inode. Por isso, ele **não prova a
identidade do objeto atualmente no caminho** com o rigor exigido pelo helper
Python. A reversão automática de journal legado é explicitamente recusada
antes de chamar Polkit/helper. O journal e os dois arquivos permanecem
intocados; qualquer recuperação de um estado legado exige revisão manual
separada. O helper privilegiado e o journal JSON atual mantêm o contrato
por identidade para transações criadas pela implementação Python.

### Implementação Python atual

- `src/05_memory_sysctl.py` usa `run_installer` e oferece
  `--dry-run`, `--status`, `--install` e `--rollback`; recusa
  `--auto-install`. Valida HOME, owner/mode e todos os diretórios privados
  antes de logs, locks ou staging. O processo principal permanece como
  usuário normal.
- `src/05_memory_sysctl_helper.py` é um helper root-only no destino fixo
  `/usr/libexec/hypr-setup/05_memory_sysctl_helper.py`. A bootstrap sob
  Polkit valida o payload SHA-256, usa staging root-owned e promoção
  atômica no-replace. Um helper instalado diferente nunca é sobrescrito.
  O helper só aceita `apply <token>` e `rollback`; deriva os destinos do
  próprio código e do `PKEXEC_UID`, sem aceitar caminhos/comandos arbitrários.
- O journal root-owned `/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest`
  grava CREATE/KEEP, `device/inode/uid/gid/mode/size/SHA-256`, baseline
  dos sete sysctls e estado de reload Udev pendente. PREPARED/COMMITTED/
  ROLLBACK_FAILED permitem recuperar interrupções sem apagar objeto cuja
  identidade não possa ser provada.
- Arquivo exato existente sem journal é KEEP e nunca é reivindicado.
  CREATE usa staging e hard-link atômico que falha em EEXIST. Rollback só
  remove o mesmo inode criado pela transação; substituições externas,
  inclusive com bytes idênticos, são preservadas. Valores runtime são
  restaurados apenas se ainda coincidirem com o target da política.
- Status/dry-run não chamam Polkit nem modificam arquivos persistentes,
  sysctls ou Udev. Install é somente persistente: não usa sysctl -w/
  --system nem udevadm trigger; só pode usar udevadm control --reload se
  criou a regra. Compara os sete valores runtime, vfs_cache_pressure=50
  e a identidade de /dev/zram0 antes/depois.
- `src/05_memory_sysctl.sh` é stub de compatibilidade não-executável.
  O runner usa a entrada Python e inclui o helper root no fingerprint.
- `tests/test_phase05.py` cobre payload, parsing, CREATE/KEEP, conflito,
  corridas no-replace, PREPARED recovery, troca de inode, rollback parcial,
  restauração runtime condicional e reload Udev. Os testes usam somente
  diretórios temporários e callbacks simulados.

**Estado de validação:** a CI passou com 153 testes no commit c654012 e
novamente no commit de diagnóstico 4ca6655 (workflow 50930184684, job
157220278266). A coleta host mais recente e válida é
log/info/006_fase05_diagnostico_somente_leitura_20261221T235644_797858Z.txt,
de 21/12/2026 23:56:44 UTC: 153 testes PASS, journal
LEGACY_FORMAT_2_VALID_COMMITTED, --status PASS, --dry-run PASS e resultado
global PASS. A coleta anterior das 23:47:32 teve 14 erros de teste embora
os dois modos da fase 05 passassem; foi preservada como execução
intermediária, não como evidência final. O parser legado estrito foi
validado no host sem conversão do journal. O rollback permanece bloqueado
porque o formato Bash não guarda device/inode. Nenhum install, rollback,
alteração persistente, sysctl runtime, ação Udev, controle zram, Polkit ou
reinicialização foi executado.


### 11.5 Fase 06 — OOMD Python

O componente Python usa run_installer e setup_core. Faz dry-run por padrão, oferece status/install/auto-install/rollback individual e recusa auto-install por ser uma etapa explicitamente manual. Não necessita de root. A política gerenciada são os três drop-ins definidos na seção 7. A instalação do host foi confirmada anteriormente e os relatórios de 19/12 confirmaram status e dry-run com exit 0.

Não reinstalar sem necessidade. A migração não deve alterar limites, duração, escopo do monitor ou topologia aprovada. O antigo src/06_oomd_tuning.sh foi substituído por stub fail-closed; chamadas sem argumentos ou com --install retornam erro, sem executar a instalação Bash.

### 11.6 Fase 07 — app subtree (Python; transação por identidade; CI e coleta host somente leitura aprovadas)

A política aprovada permanece byte a byte:
- app.slice MemoryLow=2G;
- app-graphical.slice MemoryLow=1G;
- app-interactive.slice MemoryLow=1G, CPUWeight=300 e IOWeight=300.

`src/07_app_memory_slices.py` valida cgroup v2/controladores, os ancestrais de
4 GiB e a ramificação de sessão de 1 GiB da fase 02, e a topologia OOMD da fase
06. Não classifica nem move aplicações. Não habilitar BFQ/IOCost nem alterar
scheduler; preservar IOWeight=300. O catálogo `data/app-policy.toml` continua
sendo a única fonte da classificação de aplicativos; Kando permanece no grupo
`interactive` e em `app-interactive.slice`.

A transação Python usa `IdentityFileTransaction` com CREATE/KEEP-only. Arquivos
CREATE são promovidos sem sobrescrita e registrados por device/inode, owner,
group, mode, size e SHA-256. Rollback e recovery removem somente os mesmos
objetos, verificando link count; hardlinks externos e substituições, inclusive
com bytes idênticos, são preservados. Arquivos KEEP exatos preexistentes não
são reivindicados.

O manifesto Bash FORMAT=2 é lido com parser estrito, arquivo regular privado,
owner/mode/link count verificados. COMMITTED permite status/dry-run e install
no-op somente após confirmar os três arquivos e o estado systemd/cgroup
efetivo. O manifesto não é convertido ou regravado. PREPARED, inválido ou
divergente falha fechado. Rollback de FORMAT=2 é sempre recusado porque o
formato não registra device/inode. Se coexistirem manifestos Bash e Python, a
fase recusa inferir ownership.

`--status` e `--dry-run` não criam diretórios, logs ou locks; usam somente
logging de console e não executam reload/start. `--status` retorna falha quando
um arquivo ou estado efetivo não corresponde à política. `--install` continua
manual e usa lock; transações mistas CREATE/KEEP exigem que os arquivos KEEP
já estejam efetivos antes de alterar qualquer outro arquivo. Rollback Python
usa baseline dos valores systemd/cgroup pré-instalação e mantém
`activation_pending` no journal se daemon-reload/start falhar, permitindo
repetir a recuperação.

O script `src/07_app_memory_slices.sh` é agora um stub não-executável. A fase
Python está no runner depois das fases 02 e 06; a fase 08 depende dela. A CI
`50966482678` passou em Python 3.12 e 3.14, com 209 testes em cada ambiente,
`compileall` e sintaxe Bash aprovados. O coletor 009 foi adaptado para executar
somente `--status` e `--dry-run` Python, ler o manifesto por identidade sem
expor conteúdo e verificar snapshots dos caminhos antes/depois. Falta apenas
a nova coleta host somente leitura. Nenhum install/rollback host foi executado
durante a implementação.

### 11.7 Fase 08 — catálogo especializado

O `src/08_app_policy.py` preserva seu CLI especializado e o catálogo TOML v1 como fonte única da política. A sincronização nova usa `IdentityMutationTransaction` para CREATE/KEEP/UPDATE/REMOVE e journal identity-v3; o `last-transaction.json` legado é somente leitura, nunca convertido ou adotado por igualdade de conteúdo. O runner central permanece manual e com confirmação individual; a fase 08 não deve ser executada como teste.

**Validação host read-only concluída:** após a manutenção restrita do modo do diretório privado para 0700, a coleta de 22/12/2026 compilou 65 fontes, aprovou 330 testes no Python 3.14.10, confirmou os nove drop-ins como EXACT e passou em `sync --status`, `sync --dry-run` e snapshot antes/depois. A CI #103 passou em Python 3.12 e 3.14.

A fotografia host anterior à migração mostrava `last-transaction.json` presente e `identity-transaction.json` ausente. Esse estado foi superado: o relatório 017 registra `last-transaction.json` ausente, manifesto `IDENTITY_V3` e journal `COMMITTED`, com `sync --status`, `sync --dry-run` e snapshot `PASS`. Os limites de medição do pós-coletor estão documentados na seção 8.31. A fase 08 não foi reinstalada nem o TOML alterado. Próximo item: revisar scopes/transientes (Kitty, Vivaldi, Chromium e demais unidades observadas) antes de qualquer alteração do catálogo.

## 12. Fase 02 — implementação Python e validação de recuperação aprovada

A fase 02 foi migrada para Python no código versionado. O objetivo permanece preservar exatamente os cinco drop-ins e os valores MemoryLow aprovados. A validação automatizada ampliada e a verificação somente leitura no host foram concluídas com sucesso, conforme o relatório 008; nenhuma política foi reinstalada ou alterada.

### 12.1 Arquivos e responsabilidade

- `src/02_session_memory_low.py`: processo principal do usuário; faz preflight, lock, logs, snapshots, coordenação, arquivos do user manager e validação final.
- `src/02_session_memory_low_helper.py`: helper administrativo estreito, com CLI limitado a `apply` e `rollback`.
- `src/02_session_memory_low.sh`: stub Bash legado não-executável.
- `src/setup.py`: registra a fase Python e inclui o helper no fingerprint da etapa, sem executá-lo como fase independente.

O processo principal não é executado como root. O preflight valida ownership, tipo e ausência de escrita por grupo/outros em `~`, `~/.config`, `~/.config/systemd`, `~/.config/systemd/user` e em cada diretório-pai exato dos dois drop-ins do user manager. Ele usa `FileTransaction` para os dois drop-ins em `~/.config/systemd/user`. A origem do helper e toda a sua cadeia de diretórios são verificadas antes da leitura: arquivo regular pertencente ao usuário, sem escrita por grupo/outros e sem hardlinks; os diretórios ancestrais devem ser diretórios confiáveis, sem escrita por grupo/outros. O helper é instalado em `/usr/libexec/hypr-setup/02_session_memory_low_helper.py` somente quando pelo menos um dos três drop-ins system-manager precisa ser criado. A instalação ocorre via Polkit em contexto interativo, mas o processo root não lê o checkout do usuário: recebe os bytes capturados e seu SHA-256, grava primeiro um staging root-owned em modo 0600, valida conteúdo e metadados, promove sem sobrescrever um destino existente e só então altera o modo para 0755. O helper instalado é root:root, modo 0755, arquivo regular sem hardlinks; a cadeia de diretórios de destino é root-owned e não pode ser gravável por grupo/outros. Um helper existente com conteúdo diferente não é sobrescrito automaticamente.

### 12.2 Fronteira privilegiada

O helper:
- deriva o UID solicitado de `PKEXEC_UID`; não aceita UID, caminho ou conteúdo de arquivo como argumento;
- aceita somente `apply` e `rollback`;
- limita-se aos três arquivos fixos sob `/etc/systemd/system`;
- preserva arquivos exact preexistentes e recusa conteúdo, tipos, ownership, permissões ou diretórios inesperados;
- usa journal root-owned em `/var/lib/hypr-setup/phase02/`, sem gravar manifesto ou log root-owned em `~/.local/state/hypr-setup`;
- registra identidade de arquivos temporários/destinos e só remove no rollback aquilo que o journal comprova ter criado;
- mantém `reload_pending` no journal antes de remover arquivos durante o rollback e repete `systemctl --no-pager daemon-reload` até obter sucesso, mesmo que os drop-ins já tenham sido removidos numa tentativa anterior.

O helper não aceita comandos shell, scripts, argumentos ou caminhos arbitrários. O journal do helper é separado dos manifestos privados do usuário por pertencer a outro domínio de privilégio. Diretórios ancestrais de `/etc/systemd/system` e `/var/lib/hypr-setup` são verificados quanto a tipo, ownership e ausência de escrita por grupo/outros. O lock root é global, pois `user.slice.d` é um destino compartilhado; o helper serializa todas as contas e permite somente uma transação system-manager ativa por vez. Uma transação ativa de outro UID faz `apply` e `rollback` falharem de modo fechado, em vez de disputar ou remover o drop-in global. O journal e o lock exigem arquivos regulares, sem hardlinks inesperados, e metadados de recuperação coerentes. Se o journal não existir mas algum destino fixo ainda estiver presente, o helper recusa declarar rollback concluído.

### 12.3 Coordenação e recuperação

A coordenação do usuário fica em `~/.local/state/hypr-setup/transactions/02_session_memory_low_coordinator.json`. A transação FileTransaction dos arquivos locais mantém o próprio manifesto `02_session_memory_low_user.json`; o helper mantém o journal root-owned em `/var/lib/hypr-setup/phase02/<UID>.json`.

Sequência:
1. Preflight dos cinco destinos, metadados, diretórios e symlinks; validar também os diretórios-pai exatos dos destinos locais e confirmar a disponibilidade dos managers e caminhos ControlGroup. Capturar, antes de qualquer instalação ou elevação, os valores `MemoryLow` de systemd e `memory.low` efetivo dos cinco cgroups.
2. Classificar destinos como CREATE/KEEP; conflitos desconhecidos abortam.
3. Se um drop-in system-manager precisar ser criado, instalar/verificar o helper antes de iniciar a transação dos arquivos.
4. Gravar o coordenador PREPARED.
5. Aplicar o lote local do user manager e recarregá-lo somente se houver CREATE.
6. Registrar a intenção do lote system-manager no coordenador e executá-lo pelo helper.
7. Verificar MemoryLow em systemctl e nos cinco arquivos `memory.low` reais dos cgroups.
8. Marcar o coordenador COMMITTED somente após as verificações.
9. Em falha ou `--rollback`, reverter system-manager e depois user-manager; registrar separadamente cada reversão concluída para que uma nova tentativa não repita uma etapa já revertida. O helper persiste `reload_pending` antes de remover drop-ins e só apaga seu journal após o `daemon-reload` ser confirmado. Após as duas reversões, comparar os valores systemd/cgroup com o snapshot pré-instalação; preservar o coordenador como `rollback_failed` se houver falha, ausência de baseline ou divergência efetiva.

O rollback remove/restaura apenas arquivos cuja propriedade esteja comprovada pelos manifestos. Quando os cinco arquivos já existiam exact antes da migração, eles são preservados; não se atribui retroativamente propriedade ao instalador Python sobre arquivos que o Bash antigo criou. Diretórios criados pela transação só são removidos quando o journal comprova identidade de dispositivo/inode, UID, GID e modo; manifestos antigos sem essas identidades preservam os diretórios em vez de arriscar remover um diretório substituto.

### 12.4 Modos

- `--dry-run` (modo padrão do componente): mostra CREATE/KEEP e valores atuais; não chama Polkit nem recarrega systemd.
- `--status`: exige que os cinco arquivos e as propriedades efetivas estejam exact; retorna erro em divergência.
- `--install`: modo interativo, para uma instalação futura limpa; pode instalar o helper via Polkit somente se for necessário criar arquivos system-manager.
- `--auto-install`: nunca chama Polkit. Só valida quando todos os cinco destinos já estão exact; se houver CREATE, falha antes de qualquer alteração.
- `--rollback`: reverte somente os arquivos criados/gerenciados pela transação Python coordenada. Se não existir coordenador, preserva os drop-ins legados preexistentes.

**Regra do host atual:** a política das fases 01/02 já está instalada e verificada. Não executar `--install` nem `--rollback` para validar a migração. A validação 008 da fase 02 executou somente os testes, compileall, `--status` e `--dry-run`; seu `NEXT.sh` foi removido após a revisão do relatório. A verificação de proveniência da fase 01 foi concluída pelo relatório 003, e o `NEXT.sh` correspondente foi removido antes do commit que encerra essa coleta.

### 12.5 Validação de recuperação aprovada e lacunas restantes

O relatório `log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt` registra a validação final desta rodada no CachyOS:
- 23 testes específicos de `tests/test_phase02.py`: todos aprovados;
- 66 testes na suíte completa: todos aprovados;
- `compileall`: exit 0;
- `src/02_session_memory_low.py --status`: exit 0; os cinco drop-ins foram classificados como KEEP e os valores efetivos MemoryLow foram confirmados em 4 GiB nos três ancestrais system-manager e 1 GiB nas duas slices da sessão;
- `src/02_session_memory_low.py --dry-run`: exit 0; nenhum arquivo, manifesto, helper ou estado do systemd foi alterado;
- resultado global: `RESULT=PASS`.

A validação não executou `--install`, `--auto-install` ou `--rollback`. O relatório sanitiza HOME e UID. As mensagens de traceback nele presentes são produzidas por falhas injetadas intencionalmente nos testes de recuperação; os casos correspondentes terminaram em `ok` e ambas as suítes terminaram em `OK`.

A cobertura ampliada adiciona cinco métodos de teste: falha de `daemon-reload` no system-manager após apply; falha do user-manager durante rollback e nova tentativa a partir do coordenador persistido; falha de verificação efetiva após rollback sem repetir operações já concluídas; falhas após commit local com rollback coordenado dos dois managers; e divergência entre coordenador e manifesto local recusada em `--status` e `--rollback`. Os testes usam ambientes temporários, mocks e falhas simuladas; a retomada a partir do coordenador recarregado prova a lógica de persistência/retry no teste, não uma interrupção real do processo ou do host.

Permanecem como lacunas: injeção exaustiva em cada escrita/fsync e em cada estágio interno do journal root-owned; interrupção abrupta em todos os limites de staging/promoção do helper; matriz completa de códigos de saída do CLI para divergências; e execução real do caminho Polkit/root numa instalação limpa. Não tentar fechar essas lacunas executando `--install` ou `--rollback` no host atual, cuja política já está instalada.

O `NEXT.sh` temporário foi removido após a revisão do relatório 008, pois não há comandos locais pendentes desta validação.

## 13. Ferramentas e diagnóstico

Ferramentas em tools/ não são etapas do runner.

| Arquivo | Função |
|---|---|
| 14_session_process_memory_v3.py | Gera grupos.csv, unidades.csv, programas.csv e processos.csv para session.slice. Usa métricas cgroup e PSS/USS/RSS por processo; não atribui memory.current hierárquico a processos individuais. |
| 15_io_weight_diagnostics.sh | Diagnóstico somente leitura de dispositivos, schedulers, controladores cgroup v2, IOCost/BFQ, io.weight e propriedades de I/O do systemd. Não muda scheduler nem IOCost. |
| 16_confirm-rofi-unit.sh | Aguarda processo Rofi novo e identifica seu cgroup/unidade systemd. |
| rofi_test.sh | Diagnóstico simples de processos e cgroups Rofi; ferramenta auxiliar. |
| migration/001_coletar_estado_cachyos_fase06.py | Coleta host/systemd/cgroup/OOMD, drop-ins e manifesto da fase 06; executa status/dry-run do Python 06; escreve relatório em log/migration/. |
| migration/002_validar_base_python_e_oomd.py | Compila fontes em memória, executa testes, ajuda CLI, status/dry-run da fase 06, examina UIDs externos citados pelo oomctl; escreve relatório em log/migration/. |
| migration/003_validar_runner_setup.py | Executa somente src/setup.py --status e --dry-run como usuário normal; escreve relatório em log/migration/. |
| info/001_estado_fase02.py | Coleta somente o estado dos cinco drop-ins da fase 02 e os valores MemoryLow efetivos em systemd/cgroup; omite UID, nome de usuário, caminhos reais, conteúdo de arquivos e demais informações privadas; escreve relatório sanitizado em log/info/. |
| info/002_hyprland_setup_autostart.py | Examina apenas diretórios allowlist para referências conhecidas ao autostart legado; symlinks são ignorados e resultado vazio não prova ausência fora do escopo; escreve relatório em log/info/. |
| info/003_validar_fase01_session_slice.py | Coleta estado sanitizado do drop-in session.slice, propriedades systemd/cgroup, testes, compilação em memória e status/dry-run das fases 01/02; grava em log/info/ e não instala nem altera política. |
| info/004_inspectar_fase01_runtime_user_control.py | Primeira inspeção dos DropInPaths de session.slice, comparando raízes user.control com XDG_CONFIG_HOME/XDG_RUNTIME_DIR do processo coletor; relatório 002 revelou três caminhos não classificados e não permite concluir ausência de overrides nessas origens. |
| info/005_validar_fase01_user_control_paths.py | Reavalia todo DropInPath que contenha user.control, inclusive origens não previstas nos XDG paths do coletor; valida arquivos sem exibir caminhos/conteúdo e grava relatório sanitizado em log/info/. |
| info/012_auditar_scopes_transitorios_readonly.py | Audita somente scopes/serviços de famílias allowlisted e compara Slice/ManagedOOMPreference com o catálogo pelo matcher de produção. Inclui AppManager via `app-com.github.AppManager-<identificador>.scope`; grava somente contagens/buckets fixos. Read-only; não altera política. |
| info/013_diagnosticar_falha_migracao_legacy_readonly.py | Após falha da tentativa host da fase 08, classifica metadados/schema/identidades, valida o plano por dry-run e executa somente sync --status/--dry-run; grava relatório sanitizado 015 em log/info/. |
| info/023_auditar_scopes_process_cgroups_readonly.py | Correlaciona scopes ativos não classificados com processos por ControlGroup exato e consulta Slice/ManagedOOMPreference. Lê `/proc/PID/exe` duas vezes e testa, por leitura limitada de `/proc/PID/cmdline`, somente a assinatura estrita de dois argumentos cujo segundo é `--background-update`; descarta argv[0] byte a byte e não persiste caminho nem argumento bruto. O relatório agrega origem AppImage e modo do daemon AppManager em buckets fixos. Read-only; não altera catálogo/configuração. |
| info/024_inspecionar_diretorios_probe_app_scope.py | Inspeciona por metadados os diretórios fixos e dinâmicos da prova app-.scope; registra apenas estados/contagens no relatório 029. |
| maintenance/002_validar_dropin_app_scope.py | Prova temporária de app-.scope.d com systemd CLI >=248: valida regra genérica, override interactive e controle não-app no user manager conectado; não é read-only, é iniciada pela execução manual do NEXT.sh, não exige TTY nem frase adicional, preserva scopes existentes, usa objetos aleatórios, registra a versão CLI detectada, limpa por identidade e grava relatório agregado 028. |

Coletores:
- Executar como usuário normal da sessão, não com sudo.
- Devem poder ser executados a partir de qualquer diretório.
- Usar Path(__file__) para localizar projeto/relatório.
- Usar argv sem shell=True, stdin fechado, timeout e códigos de saída.
- Não instalar, modificar, reparar, apagar, reiniciar serviço nem executar daemon-reload.
- Não registrar o ambiente completo, tokens, credenciais ou conteúdo de arquivos de autenticação.
- Preservar relatórios antigos; se o nome já existir, acrescentar timestamp.
- Relatórios de coletores legados devem ser tratados com cautela e revisados antes de compartilhar, pois podem conter detalhes de host.
- Coletores em tools/info/ obedecem à regra 14 do README da raiz: somente leitura quanto ao sistema, escopo mínimo e allowlist explícita de dados não privados. Não podem registrar nome de usuário, UID/GID, hostname, caminhos reais do usuário, lista de processos, argumentos brutos, variáveis de ambiente, identificadores de máquina, conteúdo arbitrário de arquivos ou credenciais. O coletor 023 tem uma exceção estritamente minimizada: examina argv[0] sem armazená-lo e compara somente argv[1] com o token allowlisted `--background-update`, sem guardar a linha de comando.
- O relatório do coletor 023 deve ser autossuficiente para revisão remota: cada scope desconhecido recebe um ordinal válido somente dentro daquela coleta e uma família/prefixo escolhido de uma allowlist fixa, junto do estado de consulta, Slice/OOM em buckets, quantidade de processos, origem executável e modo `appmanager_background_update_mode` em buckets YES/NO/UNAVAILABLE/UNVERIFIED/INVALID. Não exigir transcrição da saída terminal. Nunca persistir nome de unidade, comm, PID/starttime, caminho, basename, argv/argumentos brutos, valor arbitrário de política ou saída bruta.
- O relatório de info/001_estado_fase02.py é intencionalmente sanitizado: registra apenas estados dos cinco arquivos gerenciados, categorias genéricas de ownership/permissões e valores numéricos MemoryLow esperados/efetivos. Não imprime conteúdo, nomes de usuário, IDs ou caminhos concretos.
- Se não for possível determinar com segurança se um dado é privado, não o coletar; perguntar ao usuário antes de ampliar o escopo.
- Relatórios de tools/info/ devem ser gravados exclusivamente em log/info/; se o nome já existir, acrescentar timestamp sem substituir a evidência anterior.
- Relatórios de tools/migration/ devem ser gravados em log/migration/. Não misturar as duas categorias.

## 14. Testes e validação

### 14.1 Comandos de desenvolvimento

Executar a partir da raiz setup/ do checkout:

~~~bash
cd setup
PYTHONPATH=src python -m unittest discover -s tests -v
python -m compileall -q src
~~~

O PYTHONPATH=src é necessário para que os testes encontrem src/setup_core/. O compileall pode gerar __pycache__, que deve permanecer ignorado pelo Git.

### 14.2 Validação no host

Para validar o runner Python sem instalar:

~~~bash
python src/setup.py --status
python src/setup.py --dry-run
~~~

Para instalar, executar manualmente `python src/setup.py` ou `python src/setup.py --install` em um terminal interativo. O runner pede confirmação individual antes de cada fase e recusa iniciar a sequência quando stdin ou stdout não são TTY. Não chamar o runner a partir de autostart.

Para fase 06 individual:

~~~bash
python src/06_oomd_tuning.py --status
python src/06_oomd_tuning.py --dry-run
~~~

Para validar o catálogo:

~~~bash
python src/08_app_policy.py validate
python src/08_app_policy.py list
python src/08_app_policy.py units
python src/08_app_policy.py sync --dry-run
~~~

Os modos --status e --dry-run da fase 06 podem atualizar somente logs/lock/metadados privados do componente. Isso deve ser documentado e não confundido com alteração das políticas do sistema.

### 14.3 Evidências já existentes

Os relatórios 001 e 002 foram gerados em 19/12/2026 no CachyOS:
- CachyOS, kernel 7.3.9-1-cachyos, systemd 262.2, Python 3.14.10.
- cgroup v2; controladores cpu/io/memory estavam disponíveis/delegados.
- ancestrais do system manager em OOMD auto/auto.
- user manager: app.slice era o único monitor de pressão do usuário, 60%/10s; nenhum monitor de swap na árvore do UID 1000.
- MemoryLow efetivo observado: user.slice/user-1000.slice/user@1000.service=4 GiB; session.slice/session-graphical.slice=1 GiB; app.slice=2 GiB; app-graphical.slice/app-interactive.slice=1 GiB.
- session.slice CPUWeight=500; app-interactive.slice CPUWeight=300 e IOWeight=300.
- fase 06 status e dry-run: exit 0.
- 21 arquivos Python compilaram em memória no estado de código testado; 32 testes passaram.
- runner Python status/dry-run: exit 0; no estado daquele relatório, o registry tinha somente a fase 06; nenhum install/auto-install foi chamado. Essa validação histórica precede a expansão do registry e não valida a nova sequência interativa.
- UID 60578 citado em caminhos antigos do oomctl não tinha entrada passwd, unidade/cgroup ou sessão correspondente; tratado como referência stale não pertencente ao usuário atual.

Esses relatórios foram produzidos antes da última reestruturação para src/. Após a correção dos paths, os coletores foram atualizados, mas os relatórios presentes continuam sendo evidência da execução histórica anterior. Não afirmar que os caminhos neles impressos são os atuais nem que os coletores já foram reexecutados após a mudança para src/. O coletor info/001_estado_fase02.py foi criado para uma nova coleta sanitizada; até que seja executado no CachyOS, nenhum resultado atual da fase 02 deve ser presumido.

Não alegar que os testes foram executados na sessão atual de desenvolvimento se apenas foram lidos em um relatório anterior. Reexecutar após mudanças relevantes.

## 15. Regras de segurança e qualidade para qualquer alteração

### 15.1 Pré-condições e mudanças

- Fazer preflight completo antes de escrever.
- Nunca sobrescrever silenciosamente arquivo desconhecido ou diferente.
- Distinguir CREATE, KEEP, UPDATE e REMOVE e registrar ownership.
- Preservar configurações e metadados preexistentes que não pertencem ao projeto.
- Não remover arquivos só porque não aparecem no catálogo atual sem comparar o manifesto anterior e o conteúdo exato.
- Fazer backups quando uma operação exige substituir conteúdo gerenciado; manter backup privado e recuperar de forma verificável.
- Usar escrita atômica no mesmo filesystem e fsync nos componentes Python.
- Verificar resultado efetivo no systemd/cgroup; arquivo presente não prova configuração efetiva.
- Não fazer rollback destrutivo se o arquivo foi alterado externamente.
- Não executar uma instalação apenas para confirmar um dry-run.

### 15.2 Privilégios

- Executar normalmente como usuário comum.
- Usar Polkit apenas em modo --install manual, via helper de propósito único e argumentos validados.
- O runner central só instala após chamada manual em terminal interativo (python src/setup.py, sem argumentos, ou --install); pede confirmação por fase e não oferece --auto-install.
- Nunca usar sudo como atalho dentro do script.
- Nunca depender de senha em stdin/TTY de autostart.
- Nunca usar pkexec em --auto-install de componentes.
- Não criar regra Polkit permissiva para eliminar autenticação.
- Não executar o processo inteiro como root.

### 15.3 Processos e sistema

- Processos externos por vetor argv, shell=False.
- stdin DEVNULL em status, dry-run e auto-install de componentes; a instalação central herda o terminal e pede confirmação por fase.
- Timeouts para subprocessos.
- systemctl e oomctl sempre com --no-pager.
- Não despejar variáveis de ambiente completas. A fase Python 06 já removeu a consulta show-environment; preservar essa proteção.
- Não editar /usr/lib ou arquivos vendor.
- Não alterar outros UIDs ou ramos system-manager sem evidência e autorização específicas.

### 15.4 Memória e armazenamento

- Não usar MemoryMax como substituto de MemoryLow sem projeto específico.
- Não presumir que MemoryLow seja reserva rígida.
- Não mudar zram ativo em sessão; configurar para próximo boot e validar depois de reiniciar.
- Não reduzir capacidade de swap sem analisar alternativas e risco.
- Não instalar swapfile ou swap dinâmico por padrão.
- Não habilitar IOCost ou mudar scheduler automaticamente.
- Preservar IOWeight=300 da slice interativa até revisão formal da política.

### 15.5 Diferenças entre ambientes

O script deve reconhecer configurações externas, variações de hardware, versões e estado real. Se o sistema apresentar propriedades inesperadas, reportar e abortar com mensagem clara em vez de forçar estado desejado sobre configuração desconhecida. Preferir migração gradual, testes de paridade e validação, em vez de reescrita ampla.

## 16. Plano de continuidade

### 16.1 Pendências atuais

A Fase 09 está concluída. A prova temporária 028 passou integralmente no host (systemd CLI 263), preservando scopes app-* ativos e o drop-in OOMD da fase 06. A instalação genérica app-*.scope foi aplicada uma única vez; os relatórios 018/019 confirmam journal identity-v3 COMMITTED, daemon-reload e 13 drop-ins EXACT. As auditorias 012 e 023 pós-instalação também concluíram PASS. Os relatórios atuais são `018_fase09_preflight_catalogo_scopes_20261230T161929_471056Z.txt`, `019_fase09_instalacao_catalogo_scopes_20261230T161930_326339Z.txt`, `013_auditar_scopes_transitorios_20261230T161930_469197Z.txt` e `027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt`. Não repetir a prova 002 nem a instalação 014/015.

**Estado após a auditoria 027 pós-instalação:** a trilha de I/O continua suspensa neste host; BFQ/IOCost estão disponíveis mas inativos e não há balanceamento proporcional efetivo. Não executar atribuição de PSI por serviço nem habilitar `IOAccounting=`; a intenção portátil `IOWeight=300` permanece para hardware compatível. A geração atual da fase 08 contém 13 drop-ins gerenciados e quatro exceções explícitas de scope (Dolphin, Ghostty, Kando e Kitty); os demais `app-*.scope` e `app-*.service` recebem graphical/none pelo padrão. A auditoria de identidade encontrou Desktop Plus e o daemon AppManager background nos dois scopes app-* genéricos; ambos estão em `app-graphical.slice`/none. O runtime FUSE AppManager continua em `app.slice` fora do prefixo `app-`; TMUX continua em `session.slice`. Nenhum aplicativo foi encerrado ou reiniciado e o contador de avisos de reinício do instalador foi zero.

1. [x] Concluir a sincronização do catálogo de scopes pelo fluxo identity-v3: relatório 019 confirma uma chamada `sync --install`, exit code 0, daemon-reload confirmado, journal COMMITTED e 14 drop-ins EXACT.
2. [x] Auditar o runtime após a instalação: os dois relatórios 020 registram `RESULTADO_GLOBAL: PASS`, com slices, hierarquia MemoryLow, topologia OOMD e unidades catalogadas alinhadas; análise no diário consolidado.
3. [x] Atualizar esta SPEC para eliminar instruções antigas que ainda descreviam a sincronização de scopes como pendente.
4. [x] Executar e revisar no host a auditoria read-only de scopes não classificados. O relatório sanitizado 027 registrou quatro scopes candidatos, quatro com processos associados e cinco associações ao todo, sem falhas, ambiguidades ou mudanças no host. A correlação usa ControlGroup e /proc; nomes de unidade e rótulos comm foram exibidos apenas no terminal local. A análise das famílias observadas e a decisão de arquitetura estão em docs/stats/025_regra_generica_scopes_app.md. Nenhuma unidade, processo, cgroup, catálogo ou configuração foi controlado.
5. [x] Validar no host o coletor read-only 019 durante a janela de transferência iniciada pelo usuário. O relatório `023_auditar_kio_dolphin_20261224T221033_089592Z.txt` registrou 61 amostras em 60.003 ms, `proc_scan_state=PASS`, um Dolphin observado em 61/61 amostras e cinco workers KIO externos em 305 observações. Dolphin ficou no bucket `DOLPHIN_SCOPE` e os workers em `DOLPHIN_SERVICE`; ambos permaneceram em `app-interactive.slice`. O template de serviço e o padrão de scope já existentes no catálogo cobrem esses processos, sem lacuna de mapeamento. A relação direta de PPID não foi observada (0/305) e não deve ser inferida; os contadores não devem ser somados. Os deltas de armazenamento do Dolphin foram 7.875.588.096 bytes lidos e 7.867.625.472 escritos; os workers registraram zero bytes de armazenamento nessa janela. Isso é compatível com a transferência observada, mas não identifica a operação nem prova enforcement de IOWeight. Nenhuma política ou configuração do host foi alterada.
6. [x] Observar Ghostty e Firefox pelos caminhos reais de lançamento. A auditoria de 29/12 encontrou cinco scopes Ghostty com o prefixo transitório allowlisted, todos antes em APP/none. Firefox teve zero scopes/serviços correspondentes; nenhum padrão novo foi inferido.
7. [x] Concluir o handoff incremental Ghostty. O preflight inicial 018 (22:42:23 local) confirmou CREATE=1/KEEP=13/UPDATE=1/REMOVE=0; o relatório 019 (22:42:24) confirmou uma única chamada sync --install, exit 0, daemon-reload, journal COMMITTED e 14 drop-ins EXACT. Após reabrir Ghostty, a auditoria 013 (22:42:55) confirmou um scope ativo alinhado em app-interactive.slice/AVOID. Dois preflights adicionais (22:43:57 e 22:44:18) retornaram REVIEW_REQUIRED com CREATE=0/KEEP=15/UPDATE=0/REMOVE=0; ambos foram somente leitura e o set -e do NEXT.sh impediu nova chamada do instalador. Nenhuma segunda instalação ou alteração foi tentada.
8. [x] Implementar e validar o coletor read-only 022 de processos/cgroups Firefox: allowlist exata de comm, leitura somente de comm/stat/cgroup, proteção de identidade PID+starttime, buckets sanitizados, nome de unidade somente no terminal local e testes de privacidade. CI #240 aprovada em Python 3.12 e 3.14.
9. [x] Auditar processos Firefox e seus cgroups via coletor read-only 022. Os dois relatórios 026 (23:17:53 e 23:18:34 local) retornaram PASS e encontraram um processo em cada fotografia, em `app-graphical.slice`, associado ao bucket `FIREFOX_SERVICE`. A categoria comprova correspondência com um dos dois templates Firefox allowlisted; o identificador completo não foi persistido e não se distingue a variante. O catálogo já cobre ambos por `default_group=graphical` e pelo drop-in genérico `app-.service.d`; não acrescentar `service_units` nem scope. O coletor não encontrou scopes (`FIREFOX_SCOPE=0`) e não alterou o host. `NEXT.sh` foi consumido e removido.
10. [x] Melhorar a telemetria por unidade do coletor runtime: separar estados sanitizados de leitura de `memory.current`, `cpu.stat` e `io.stat`, com buckets fixos por grupo e sem nomes/IDs dinâmicos.
11. [x] Ampliar a telemetria de slices e ancestrais com CPU PSI, `memory.events.low` e contadores allowlisted de reclaim/refault de `memory.stat`; atualizar parsers, testes e documentação.
12. [x] Validar a versão ampliada no host: o relatório 020 de 10:54:54 local retornou PASS, registrou 14/14 leituras PASS de memory.current e cpu.stat e isolou 14/14 leituras MISSING de io.stat nas unidades ativas.
13. [x] Executar e analisar o coletor read-only 017: o relatório 021 confirmou a disponibilidade/habilitação ancestral de `io` e identificou a interrupção de propagação em `session.slice`, `app-graphical.slice` e `app-interactive.slice`; 13 pais imediatos de unidades ativas foram verificados. Nenhum controlador ou configuração foi alterado.
14. [x] Revisar documentalmente `IOAccounting=`, `IOWeight`, BFQ e IOCost. A revisão confirmou que accounting é distinto de enforcement, que `IOAccounting=` tem propagação implícita ampla e que o peso depende de mecanismo ativo por dispositivo. Não houve alteração host.
15. [x] Implementar o diagnóstico read-only/sanitizado 018 de capacidade proporcional por dispositivo de backing. O coletor verifica BFQ hierárquico ativo, IOCost habilitado, mecanismos inativos, opções explicitamente ausentes e estado desconhecido; percorre partições/dispositivos empilhados, exige enumeração completa de Btrfs montado e usa PARTIAL apenas para diferenças conhecidas. Não troca scheduler nem habilita IOCost. CI e handoff host seguem em etapas separadas.
16. [x] Concluir o diagnóstico read-only de capacidade de I/O após as correções de topologia e classificação `nodev`. A quinta coleta `022_capacidade_controle_io_20261223T195905_484795Z.txt` registrou topologia `COMPLETE`, um dispositivo de backing e capacidade `AVAILABLE_INACTIVE`; o inventário Btrfs foi validado por sysfs e uma montagem `nodev` foi classificada sem backing de bloco. BFQ/IOCost estavam disponíveis, porém inativos. A coleta não habilitou mecanismos nem alterou scheduler, controlador, cgroup, IOWeight ou política. CI #198 aprovada.
17. [ ] **Adiado no host atual:** avaliar o alcance real e o overhead de `IOAccounting=` no user manager somente se surgir um requisito independente de contabilidade de I/O; não habilitar durante a etapa atual.
18. [x] Validar no host a janela-alvo de 60 segundos do coletor 016 durante uso representativo: relatório `020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt`, alvo 60 s e duração efetiva 60.014 ms, RESULTADO_GLOBAL PASS e CI #203 aprovada. A amostra continua sendo observação, não benchmark nem prova de desempenho sustentado.
19. [x] Validar no host a nova telemetria de intervalos por unidade do coletor 016. O relatório `020_auditar_runtime_politica_apps_20261224T223252_443310Z.txt` foi coletado com janela-alvo de 60 s (`sample_window_ms=60011`) e envelope das varreduras por unidade de 60.262 ms. As varreduras `scope_baseline_scan`, `service_baseline_scan`, `scope_scan` e `service_scan` e `unit_metric_interval_state` retornaram PASS. Dezesseis unidades ativas allowlisted (quatro scopes e doze serviços) foram pareadas; não houve unidades novas, encerradas, recriadas, com mudança de grupo ou identidade não verificada. `memory.current` e uso de CPU tiveram deltas disponíveis em 16/16; `io.stat` ficou PASS em 4/16 e MISSING em 12/16, sem converter ausência em zero; contadores de throttling de CPU ficaram disponíveis em 4/16 e indisponíveis em 12/16. Não houve resets de contadores. `RESULTADO_GLOBAL: PASS`, topologia OOMD EXPECTED e políticas/alinhamento sem divergência. O relatório não escreveu nomes/IDs/caminhos nem dados de processos e confirma ausência de mudanças host. As CI #214 (handoff) e #215 (sincronização do relatório) passaram; o `NEXT.sh` foi removido no commit de encerramento.
20. [x] Avaliar e validar a integração dos launchers por evidências de unidade/cgroup. Dolphin/KIO: um processo Dolphin e cinco workers KIO externos observados em `app-interactive.slice`, com os padrões já cadastrados. Ghostty: scope transitório inicialmente em `app.slice`/NONE foi cadastrado e sincronizado; pós-reabertura confirmou scope em `app-interactive.slice`/AVOID. Kitty e Kando foram observados alinhados em `interactive`; Vivaldi e Chromium em `graphical`. Firefox apareceu em `app-graphical.slice` dentro de um serviço coberto pela regra genérica `app-.service.d`. Rofi já possui template explícito `app-Hyprland-rofi@.service` em `interactive` e a entrada do catálogo registra confirmação anterior via `runapp`; as fotografias atuais com contagem zero não demonstram falha por se tratar de unidade transitória. A instalação vigente confirmou 14/14 drop-ins EXACT. Não foi identificada lacuna que justifique alterar TOML, reinstalar drop-ins, mudar launchers ou criar classificador paralelo. O comportamento de alternância SUPER+S/SUPER+SHIFT+S não foi exercitado nesta auditoria, mas não foi modificado. Registro 021.
21. [x] Tornar configurável a janela do coletor runtime 016, com padrão de 300 s, limites de 60–1800 s, opção `--duration-seconds`, validação anterior às consultas host e preservação dos deltas PSI já existentes. CI #219 aprovada com 489 testes em Python 3.12 e 489 em Python 3.14, `compileall` e sintaxe Bash PASS; validação host concluída e registrada no item 19.
22. [x] Validar no host a janela padrão de 300 s durante uso representativo normal, revisando duração efetiva, PSI `total_delta_usec`, eventos/reclaim/refault, deltas por unidade, OOMD e alinhamento. Coleta registrada em `docs/stats/004_resultado_coleta_runtime_5min_2026-12-24.md`; sem carga artificial e sem alterações de política.
23. [x] Executar e analisar a observação contínua do coletor 020. O relatório 024 registrou 900.014 ms, 91 ciclos, pré/pós-política ALIGNED, OOMD EXPECTED e zero marcadores subjetivos; PSI I/O permaneceu alta em APP_INTERACTIVE/SESSION/APP/ROOT, enquanto PSI CPU/memória ficou baixa. A análise não identifica aplicativo responsável nem comprova lentidão percebida. Registro 008.
24. [x] Implementar e validar na CI #228 o coletor read-only 021 e seus testes: 513 testes em Python 3.12 e 513 em Python 3.14, compileall e sintaxe Bash PASS. A implementação compara PSI global, slices e cgroups de unidades allowlisted sem expor nomes/IDs/caminhos; nenhuma coleta host foi executada neste commit.
25. [x] Executar e analisar a coleta host do diagnóstico 021 por 600 s. O relatório 025 registrou 600.012 ms, 61 ciclos, PSI global I/O mediana some/full avg10 de 77,37%/70,18%, CPU/memória baixas e concentração em um de três cgroups SERVICE INTERACTIVE (full avg10 >=90% nos 61 ciclos). Uma unidade nova apareceu somente na varredura final; nenhum marcador subjetivo foi registrado. Atribuição de identidade e causalidade permanecem não demonstradas. Registro 011; NEXT.sh consumido e removido.
26. [ ] **Adiado no host atual:** projetar diagnóstico read-only para atribuir a pressão de I/O ao cgroup SERVICE INTERACTIVE. Reconsiderar apenas em outro host/cenário com balanceamento proporcional de I/O efetivamente disponível e habilitado, se ainda houver uma questão operacional concreta. Não alterar políticas, cgroups, controladores, pesos, scheduler ou configuração para viabilizar essa investigação.


27. [x] **Prova host temporária de app-.scope:** concluída em 30/12/2026 no systemd CLI 263, relatório `028_validar_dropin_generico_app_scope_20261230T081147_410247Z.txt`, `RESULTADO_GLOBAL=PASS`. A prova confirmou o default graphical/none, precedência de override interactive/avoid, exclusão de nomes fora de app-, tratamento de nome escapado, preservação dos scopes app-* já ativos, preservação do drop-in OOMD da fase 06 e limpeza/segundo daemon-reload. Não repetir a prova mutável 002.
28. [x] **Identificar o daemon em background do AppManager:** a nova coleta 027 de 30/12/2026 16:36:15 UTC confirmou `appmanager_background_update_mode=YES` em um processo do candidato anônimo 02, origem APPIMAGE_MOUNT, família de unidade `APP_OTHER`, prefixo APP, Slice APP_GRAPHICAL e OOM NONE. Isso confirma a assinatura de inicialização do daemon, não atualização ativa. O candidato não corresponde à família específica `appmanager` do auditor 012; o padrão teórico derivado do desktop ID `com.github.AppManager` não foi observado nesta fotografia. O fallback genérico já fornece a política correta; não inferir um scope específico a partir da assinatura.
29. [x] **Fechar a decisão de política do AppManager:** não é necessária regra específica `app-com.github.AppManager-.scope` para o daemon observado. Na coleta 027 o daemon aparece em `APP_OTHER`/prefixo APP; a auditoria 012 contabiliza dois `generic_scope` e zero scopes da família `appmanager`. Ambos os scopes app-* genéricos estão em `app-graphical.slice`/none. O registro `appmanager` do catálogo permanece no grupo graphical com arrays explícitos vazios; não criar exceção ou mover `uruntime-fuse-AppManager`, que continua fora de `app-` em `app.slice`.

30. [ ] **Avaliar responsividade após a regra genérica de app scopes:** executar o coletor read-only 020 por 900 s/10 s durante uso habitual que inclua, sem abrir programas ou criar carga apenas para teste, a mistura natural de aplicações comuns e interativas. Registrar somente marcadores voluntários 0–3 quando houver percepção de atraso/lentidão/travamento; `q` encerra cedo. Analisar PSI CPU/memória, `memory.events`, reclaim/refault, swap e a política pré/pós-coleta por slice. A amostra não mede frame time/FPS nem identifica a aplicação causadora; não usar PSI/IOAccounting para retomar a trilha de I/O sem suporte proporcional ativo.

### 16.2 Saneamento dos runners e limites externos

O `src/setup.sh`, `src/01_session_slice.sh`, `src/02_session_memory_low.sh`, `src/04_zram_memory_tuning.sh`, `src/05_memory_sysctl.sh`, `src/06_oomd_tuning.sh` e `src/07_app_memory_slices.sh` versionados são stubs de compatibilidade, não instaladores. O `src/setup.py` executa somente fases Python explicitamente registradas e exige chamada manual em terminal interativo, com confirmação individual.

A chamada externa de autostart do Hyprland não é administrada por este repositório. A decisão de removê-la foi atribuída à configuração local do usuário, mas os coletores não examinaram o caminho symlink `~/.config/hypr`; portanto, o estado atual dessa chamada não está comprovado por evidência deste repositório. Não editar a configuração externa sem uma verificação específica e autorização.

O `NEXT.sh` deve existir somente em handoffs que realmente exijam uma ação no host e ser o último commit antes de solicitar essa ação. Sem coleta/comando host pendente, deve ficar ausente.

### 16.3 Migração e etapas funcionais

As fases de instalação 01, 02, 04, 05, 06 e 07 possuem implementação Python no runner. A fase 08 permanece uma ferramenta Python especializada que administra o catálogo TOML e os drop-ins por transação identity-v3. As antigas implementações Bash de instalação foram aposentadas; os caminhos shell permanecem como stubs fail-closed/de compatibilidade. Não há outra fase de instalação Bash comum a migrar.

Historicamente, a instalação inicial da fase 09 gerou 13 drop-ins e a atualização Ghostty seguinte, 14. Esse estado foi superado pela implementação genérica app-*.scope: a geração vigente foi instalada em 30/12/2026 com CREATE=1/KEEP=12/UPDATE=1/REMOVE=2, 13 drop-ins EXACT e journal identity-v3 COMMITTED (relatórios 018/019). O catálogo vigente mantém quatro exceções explícitas de scope; os demais app-* usam o grupo default graphical. Não repetir `sync --install`, `sync --migrate-legacy` ou `sync --rollback` como teste.

A auditoria read-only Dolphin/KIO foi concluída e está resumida no diário consolidado. O processo Dolphin foi observado no padrão de scope já cadastrado e os workers externos no template de serviço Dolphin já cadastrado; ambos permaneceram em `app-interactive.slice`. A ausência de relação direta de PPID não invalida a classificação por unidade/cgroup, e a auditoria não comprova enforcement de I/O. Não foi necessária nova regra para Dolphin. O runtime continua contando scopes não classificados sem identidade; não atribuí-los a aplicativos. Ghostty agora tem prefixo de scope comprovado e cadastrado na fonte TOML, com sincronização incremental pendente. Firefox continua sem regra específica até uma unidade real ser identificada.

A avaliação da etapa 10 foi encerrada sem alterações de launcher ou política: as evidências de unidade/cgroup disponíveis não mostraram lacuna de classificação que justifique um novo mecanismo. Preservar o comportamento nativo de Rofi, Kando, Ghostty e Kitty; não mover processos por launcher paralelo nem duplicar a lógica do catálogo em Lua. O comportamento dos atalhos Rofi não foi reexecutado/medido nesta etapa e permanece fora de qualquer alegação de validação dinâmica. Uma nova investigação só deve ser aberta diante de divergência concreta observada no host.

A fase 03 Btrfs continua deliberadamente em `src/dangerous/`, manual e fora do runner. As ferramentas Bash independentes de diagnóstico também permanecem fora do registry.

### 16.4 Avaliação de desempenho

A auditoria runtime atual valida propriedades e topologia; não é benchmark. A prova genérica app-*.scope e a auditoria de identidade 023 estão concluídas. A próxima coleta é a observação pós-mudança com o coletor 020, cujo handoff usará 900 segundos e intervalo de 10 segundos. A próxima avaliação, depois da melhoria da telemetria, deve:

- observar PSI de memória e CPU em intervalo mais longo;
- observar `memory.events`, reclaim/refault e swap, distinguindo contadores cumulativos de fotografias;
- confirmar a localização efetiva dos processos relevantes por unidade/cgroup;
- manter a auditoria Dolphin/KIO como evidência de localização e atividade dos processos; qualquer conclusão sobre enforcement de IOWeight exige mecanismo ativo e medição específica, não apenas a presença do processo em `app-interactive.slice`;
- comparar deltas de CPU/I/O por unidade somente entre a mesma `InvocationID` e o mesmo `ControlGroup`; unidades iniciadas, encerradas ou recriadas durante a janela devem ser classificadas separadamente, e deltas ausentes nunca devem ser tratados como zero;
- avaliar responsividade durante uso simultâneo de aplicativos comuns e interativos;
- comparar o comportamento observado com a experiência do usuário, sem inferir que valores isolados de `memory.current` equivalem ao heap de um processo: file/page cache e anon são categorias distintas.



A observação deve ocorrer durante uso habitual, idealmente enquanto a rotina normal mantém algum app comum e algum interativo em uso, sem abrir programas ou produzir carga apenas para a medição. Os marcadores 0–3 representam percepção global no momento (normal, pequeno atraso, lentidão perceptível, travamento severo); eles não identificam qual aplicação causou o evento. O relatório correlaciona esses marcadores com séries temporais de PSI CPU/memória, eventos de memória, reclaim/refault, swap e estados de política. Não é benchmark objetivo de FPS/frame time e não prova causalidade. Métricas de I/O permanecem registradas apenas como observação; não retomar atribuição/ajuste de I/O neste host enquanto BFQ/IOCost não estiverem ativos.

## 17. Como uma nova instância de IA deve continuar

Antes de responder ou alterar código:

1. Ler esta SPEC.md integralmente.
2. Ler docs/README.md e docs/README-python-setup.md.
3. Ler integralmente `docs/stats/001_estado_consolidado_setup.md` e todos os arquivos de diário consolidado+ em ordem numérica. Ler também os relatórios pertinentes em log/.
4. Inspecionar a árvore atual e os arquivos efetivos antes de assumir que o código ainda coincide com o último estado descrito.
5. Verificar o HEAD atual e mudanças posteriores a esta SPEC.
6. Respeitar que a configuração funcional de fases anteriores está instalada; migrar código sem reinstalar políticas.
7. Não solicitar novamente informações já presentes nesta especificação ou nos arquivos.
8. Se houver divergência entre código, SPEC e host, expor a divergência antes de realizar alterações.
9. Usar Python para novas lógicas complexas. Preservar strings, nomes, comentários e formatação não relacionados para reduzir ruído no diff.
10. Atualizar SPEC no mesmo commit sempre que a especificação aprovada mudar.

### Convenção de comandos

Fornecer chamadas sem paginador, por exemplo:

~~~bash
systemctl --no-pager status systemd-oomd
systemctl --no-pager show user.slice -p MemoryLow
systemctl --user --no-pager show app.slice -p ManagedOOMMemoryPressure
oomctl --no-pager dump
~~~

### Convenção de entregas de código

- Não entregar cópias completas do repositório para alterações pequenas.
- Se for solicitado pacote para aplicação local, respeitar a convenção de um único ZIP contendo somente arquivos modificados/novos e caminhos relativos preservados.
- Preferir commits pequenos e semanticamente coesos.
- Não incluir bytecode, caches, relatórios sensíveis ou artefatos temporários em commits.
- Manter .gitignore abrangendo __pycache__/ e *.py[cod].

---

## 18. Histórico de revisões desta SPEC

| Versão | Data | Alteração |
|---|---|---|
| 1.0 | 20/12/2026 | Primeira especificação mestre: consolida objetivo funcional, valores e políticas aprovados, catálogo, arquitetura Python, inventário real do código, riscos dos runners legados, status das fases, requisitos da migração 02 e plano de continuidade. |
| 1.1 | 20/12/2026 | Alinha a estrutura documental ao único status consolidado, remove referências a registros e pastas históricas ausentes, formaliza a regra de privacidade para tools/info/ e documenta o coletor sanitizado da fase 02. |
| 1.2 | 20/12/2026 | Elimina a execução automática de etapas pelo runner central, restringe --install à chamada manual em terminal interativo, desativa o runner Bash legado e documenta o novo fluxo. |
| 1.3 | 20/12/2026 | Delimita o efeito do stub versionado, documenta que a cópia/call-site local ainda precisa ser verificada e adiciona coletor sanitizado de referências de autostart. |
| 1.4 | 20/12/2026 | Corrige a distinção entre inicialização automática e execução sequencial: setup.py passa a instalar todas as fases permitidas após chamada manual, com confirmação individual. Inclui Bash legado explicitamente em allowlist e mantém operações perigosas/duplicadas fora do fluxo. |
| 1.5 | 20/12/2026 | Registra a migração da fase 02 para Python, a fronteira privilegiada estreita, os journals separados por domínio de privilégio, o stub Bash, os testes isolados iniciais e a validação host somente por status/dry-run. |
| 1.6 | 20/12/2026 | Detalha as verificações de ownership/permissões dos ancestrais e dos journals root-owned, amplia a cobertura prevista para destino removido após commit e registra que a remoção do autostart externo cabe ao usuário. |
| 1.7 | 20/12/2026 | Documenta a consistência obrigatória entre o manifesto local e o coordenador, o rollback parcial retomável e as verificações prévias da árvore de configuração do usuário. |
| 1.8 | 20/12/2026 | Especifica a recusa de rollback quando existe manifesto local sem journal coordenador, evitando presumir ownership de arquivos legados. |
| 1.9 | 20/12/2026 | Exige diretórios root-owned e não graváveis por grupo/outros ao longo do caminho do helper privilegiado e inclui o teste correspondente. |
| 1.10 | 20/12/2026 | Consolida o resultado da validação da fase 02 no host: 61 testes, compilação, status e dry-run aprovados; registra a limpeza do NEXT.sh temporário. |
| 1.11 | 20/12/2026 | Amplia os testes de recuperação coordenada, falhas dos dois managers, verificação efetiva, persistência do journal entre execuções e divergência dos manifestos; define as novas lacunas e a validação segura. |
| 1.12 | 20/12/2026 | Registra a aprovação da validação 008 (23 testes focados, 66 testes totais, compileall, status e dry-run), explicita as limitações restantes dos testes simulados e remove o NEXT.sh temporário após a execução. |
| 1.13 | 20/12/2026 | Migra a fase 01 para Python com transação compartilhada, status/dry-run/rollback, verificação do estado cgroup v2 e stub Bash; atualiza o registry e prepara validação local somente leitura. |
| 1.14 | 20/12/2026 | Revoga a política de status consolidado único. Define docs/stats como diário técnico incremental, numerado e obrigatório; exige um registro completo a cada passo material, leitura integral em ordem numérica, preservação dos registros anteriores e inclusão do novo registro no mesmo commit. Corrige as instruções de retomada e inclui o registro 002 como atualização desta política. |
| 1.15 | 21/12/2026 | Atualiza a representação da árvore documental para refletir a sequência incremental de docs/stats sem tratar os registros futuros como uma lista fechada; nenhuma política funcional ou de instalação foi alterada. |
| 1.16 | 21/12/2026 | Separa os destinos: tools/migration/ grava em log/migration/ e tools/info/ grava em log/info/. Introduz coletor sanitizado para validação da fase 01 e faz NEXT.sh delegar a ele, registrando dados de runtime, testes e modos somente leitura em um relatório único. |
| 1.17 | 21/12/2026 | Registra a validação somente leitura da fase 01 no host e a divergência histórica do set-property --runtime entre Bash e Python. Adiciona diagnóstico sanitizado dos DropInPaths e das camadas user.control, sem alterar ou remover overrides. |
| 1.18 | 21/12/2026 | Registra a limitação do diagnóstico user.control inicial (três DropInPaths não classificados por potencial divergência de XDG paths entre coletor e user manager). Adiciona coletor 005 e testes para inspecionar todas as origens user.control sem expor caminhos ou conteúdo. |
| 1.19 | 21/12/2026 | Corrige a contagem de raízes user.control que o coletor 004 reconhecia: eram duas (persistente e runtime), enquanto três DropInPaths permaneceram sem classificação. Atualiza o registro 007 e o plano de continuidade para refletir essa contagem. |
| 1.20 | 21/12/2026 | Encerra a investigação user.control da fase 01 com base no relatório 003, preservando o escopo temporal da evidência; remove o NEXT.sh após a coleta e registra a auditoria de segurança da fase 04 como próximo passo da migração. |
| 1.21 | 21/12/2026 | Migra a fase 04 zram para Python com helper root transacional, journal por identidade, CLI somente leitura e rollback; atualiza registry/dependência da fase 05, stub Bash e testes. A validação host somente leitura permanece pendente. |
| 1.22 | 21/12/2026 | Registra a validação automatizada no GitHub Actions: compileall aprovado e 100 testes aprovados após corrigir PYTHONPATH da descoberta; atualiza a tabela do registry e a referência ao workflow permanente. A validação somente leitura no host permanece pendente. |
| 1.23 | 21/12/2026 | Cria o coletor 006 e NEXT.sh para validar no CachyOS a compilação, suíte, --status e --dry-run da fase 04; relatório sanitizado 004 pendente. Nenhuma instalação ou alteração do zram ativo será executada. |
| 1.24 | 21/12/2026 | Confirma no GitHub Actions a compilação e 106 testes, incluindo os seis testes do coletor 006; registra a atualização sem antecipar a validação real no host. |
| 1.25 | 21/12/2026 | Fecha a validação de leitura da fase 04 com dois relatórios host idênticos: 41 fontes compiladas, 106 testes, status/dry-run PASS. Remove NEXT.sh e registra a auditoria da fase 05, incluindo a correção necessária da fronteira privilegiada e do journal antes da migração Python. |
| 1.26 | 21/12/2026 | Migra a fase 05 sysctl/Udev para Python com helper root fixo/autenticado, journal por inode, no-replace, restauração runtime condicional e runner atualizado. A validação automatizada e a validação host somente leitura ainda estão pendentes; nenhuma instalação/rollback foi executada. |
| 1.27 | 21/12/2026 | Registra a primeira execução CI da fase 05: compileall passou, mas nove testes falharam por referência à variável errada no parser do journal e asserção que incluía comentário. Corrige os dois defeitos; CI rerun pendente. |
| 1.28 | 21/12/2026 | Registra o CI rerun da fase 05 aprovado no commit a1b4540: compileall PASS e 121 testes OK; validação host somente leitura continua pendente. |
| 1.29 | 21/12/2026 | Define compatibilidade restrita para o journal Bash formato 2: leitura/status/dry-run e install no-op somente após validar os 20 campos, hashes, alvos e metadados; bloqueia rollback legado por ausência de identidade inode. |
| 1.30 | 21/12/2026 | Registra a validação host final da fase 05 (153 testes, status/dry-run PASS) e os bloqueios de segurança encontrados na auditoria estática da fase 07; especifica a coleta sanitizada antes da migração Python. |
| 1.31 | 22/12/2026 | Fecha a auditoria somente leitura da fase 07 após 176 testes e todas as verificações de política/runtime PASS no CachyOS; registra a correção dos fixtures dependentes de umask e mantém a migração Python, identidade de arquivos e compatibilidade legada como pendências. |
| 1.32 | 22/12/2026 | Adiciona a primitiva compartilhada IdentityFileTransaction para CREATE/KEEP-only com journal por device/inode, hard-link no-replace e rollback limitado à identidade dos objetos; ainda não conectada à fase 07. |
| 1.33 | 22/12/2026 | Endurece a leitura do manifesto identity (arquivo privado regular, modo/ownership/link count e leitura no-follow), valida hardlinks durante promoção/rollback e evita leitura ilimitada na classificação CREATE/KEEP. |
| 1.34 | 22/12/2026 | Registra activation_pending no journal quando arquivos gerenciados já afetaram systemd; rollback retry repete o callback de ativação até sucesso, mesmo depois de os arquivos já terem sido removidos. |
| 1.35 | 22/12/2026 | Infere activation_required quando a transação recebe callback de ativação, preservando o contrato existente e permitindo recuperação persistente de falhas em reload/start. |
| 1.36 | 22/12/2026 | Migra a fase 07 para Python com IdentityFileTransaction, compatibilidade FORMAT=2 sem rollback, baseline para recuperação e status/dry-run sem escrita privada; CI e validação host pendentes. |
| 1.37 | 22/12/2026 | Registra CI da fase 07/coletor 009 aprovada: 209 testes em Python 3.12 e 3.14, compileall e Bash syntax PASS; próxima ação é coleta host somente leitura via NEXT.sh. |
| 1.38 | 22/12/2026 | Fecha a validação host da fase 07 com o relatório 007 (209 testes, status/dry-run e snapshot PASS), registra a auditoria estática inicial da fase 08 e especifica a necessidade de testes e transação identidade-safe que preserve UPDATE/REMOVE sem quebrar o CLI especializado. |
| 1.39 | 22/12/2026 | Adiciona a primeira suíte isolada `tests/test_phase08.py` para catálogo, validação, precedência, geração de regras, paths e migração legada do Kando; mantém transação completa e modos somente leitura como pendências. |
| 1.40 | 22/12/2026 | Corrige fixtures da suíte inicial da fase 08: padrões de prefixo systemd agora usam o sufixo completo `.service`, conforme o contrato do catálogo; nenhuma lógica de produção foi modificada. |
| 1.41 | 22/12/2026 | Registra a matriz CI da primeira suíte da fase 08 aprovada com 228 testes em Python 3.12 e 3.14, compileall e sintaxe Bash PASS; transação/rollback permanecem pendentes. |
| 1.42 | 22/12/2026 | Remove criação de estado privado/lock file dos modos de leitura da fase 08, usa flock compartilhado/exclusivo no diretório de catálogo e acrescenta testes de regressão; identidade transacional continua pendente. |
| 1.43 | 22/12/2026 | Corrige o import de `unittest.mock.patch` ausente no novo harness de testes read-only da fase 08 após a primeira CI; implementação de produção não foi alterada. |
| 1.44 | 22/12/2026 | Registra a CI aprovada da refatoração read-only da fase 08: 232 testes em Python 3.12 e 3.14, compileall e sintaxe Bash PASS; transação identity-safe permanece pendente. |
| 1.45 | 22/12/2026 | Define a arquitetura IdentityMutationTransaction para CREATE/KEEP/UPDATE/REMOVE, renameat2, backups por inode, journal PREPARED/COMMITTED e recuperação; implementação e testes completos ficam como próximas etapas. |
| 1.46 | 22/12/2026 | Adiciona primitivas Linux fd-relative para captura de identidade, staging, hard link no-replace e renameat2 exchange/no-replace, com 14 testes isolados; a classe transacional ainda não foi implementada. |
| 1.47 | 22/12/2026 | Corrige o fixture do teste de captura de identidade para aplicar explicitamente modo 0644 sob umask 077; somente testes/documentação alterados, sem mudança de produção. |
| 1.48 | 22/12/2026 | Corrige a árvore Git que omitiu `setup_core/identity_mutation.py` durante a correção do fixture; restaura o módulo e registra a causa na CI 50974647916, sem alterar a implementação. |
| 1.49 | 22/12/2026 | Registra a CI aprovada das primitivas identity mutation: 246 testes em Python 3.12 e 3.14, compileall e sintaxe Bash PASS; classe transacional ainda pendente. |
| 1.50 | 22/12/2026 | Adiciona o primeiro núcleo file-level IdentityMutationTransaction e 34 testes locais em harness isolado; CI real, ciclo de diretórios, rotação de backups e integração à fase 08 continuam pendentes. |
| 1.51 | 22/12/2026 | Avança a transação para journal v2 e adiciona diretórios-pai via stage dirfd/no-follow, rename no-replace, rollback por identidade e 47 testes locais; CI da revisão e rotação de gerações/backups pendentes. |
| 1.52 | 22/12/2026 | Adiciona journal v3 com generation_id/previous_generation, handoff atômico, cleanup idempotente por identidade e recuperação da geração anterior; 53 testes na suíte, CI v3 pendente. |
| 1.53 | 22/12/2026 | Registra CI aprovada do journal v3/handoff de gerações em Python 3.12/3.14, compileall, sintaxe Bash e suíte completa (workflow 50990943808). |
| 1.54 | 22/12/2026 | Integra a fase 08 ao journal identity-v3 para arquivos e manifesto, com legado estrito no-op/rollback recusado e 7 testes de integração adicionados; CI pendente. |
| 1.55 | 22/12/2026 | Preserva o estado gerenciado após rollback da fase 08 por reancoragem KEEP identity-safe e torna rollback de geração somente KEEP um no-op; CI pendente. |
| 1.56 | 22/12/2026 | Exige regra substituta de scope Kando no catálogo antes de remover o override legado; aplica o mesmo gate no dry-run e bloqueia instalação com aplicativos pendentes antes de criar estado. |
| 1.57 | 22/12/2026 | Estabelece diário técnico único 001, incorpora os registros 001–072 e atualiza governança documental e situação da CI da fase 08. |
| 1.58 | 22/12/2026 | Torna recuperável a reancoragem KEEP da fase 08: a geração-alvo é persistida no journal antes do rollback, e recovery promove o alvo após reverter os objetos por identidade. |
| 1.59 | 22/12/2026 | Especifica o coletor host read-only da fase 08: somente status/dry-run, snapshots antes/depois, validação de ancestry privada e relatório sanitizado sem saída bruta. |
| 1.60 | 22/12/2026 | Detalha o diagnóstico do diretório privado da fase 08 e distingue comandos bloqueados no preflight (`NOT_RUN`) de falhas de subprocessos. |
| 1.61 | 22/12/2026 | Alinha a governança documental ao protocolo atualizado: diário histórico 001 mais arquivos de status numerados por etapa, todos preservados e lidos em ordem. |
| 1.62 | 22/12/2026 | Registra a segunda coleta host da fase 08 e adiciona inspeção independente, somente por metadados, dos arquivos privados quando o modo do diretório bloqueia o preflight. |
| 1.63 | 22/12/2026 | Corrige a janela dos snapshots do coletor 011 para abranger a coleta inteira e adiciona teste que verifica a ordem das verificações. |
| 1.64 | 22/12/2026 | Aprova a CI #95 da janela de snapshot corrigida e registra o handoff final da coleta de metadados privados com NEXT.sh como último commit antes da execução host. |
| 1.65 | 22/12/2026 | Registra a inspeção de metadados do relatório 011 e especifica uma correção condicional, identity-safe e não recursiva do modo do diretório privado antes de repetir status/dry-run. |
| 1.66 | 22/12/2026 | Corrige a classificação do coletor 010 para tratar o marcador OK do status legado como drop-in exato, evitando falso FAIL no relatório da fase 08. |
| 1.67 | 22/12/2026 | Corrige a fixture do teste de normalização do marcador OK legado, que antes continha escapes de nova linha literais e fazia o parser receber uma única linha. |
| 1.68 | 22/12/2026 | Aprova a manutenção restrita e o parser legado nas CI #98/#101 e registra o handoff final que ajusta somente o modo do diretório privado antes de repetir status/dry-run. |
| 1.69 | 22/12/2026 | Registra a manutenção restrita aplicada com identidade preservada e a validação host read-only da fase 08: 65 fontes compiladas, 330 testes, nove drop-ins EXACT, status/dry-run e snapshot PASS; mantém o estado legado sem conversão e fecha o handoff removendo NEXT.sh. |
| 1.70 | 22/12/2026 | Especifica o coletor sanitizado 012 para auditoria de scopes transitórios: allowlist de unidades, consulta somente de propriedades fixas, agregação sem PIDs/nomes dinâmicos e validação pelo matcher real da fase 08; revisão host pendente. |
| 1.71 | 22/12/2026 | Registra aprovação da CI #105 em Python 3.12/3.14 para o coletor read-only de scopes transitórios e confirma que a coleta host está pronta para handoff; nenhuma política do catálogo foi alterada. |
| 1.72 | 22/12/2026 | Publica o handoff host final do coletor de scopes após as CI #105/#106 PASS em Python 3.12/3.14; NEXT.sh executa somente a auditoria sanitizada e fica como último commit antes da coleta. |
| 1.73 | 22/12/2026 | Registra o resultado host da auditoria de scopes: 3 Kitty sem avoid, 1 Vivaldi e 1 Chromium não gerenciados, Kando alinhado e quatro scopes não classificados descartados. Bloqueia mudanças no TOML até existir transição explícita e identity-safe do journal legado; remove NEXT.sh após a coleta. |
| 1.74 | 22/12/2026 | Especifica a transição opt-in legacy→identity-v3, limitada a KEEP dos drop-ins, UPDATE do manifesto e REMOVE/backup do journal legado; exige confirmação TTY literal e inclui rollback especial reversível. Código/testes preparados, CI pendente e nenhuma execução host. |
| 1.75 | 22/12/2026 | Aprova a transição explícita legacy→identity-v3 na CI #110 (Python 3.12/3.14): mantém drop-ins por KEEP, atualiza manifesto, move o journal antigo para backup transacional e oferece rollback especial ao legado. Publica o handoff para confirmação interativa no host; nenhuma migração executada ainda. |
| 1.76 | 22/12/2026 | Registra que a primeira tentativa host da migração retornou código 1 sem preservar a mensagem da CLI; impede nova tentativa automática e especifica coletor read-only para classificar schema, metadados, identidades, plano transacional e status/dry-run antes de qualquer novo handoff. |

| 1.77 | 22/12/2026 | Corrige a falha de integração do coletor 013 ao classificar metadados privados por `lstat`, adiciona quatro testes de regressão e registra a CI #115 aprovada antes do novo handoff read-only. |

| 1.78 | 22/12/2026 | Corrige falso bloqueio do coletor 013: o agregador passa a exigir `EXACT_LEGACY_SCHEMA` explicitamente, preserva os gates read-only e privados, adiciona quatro regressões e reserva o relatório 016 para a nova coleta. |

| 1.79 | 22/12/2026 | Prepara novo handoff TTY após o preflight 016 PASS: falhas transacionais recebem códigos sanitizados, wrapper preserva exit code e coletor 013 gera relatório 017 com estado pós-migração; sem recover/rollback automático. |
| 1.80 | 22/12/2026 | Registra o resultado do handoff executado: relatório 017 com migração exit 0, manifesto IDENTITY_V3, journal COMMITTED, status/dry-run/snapshot PASS e limites NOT_RUN/NOT_MEASURED. Atualiza o estado corrente, corrige o cabeçalho do transactor integrado à fase 08 e remove NEXT.sh consumido; catálogo TOML preservado. |
| 1.81 | 22/12/2026 | Registra a aprovação da CI #125 para a consolidação Identity V3: 374 testes PASS em Python 3.12 e 374 em Python 3.14, compileall e verificações de sintaxe Bash/entrypoint PASS. NEXT.sh permanece ausente; nenhum comando de host ou alteração de política foi necessário. |
| 1.82 | 22/12/2026 | Distingue por códigos enumerados as variantes de scope Chromium/Firefox e os templates de serviço Firefox no coletor 012, adiciona testes de redaction/distribuição e explicita que a auditoria não identifica processos KIO. Catálogo e host permanecem sem alterações; nova coleta depende de CI e handoff. |
| 1.83 | 22/12/2026 | Registra a CI #127 aprovada (378 testes em Python 3.12 e 3.14), os limites do handoff read-only e a execução do novo coletor 012 pelo NEXT.sh como último commit antes da coleta host. Nenhuma política foi alterada. |
| 1.84 | 22/12/2026 | Registra a fotografia host 013 com variante Chromium confirmada, Dolphin/Kitty/Vivaldi observados e Kando alinhado; cadastra quatro padrões específicos de scope no TOML, inclui Chromium no grupo graphical e adiciona testes do matcher e dos drop-ins esperados. KIO/Ghostty/Firefox permanecem sem inferências; validação dry-run host pendente. |
| 1.85 | 22/12/2026 | Corrige expectativa histórica do teste do coletor 012 após Dolphin passar a ter scope explícito no catálogo. A CI inicial #129 identificou somente essa asserção desatualizada (379 testes, um erro em cada versão); o reteste ficou aprovado na CI #130 com 379 testes em ambas as versões. Remove o NEXT.sh consumido antes de preparar o novo coletor de dry-run. |
| 1.86 | 22/12/2026 | Especifica e implementa o coletor read-only 014 para validar os quatro mapeamentos, sync --status/--dry-run, plano 4 CREATE/9 KEEP/1 UPDATE/0 REMOVE e snapshot antes/depois. Nenhum comando de host foi executado; CI do novo coletor e handoff ainda pendentes. |
| 1.87 | 22/12/2026 | Corrige a asserção do coletor 014: build_desired gera 13 drop-ins (nove KEEP e quatro CREATE); o UPDATE do manifesto é uma operação separada. A CI #131 identificou apenas essa expectativa incorreta, e o reteste ficou aprovado na CI #132 com 391 testes por versão. Nenhum comando host ou alteração de produção foi realizado. |
| 1.88 | 22/12/2026 | Registra a CI #132 aprovada (391 testes em Python 3.12 e 3.14, compileall e sintaxe Bash/entrypoint) e prepara handoff read-only para sync --status/--dry-run e snapshot do plano 4 CREATE/9 KEEP/1 UPDATE/0 REMOVE. O NEXT.sh será adicionado no commit final separado. |
| 1.89 | 22/12/2026 | Registra o preflight host 018 PASS e especifica o instalador 015: gate read-only imediato, uma chamada transacional sync --install e pós-verificação agregada; ressalva que unidades já carregadas podem exigir reinício. |
| 1.90 | 22/12/2026 | Endurece o gate do instalador de scopes com uma consulta somente leitura systemctl --user show-environment; a criação de drop-ins só começa quando o user manager responde, além da validação do XDG_RUNTIME_DIR. |
| 1.91 | 22/12/2026 | Registra a CI #139 aprovada do instalador 015: 402 testes em Python 3.12 e 3.14, compileall e verificações de sintaxe/entrypoint. A instalação host ainda não foi executada; handoff NEXT.sh será commit final. |
| 1.92 | 23/12/2026 | Registra a falha TypeError do primeiro handoff 015, identifica o argumento manager_connection_state ausente antes do bloco de instalação, corrige o gate e adiciona regressão que prova que gate bloqueado não chama sync --install. CI e novo handoff pendentes. |
| 1.93 | 23/12/2026 | Registra a CI #142 aprovada da correção do gate: 403 testes em Python 3.12 e 3.14; a regressão confirma que um gate BLOCKED não chama sync --install. Novo NEXT.sh será publicado separadamente como último commit. |
| 1.94 | 23/12/2026 | Registra a instalação host concluída da fase 09: sync --install único com exit 0, daemon-reload confirmado, journal COMMITTED, 13 drop-ins EXACT, snapshots PASS e zero avisos de reinício; remove o NEXT.sh consumido. |
| 1.95 | 23/12/2026 | Aposenta as implementações Bash das fases de instalação: fase 06 vira stub fail-closed; runner aceita somente Python; preserva stubs nos caminhos antigos e mantém operação Btrfs/ferramentas Bash independentes fora do registry. Atualiza testes, CI e inventário documental. |
| 1.96 | 23/12/2026 | Registra CI #51255630239 aprovada para a aposentadoria Bash: 405 testes em Python 3.12 e 405 em Python 3.14, compileall e sintaxe de todos os scripts Bash retidos. Nenhuma alteração de host. |
| 1.97 | 23/12/2026 | Prepara a coleta somente leitura do runtime da política de aplicativos após a fase 09: slices, OOMD, alinhamento do catálogo e métricas cgroup agregadas. Não altera TOML, drop-ins ou políticas; handoff host depende da CI e será publicado em commit final separado. |
| 1.98 | 23/12/2026 | Corrige a comparação das propriedades das slices e a classificação de serviços cobertos por regras explícitas; preserva agregados de scopes e serviços; amplia a coleta à hierarquia MemoryLow de 4 GiB do system manager e às slices de sessão de 1 GiB. CI e handoff host pendentes. |
| 1.99 | 23/12/2026 | Corrige o validador dos nomes de unidades system manager e adiciona regressão para as consultas somente leitura; atualiza o fixture do relatório com os três ancestrais de 4 GiB. CI e handoff host pendentes. |
| 2.00 | 23/12/2026 | Corrige a fixture da consulta systemctl show para devolver propriedades em linhas separadas; os testes do coletor passam a exercitar a forma real da saída. CI e handoff host pendentes. |
| 2.01 | 23/12/2026 | Registra CI #51258818234 aprovada (423 testes em Python 3.12 e 3.14, compileall e sintaxe Bash) e publica o handoff final somente leitura via NEXT.sh para medir a hierarquia system/user cgroup e as políticas de OOMD/CPU/I/O. Nenhuma política é alterada. |

| 2.02 | 23/12/2026 | Atualiza o estado corrente após a fase 09: sincronização do catálogo e auditoria runtime concluídas; corrige inventário e plano de continuidade, separa a investigação residual de scopes/KIO da integração futura de launchers e documenta as limitações de telemetria por unidade. |
| 2.03 | 23/12/2026 | Melhora a telemetria por unidade com resultados de leitura separados para memory.current/cpu.stat/io.stat; acrescenta CPU PSI, memory.events.low e deltas de reclaim/refault de memory.stat nas slices/ancestrais. Atualiza testes, privacidade, documentação e plano de continuidade; nenhuma política ou configuração host é alterada. |
| 2.04 | 23/12/2026 | Registra a coleta host da telemetria ampliada: políticas/topologia PASS; 14/14 unidades ativas com memory.current e cpu.stat disponíveis, mas io.stat MISSING; esclarece que PASS global não garante disponibilidade total das métricas, registra um scope não classificado e planeja diagnóstico read-only de cgroup.controllers/subtree_control. Corrige a numeração do plano e encerra o NEXT.sh consumido. |
| 2.05 | 23/12/2026 | Registra a auditoria 012 posterior: quatro scopes e três serviços reconhecidos/alinhados, dois scopes não classificados e limites de identificação; encerra o handoff e mantém o diagnóstico read-only do controlador IO como próximo trabalho. |
| 2.06 | 23/12/2026 | Especifica o coletor 017 de diagnóstico read-only da propagação do controlador IO, com caminhos fixos, leitura nofollow, validação dos pais de unidades catalogadas e relatório agregado; execução host ainda pendente de CI/handoff. |
| 2.07 | 23/12/2026 | Registra CI #51355310052 aprovada com 439 testes em Python 3.12/3.14, correção do path do teste e publicação do handoff final para a auditoria read-only do controlador IO; coleta host pendente. |
| 2.08 | 23/12/2026 | Registra o relatório 021: 13 unidades ativas verificadas, controlador IO disponível/habilitado nos ancestrais, mas sem propagação a session-graphical/app-graphical/app-interactive; encerra NEXT.sh e define avaliação separada de IOAccounting via systemd, sem mudança de política. |
| 2.09 | 23/12/2026 | Conclui a revisão de IOAccounting/BFQ/IOCost, separa contabilidade de enforcement e registra que IOWeight=300 permanece como intenção portátil; define detecção read-only de capacidade por dispositivo e teste separado do alcance/overhead de IOAccounting. |
| 2.10 | 23/12/2026 | Implementa o coletor read-only 018 para capacidade por dispositivo de backing, incluindo BFQ/IOCost, volumes empilhados e Btrfs multidispositivo, com estados conservadores e relatório sanitizado; execução host e CI/handoff separados. |
| 2.11 | 23/12/2026 | Corrige os links sysfs dos dispositivos finais nos testes, delega a enumeração Btrfs à lista de membros e valida o relatório real sanitizado; CI e handoff host ainda pendentes. |
| 2.12 | 23/12/2026 | Registra CI #51372319615 aprovada (456 testes em Python 3.12 e 3.14, compileall e Bash syntax) e publica o handoff final do coletor 018 via NEXT.sh; coleta host pendente. |
| 2.13 | 23/12/2026 | Analisa a primeira coleta 022 (topologia INCOMPLETE/UNKNOWN), corrige o parser para contar montagens lógicas overlay/FUSE sem tratá-las como blocos locais, adiciona diagnóstico agregado de falhas e corrige o relatório para linhas reais; coleta repetida pendente. |
| 2.14 | 23/12/2026 | Registra CI #51378464753 aprovada (456 testes em Python 3.12 e 3.14, compileall e Bash) e publica segundo handoff do coletor 018 para verificar a topologia com buckets de falha sanitizados; coleta pendente.
| 2.15 | 23/12/2026 | Acrescenta códigos de causa allowlisted para montagens locais não resolvidas e falhas de validação dos caminhos Btrfs no coletor 018; mantém UNKNOWN diante de topologia incompleta, amplia testes de sanitização e atualiza o inventário documental. Nenhuma política ou configuração host é alterada.
| 2.16 | 23/12/2026 | Corrige a recursão no inicializador de contadores de mountinfo detectada pela CI #179 e adiciona teste direto para os inicializadores de buckets; nenhuma alteração de política ou host.
| 2.17 | 23/12/2026 | Registra CI #180 aprovada com 461 testes em Python 3.12 e 3.14, compileall e sintaxe Bash; encerra a validação de código e prepara novo handoff read-only do coletor 018. NEXT.sh será adicionado somente no commit final antes da coleta.
| 2.18 | 23/12/2026 | Acrescenta correlação do inventário Btrfs com `/sys/fs/btrfs/<UUID>/devices` e `devinfo/<DEVID>`, com recuperação somente quando a topologia kernel é completa e coerente; classifica o filesystem das montagens locais não resolvidas por allowlist. Atualiza testes, sem alterar políticas ou estado host.
| 2.19 | 23/12/2026 | Corrige a fixture preexistente de Btrfs para representar dois dispositivos com identidades major/minor distintas. A CI #184 revelou a duplicação irreal; a validação conservadora de identidade permanece inalterada.
| 2.20 | 23/12/2026 | Registra CI #185 aprovada com 466 testes em Python 3.12 e 3.14, compileall e Bash; confirma a correlação read-only Btrfs/sysfs e prepara a terceira coleta host. O novo NEXT.sh será adicionado somente no commit final do handoff. |
| 2.21 | 23/12/2026 | Registra a terceira coleta 022: Btrfs recuperado por sysfs, mas uma montagem local continua UNKNOWN por DEVICE_ENTRY_MISSING. Acrescenta fuseblk à allowlist fixa de classes mountinfo, sem tratá-lo como FUSE lógico nem relaxar a exigência de resolução do dispositivo. CI e próxima coleta read-only pendentes. |
| 2.22 | 23/12/2026 | Registra CI #189 aprovada para a classificação allowlisted de fuseblk (467 testes em Python 3.12/3.14, compileall e Bash) e prepara o quarto handoff read-only do coletor 018, com NEXT.sh em commit final isolado. |
| 2.23 | 23/12/2026 | Analisa a quarta coleta 022, que continua UNKNOWN com uma montagem local classificada como OTHER e fuseblk=0. Acrescenta leitura read-only de /proc/filesystems para classificar dinamicamente filesystems nodev sem registrar nomes; falha de leitura/formato mantém a topologia UNKNOWN. CI e quinta coleta pendentes. |
| 2.24 | 23/12/2026 | Registra CI #193 com falha exclusiva da fixture do parser nodev (separadores de linha escapados incorretamente), corrige o teste e registra CI #194 aprovada com 470 testes por versão Python, compileall e Bash; prepara novo handoff read-only via NEXT.sh isolado. |
| 2.25 | 23/12/2026 | Registra a quinta coleta 022: catálogo nodev válido, topologia COMPLETE, um dispositivo de backing e capacidade AVAILABLE_INACTIVE; esclarece que PASS é estrutural, não enforcement, correlaciona a propagação cgroup pendente e encerra o handoff removendo NEXT.sh. CI do registro pendente. |
| 2.26 | 23/12/2026 | Registra CI #198 aprovada para o fechamento da quinta coleta: 470 testes em Python 3.12 e 3.14, compileall e sintaxe Bash PASS; confirma NEXT.sh ausente e nenhuma ação host pendente. |
| 2.27 | 24/12/2026 | Amplia a janela-alvo de amostragem do coletor runtime 016 de 3 para 60 segundos; registra alvo e duração efetiva no relatório, esclarece a semântica temporal dos contadores/fotografias e prepara validação read-only no host. CI e coleta host pendentes. |
| 2.28 | 24/12/2026 | Registra CI #200 aprovada para a janela de 60 segundos do coletor runtime 016: 471 testes em Python 3.12/3.14, compileall e sintaxe Bash PASS; prepara handoff read-only. |
| 2.29 | 24/12/2026 | Registra a coleta host da janela runtime de 60 segundos: 60.014 ms, propriedades/slices/OOMD alinhadas, sem OOM; identifica reclaim/refault e 18/18 io.stat MISSING nas unidades. Registra scope FAILED não identificado, preserva política e encerra NEXT.sh consumido. CI #203 aprovada. |
| 2.30 | 24/12/2026 | Implementa o coletor read-only 019 para observar Dolphin e workers externos KIO por /proc, com buckets fixos, janela de 60 s, deltas por PID+starttime interno e relatório sem nomes/IDs/caminhos. Documenta a semântica de file:// e a sobreposição dos contadores pai/filho. CI #207 aprovada; coleta host pendente. |
| 2.31 | 24/12/2026 | Registra CI #208 aprovada para a documentação da auditoria KIO/Dolphin: 486 testes em Python 3.12/3.14, compileall e sintaxe Bash PASS; prepara handoff read-only dependente de transferência iniciada pelo usuário. |
| 2.32 | 24/12/2026 | Fecha a auditoria KIO/Dolphin no host: Dolphin e workers externos aparecem nas unidades já cobertas pelo catálogo e em app-interactive.slice; registra os deltas separados e seus limites, conclui a coleta de capacidade I/O e mantém sem alterações as políticas/controle do host. |
| 2.33 | 24/12/2026 | Melhora a telemetria por unidade do coletor 016: compara contadores cgroup em duas pontas, pareando somente unidades com mesmo ControlGroup e InvocationID; separa unidades novas, encerradas, recriadas e identidades não verificadas, preserva leituras MISSING/INVALID como indisponíveis e mantém a hierarquia de métricas sem somar filhos aos pais. Validação host pendente. |
| 2.34 | 24/12/2026 | Aprova na CI #213 a melhoria de deltas por unidade e publica handoff somente leitura para validar no host os snapshots pareados por ControlGroup/InvocationID; NEXT.sh é o último commit antes da execução host. |
| 2.35 | 24/12/2026 | Registra a validação host dos deltas por unidade no relatório 020 de 22:32:52 UTC: 16 unidades pareadas, deltas de memória/CPU 16/16, I/O 4/16 PASS e 12/16 MISSING, sem resets nem mudanças host; corrige os nomes documentados dos campos de varredura, mantém os quatro scopes não classificados sem identidade e encerra o handoff removendo NEXT.sh. CI #215 aprovada para a sincronização do relatório. |
| 2.36 | 24/12/2026 | A pedido do usuário, condensa os registros 001–082 em um documento-base `docs/stats/001_estado_consolidado_setup.md`, preservando o histórico detalhado no Git e os relatórios em `log/`. A regra então adotada de manter apenas o 001 foi posteriormente esclarecida como incorreta e é corrigida na versão 2.37. |
| 2.37 | 24/12/2026 | Formaliza `docs/stats/` como ciclo periódico de compactação do histórico: 001 é a consolidação-base, 002+ são registros incrementais após cada compactação; uma nova compactação incorpora o que continua relevante no 001, remove os incrementais absorvidos da árvore corrente e reinicia a numeração em 002. Alinha o protocolo raiz, READMEs e o próprio estado consolidado. |
| 2.38 | 24/12/2026 | Torna configurável a janela do coletor runtime 016, com padrão de cinco minutos, limites de 60–1800 segundos e opção `--duration-seconds`; explicita os campos temporais, preserva os deltas PSI cumulativos existentes e atualiza testes/guias. CI #219 aprovada (489 testes em Python 3.12/3.14, compileall e Bash PASS); validação host pendente. |
| 2.39 | 24/12/2026 | Valida a janela padrão de cinco minutos do coletor 016 no host (registro 004) e prepara o coletor read-only 020 para observação contínua de responsividade por slice, com PSI CPU/memória/I/O, reclaim/refault, swap, deltas entre amostras e marcadores subjetivos numéricos sem texto livre. CI e handoff host pendentes nesta revisão. |
| 2.40 | 24/12/2026 | Registra CI #224 aprovada para o coletor read-only 020 e extensão da allowlist io.pressure: 501 testes em Python 3.12 e 501 em Python 3.14, compileall e Bash PASS. Corrige a referência à validação host 016 já concluída e mantém NEXT.sh ausente até o handoff. |
| 2.41 | 24/12/2026 | Publica o handoff read-only de responsividade por NEXT.sh em commit isolado. Documenta execução interativa como usuário comum, janela de 900 s/intervalo de 10 s, marcadores 0–3 e retorno do relatório 024. A validação do script no CI acionado pelo push fica registrada no estado da execução; NEXT.sh é o último commit antes da execução host. |
| 2.42 | 24/12/2026 | Analisa o relatório 024: 900.014 ms, 91 ciclos, política/OOMD alinhados, PSI de I/O persistente em APP_INTERACTIVE/SESSION/APP/ROOT, PSI CPU/memória baixas e zero marcadores subjetivos. Prepara coletor read-only 021 para comparar PSI global, slices e unidades ativas catalogadas; nenhum ajuste de política é autorizado. CI e handoff pendentes. |
| 2.43 | 24/12/2026 | Aprova na CI #228 o coletor 021 e publica handoff separado via NEXT.sh: 513 testes em Python 3.12 e 513 em Python 3.14, compileall e sintaxe Bash PASS. A coleta host de PSI global/slices/unidades fica pendente; NEXT.sh é o último commit antes da execução. |
| 2.44 | 25/12/2026 | Analisa o relatório 025 da janela de 600 s: pressão global de I/O elevada, PSI baixa de CPU/memória e um cgroup SERVICE INTERACTIVE com full avg10 >=90% em todos os 61 ciclos. Uma unidade nova surgiu só na varredura final; nomes foram preservados fora do relatório, nenhum marcador subjetivo foi registrado e a relação com o carregamento de IA não é demonstrada. Registra a próxima lacuna de identificação local e encerra o handoff removendo NEXT.sh. CI #230 aprovada. |
| 2.45 | 25/12/2026 | Reprioriza o plano após decisão do usuário: suspende atribuição de PSI/contabilidade de I/O no host atual devido à ausência de balanceamento proporcional efetivo nesta configuração; preserva a intenção portátil de IOWeight para hardware compatível. Define como próxima etapa a observação de unidades reais de Ghostty e Firefox, reutilizando o coletor read-only 012, sem alterar o catálogo por suposição. |
| 2.46 | 28/12/2026 | Registra a auditoria host de Ghostty/Firefox: cinco scopes Ghostty confirmam o prefixo app-ghostty-surface-transient-; acrescenta a regra interactive ao TOML, atualiza matcher, preflight e instalador para seis regras/14 drop-ins e plano incremental CREATE=1/KEEP=13/UPDATE=1/REMOVE=0. Firefox não teve unidade allowlisted observada e permanece sem regra. A instalação Ghostty depende de CI e handoff final. |
| 2.47 | 28/12/2026 | Corrige a fixture e as interpretações do preflight 014: a CI inicial expôs uma única fixture de relatório ainda com o plano histórico 4/9; agora o teste e o texto acompanham CREATE=1/KEEP=13/UPDATE=1/REMOVE=0. Nenhuma política ou estado do host foi alterado. |
| 2.48 | 28/12/2026 | Corrige a separação de linhas no renderer 014 e acrescenta asserções que verificam as interpretações individualmente; ordena a pendência de instalação Ghostty na lista 16.1. A CI do commit 193f3a02 passou em Python 3.12/3.14. |
| 2.55 | 28/12/2026 | Aprova o coletor 023 na CI #247 (533 testes em Python 3.12 e 3.14, compileall e Bash PASS) e publica NEXT.sh isolado para correlação read-only dos scopes ativos não classificados com processos por ControlGroup; coleta host pendente. Nenhuma alteração de catálogo ou configuração. |
| 2.56 | 29/12/2026 | Corrige o preflight do NEXT.sh: valida o destino real do symlink PROJETO comparando caminhos canônicos com realpath, aceitando o link versionado cujo alvo literal é `setup` sem barra final. A tentativa anterior foi bloqueada antes do coletor; nenhuma coleta ou alteração host ocorreu. Publica novo handoff após CI. |
| 2.54 | 28/12/2026 | Implementa diagnóstico read-only de scopes não allowlisted por correlação exata entre ControlGroup do systemd e cgroups de processos do usuário; nomes dinâmicos/comm somente no terminal e relatório fixo sanitizado. Adiciona testes de privacidade, integridade de processo e limites de atribuição; CI e handoff host pendentes. Nenhuma política/configuração é alterada. |
| 2.53 | 28/12/2026 | Conclui a avaliação da integração dos launchers com base nas auditorias de unidade/cgroup: os caminhos observados já estão cobertos pelo catálogo e pelos drop-ins systemd; Rofi permanece explicitamente mapeado por evidência anterior via runapp, e snapshots sem unidade não são tratados como falha. Nenhuma mudança de launcher, atalho, classificador, política ou host. Registra a conclusão da etapa 10 e suas limitações. |
| 2.52 | 28/12/2026 | Analisa as duas fotografias Firefox: processo identificado em app-graphical.slice e serviço coberto pelo drop-in genérico app-.service.d; nenhuma regra nova; encerra o handoff e remove NEXT.sh. |
| 2.51 | 28/12/2026 | Aprova o coletor Firefox por /proc na CI #240, torna a allowlist de comm estritamente exata, atualiza a pendência para execução host e publica NEXT.sh isolado como último commit do handoff. |
| 2.50 | 28/12/2026 | Registra o resultado do handoff Ghostty: instalação única confirmada, reabertura alinhada e dois preflights repetidos bloqueados antes de instalar; especifica coletor read-only Firefox por /proc/cgroup, sanitização do relatório e exibição local efêmera do nome de unidade. |
| 2.49 | 28/12/2026 | Publica NEXT.sh como último commit do handoff host Ghostty: preflight read-only 014, instalação incremental 015 sob gates identity-v3, reabertura manual do Ghostty e auditoria read-only 012. CI #237 aprovada com 513 testes em cada runtime, compileall e sintaxe Bash PASS; aguardar relatórios 018/019/013 antes de novos commits. |

| 2.57 | 29/12/2026 | Formaliza graphical como regra padrão para unidades app-*.service e app-*.scope, com validação pendente antes de ativar drop-ins genéricos de scopes. Define catálogo orientado a exceções, registra a auditoria 027 e a análise de Desktop Plus, AppManager/uruntime e tmux-spawn; encerra o handoff e remove NEXT.sh. |

| 2.58 | 29/12/2026 | Prepara prova temporária e controlada da busca de drop-ins em scopes app-*; adiciona ferramenta 002, testes, documentação e contrato de handoff. A validação no host permanece pendente; nenhuma política persistente ou catálogo é alterado. |
| 2.59 | 29/12/2026 | Registra a CI #52503951304 aprovada para a ferramenta temporária de validação app-.scope.d: 542 testes em Python 3.12 e 542 em Python 3.14, compileall e checks Bash PASS. Prepara publicação do NEXT.sh como último commit do handoff host; nenhuma política persistente ou catálogo é alterado. |

| 2.60 | 29/12/2026 | Analisa duas tentativas host da prova app-.scope bloqueadas antes da mutação. Corrige a descoberta de dependências para usar `systemctl --version` e comandos estritamente necessários, distingue falhas de TTY e torna estados de limpeza NOT_REQUIRED quando nenhuma sonda foi criada; prepara nova execução via handoff. Nenhuma política persistente foi alterada. |

| 2.61 | 29/12/2026 | Corrige o escape da expressão regular e da fixture que validam a versão extraída de `systemctl --version`; revisão estática encontrou o escape duplicado antes do handoff. Nenhuma alteração host ou política persistente. |

| 2.62 | 29/12/2026 | Registra CI #52516453270 aprovada para a correção do preflight: 546 testes em Python 3.12 e 546 em Python 3.14, compileall e Bash PASS. A validação no host permanece pendente; o novo NEXT.sh será o último commit do handoff. |
| 2.63 | 29/12/2026 | Corrige a exigência indevida de igualdade com systemd 262: o preflight passa a aceitar systemd CLI >=248, registra a major detectada e distingue versão não detectada de versão abaixo do mínimo. A prova efetiva no user manager continua pendente. |
| 2.64 | 29/12/2026 | Registra CI #52520718706 (#263) aprovada após a flexibilização da versão mínima: 547 testes em Python 3.12 e 547 em Python 3.14, compileall e checks Bash PASS. Prepara novo handoff isolado; a prova host ainda não ocorreu. |
| 2.65 | 29/12/2026 | Corrige a interação do coletor após o relatório 028 ser bloqueado por stdin redirecionado: exige saída em TTY e terminal controlador /dev/tty, lendo dele a confirmação literal sem depender do stdin herdado. Mantém todos os gates de segurança e limpeza; CI e nova prova host pendentes. |
| 2.66 | 29/12/2026 | Registra CI #52575843420 (#267) aprovada para a confirmação via terminal controlador: 551 testes em Python 3.12 e 551 em Python 3.14, compileall e Bash PASS. A prova host segue pendente; o handoff será publicado após a CI desta atualização documental. |

| 2.67 | 29/12/2026 | Remove a confirmação textual redundante e o requisito de TTY da prova app-.scope. A execução manual do NEXT.sh dedicado é suficiente; os gates técnicos permanecem. CI pendente, sem execução host. |

| 2.68 | 29/12/2026 | Registra CI #52579420473 (#270) aprovada para remover confirmação textual e TTY da prova app-.scope: 547 testes em Python 3.12/3.14, compileall e Bash PASS. A validação host continua pendente; NEXT.sh será publicado em commit isolado. |

| 2.69 | 29/12/2026 | Registra a prova app-.scope bloqueada por diretório não vazio e acrescenta o coletor read-only 024; nenhuma limpeza ou mudança de política é autorizada. |

| 2.70 | 29/12/2026 | Corrige o coletor read-only 024 após a CI #274: regex dinâmicas, HOME temporário dos testes e inspeção nofollow com identidade device/inode. CI da correção pendente; sem execução host. |

| 2.71 | 29/12/2026 | Corrige os dois defeitos identificados pela CI #275 no coletor 024: anchor final das regex e alias do módulo nos testes. CI da segunda correção pendente; sem execução host. |

| 2.72 | 29/12/2026 | Registra CI #52585643841 (#276) aprovada para o coletor read-only 024: 551 testes em Python 3.12 e 551 em Python 3.14, compileall e Bash PASS. O diagnóstico host 029 ainda está pendente. |
| 2.73 | 29/12/2026 | Reconcilia o relatório host 029, que já existe e registrou uma entrada não identificada em app-.scope.d. Formaliza a coexistência estrita da prova com o drop-in OOMD legítimo da fase 06: aceitar somente SCOPE_CONTENT exato, capturar identidade/metadados/hash em memória e comprovar preservação após reloads/limpeza; entradas desconhecidas continuam bloqueadas. Atualiza o contrato e os gates da prova temporária; nenhuma regra genérica é ativada nesta etapa. |
| 2.74 | 29/12/2026 | Registra a prova 028 bloqueada antes de qualquer mutação por scope app-* ativo sem override protetor; aprimora o diagnóstico com identidade/propriedades apenas no terminal local, preservação da major systemd CLI no relatório e testes de sanitização. Mantém a regra genérica de scopes inativa até prova host PASS. |
| 2.75 | 29/12/2026 | Registra CI #284 (52615184592) aprovada para o diagnóstico de bloqueadores da prova app-.scope: 558 testes em Python 3.12 e 558 em Python 3.14, compileall e Bash PASS. O NEXT.sh permanece ausente até ser publicado como handoff final isolado. |
| 2.76 | 29/12/2026 | Amplia o coletor read-only 023 para consultar Slice e ManagedOOMPreference dos scopes ativos não classificados; agrega somente buckets fixos no relatório e exibe nomes/propriedades validadas exclusivamente no terminal local. Atualiza testes de privacidade e o handoff para coleta antes de decidir o tratamento dos scopes persistentes. CI pendente nesta revisão. |
| 2.77 | 29/12/2026 | Registra a CI #290 (52634276204) do coletor 023: 561 testes aprovados em Python 3.12 e 561 em Python 3.14, compileall e verificações Bash PASS. A CI #291 (52634523748) também aprova a sincronização documental. O NEXT.sh antigo da prova mutável é retirado durante a preparação; o novo handoff read-only será publicado em commit isolado final. |
| 2.78 | 29/12/2026 | Amplia o coletor 023 para classificar falhas de consulta systemd com códigos fixos e mostrar a unidade validada/motivo somente no terminal local. Inclui scopes com ControlGroup inválido na visão local, sem associá-los a processos; relatório permanece agregado. CI pendente. |
| 2.79 | 29/12/2026 | Registra a CI #295 (52637625936) aprovada para o diagnóstico das falhas de consulta dos scopes desconhecidos: 564 testes em Python 3.12 e 564 em Python 3.14, compileall e verificações Bash PASS. Analisa o relatório 027: cinco scopes desconhecidos, quatro consultas concluídas e uma falha, com os dois scopes app-* consultados fora de app-graphical.slice. |
| 2.80 | 29/12/2026 | Torna o relatório 027 autossuficiente: cada candidato é descrito por ordinal local à coleta, categoria fixa de família/prefixo, estado de consulta, Slice/OOM em buckets e quantidade de processos. Elimina a necessidade de enviar saída do terminal ou persistir identificadores dinâmicos. CI pendente. |
| 2.81 | 29/12/2026 | Registra CI #296 (52638870606) aprovada para o relatório autossuficiente: 563 testes em Python 3.12 e 563 em Python 3.14, compileall e Bash PASS. Acrescenta regressão que comprova a correlação por cgroup sem ler /proc/PID/comm e alinha os guias ao contrato sem terminal; CI #297 pendente. |
| 2.82 | 29/12/2026 | Registra CI #297 (52639278154) aprovada: 563 testes em Python 3.12 e 563 em Python 3.14, compileall e Bash PASS. A regressão confirma correlação por cgroup e identidade PID/starttime sem depender de /proc/PID/comm; guias documentam que o usuário envia somente o relatório 027. CI documental #298 pendente antes do handoff final. |
| 2.83 | 29/12/2026 | Analisa o relatório 027 de 23:50:24 UTC: quatro candidatos, cinco associações, todas as consultas e correlações PASS; dois scopes app-* seguem fora da política graphical/none e a prova 002 permanece BLOCKED antes de mutação. Amplia o coletor 023 para classificar, em buckets fixos, a origem do symlink /proc/PID/exe com dupla leitura estável, sem armazenar caminhos/basenames; distingue mountpoint AppImage de ferramenta de update allowlisted e explicita os limites de inferência. Atualiza testes/guias; CI e novo handoff read-only pendentes. |
| 2.84 | 29/12/2026 | Registra a CI #301 aprovada para a extensão de origem executável (Python 3.12/3.14, suíte completa, compileall e Bash PASS). Corrige na documentação os nomes oficiais das ferramentas: AppImageUpdate (GUI) e appimageupdatetool (CLI), mantendo o código allowlisted já validado. Handoff read-only atualizado pendente de publicação final. |
| 2.85 | 29/12/2026 | Analisa a coleta host de 30/12 01:32 UTC: dois processos sob mountpoints AppImage e zero binários externos de update. A revisão do código upstream AppManager identifica a assinatura exata do daemon (`--background-update`), mas não prova atividade de atualização. Amplia o contrato do coletor 023 para comparar somente esse modo com leitura minimizada de cmdline, sem persistir argv; CI e nova coleta pendentes. Política TOML e prova mutável `app-.scope` permanecem inalteradas/suspensas. |
| 2.86 | 29/12/2026 | CI #305 falhou nos dois runtimes em três testes da extensão AppManager. Corrige escaping NUL dos fixtures, semântica de processo sem argv[1] (NO) e privacidade da explicação persistida; CI de reteste pendente. NEXT.sh permanece ausente e não houve coleta host. |
| 2.87 | 29/12/2026 | Registra a CI #306 aprovada: 570 testes em Python 3.12 e 570 em Python 3.14, compileall e Bash PASS para o reconhecimento minimizado do modo daemon AppManager. A próxima etapa é um handoff read-only isolado com NEXT.sh; nenhum dado novo do host ou alteração de política foi produzido. |
| 2.88 | 29/12/2026 | Analisa a coleta 027 de 02:05:30 UTC e identifica o daemon AppManager no candidato 02. Deriva o scope do desktop ID oficial e cadastra somente `app-com.github.AppManager-.scope` no grupo graphical; adiciona reconhecimento no auditor 012 e regressões do matcher. Desktop Plus, TMUX e `uruntime-fuse-AppManager` não são alterados; instalação host e pós-auditoria 013 pendentes. |
| 2.89 | 29/12/2026 | Registra a CI #310: dois testes falharam nos dois runtimes por fixture de propriedades com `\\n` duplo e expectativas antigas do preflight 014. Corrige somente os testes para 12 aplicações, 7 scopes e 15 drop-ins desejados; CI de reteste pendente. Nenhuma mutação host. |
| 2.90 | 29/12/2026 | Registra CI #311 aprovada após as correções dos testes AppManager: 571 testes em Python 3.12 e 571 em Python 3.14, compileall e sintaxe Bash PASS. Código e catálogo específicos estão validados; segue o handoff host transacional `sync --dry-run` → `sync --install` → auditoria 012, sem reiniciar AppManager nem ativar app-.scope global. |
| 2.91 | 30/12/2026 | Substitui o bloqueio por scopes ativos fora de graphical/none por guards temporários exatos que preservam Slice/ManagedOOMPreference durante a prova app-.scope; adiciona limite, validação de identidade/valores, verificação de DropInPaths, limpeza por device/inode, contagem sanitizada e regressões. A regra genérica produtiva continua desligada até prova host PASS. |
| 2.92 | 30/12/2026 | Direciona guards de unidades transient para a árvore runtime de FragmentPath e adiciona validação estrita de diretórios, identidade e limpeza por device/inode; CI #327/#328 aprovada. A execução host seguinte mostrou que a mudança de destino não resolve um caso com nome escapado, mantendo a política genérica desligada. |
| 2.93 | 30/12/2026 | Analisa o segundo relatório 028 FAIL e acrescenta um quarto scope temporário com ID escapado `\x2d`, Slice/OOM controlados e validação simultânea dos drop-ins genérico e específico após reload. Nenhuma política de produção é alterada. |
| 2.94 | 30/12/2026 | Corrige a indentação do bloco de mensagens, removendo o erro de sintaxe identificado pela CI #329 em ambos os runtimes. Registra que a prova continua sem handoff até a CI completa aprovar a revisão. |
| 2.95 | 30/12/2026 | Restaura a declaração e a atribuição de `escaped_snapshot`, variável usada pelo criador do guard de controle escapado e removida incorretamente na revisão 2.94. A correção foi detectada na revisão do diff, antes do handoff; CI da árvore corrigida pendente. |
| 2.96 | 30/12/2026 | Registra CI #331 (execução 52694909306) aprovada para a árvore corrigida: 584 testes em Python 3.12 e 584 em Python 3.14, compileall e verificações Bash PASS. O teste host real continua pendente e o NEXT.sh será publicado isoladamente. |
| 2.97 | 30/12/2026 | Diagnostica que o systemd v263 filtra pastas específicas de drop-in por `unit_path_cache`; a prova registra diretórios via `set-property --runtime` reaplicando a ManagedOOMPreference atual, antes de criar o guard exato. Seed e guard são limpos por identidade. Nenhuma política de produção é modificada; CI/host pendentes. |
| 2.98 | 30/12/2026 | Corrige a CI #334: remove declaração duplicada/sem corpo do teste transient e normaliza o ID escapado da fixture para uma única barra invertida literal. Código funcional e política permanecem inalterados; CI retest pendente. |
| 2.99 | 30/12/2026 | Registra CI #337 (execução 52700631439) aprovada para o registro de pastas específicas: 586 testes em Python 3.12 e 586 em Python 3.14, compileall e verificações Bash PASS. A prova real no host continua necessária; nenhuma regra de produção foi ativada. |
| 2.100 | 30/12/2026 | Analisa o relatório host 028 de 07:35 UTC: preflight/cleanup PASS, registro do guard FAIL e cenários funcionais NOT_RUN. Identifica a representação shell-quoted de DropInPaths como incompatível com split por espaços; prepara parser shlex com comparação de caminho exato, regressões e documentação. CI e nova prova host pendentes; política produtiva inalterada. |
| 2.101 | 30/12/2026 | Registra CI #341 (52706314756) aprovada para o parser shell-quoted de DropInPaths: 587 testes em Python 3.12 e 587 em Python 3.14, compileall, sintaxe Bash e NEXT ausente PASS. |
| 2.102 | 30/12/2026 | Prova host 028 integralmente PASS para app-.scope em systemd CLI 263; generaliza phase08, auditorias 012/016, catálogo, preflight e instalador para o default app-*.scope. Mantém Dolphin/Ghostty/Kando/Kitty como exceções explícitas. Plano incremental 1/12/1/2; instalação host depende da CI desta implementação e de handoff final isolado. |
| 2.103 | 30/12/2026 | Corrige a distinção entre política e identidade: auditor 012/runtime 016 usam generic_scope como fallback graphical, enquanto coletor 023 continua correlacionando generic_scope como candidato sem identidade funcional. Ajusta fixture textual do preflight 014 após CI #342. Nova CI completa pendente. |
| 2.104 | 30/12/2026 | CI #343 (52788265645) aprovada após a correção da integração generic_scope: 589 testes em Python 3.12 e 589 em Python 3.14, compileall e sintaxe Bash PASS. Publica NEXT.sh isolado como último commit para preflight 014, instalação guardada 015 e auditoria read-only 012; instalação host ainda não executada. |
| 2.105 | 30/12/2026 | Registra a instalação host genérica app-*.scope: preflight e sync PASS, 13 drop-ins EXACT, journal identity-v3 COMMITTED e auditoria pós-instalação alinhada; distingue dois generic_scope de outros dois scopes sem identidade e prepara auditoria 023 read-only. |
| 2.106 | 30/12/2026 | Prepara auditoria read-only 023 após a instalação: investiga separadamente generic_scope (fallback de política) e scopes sem família via ControlGroup/processos; relatório 027 sanitizado, sem alteração de catálogo/host. NEXT.sh ausente durante CI. |
| 2.107 | 30/12/2026 | CI da preparação 52791723162 aprovada (589 testes em Python 3.12/3.14, compileall e Bash PASS); publica NEXT.sh isolado para executar somente o coletor read-only 023. Aguardar o relatório 027 antes de novos commits. |
| 2.108 | 30/12/2026 | Analisa o relatório 027 pós-instalação: os dois scopes app-* antes fora de graphical estão alinhados em app-graphical/none; AppManager background daemon foi identificado em APP_OTHER e também recebe o default. Fecha prova/instalação e define avaliação de responsividade pós-mudança via coletor 020; CI e handoff pendentes. |
| 2.109 | 30/12/2026 | CI #52794360358 aprova a preparação da observação de responsividade (589 testes em Python 3.12/3.14, compileall e Bash PASS); publica NEXT.sh isolado para o coletor 020, 900 s/10 s, sem alteração host/política. Aguardar relatório 024. |

### 8.84 Parsing correto da propriedade DropInPaths

O relatório host `028_validar_dropin_generico_app_scope_20261230T073513_876889Z.txt` terminou em FAIL com `SCOPE_GUARD_REGISTRATION_NOT_LOADED`. O preflight e a limpeza passaram; a prova não chegou aos cenários funcionais. A inspeção da implementação systemd mostra que `systemctl show` imprime arrays de strings usando `shell_maybe_quote`, não como uma lista simples separada por espaços. O parser anterior com `str.split()` preservava aspas e barras invertidas duplicadas em caminhos de unidade escapados, causando falha na comparação do caminho do seed/guard.

A prova usa agora `shlex.split(value, comments=False, posix=True)` para reconstruir os itens de `DropInPaths`. A validação continua exigindo o caminho absoluto exato e identidade device/inode do arquivo criado; não aceita apenas o basename nem relaxa qualquer propriedade de preservação. Entrada com quoting inválido falha fechado com `DROPIN_PATHS_PARSE_FAILED`. Os testes simulam a representação shell-quoted com `\x2d` e a rejeição de aspas não terminadas.

Esta correção não ativa a regra genérica, não muda `data/app-policy.toml`, a fase 08, o drop-in OOMD da fase 06 ou qualquer configuração do host. CI e nova execução host são gates obrigatórios antes de qualquer alteração produtiva.


### 8.85 CI #341 — parsing shell-quoted de DropInPaths

A CI #341 (execução `52706314756`) aprovou o commit `6241b1b6ad669bde156eddcb94ad0d4866b0fc99`. Python 3.12 e Python 3.14 executaram **587 testes cada**, todos aprovados; `compileall`, sintaxe dos scripts Bash e validação de ausência de `NEXT.sh` durante a preparação também passaram.

A regressão comprova que valores de `DropInPaths` com quoting de shell são reconstruídos sem perder barras invertidas de nomes escapados e que quoting malformado é rejeitado com `DROPIN_PATHS_PARSE_FAILED`. A fixture transient usa a mesma representação shell-quoted. A CI não representa validação do user manager real. O próximo handoff será publicado em commit isolado e executará somente a prova 002. A regra genérica de produção continua inativa até relatório 028 integralmente PASS.


### 8.86 Instalação host e pós-auditoria de app-*.scope

Os relatórios 018, 019 e 013, coletados em 30/12/2026 às 16:19:29–16:19:30 UTC, confirmam a conclusão da Fase 09. O preflight foi PASS e validou o plano exato CREATE=1/KEEP=12/UPDATE=1/REMOVE=2. A transação da fase 08 instalou a regra genérica de scope uma única vez, com exit code 0 e daemon-reload confirmado. O manifesto identity-v3 permaneceu COMMITTED e os 13 drop-ins gerenciados foram validados como EXACT, sem ausentes ou alterados. O contador de avisos de unidades carregadas foi zero; nenhum aplicativo foi encerrado ou reiniciado.

A auditoria posterior 013 terminou com PASS. Dois scopes `generic_scope` estavam ativos, alinhados ao fallback graphical/none. Isso é classificação de política, não identidade funcional. O campo `scope_unclassified_total=2` contabiliza **outros dois scopes**, cuja família não foi reconhecida; não inclui os dois generic_scope. A coleta 012 preserva somente a contagem e não permite atribuí-los a aplicativos. Scopes/services allowlisted observados (Ghostty, Kitty, Kando, Chromium e Vivaldi) estavam alinhados com o catálogo. Contagens zero para Dolphin, AppManager, Firefox ou Rofi significam apenas que não houve match carregado nesta fotografia.

Os relatórios sanitizados são:
- `log/info/018_fase09_preflight_catalogo_scopes_20261230T161929_471056Z.txt`;
- `log/info/019_fase09_instalacao_catalogo_scopes_20261230T161930_326339Z.txt`;
- `log/info/013_auditar_scopes_transitorios_20261230T161930_469197Z.txt`.

Não repetir o preflight/install como parte de diagnóstico, não executar novamente a prova mutável 002 e não alterar o catálogo com base nos dois contadores anônimos.

### 8.87 Próxima auditoria de identidade read-only

O próximo passo é o coletor existente `tools/info/023_auditar_scopes_process_cgroups_readonly.py`. Ele precisa tratar tanto `generic_scope` (fallback de política sem identidade de aplicativo) quanto a família `None` (scope sem padrão conhecido) como candidatos à investigação; essa distinção foi preservada na CI #343. A correlação usa ControlGroup e cgroups de processos do usuário, mantendo buckets fixos no relatório. A assinatura minimizada `--background-update` identifica o modo de inicialização do daemon AppManager, nunca prova que uma atualização está ocorrendo.

A coleta é read-only: não altera catálogo, configuração, processos, unidades ou slices. NEXT.sh será publicado em commit isolado final, depois da validação documental, e chamará exclusivamente esse coletor. A instalação de produção desta etapa está concluída.

### 8.88 Preparação da auditoria de identidade após a instalação

A auditoria 012 posterior à instalação genérica terminou PASS. Foram vistos dois scopes `generic_scope`, alinhados ao fallback graphical/none, e outros dois scopes em `scope_unclassified_total`. O segundo contador exclui os generic_scope. A auditoria 012 não preserva nomes/IDs dos scopes sem família e não fornece identidade funcional. Nenhuma alteração de catálogo deve decorrer desses contadores isoladamente.

A ferramenta existente `tools/info/023_auditar_scopes_process_cgroups_readonly.py` foi concebida para investigar tanto scopes sem família (`None`) quanto `generic_scope`. O coletor correlaciona ControlGroup de unidades do systemd --user com cgroups de processos pertencentes ao usuário, e registra apenas buckets fixos/ordinais. Também categoriza a origem executável e reconhece por comparação minimizada a assinatura do daemon AppManager `--background-update`; YES significa que o processo foi iniciado nesse modo, não que um download/instalação esteja ativo.

A etapa atual é apenas preparação documental. O coletor não foi executado, não houve mudança no host/catálogo/manifesto/drop-ins e NEXT.sh permanece ausente durante a CI. Após CI PASS, um handoff final separado publicará NEXT.sh para chamar exclusivamente o coletor 023. Não repetir a instalação 014/015 nem a prova mutável 002.

### 8.89 Handoff final do coletor read-only 023

A preparação documental foi aprovada na CI (execução `52791723162`): Python 3.12 e Python 3.14, 589 testes em cada runtime, `compileall` e verificações Bash PASS. O NEXT.sh é publicado neste commit como último passo antes da coleta host.

Execute `./NEXT.sh` a partir da raiz do repositório, após sincronizar este commit, em terminal interativo e como usuário normal. O script valida `PROJETO` → `setup/` e chama **somente** `tools/info/023_auditar_scopes_process_cgroups_readonly.py`. Ele não executa preflight/install da fase 08, rollback/recovery, daemon-reload ou controle de processos/unidades. O coletor é read-only e gera `log/info/027_auditar_scopes_process_cgroups_<timestamp>.txt`.

A investigação inclui generic_scope e scopes sem família reconhecida; ela não autoriza por si só adicionar padrões ou exceções ao catálogo. Envie o relatório sanitizado 027 pelo fluxo normal do repositório. Depois deste commit, não fazer novos commits até analisar a coleta.

### 8.90 Resultado da auditoria de identidade após a regra genérica app-*.scope

A coleta `027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt` terminou com `RESULTADO_GLOBAL: PASS`. Foram enumerados 11 scopes, cinco famílias específicas reconhecidas pela allowlist e cinco candidatos investigados. As cinco consultas systemd foram aprovadas; não houve falhas de consulta, ControlGroup inválido/duplicado, inconsistência de PID/starttime/cgroup ou candidato sem processo. Nove associações processo/cgroup foram obtidas.

Os dois candidatos com prefixo `app-` agora usam `app-graphical.slice`/OOM `none`:
- `DESKTOP_PLUS`: um processo, origem `APPIMAGE_MOUNT`, assinatura AppManager `NO`;
- `APP_OTHER`: um processo, origem `APPIMAGE_MOUNT`, assinatura AppManager `YES`.

O segundo candidato contém o daemon de atualização em segundo plano do AppManager, reconhecido pela assinatura minimizada exata `--background-update`. A unidade foi classificada como `APP_OTHER`, não como a família específica `appmanager`. A auditoria 012 da mesma sessão registrou dois `generic_scope` e zero scopes específicos AppManager; portanto, o padrão `app-com.github.AppManager-` derivado anteriormente do desktop ID não foi observado nesta fotografia. Não é necessário criar uma exceção: a regra genérica já coloca o daemon em graphical/none. `YES` indica modo de inicialização, não atividade de download/instalação.

Os demais candidatos mantêm seus domínios observados: `OTHER`/prefixo OTHER em `app.slice` com quatro processos e sem identidade; `TMUX_SPAWN` em `session.slice` com dois processos; `APP_MANAGER_FUSE_RUNTIME` em `app.slice` com um processo. Nenhum deles corresponde ao prefixo `app-` e não deve ser movido para a regra genérica por inferência. O candidato OTHER permanece sem atribuição e sem alteração de catálogo.

O relatório persistiu somente famílias, ordinais, contagens e buckets fixos; não gravou nomes de unidades/processos, PIDs, caminhos, argv, ambiente ou saída bruta. Nenhum processo/unidade foi iniciado, parado, movido ou controlado; configuração, política, drop-ins e catálogo permaneceram inalterados durante a coleta.

O resumo integral e a decisão estão em `docs/stats/077_resultado_auditoria_identidade_scopes.md`.

### 8.91 Handoff pós-instalação para observação de responsividade

A CI #52794360358 aprovou a preparação documental: 589 testes em Python 3.12 e 589 em Python 3.14, `compileall` e verificações Bash PASS. O NEXT.sh deste commit executa exclusivamente `tools/info/020_observar_responsividade_readonly.py`, com janela de 900 segundos e intervalo de 10 segundos. Ele valida o symlink `PROJETO`, a pasta `setup/`, usuário normal, terminal interativo e o coletor como arquivo regular/não symlink.

Execute `./NEXT.sh` depois de sincronizar este commit. Durante a janela, use o desktop como de costume; é útil que a rotina normal inclua aplicações comuns e interativas que já seriam usadas, mas não abra apps nem produza carga artificial apenas para a coleta. Os marcadores voluntários no terminal são 0 (normal), 1 (pequeno atraso), 2 (lentidão perceptível), 3 (travamento severo); digite o código e Enter no momento observado. `q` encerra cedo. Texto livre não é preservado.

O relatório esperado é `log/info/024_observar_responsividade_<timestamp>.txt`. A ferramenta observa PSI CPU/memória/I/O, eventos de memória, reclaim/refault, swap e contadores cgroup em grupos fixos, com validação da política antes/depois. Marcadores representam percepção global, não identificam a aplicação causadora nem medem FPS/frame time. Não inferir causalidade apenas por coincidência temporal. Métricas de I/O permanecem observacionais e não autorizam mudanças enquanto BFQ/IOCost estiverem inativos.

Este é o commit final do handoff. Não fazer commits adicionais até receber e analisar o relatório 024.

**Fim da especificação mestre do projeto setup.**
