# 019 — Especificação de arquitetura Python e contrato universal do instalador

**Data:** 19/12/2026  
**Estado:** decisão arquitetural aprovada; implementação ainda não iniciada.  
**Projeto:** port seletivo das melhorias do Omarchy 4.6 para CachyOS + Hyprland/UWSM.  
**Finalidade:** documento autossuficiente de continuidade, destinado também a uma nova instância de IA. Deve ser lido antes de propor ou modificar código.

Este registro complementa `LOG/001` a `LOG/018`. Em caso de divergência, as decisões deste documento prevalecem **somente** para linguagem, arquitetura do instalador, interface dos scripts, logging, transações e estratégia de migração. Os registros `017` e `018` continuam sendo as referências para o estado funcional aplicado e auditado das políticas do sistema.

---

## 1. Decisão principal

O projeto passa a adotar **Python como linguagem padrão para todos os scripts de instalação, configuração, validação e orquestração**.

A migração será progressiva, não uma reescrita simultânea. Bash poderá permanecer temporariamente quando ainda não houver uma versão Python validada, ou como wrapper mínimo de compatibilidade quando existir uma razão concreta. Novas funcionalidades de instalação não devem ser iniciadas em Bash sem justificativa técnica explícita.

### Motivos

O projeto já administra estado persistente, arquivos de configuração, unidades systemd, cgroups, manifestos, hashes, locks, transações, validações e rollback. Python oferece estruturas mais adequadas para esse nível de lógica: `pathlib`, `subprocess`, `argparse`, `logging`, `dataclasses`, tratamento de exceções, JSON/TOML e testes automatizados.

A vantagem pretendida não é apenas reduzir linhas de código. É tornar o fluxo de execução, os erros, a propriedade dos arquivos, o estado transacional e a recuperação mais claros, testáveis e previsíveis.

### Dependências

- Preferir a biblioteca padrão do Python.
- Não introduzir dependências de terceiros sem necessidade demonstrada.
- O catálogo atual `08_app_policy.py` já utiliza Python e `tomllib`; é uma referência útil de implementação, mas não deve ser copiado cegamente nem considerado automaticamente conforme ao novo contrato.
- Confirmar a versão de Python disponível no CachyOS antes de escolher APIs que imponham uma versão mínima. O código existente menciona Python 3.11+ para `tomllib`.

---

## 2. Objetivo geral do projeto

Portar seletivamente para CachyOS com Hyprland/UWSM as melhorias de gerenciamento de memória e responsividade do Omarchy 4.6, adaptando-as à arquitetura real da máquina e do systemd.

Prioridades permanentes:

1. Preservar a responsividade do Hyprland e da infraestrutura essencial da sessão.
2. Organizar processos em cgroups/slices de acordo com sua função real.
3. Aplicar proteção flexível de memória e prioridades relativas, sem criar reservas independentes fictícias nem limites rígidos indiscriminados.
4. Configurar zram, sysctl e OOMD de maneira coerente com o hardware e com os workloads reais.
5. Manter as alterações persistentes, auditáveis, idempotentes, reproduzíveis após reinstalação e reversíveis.
6. Automatizar a instalação por meio de um orquestrador central em `~/.config/hypr/setup/`.

Fora do escopo, salvo decisão expressa posterior:

- importar integralmente a configuração do Omarchy sem adaptação;
- trocar o UWSM ou a forma atual de iniciar Hyprland;
- instalar o gerenciador dinâmico de swap do BigLinux;
- criar ou remover swapfiles dinamicamente;
- aplicar limites rígidos de memória a aplicativos ou modelos locais sem análise específica;
- alterar a árvore Lua já concluída apenas por conveniência da migração de linguagem.

O swapfile Btrfs estático de `dangerous/03_btrfs_swapfile.sh` é uma operação separada e sensível. Não deve ser executado pelo instalador automático.

---

## 3. Estado funcional confirmado — não refazer sem motivo

A auditoria funcional foi concluída e registrada em `LOG/018_auditoria_funcional_pos_fase_08.md`. O arquivo `LOG/017_08_aplicado.md` registra a aplicação da fase 08. A fase 08 não está em preparação: está instalada e foi validada posteriormente.

### 3.1 Hierarquia e valores atualmente aprovados

| Unidade/slice | `MemoryLow` aprovado | Observação |
|---|---:|---|
| `user.slice` | 4 GiB | Ancestral do usuário |
| `user-1000.slice` | 4 GiB | Ancestral do usuário observado |
| `user@1000.service` | 4 GiB | Raiz do gerenciador do usuário |
| `session.slice` | 1 GiB | Infraestrutura da sessão |
| `session-graphical.slice` | 1 GiB | Componentes gráficos essenciais da sessão |
| `app.slice` | 2 GiB | Ancestral e ponto de monitoramento OOMD dos aplicativos |
| `app-graphical.slice` | 1 GiB | Aplicativos comuns |
| `app-interactive.slice` | 1 GiB | Aplicativos interativos prioritários |

Os valores são hierárquicos. Não somar os valores dos descendentes como se fossem reservas físicas independentes.

Políticas adicionais confirmadas:

