# 011 — Estado atual do projeto Omarchy 4.6 → CachyOS + Hyprland

**Data do registro:** 2026-12-09  
**Ponto de continuidade:** fase 06 (`systemd-oomd`) concluída e instalada com sucesso. Próxima etapa de implementação: fase 07 (`app-interactive.slice`).

Este documento deve ser lido junto com os registros anteriores em `LOG/001` a `LOG/010`. Ele registra o estado mais recente e prevalece sobre decisões intermediárias dos logs anteriores quando houver divergência explícita.

---

## 1. Objetivo e princípio arquitetural

O projeto porta melhorias de desempenho e gerenciamento de memória do Omarchy 4.6 para CachyOS com Hyprland.

A arquitetura acordada é:

1. **Os aplicativos/launchers continuam iniciando seus filhos pelos mecanismos próprios.** Não se deve substituir Rofi, Noctalia, Kando, Dolphin/KIO, Ghostty, Hyprland ou outros launchers por um mecanismo paralelo de lançamento apenas para classificar recursos.
2. **O systemd é a camada central de classificação e gerenciamento.** Drop-ins aplicáveis às unidades criadas pelos launchers definem `Slice=`, `ManagedOOMPreference=` e outras políticas.
3. **Um catálogo central TOML é a fonte da verdade** para associar aplicações e famílias de unidades systemd às categorias de recursos. O gerador Python sincroniza o catálogo com os drop-ins gerenciados.
4. Aplicações iniciadas de modo independente precisam estar em unidades independentes (`.service` ou `.scope`) para receber uma classificação própria. Processos que permanecem no cgroup do launcher continuam herdando esse cgroup; drop-ins não separam processos filhos arbitrários.
5. Preferências OOM, slice e classificação são conceitos distintos. `ManagedOOMPreference=avoid` não desativa a inscrição de um cgroup no monitoramento; para desativar o monitoramento individual usa-se `ManagedOOMMemoryPressure=auto` e `ManagedOOMSwap=auto`. Um cgroup descendente continua elegível como vítima do monitor OOMD ancestral, conforme a política do OOMD.

### Categorias planejadas

| Grupo | Slice | Aplicações / finalidade |
|---|---|---|
| `session` / `session_graphical` | `session.slice` / `session-graphical.slice` | Infraestrutura essencial do desktop: Hyprland, PipeWire, WirePlumber, portais, D-Bus; Noctalia e Quickshell na subárvore gráfica da sessão. |
| `interactive` | `app-interactive.slice` | Aplicações prioritárias de uso diário: Rofi, Kando, Kitty, Ghostty, Dolphin e aplicações que venham a ser adicionadas, por exemplo Files/Nautilus. |
| `graphical` | `app-graphical.slice` | Aplicações gráficas comuns: Firefox, Vivaldi, Qimgv e demais aplicações não privilegiadas. |

O mapeamento final de cada aplicação será governado por `data/app-policy.toml`, incluindo as unidades/nomes reais observados para cada mecanismo de lançamento.

---

## 2. Estado da fase 06 — systemd-oomd

<ins>FASE 06 CONCLUÍDA E INSTALADA COM SUCESSO</ins>

O script `06_oomd_tuning.sh` foi revisado várias vezes durante os testes. A versão final instalada inclui três drop-ins e manifesto `FORMAT=3`.

### 2.1 Drop-ins instalados

**A. Baseline geral das slices do gerenciador do usuário**

Caminho:

```text
~/.config/systemd/user/slice.d/20-desktop-oomd-baseline.conf
```

Conteúdo efetivo:

```ini
[Slice]
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
```

Neutraliza os padrões gerados pelo CachyOS (`kill`) para as slices no gerenciador do usuário. Não altera arquivos vendor nem o gerenciador do sistema.

**B. Monitor agregado da árvore de aplicativos**

Caminho:

```text
~/.config/systemd/user/app.slice.d/30-desktop-oomd-monitor.conf
```

Conteúdo efetivo:

```ini
[Slice]
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=kill
ManagedOOMMemoryPressureLimit=60%
ManagedOOMMemoryPressureDurationSec=10s
```

`app.slice` é o único monitor de pressão de memória dentro da árvore do gerenciador do usuário. O limite de 60% por 10 segundos foi adotado para reproduzir a intenção da melhoria do Omarchy registrada em LOG/003, sem alterar a duração global do OOMD.