- `session.slice`: `MemorySwapMax=0` e `CPUWeight=500`.
- `app-interactive.slice`: `CPUWeight=300` e `IOWeight=300`.
- OOMD: monitoramento agregado de pressão de memória em `app.slice`, `ManagedOOMMemoryPressure=kill`, limite de 60% por 10 segundos; `ManagedOOMSwap=auto`.
- O baseline das demais slices do gerenciador do usuário neutraliza monitoramento individual (`ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=auto`).
- Os scopes `app-*.scope` têm baseline para não se tornarem monitores independentes; permanecem elegíveis como vítimas do monitor agregado ancestral conforme a política do OOMD.

### 3.2 Política de I/O — preservar

O `IOWeight=300` de `app-interactive.slice` deve permanecer, mesmo que o NVMe atual não ofereça escalonamento proporcional comprovado.

Diagnóstico realizado em 12/12/2026:

- `/` e `/home` estão em Btrfs sobre `/dev/nvme0n1`.
- O scheduler ativo do NVMe era `none`.
- BFQ estava disponível no kernel, mas não ativo no NVMe.
- IOCost estava compilado, mas não configurado para o dispositivo.
- O valor `io.weight=300` foi confirmado no cgroup.

**Decisão:** manter `IOWeight=300` como política portátil para hardware futuro compatível com BFQ ou IOCost. Não remover nem alterar os pesos, não trocar scheduler e não habilitar IOCost nesta etapa. A eficácia no NVMe atual é uma limitação do hardware/configuração presente, não motivo para retirar a política.

### 3.3 Estado de OOMD e UID 942

- `systemd-oomd` estava ativo.
- A política principal do usuário 1000 foi confirmada em `app.slice`.
- O UID 942 foi identificado como `greeter` do greetd.
- `user@942.service` estava inativo e os diretórios correspondentes não existiam em `/sys/fs/cgroup`.
- `oomctl dump` ainda listava caminhos antigos de monitoramento de swap para `user-942`; não havia cgroups correspondentes ativos. Isso foi registrado como referência residual, não como sessão greeter em execução.

Não alterar a política OOMD por causa desse registro residual sem nova evidência.

### 3.4 Fase 08 e classificação de aplicativos

A fase 08 confirmou:

- `data/app-policy.toml` válido, com 10 aplicativos e 3 grupos;
- 9 drop-ins gerenciados, todos `[MANTER]` e íntegros no `sync --status`;
- manifesto válido e última transação `committed=True`;
- `Slice=` e `ControlGroup=` efetivos coerentes nos serviços principais após a migração.

Classificação funcional vigente:

| Categoria | Slice | Aplicativos/componentes |
|---|---|---|
| Infraestrutura da sessão | `session.slice` | Hyprland/UWSM e serviços essenciais da sessão |
| Gráficos essenciais da sessão | `session-graphical.slice` | Noctalia e Quickshell |
| Aplicativos prioritários | `app-interactive.slice` | Kando, Rofi, Dolphin, Ghostty e Kitty |
| Aplicativos comuns | `app-graphical.slice` | Firefox, Vivaldi, Qimgv e aplicações comuns |
| Ancestral dos aplicativos | `app.slice` | Fronteira de monitoramento OOMD |

Os testes de Rofi confirmaram os dois atalhos (`SUPER+S` e `SUPER+SHIFT+S`) criando unidades `app-Hyprland-rofi@…service` em `app-interactive.slice`, com `ManagedOOMPreference=avoid`.

Observações para revisão futura, sem invalidar a auditoria:

- o scope filho do Kitty estava na slice interativa, mas foi observado com `ManagedOOMPreference=none`, enquanto o serviço principal tinha `avoid`;
- scopes de Vivaldi e Chromium foram observados em `app.slice`; a cobertura/classificação deles deve ser avaliada em etapa própria.

### 3.5 Decisões de preservação

Durante a migração para Python:

- não reinstalar fases já aplicadas apenas por terem sido convertidas de linguagem;
- não modificar os nove drop-ins existentes da fase 08;
- não modificar catálogo, classificação, MemoryLow, CPUWeight, IOWeight ou política OOMD sem necessidade técnica demonstrada e autorização adequada;
- não alterar a árvore Lua já concluída;
- não executar `dangerous/03_btrfs_swapfile.sh` automaticamente;
- não renomear slices nesta versão. A proposta de renomeação de `app-interactive`/`app-graphical` permanece futura, conforme LOG/014 e LOG/015.

---

## 4. Contrato universal da linha de comando

Todos os **scripts de instalação/configuração** do projeto devem convergir para a mesma interface. O contrato deve ser aplicado progressivamente, começando pela infraestrutura comum, pela fase 06 e pelo novo runner.

| Execução | Comportamento |
|---|---|
| Sem argumento | `--dry-run` |
| `--dry-run` | Simulação; não aplica configuração |
| `--status` | Diagnóstico do estado atual, sem alterações de configuração |
| `--install` | Instalação interativa, destinada ao usuário |
| `--auto-install` | A mesma instalação, solicitada pelo orquestrador, sem interação/saída de progresso na tela |
| `--rollback` | Reverte a última transação gerenciada pelo próprio script, quando suportado e seguro |

`--setup-runner` foi uma possibilidade discutida, mas **não é o parâmetro adotado**. O nome definitivo é `--auto-install`.

### 4.1 `--install`: modo interativo