**C. Baseline genérico para scopes de aplicativos**

Caminho:

```text
~/.config/systemd/user/app-.scope.d/10-desktop-oomd-defaults.conf
```

Conteúdo efetivo:

```ini
[Scope]
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
```

Desativa o monitoramento individual dos scopes `app-*.scope`, mantendo-os elegíveis como vítimas do monitor agregado `app.slice`.

### 2.2 Verificação real após instalação

A tentativa bem-sucedida ocorreu em 2026-12-09 às 02:02:25–02:02:26. O script terminou com `SUCCESS`, sem rollback.

Resultados confirmados:

- Ancestrais do gerenciador do sistema: `-.slice`, `user.slice`, `user-1000.slice` e `user@1000.service` permanecem `ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=auto`.
- Raiz do gerenciador do usuário: `-.slice` efetiva em `auto/auto`.
- `app.slice`: `ManagedOOMSwap=auto`, `ManagedOOMMemoryPressure=kill`, limite 60%, duração 10s.
- Slices descendentes verificadas (`app-graphical.slice`, `session.slice`, `session-graphical.slice`, slices D-Bus, `background.slice`, etc.) ficaram em `auto/auto`.
- Os quatro scopes `app-*.scope` carregados na verificação estavam em `ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=auto` (incluindo Vivaldi, Kando, Chromium e Dolphin naquela amostra).
- Verificador do `oomctl`: `memory monitors=1; swap monitors=0` na árvore do UID 1000.
- O único caminho de monitoramento de pressão do UID 1000 foi:

```text
/user.slice/user-1000.slice/user@1000.service/app.slice
```

- `oomctl` continuou mostrando `/system.slice` e cgroups do UID 942. Eles pertencem a outras árvores e não foram modificados.
- Não foram alterados `MemoryLow`, CPUWeight, IOWeight, configuração global `/etc/systemd/oomd.conf`, unidades do gerenciador do sistema ou arquivos vendor.

A saída final do script confirmou:

```text
SUCCESS: system-manager ancestors remain auto/auto;
app.slice is the sole user-app memory-pressure monitor;
app-*.scope units are auto/auto.
```

**Estado atual:** a política OOMD da fase 06 está instalada. Não repetir a instalação sem necessidade. Para verificar o estado atual em novo chat, usar:

```bash
bash 06_oomd_tuning.sh --status
```

Sempre incluir `--no-pager` nos comandos `systemctl`, tanto system quanto user manager.

### 2.3 Histórico dos problemas encontrados e resolvidos

Durante a revisão do script ocorreram falhas no próprio verificador, não na intenção da política:

- consulta errada da duração: a propriedade exposta por `systemctl show` é `ManagedOOMMemoryPressureDurationUSec`, cuja saída apareceu como `10s`; a configuração no drop-in continua usando `ManagedOOMMemoryPressureDurationSec=10s`;
- consultas de `-.slice` com o delimitador `--` na posição incorreta;
- verificador do `oomctl` inicialmente rejeitava scopes transitórios que estavam registrados individualmente.

Essas falhas provocaram rollbacks seguros em tentativas anteriores. A versão final corrigiu esses pontos, incluiu o baseline de scopes e passou pela instalação real.

### 2.4 Duração global

A saída do `oomctl` continuou mostrando `Default Memory Pressure Duration: 30s`. Isso é esperado: a duração global não foi alterada. `app.slice` possui o override local de 10s. `/system.slice` e outros ramos preservados continuam sujeitos aos seus próprios valores.

---

## 3. Evidências dos drop-ins genéricos de serviços e scopes

O projeto validou a capacidade de aplicar drop-ins a unidades transitórias criadas pelos mecanismos de lançamento.

### 3.1 `.service`

- O KIO/Dolphin cria serviços transitórios como `app-qimgv@<UUID>.service`, originalmente em `app.slice`.
- Um drop-in de template `app-qimgv@.service.d/` foi comprovadamente aplicado a uma nova instância e alterou propriedades como `Slice=app-graphical.slice` e `ManagedOOMPreference=none`.
- Um teste de prefixo genérico `app-.service.d/` produziu a descrição de teste, `DropInPaths` e propriedades esperadas na saída consultada. Porém, uma inspeção posterior de PID/cgroup encontrou um caminho terminado em `/`, e a extração do nome da unidade retornou string vazia. Portanto, o vínculo PID→unidade naquela consulta específica não foi totalmente comprovado. Revalidar a associação com um parser correto do cgroup, se necessário, antes de depender exclusivamente do prefixo genérico para todos os serviços.