- Exibir na tela o progresso, as etapas, o estado das verificações, avisos, confirmações, sucessos e falhas.
- Gravar as mesmas informações no arquivo de log do script.
- Antes de alterações relevantes, apresentar resumo do plano e solicitar confirmação quando a operação tiver impacto destrutivo, substituir configuração gerenciada, exigir reinício de serviço ou demandar decisão do usuário.
- Não solicitar confirmação para operações que não alteram nada porque o estado já está correto.
- Se uma operação exigir autenticação privilegiada, usar o fluxo gráfico Polkit/pkexec previsto pelo projeto; nunca presumir que existe um terminal interativo.

### 4.2 `--auto-install`: modo não interativo

- Executar a mesma lógica, as mesmas verificações e as mesmas alterações de `--install`.
- Não solicitar input, senha em stdin, confirmação, diálogo ou escolha do usuário.
- Não exibir progresso/diagnóstico na tela. Registrar todas as mensagens e saídas de subprocessos nos arquivos de log.
- Comunicar o resultado ao `setup.py` pelo código de saída.
- Se uma decisão/consentimento humano for indispensável, detectar isso no preflight e falhar **antes de modificar qualquer coisa**. Não assumir consentimento.
- Nunca interpretar `--auto-install` como uma versão reduzida ou menos rigorosa da instalação.

A diferença entre os dois modos é a interação e a apresentação, não o nível de segurança.

### 4.3 `--dry-run` e `--status`

- `--dry-run` apresenta o que seria criado, alterado, preservado ou removido e quais verificações serão feitas. Não modifica arquivos de configuração, drop-ins, unidades, sysctl ou estado operacional. Atualizar um arquivo de log/lock pode ser permitido e deve ser documentado.
- `--status` é somente leitura: mostra arquivos gerenciados, manifestos, propriedades efetivas e divergências relevantes. Não deve chamar `daemon-reload`, escrever drop-ins ou corrigir automaticamente o estado.
- Ambos podem exibir informações na tela e registrar o diagnóstico, pois são executados diretamente pelo usuário.

### 4.4 `--rollback`

- Reverter somente alterações identificadas como pertencentes à transação do próprio script.
- Restaurar o estado anterior, não simplesmente apagar os arquivos atuais.
- Preservar arquivos preexistentes, vendor-owned, desconhecidos ou modificados externamente.
- Se detectar conflito entre o conteúdo atual e o conteúdo que a transação aplicou, não sobrescrever silenciosamente; registrar e interromper a reversão daquela operação, mantendo backup e manifesto.
- O rollback manual deve informar progresso e resultados na tela e no log. O rollback automático acionado por `--auto-install` deve ficar somente no log.
- Não apagar manifesto/backups até comprovar a restauração.

### 4.5 Argumentos inválidos e códigos de saída

- Argumentos desconhecidos, múltiplos modos contraditórios ou uso inválido devem falhar claramente, sem alterações.
- Código `0`: operação solicitada concluída e estado verificado.
- Código diferente de zero: falha, pré-condição não atendida ou recuperação incompleta. O runner nunca registra hash de conclusão em caso de retorno diferente de zero.
- Usar códigos consistentes; por exemplo, `2` para erro de CLI, `1` para falha operacional e `130` para interrupção por teclado. Documentar os códigos próprios se houver necessidade.

---

## 5. Requisito central: transações e rollback automático

Tanto `--install` quanto `--auto-install` devem ser transacionais. O objetivo é que uma falha não deixe o sistema em estado parcial ou inconsistente.

Nenhum script pode considerar a instalação concluída apenas porque conseguiu escrever os arquivos. Precisa validar o estado efetivo.

### 5.1 Ciclo obrigatório

1. **Preflight:** validar usuário, permissões, dependências, versão de systemd/Python, cgroup, diretórios, estado existente e compatibilidade.
2. **Plan:** calcular exatamente o que será criado, mantido, atualizado ou removido; distinguir recursos `CREATE`, `KEEP` e `UPDATE`.
3. **Snapshot:** registrar o estado anterior de todos os recursos que possam ser alterados.
4. **Prepare:** preparar conteúdo temporário e manifesto `PREPARED`, sem perder a versão anterior.
5. **Apply:** aplicar mudanças de forma controlada e atômica sempre que possível.
6. **Reload/activate:** recarregar apenas os componentes necessários. Não reiniciar serviços essenciais ou sessão gráfica sem justificativa e autorização.
7. **Verify:** ler propriedades efetivas e estado real do sistema (systemd, `/sys/fs/cgroup`, processos, arquivos, etc., conforme o script).
8. **Commit:** marcar a transação como `COMMITTED` somente depois de todas as verificações obrigatórias passarem.
9. **Failure path:** diante de falha após o primeiro efeito colateral, registrar a causa, executar rollback automático, recarregar o necessário e verificar a restauração.

### 5.2 Snapshot e propriedade dos recursos

O snapshot deve registrar o suficiente para restaurar o estado anterior:

- existência anterior ou ausência do arquivo;
- conteúdo exato, ou backup íntegro equivalente;
- tipo do objeto (arquivo regular, diretório, symlink); nunca seguir symlinks inesperados;
- permissões e, quando relevante, proprietário/grupo;
- valores anteriores de propriedades systemd/sysctl ou outros recursos de runtime que o script alterar;
- hashes e caminhos relativos seguros;
- versão/formato do manifesto e fase atual da transação.

Se um arquivo preexistente já estiver correto, classificá-lo como `KEEP` e não reivindicar sua propriedade. Se existir com conteúdo diferente e não houver prova de que pertence a uma versão anterior do script, parar e pedir revisão; não sobrescrever.

### 5.3 Aplicação atômica e integridade

- Usar `pathlib` para caminhos e validar cada caminho gerenciado.
- Criar arquivos temporários no mesmo filesystem/diretório do destino e substituir com `os.replace` após escrever, fazer `flush` e `fsync`.
- Fazer `fsync` do diretório quando aplicável.
- Recusar symlinks inesperados nos caminhos de destino e nos diretórios-pai críticos.
- Não editar arquivos vendor em `/usr/lib`; preferir drop-ins em `/etc` ou `~/.config`.
- Não remover diretórios que já existiam ou que contenham arquivos desconhecidos.
- Usar operações privilegiadas mínimas, via Polkit/pkexec quando necessário.

### 5.4 Rollback automático

Em qualquer falha depois de iniciar a aplicação:

1. registrar a exceção e a etapa que falhou;
2. impedir que a transação seja marcada como `COMMITTED`;
3. restaurar arquivos/valores ao snapshot anterior;
4. executar `daemon-reload` ou ativação inversa quando necessário;
5. verificar novamente os recursos restaurados;
6. manter manifesto, backups e evidências se a restauração não puder ser comprovada;
7. retornar falha ao chamador.

Não declarar rollback bem-sucedido se alguma restauração falhou.

**Limite físico:** interrupção de energia, falha de armazenamento, kernel ou processo externo pode impedir qualquer software de concluir a recuperação. A implementação deve reduzir as janelas de inconsistência, permitir recuperação após interrupção e reportar explicitamente uma recuperação incompleta. Nunca esconder essa condição nem apagar os backups necessários.

### 5.5 Recuperação de transação interrompida

Ao encontrar uma transação `PREPARED` não concluída:

- validar manifesto, hashes e backups;
- determinar quais operações ocorreram;
- completar a recuperação ou executar rollback seguro;
- não assumir que o sistema está limpo só porque o processo anterior terminou;
- não iniciar uma transação nova enquanto uma transação anterior permanecer irresolvida.

---

## 6. Logging e apresentação

Cada script de instalação deve manter um arquivo de log próprio em:

```text
~/.local/state/hypr-setup/
```

Exemplos existentes a preservar:

```text
06_oomd_tuning.log
06_oomd_tuning.manifest
06_oomd_tuning.lock
```

O orquestrador mantém:

```text
~/.local/state/hypr-setup/
├── machine-id
├── setup.log
├── setup.lock
├── runner-version
└── completed-scripts/
```

### Regras

- Usar `logging` da biblioteca padrão, com timestamps, nível, nome da etapa e mensagens claras.
- `--install`: handler de arquivo + handler de console.
- `--auto-install`: somente handler de arquivo; não imprimir progresso, aviso ou traceback no terminal. O erro permanece disponível no log e pelo exit code.
- `--dry-run` e `--status`: apresentar o resultado ao usuário e, quando o script já tiver log próprio, registrar também no arquivo.
- Capturar stdout/stderr de subprocessos e anexar ao log. Em modo automático, nunca deixar saída de subprocesso escapar para a tela.
- Logs devem identificar claramente `DRY-RUN`, `INSTALL`, `AUTO-INSTALL`, `STATUS`, `ROLLBACK`, `COMMIT` e `ROLLBACK-FAILED`.
- Não registrar senhas, tokens, conteúdo sensível ou variáveis de ambiente secretas.
- Rotação de logs pode ser introduzida quando necessária; não apagar histórico de transações ainda recuperáveis.

---

## 7. Arquitetura Python proposta

A intenção é concentrar comportamento repetido em uma biblioteca local, sem criar uma estrutura excessivamente abstrata.

### 7.1 Estrutura recomendada

```text
setup/
├── setup.py                         # orquestrador Python
├── setup.sh                         # wrapper temporário, somente se necessário para compatibilidade
├── setup_core/                      # biblioteca compartilhada; nunca é uma etapa
│   ├── __init__.py
│   ├── cli.py                       # contrato CLI comum
│   ├── context.py                   # contexto da execução e caminhos
│   ├── logging.py                   # handlers console/arquivo
│   ├── commands.py                  # subprocessos sem shell=True
│   ├── filesystem.py                # caminhos seguros, snapshots, escrita atômica
│   ├── transaction.py               # manifesto, commit, recovery e rollback
│   ├── systemd.py                   # helpers systemctl/oomctl/cgroups
│   └── runner.py                    # descoberta, hashes, locks e execução de etapas
├── 01_...py                         # etapas migradas gradualmente
├── 02_...py
├── ...
├── 08_app_policy.py                 # utilitário/catálogo existente, adaptar com cuidado
├── dangerous/                       # operações sensíveis excluídas do runner
├── data/                            # dados, incluindo app-policy.toml
├── docs/                            # documentação, caso exista/venha a existir
├── LOG/                             # registros cronológicos; excluído do runner
├── old/                             # legado desativado; excluído do runner
├── tests/                           # testes automatizados; excluído do runner
└── tools/                           # diagnósticos/utilitários; excluído do runner
```

A divisão exata dos módulos pode ser refinada após examinar as dependências reais. Não criar módulos vazios ou camadas sem uso. `setup_core/` é a proposta de nome para o pacote compartilhado.

### 7.2 Princípios de implementação