### 3.2 `.scope`

- Foi comprovado no sistema real que Ghostty iniciado pelo Rofi cria uma superfície em `app-ghostty-surface-transient-<PID>.scope`.
- O drop-in experimental `app-.scope.d/10-scope-prefix-probe.conf` foi aplicado a uma nova unidade transitória. A saída mostrou:
  - `Description=GENERIC APP SCOPE PREFIX DROP-IN TEST`;
  - `DropInPaths=/home/rhd/.config/systemd/user/app-.scope.d/10-scope-prefix-probe.conf`;
  - `ManagedOOMSwap=auto`;
  - `ManagedOOMMemoryPressure=auto`.
- Ghostty iniciado pelo Hyprland produziu uma unidade diferente, `app-Hyprland-ghostty@<UUID>.service`; o teste de scope falhou nesse processo apenas porque ele estava em um `.service`, não em `.scope`.
- O drop-in de teste de scope foi removido antes da instalação final da fase 06. O script instalou o drop-in permanente `app-.scope.d/10-desktop-oomd-defaults.conf`.

**Implicação:** o mesmo aplicativo pode precisar de múltiplas associações no catálogo, uma para cada unidade/família criada pelos diferentes launchers.

---

## 4. Estado das etapas anteriores

| Etapa | Arquivo | Estado registrado |
|---|---|---|
| 01 | `01_session_slice.sh` | Executada. Drop-in de `session.slice`: `MemorySwapMax=0`, `CPUWeight=500`. |
| 02 | `02_session_memory_low.sh` | Executada. `MemoryLow=768M` aplicado na hierarquia da sessão conforme LOGs anteriores. |
| 03 | `dangerous/03_btrfs_swapfile.sh` | Isolada em `dangerous/`; não executar automaticamente. Swapfile permanece adiado. |
| 04 | `04_zram_memory_tuning.sh` | Configuração persistente de zram: máximo 8 GiB, `lzo-rle`, prioridade 100, `discard=pages`; confirmada após reboot. |
| 05 | `05_memory_sysctl.sh` | Configuração persistente de sysctl/Udev instalada e validada após reboot. |
| 06 | `06_oomd_tuning.sh` | **Concluída e instalada**, conforme seção 2. |
| 07 | `07_app_interactive_slice.sh` | **Ainda não implementada. Próxima etapa.** |
| 08 | `08_app_policy.py` | Ferramenta Python/catalogo desenvolvida antecipadamente; a instalação das políticas deve respeitar a dependência da etapa 07. |
| 09 | (a definir) | Migração/gerenciamento das unidades `.scope`, em especial o Kando, pela política central. |
| 10 | (a definir) | Validação e integração final dos launchers/mecanismos de lançamento. |
| 12 | `12_configurar-kando-session-slice.sh` | Script legado ainda presente; sua política está desatualizada em relação ao destino definitivo do Kando. Revisar antes de reexecutar. |

### 4.1 Memória e sysctl registrados

Valores efetivos após as etapas anteriores, conforme registros do projeto:

```text
vm.swappiness=1
vm.page-cluster=0
vm.watermark_boost_factor=0
vm.watermark_scale_factor=125
vm.dirty_background_bytes=67108864  (64 MiB)
vm.dirty_bytes=268435456            (256 MiB)
vm.dirty_writeback_centisecs=1500
vm.vfs_cache_pressure=50
```

Zram: até 8 GiB, algoritmo `lzo-rle`, prioridade 100. O dispositivo swapfile Btrfs continua uma operação manual separada.

---

## 5. Fase 07 — próxima implementação

`07_app_interactive_slice.sh` ainda não existe e deve ser a próxima etapa de implementação.

Responsabilidades previstas nos LOGs 004/005:

1. Criar `app-interactive.slice` como filha de `app.slice`.
2. Definir prioridades relativas de CPU, memória e I/O, sem alterar a política OOMD já concluída na fase 06.
3. Preservar a capacidade de o OOMD de `app.slice` tratar os descendentes.
4. Definir `ManagedOOMPreference=avoid` na slice, se adequado, lembrando que `avoid` não é recursivo e deverá ser configurado nas unidades efetivas de cada aplicação prioritária quando aplicável.
5. Validar controladores disponíveis e eficácia do IOWeight/IO controller. Diagnóstico anterior: NVMe `nvme0n1` com scheduler `kyber`; `io.cost.qos` e `io.cost.model` estavam vazios. Não presumir que peso de I/O produzirá efeito sem verificar o controlador/driver.
6. Tornar o script idempotente, transacional, com pré-validação, backup/manifesto, dry-run, verificação efetiva e rollback.