- `pathlib.Path` para caminhos; evitar concatenação manual de paths.
- `subprocess.run([...], shell=False)` com argumentos separados. Não usar `shell=True` para compor comandos.
- Capturar retorno, stdout e stderr; impor timeout quando o comando puder bloquear indefinidamente.
- Em todo comando `systemctl`, incluir `--no-pager`, inclusive `systemctl --user --no-pager`.
- Centralizar tratamento de erros, logging, locks e transações.
- Type hints e dataclasses quando melhorarem clareza; não exagerar no framework.
- Separar lógica de política (o que deve ser configurado) de execução (como arquivos/comandos são aplicados).
- Não assumir que os valores de `systemctl show` são idênticos aos valores brutos dos arquivos cgroup; validar cada camada conforme necessário.
- Não depender de parsing frágil de saída humana quando houver saída estruturada disponível; quando inevitável, testar parsing com capturas conhecidas e versões suportadas.

### 7.3 Interface comum sugerida

A biblioteca compartilhada deve oferecer uma forma consistente para cada etapa declarar:

- identificação e versão da etapa;
- caminho(s) de configuração e estado;
- pré-requisitos;
- plano de mudanças;
- snapshot/transaction;
- aplicação;
- validação efetiva;
- rollback;
- logging e apresentação;
- recursos/dados dos quais depende.

As etapas não devem reimplementar isoladamente todo o mecanismo transacional. A abstração comum deve permitir hooks específicos para systemd/cgroups sem esconder as operações críticas.

---

## 8. Orquestrador `setup.py`

O `setup.sh` atual é Bash, versão de runner 3, e foi fornecido integralmente nesta conversa. Ele:

- descobre arquivos `.sh` e `.py` diretamente na raiz de `setup/`;
- ordena os candidatos;
- exclui subdiretórios por não os percorrer;
- verifica `/etc/machine-id`;
- usa lock com `flock`;
- mantém `machine-id`, `setup.log`, `runner-version` e `completed-scripts/*.sha256`;
- detecta alteração do hash de um script e executa novamente;
- só grava hash depois de exit code 0;
- reconhece `# setup-runner: manual` nas primeiras 25 linhas;
- executa scripts Bash sem argumentos e scripts Python sem argumentos;
- acumula falhas e retorna erro ao final.

O novo orquestrador será `setup.py`, com Python como fonte da verdade.

### 8.1 Não confiar em comentários do cabeçalho

A decisão final é **não procurar comentários/diretivas dentro dos scripts para controlar sua integração**. Não usar `# setup-runner: manual`, `# setup-runner: args=...` ou equivalente como mecanismo de descoberta/execução.

A política de quais etapas são automáticas, manuais ou transitórias fica centralizada no próprio `setup.py`, por uma tabela/registro explícito. Exemplo conceitual:

```python
AUTO_INSTALL_STEPS = {
    "06_oomd_tuning.py",
    # acrescentar cada etapa após sua migração e validação do contrato
}

MANUAL_STEPS = {
    "08_app_policy.py",  # manter manual enquanto for utilitário de catálogo/sync sob decisão explícita
}
```

A estrutura real pode usar dataclasses/registro com dependências, mas não deve procurar comentários dentro dos arquivos.

`--auto-install` é o argumento encaminhado pelo orquestrador às etapas migradas. O nome `--setup-runner` foi descartado.

### 8.2 Descoberta das etapas

- Considerar somente arquivos de etapa diretamente na raiz e com padrão de nome numérico, por exemplo `NN_nome.py`.
- Não percorrer recursivamente `dangerous/`, `data/`, `docs/`, `LOG/`, `old/`, `setup_core/`, `tests/` ou `tools/`.
- Excluir o próprio `setup.py` e qualquer wrapper `setup.sh` da lista de etapas.
- Preferir lista/registro explícito de etapas e dependências para evitar executar utilitários que apenas estejam na raiz.
- Durante a migração, suportar os scripts Bash legados explicitamente e sem mudar seus argumentos/comportamento até que cada um seja convertido e testado. Não passar `--auto-install` a um Bash legado que não reconheça o contrato.
- Depois que uma etapa é migrada para Python e adota o contrato, registrá-la como apta a receber `--auto-install`.

### 8.3 Funções que devem ser preservadas

O novo runner deve preservar e testar:

- validação de `/etc/machine-id` e associação do estado ao sistema instalado;
- migração do marcador antigo para estado por etapa sem executar desnecessariamente todas as fases já concluídas;
- `setup.log`, lock exclusivo e permissões restritas do diretório de estado;
- hash por etapa e atualização somente após sucesso;
- ordenação determinística e dependências explícitas;
- resumo final de sucesso/falhas;
- nenhum stamp de conclusão para etapa que falhou, foi ignorada ou apenas simulada;
- falha de uma etapa deve impedir etapas dependentes de prosseguir. Preferir parar na primeira falha não recuperada, salvo quando o grafo de dependências provar que outra etapa independente pode continuar com segurança.

O fingerprint de conclusão deve considerar, além do arquivo da etapa, as versões/hash dos módulos compartilhados e dados declarados dos quais ela depende. Caso contrário, uma alteração em `setup_core/` ou em um arquivo TOML poderia deixar um stamp antigo aparentemente válido. Documentar a composição do fingerprint.

### 8.4 Compatibilidade de inicialização