Não alterar a fase 06 para adicionar prioridades CPU/memória/I/O: essas configurações pertencem à fase 07.

---

## 6. Fase 08 — catálogo central e drop-ins de aplicações

O catálogo está em:

```text
data/app-policy.toml
```

O programa de gerenciamento foi renomeado pelo usuário para:

```text
08_app_policy.py
```

Ele foi concebido para concentrar CRUD do catálogo, validação, sincronização de drop-ins, manifesto, status e rollback. O script deve ser mantido como uma etapa manual e não executado automaticamente pelo `setup.sh`.

### 6.1 Estado/decisões

- TOML é a fonte da verdade.
- Os launchers mantêm seus mecanismos nativos de lançamento.
- O gerador deve criar regras genéricas sempre que possível (`app-.service.d` e `app-.scope.d`) e exceções específicas usando precedência/nomes de unidade do systemd.
- Drop-ins de tipos diferentes (`.service` e `.scope`) precisam ser tratados separadamente.
- Um aplicativo pode mapear para vários templates/unidades por usar mecanismos diferentes de lançamento.
- O gerador não pode sobrescrever arquivos manuais ou pertencentes a outro componente. Deve ter manifesto próprio, hashes, dry-run, validação de conflitos, transação e rollback.
- O gerador de políticas depende das slices de destino já existirem; portanto, executar/instalar a política depois da fase 07.

### 6.2 Estado do CLI e pasta `tools/`

`tools/app-catalog.sh` foi identificado como wrapper do Python, sem lógica exclusiva. A decisão foi concentrar a interface no `08_app_policy.py` e eliminar o wrapper/pasta `tools/` depois de atualizar as referências. Confirmar o estado efetivo no checkout do usuário; não assumir que o wrapper foi removido ou que todos os aliases foram incorporados.

Os comandos Python inicialmente existentes incluíam `list`, `groups`, `validate`, `units`, `add`, `remove`, `set-group`, `rename`, `add-unit`, `remove-unit` e `sync` (`--dry-run`, `--install`, `--status`, `--rollback`). O wrapper oferecia aliases como `move`, `add-service`, `add-scope`, `remove-service` e `remove-scope`; confirmar se esses aliases foram integrados ao `08_app_policy.py` antes de remover `tools/`.

### 6.3 Aplicações a mapear

A intenção atual das categorias é:

- `session_graphical`: Noctalia, Quickshell;
- `interactive`: Rofi, Kando, Kitty, Ghostty, Dolphin; futuras aplicações como Files/Nautilus podem ser adicionadas pelo catálogo;
- `graphical`: Firefox, Vivaldi, Qimgv e demais aplicações comuns.

Não inventar nomes de unidades. Identificar cada `.service`/`.scope` realmente criado e associá-lo ao aplicativo no catálogo. Ghostty, por exemplo, já foi observado por dois mecanismos distintos:

```text
app-ghostty-surface-transient-<PID>.scope        # Ghostty iniciado pelo Rofi
app-Hyprland-ghostty@<UUID>.service              # Ghostty iniciado pelo Hyprland
```

KIO já produziu `app-qimgv@<UUID>.service`. Dolphin foi observado em scopes transitórios como `app-org.kde.dolphin-<PID>.scope` em um dos diagnósticos.

Ainda confirmar/atualizar os templates e nomes exatos de Rofi, Dolphin, Ghostty e outros aplicativos nos fluxos atuais. Não substituir mecanismos de lançamento por `runapp --slice`; a classificação é responsabilidade dos drop-ins systemd.

---

## 7. Kando e script 12 — cuidado com legado

O script `12_configurar-kando-session-slice.sh` instalou:

```text
~/.config/systemd/user/app-menu.kando.Kando-.scope.d/20-session-graphical.conf
```

com:

```ini
[Scope]
Slice=session-graphical.slice
```

Esse é um mapeamento legado. A arquitetura final pretende que Kando, como aplicativo interativo/launcher, fique em `app-interactive.slice`; seus aplicativos filhos devem continuar em suas próprias unidades e ser classificados pelo systemd, não herdar a proteção do Kando.

**Não executar novamente o script 12 no estado atual sem revisar.** Na fase 09, migrar o drop-in e tratar tanto o scope Electron quanto o serviço auxiliar Kando. O drop-in genérico de scopes da fase 06 já neutraliza monitoramento individual de OOM para o scope, mas não muda seu `Slice=`.

---

## 8. Runner `setup.sh`

O `setup.sh` permanece em Bash porque é chamado por `bash` no autostart do Hyprland; não há necessidade de migrá-lo para Python.

A versão atualizada foi desenhada para:

- descobrir `.sh` e `.py` no primeiro nível de `setup/` e ordená-los em conjunto;
- executar `.sh` por Bash e `.py` por Python 3;
- reconhecer o marcador `# setup-runner: manual` em ambos os tipos;
- não executar etapas manuais nem registrar hash de conclusão para elas;
- preservar compatibilidade com controle por `machine-id`, hashes e migração do formato anterior;
- excluir subdiretórios como `dangerous/`, `data/`, `LOG/` e `tools/` da execução automática.

Confirmar se a cópia do `setup.sh` no checkout é a versão atualizada mais recente. Arquivos manuais atuais: pelo menos `06_oomd_tuning.sh` e `08_app_policy.py` devem continuar marcados como manuais.

---

## 9. Estrutura do projeto registrada pelo usuário

A estrutura compartilhada pelo usuário foi:

```text
setup/
├── dangerous/
│   └── 03_btrfs_swapfile.sh
├── data/
│   └── app-policy.toml
├── LOG/
│   ├── 001_Especificacao_port_Omarchy_4.6_CachyOS_Hyprland.md
│   ├── 002_proximos_passos_projeto_omarchy_cachyos.md
│   ├── 003_ultimos_prompts.txt
│   ├── 004_proximos_passos.txt
│   ├── 005_systemd_drop_in.txt
│   ├── 006_oomd_tunning.txt
│   └── 007_catalogo_central_dropins.txt
├── 01_session_slice.sh
├── 02_session_memory_low.sh
├── 04_zram_memory_tuning.sh
├── 05_memory_sysctl.sh
├── 06_oomd_tuning.sh
├── 08_app_policy.py
├── 12_configurar-kando-session-slice.sh
└── setup.sh
```

O arquivo 009 e este 011 devem ser acrescentados ao diretório `LOG/`. O arquivo 010 já foi produzido para registrar o experimento de scopes genéricos. A pasta `tools/` é candidata a remoção após conferência das referências e integração dos aliases.

---

## 10. Instruções importantes para continuar no próximo chat

1. **Não reabrir a investigação nem reinstalar a fase 06 sem motivo.** Ela foi instalada com sucesso e `oomctl` confirmou a topologia desejada.
2. Começar verificando o estado persistente, se necessário:

```bash
bash 06_oomd_tuning.sh --status
```

3. Próxima etapa de desenvolvimento é **07_app_interactive_slice.sh**. Não inverter a ordem de instalação: 07 cria/configura a slice; 08 gera/instala políticas de aplicações que apontam para ela.
4. Preservar a decisão: launchers continuam usando seus mecanismos próprios; o systemd drop-in classifica unidades criadas por eles.
5. Não mover Kando para `app-interactive.slice` por `runapp --slice`; migrar seu drop-in legado na etapa 09.
6. Antes de apagar `tools/`, conferir referências e integrar os aliases do wrapper ao `08_app_policy.py` se ainda faltarem.
7. Identificar unidades reais dos aplicativos pelos processos/cgroups ativos; não adivinhar nomes de templates.
8. Sempre fornecer comandos `systemctl` com `--no-pager` (incluindo `systemctl --user --no-pager`).
9. Não executar `dangerous/03_btrfs_swapfile.sh` automaticamente.
10. Manter scripts idempotentes, transacionais, com dry-run, validação efetiva, logs e rollback. Preservar arquivos manuais/vendor desconhecidos.

### Primeiro objetivo do próximo chat

Projetar e implementar `07_app_interactive_slice.sh`, com base no LOG/004–005 e no estado atual da fase 06. Antes de escrever o script, conferir os controladores cgroup realmente disponíveis e os valores atualmente efetivos nas slices existentes. Não alterar a fase 06 já concluída.

---

**Fim do registro 011 — fase 06 instalada; próxima etapa: fase 07.**