Antes de remover `setup.sh`, procurar todas as referências reais ao caminho antigo na configuração do Hyprland/UWSM, autostart, scripts e unidades. A árvore Lua está funcional e não deve ser modificada desnecessariamente.

Se houver chamadas que ainda invoquem `bash .../setup.sh`, manter temporariamente um wrapper Bash mínimo que apenas encaminhe para `python3 .../setup.py --auto-install`, ou atualizar todos os call-sites comprovadamente. O wrapper, se mantido, não deve conter lógica de instalação: apenas localizar o diretório, executar Python e propagar o exit code.

A decisão entre atualizar referências ou preservar wrapper deve ser tomada após inspeção da árvore atual, não por suposição.

### 8.5 Interface do próprio runner

O comportamento padrão do orquestrador também deve ser previsível:

- sem argumento / `--dry-run`: mostrar o plano, sem executar instalações;
- `--status`: exibir estado dos stamps, fingerprints e versões;
- `--install`: executar a sequência em modo interativo, encaminhando `--install` às etapas migradas;
- `--auto-install`: executar silenciosamente, encaminhando `--auto-install` às etapas migradas;
- `--rollback`: não implementar rollback global superficial. Inicialmente, só oferecer rollback de lote se houver journal e rollback reverso comprovado para todas as etapas participantes. Caso contrário, retornar mensagem clara e orientar o rollback específico da etapa. Não simular uma capacidade global inexistente.

---

## 9. Estratégia de migração gradual

Não converter todos os scripts em uma única alteração. Cada etapa deve permanecer funcional enquanto outra é migrada.

### Fase A — fundação

1. Receber/inspecionar a cópia mais recente da árvore `setup/`; o ZIP `setup(3).zip` é um snapshot de 12/12/2026 e pode não conter edições posteriores.
2. Estabelecer estrutura `setup_core/` e testes.
3. Implementar logging comum, interface CLI, subprocessos, filesystem seguro, locks e transações.
4. Testar a biblioteca isoladamente com diretórios temporários e subprocessos simulados.

### Fase B — primeiro exemplo de ponta a ponta: fase 06

Migrar `06_oomd_tuning.sh` para `06_oomd_tuning.py` usando a infraestrutura compartilhada.

Manter todas as políticas e compatibilidades atuais:

- três drop-ins gerenciados: baseline geral de slices, monitor agregado `app.slice` e baseline de `app-*.scope`;
- ancestrais do gerenciador do sistema permanecem `auto/auto` e nunca são alterados pelo script;
- `app.slice`: `ManagedOOMSwap=auto`, `ManagedOOMMemoryPressure=kill`, limite 60%, duração 10 segundos;
- scopes individuais `app-*.scope`: `ManagedOOMSwap=auto`, `ManagedOOMMemoryPressure=auto`;
- `verify_oomctl_topology`: somente `app.slice` como monitor de pressão na árvore do usuário e nenhum monitor de swap do usuário;
- verificações efetivas do systemd e das unidades/slices/scopes;
- formatos antigos de manifesto atualmente reconhecidos (`FORMAT=1`, `2` e `3`) e migração segura existente, salvo se uma revisão demonstrar incompatibilidade;
- hash/ownership CREATE/KEEP, recuperação PREPARED, commit, rollback e preservação de arquivos desconhecidos.

O contrato Python da fase 06 será:

| Chamada | Comportamento |
|---|---|
| `python3 06_oomd_tuning.py` | dry-run |
| `python3 06_oomd_tuning.py --dry-run` | dry-run |
| `python3 06_oomd_tuning.py --status` | status somente leitura |
| `python3 06_oomd_tuning.py --install` | instalação interativa |
| `python3 06_oomd_tuning.py --auto-install` | instalação automática/silenciosa |
| `python3 06_oomd_tuning.py --rollback` | rollback gerenciado |

O comando `--install` e `--auto-install` devem chamar a mesma função de instalação transacional; mudar apenas os handlers de apresentação/interação.

**Não reinstalar a política OOMD apenas para provar a conversão de linguagem.** Validar primeiro por testes isolados, `--dry-run` e `--status`. No host real, executar `--auto-install` somente quando houver razão e autorização, e confirmar que os arquivos já corretos resultam em `KEEP`/sem alteração. Não alterar drop-ins aprovados apenas para gerar uma transação nova.

### Fase C — novo orquestrador Python

1. Implementar `setup.py` com descoberta/registro de etapas, fingerprints, locks e logs.
2. Preservar o estado antigo em `~/.local/state/hypr-setup/` e a compatibilidade dos hashes/machine-id.
3. Fazer o runner passar `--auto-install` somente às etapas já migradas e registradas.
4. Manter `08_app_policy.py` como utilitário manual até decidir/adaptar sua integração. Seu CLI atual (`validate`, `list`, `groups`, `units`, `sync --dry-run/--install/--status/--rollback` e comandos de catálogo) não pode ser quebrado por uma adaptação apressada.
5. Manter os Bash legados com o comportamento antigo sob registro transitório explícito, até que cada um seja convertido. Nunca chamar um legado com `--auto-install` antes de ele suportar o parâmetro.
6. Se necessário, manter `setup.sh` como wrapper temporário para compatibilidade de inicialização.

### Fase D — migração das etapas restantes

Migrar em ordem numérica e uma por vez, testando equivalência:

- `01_session_slice.sh` → Python;
- `02_session_memory_low.sh` → Python;
- `04_zram_memory_tuning.sh` → Python;
- `05_memory_sysctl.sh` → Python;
- `07_app_memory_slices.sh` → Python;
- avaliar a integração de `08_app_policy.py` com o contrato sem remover suas funções de catálogo;
- outros scripts de setup que forem reintroduzidos.

`dangerous/03_btrfs_swapfile.sh` deve ser migrado para Python quando houver motivo, mas permanecer isolado e manual; não constar na lista automática.

Ferramentas de diagnóstico em `tools/` devem preferir Python quando forem mantidas/refatoradas, mas continuam fora da descoberta automática. Ferramentas somente de leitura não precisam simular uma instalação; devem ter CLI de diagnóstico clara e não alterar o sistema.

### Critério para remover Bash

Remover um arquivo Bash somente quando:

1. a versão Python equivalente estiver completa;
2. testes demonstrarem equivalência funcional;
3. o modo de instalação e o rollback forem testados;
4. o runner estiver chamando a versão Python correta;
5. referências externas ao Bash tiverem sido atualizadas ou cobertas por wrapper validado;
6. os logs e estados antigos tiverem sido preservados/migrados.

---

## 10. Testes e critérios de aceitação

A migração não estará concluída apenas porque o código compila.

### 10.1 Testes unitários

Usar `unittest` e `unittest.mock` da biblioteca padrão, além de diretórios temporários. Testar:

- parsing de argumentos e modo default;
- diferença dos handlers de console entre `--install` e `--auto-install`;
- nenhuma chamada a `input()`/TTY no modo automático;
- captura de stdout/stderr de subprocessos;
- comandos systemd construídos com `--no-pager`;
- escrita atômica e preservação de permissões;
- recusa de symlinks e caminhos fora do escopo;
- classificação CREATE/KEEP/UPDATE;
- commit somente após validação;
- rollback após falha em cada estágio de aplicação;
- preservação de arquivos preexistentes e alterações externas;
- recuperação de manifesto PREPARED;
- retenção de backup se rollback falhar.

### 10.2 Testes do runner

Em árvore temporária e com executáveis falsos:

- descoberta apenas de etapas elegíveis no primeiro nível;
- exclusão de `setup_core/`, `dangerous/`, `data/`, `docs/`, `LOG/`, `old/`, `tests/` e `tools/`;
- ordenação estável;
- transmissão exata de `--auto-install` para as etapas migradas;
- execução sem argumentos/legado apenas para etapas explicitamente transitórias;
- stamp criado somente após exit code 0;
- hash/fingerprint alterado provoca reexecução;
- etapa falha não recebe stamp e bloqueia dependentes;
- lock impede duas execuções concorrentes;
- troca de machine-id trata o estado antigo com cuidado;
- migração de estado antigo não repete fases já comprovadamente concluídas.

### 10.3 Testes de integração

- `python3 -m compileall` ou `py_compile` nos módulos e etapas;
- `python3 ... --dry-run` não altera arquivos de configuração;
- `--status` não chama operações de escrita nem `daemon-reload`;
- `--install` mostra progresso e grava log;
- `--auto-install` não escreve progresso em stdout/stderr e grava log completo;
- falha deliberada após uma alteração causa rollback e a comparação com snapshot confirma o estado anterior;
- rollback é verificado e idempotente;
- no host, `systemctl --user --no-pager show` e `oomctl --no-pager dump` confirmam que as políticas aprovadas permanecem inalteradas.

Não realizar testes de OOM destrutivos, pressão artificial de memória, swapoff, troca de scheduler ou mudança de IOCost durante a migração do instalador.

### 10.4 Aceitação de cada etapa migrada

A etapa só pode ser declarada migrada quando:

- os seis modos definidos estiverem implementados, conforme aplicável;
- modo default for dry-run;
- `--install` e `--auto-install` usarem a mesma lógica;
- logs e apresentação respeitarem o modo;
- houver snapshot/rollback automático;
- o estado efetivo for verificado;
- os testes automatizados relevantes passarem;
- o runner atualizar stamp somente após sucesso;
- nenhuma política previamente aprovada tiver sido alterada sem autorização.

---

## 11. Regras permanentes de segurança e estilo

1. Não executar scripts como root sem necessidade explícita.
2. Operações administrativas devem usar Polkit/pkexec quando aplicável; não depender de `sudo` em terminal interativo.
3. Não criar regras que concedam root sem autenticação.
4. Incluir `--no-pager` em todos os comandos `systemctl`.
5. Não usar `shell=True` em Python para montar comandos.
6. Não sobrescrever arquivo desconhecido, vendor-owned ou manual.
7. Não reiniciar compositor, sessão ou serviços essenciais sem necessidade e autorização explícita.
8. Não declarar sucesso sem verificar o estado efetivo.
9. Não marcar uma etapa como concluída após dry-run, status ou rollback.
10. Manter os caminhos de estado sob `~/.local/state/hypr-setup/`, salvo migração documentada.
11. Preservar os prefixos numéricos `NN_` para ordenar etapas.
12. Manter ferramentas, dados, logs, testes e operações perigosas fora da descoberta automática.
13. Não modificar a árvore Lua já concluída; apenas inspecionar referências quando necessário para substituir o ponto de entrada do runner.
14. Trabalhar sobre a versão mais recente fornecida pelo usuário. Não assumir que o ZIP `setup(3).zip` ainda representa o checkout atual.
15. Não alterar políticas de memória/OOMD/I/O apenas para acomodar a refatoração de linguagem.

---

## 12. Estado dos arquivos e fontes de implementação

### 12.1 Snapshot de arquivos disponível durante a elaboração

O arquivo `setup(3).zip`, fornecido em 12/12/2026 às 22:14, continha:

```text
setup/
├── 01_session_slice.sh
├── 02_session_memory_low.sh
├── 04_zram_memory_tuning.sh
├── 05_memory_sysctl.sh
├── 06_oomd_tuning.sh
├── 07_app_memory_slices.sh
├── 08_app_policy.py
├── setup.sh
├── data/
│   └── app-policy.toml
├── dangerous/
│   └── 03_btrfs_swapfile.sh
├── tools/
│   ├── 14_session_process_memory_v3.py
│   ├── 15_io_weight_diagnostics.sh
│   ├── 16_confirm-rofi-unit.sh
│   └── rofi_test.sh
├── old/
│   ├── 02_session_memory_low.sh
│   ├── 07_app_interactive_slice.sh
│   ├── 12_configurar-kando-session-slice.disabled.sh
│   └── app-policy.toml
└── LOG/
    └── registros 001–017, incluindo dois registros distintos iniciados por 013
```

O ZIP não continha o registro `018`; ele foi criado depois, como arquivo separado. O registro `019` deve ser adicionado a `setup/LOG/` sem renomear os anteriores.

### 12.2 Fontes de código mais recentes fornecidas diretamente na conversa

O usuário colou integralmente o conteúdo de:

- `06_oomd_tuning.sh` — versão Bash atual para servir como base funcional da migração;
- `setup.sh` — runner Bash versão 3 para servir como base comportamental da migração.

Esses conteúdos colados são mais relevantes que cópias anteriores dentro do ZIP para esses dois arquivos. Antes da implementação, pedir/inspecionar o pacote mais recente do checkout local para descobrir alterações posteriores, diferenças e referências de inicialização.

### 12.3 Arquivo Python de referência existente

`08_app_policy.py` é o exemplo Python mais complexo já presente. Usa biblioteca padrão, `argparse`, `pathlib`, `subprocess`, `fcntl`, JSON/TOML, escrita atômica, manifesto e transações. Seu CLI atual é especializado:

- `list`, `groups`, `validate`, `units`;
- alterações no catálogo (`add`, `remove`, `set-group`, `rename`, `add-unit`, `remove-unit`);
- `sync --dry-run`, `sync --install`, `sync --status`, `sync --rollback`.

Não remover nem quebrar esses comandos. A adaptação ao contrato universal deve preservar a interface especializada e ser planejada conscientemente. No snapshot analisado, o cabeçalho contém `# setup-runner: manual`; o novo runner não deve depender dessa diretiva textual. Enquanto não for adaptado e explicitamente registrado, manter `08_app_policy.py` fora da execução automática.

---

## 13. Próxima sequência concreta para a nova instância de IA

Antes de editar qualquer arquivo:

1. Ler `LOG/001` até `LOG/019` em ordem alfabética, observando que há dois registros `013` diferentes e que registros posteriores sobrescrevem decisões anteriores apenas quando dizem respeito ao mesmo assunto.
2. Ler a árvore atual completa, não apenas o snapshot ZIP antigo: todos os arquivos Python e Bash ativos, `data/app-policy.toml`, o runner, `setup_core/` caso já exista, e as referências de inicialização.
3. Confirmar com o usuário que a cópia analisada é o checkout atual antes de aplicar alterações.
4. Registrar o plano de migração e começar pela fundação compartilhada e testes, não por uma conversão mecânica do script 06.
5. Migrar a fase 06 para Python como primeiro exemplo transacional completo.
6. Implementar o orquestrador `setup.py` e a integração por `--auto-install`, preservando o comportamento e os estados do runner atual.
7. Validar os modos e o rollback em ambiente temporário; não reinstalar nem alterar as políticas funcionais aprovadas sem necessidade.
8. Só então migrar os scripts restantes, um por vez, criando novos registros `LOG/020`, `LOG/021` etc. para decisões e estados subsequentes.

### Resultado esperado da migração

Ao final, o projeto deverá ter:

- Python como linguagem principal;
- um contrato CLI idêntico e documentado para etapas de instalação;
- `--install` interativo e `--auto-install` silencioso, mas funcionalmente equivalentes;
- dry-run como modo padrão;
- logging centralizado e específico por etapa;
- transações com snapshots, manifesto, commit, recuperação e rollback automático verificado;
- `setup.py` como orquestrador, com hashes/fingerprints, lock, ordenação e execução automática controlada;
- scripts perigosos e utilitários excluídos da instalação automática;
- testes automatizados e documentação cronológica;
- todas as políticas já aprovadas preservadas.

---

## 14. Instrução final de continuidade

**Não começar a converter os scripts em lote. Não reinstalar as políticas já aplicadas. Não alterar a árvore Lua.**

O trabalho agora é uma evolução da engenharia do instalador: Python, contrato comum, biblioteca compartilhada, transações verificáveis e orquestração segura. A fase 06 será o primeiro exemplo de migração, não uma exceção permanente.

Este documento define as decisões de arquitetura aprovadas até 19/12/2026. Qualquer mudança posterior deve ser registrada em novo arquivo `LOG/` e não deve apagar o histórico.
