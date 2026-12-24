# Estado consolidado do projeto setup

**Referência:** 24/12/2026 (America/Sao_Paulo). **Branch:** `main`. **HEAD-base:** `199656621c7b1ecdf4d2f5d6f4efb09165f73952`. **Projeto:** `setup/` (symlink `PROJETO`).

> Este é a consolidação-base do ciclo atual de compactação. Incorpora os registros antigos 001–082, removendo repetições de handoffs, CIs e tentativas intermediárias superadas. Após esta consolidação, novas etapas materiais voltam a gerar registros incrementais 002, 003 etc. Os fatos, decisões de segurança, evidências, limitações e pendências necessários à continuidade permanecem aqui. Commits/diffs antigos continuam no histórico Git; relatórios em `log/` permanecem separados e intactos.

## 1. Autoridade e retomada

O `README.md` da raiz é o protocolo obrigatório e deve ser lido a cada etapa. A SPEC define o contrato normativo; `data/app-policy.toml` é a fonte da verdade do mapeamento de aplicações; o código em `src/`, `src/setup_core/`, `tests/` e `tools/` revela o comportamento implementado; este arquivo é o estado operacional condensado; `log/migration/` e `log/info/` guardam evidências datadas, não especificações.

Leia integralmente este arquivo, a SPEC e os READMEs antes de retomar; leia também todos os registros incrementais 002+ presentes, em ordem numérica. Este 001 é a consolidação-base, não o único arquivo permanente. Cada etapa material posterior gera o próximo registro incremental sem sobrescrever os anteriores. Quando o conjunto crescer ou acumular redundância, faça nova compactação: incorpore no 001 as informações ainda relevantes e remova da árvore corrente os incrementais absorvidos. A sequência recomeça em 002; o Git preserva o histórico granular. Não reescreva relatórios de log.

## 2. Objetivo e arquitetura

O projeto adapta ao CachyOS + Hyprland/UWSM uma política inspirada no Omarchy 4.6. O objetivo é preservar responsividade durante contenção de CPU/memória/I/O, proteger a infraestrutura essencial, priorizar relativamente aplicações interativas e deixar apps comuns elegíveis ao systemd-oomd sob pressão real.

A política organiza processos em cgroups v2 e slices systemd. O mapeamento é centralizado em `data/app-policy.toml`; não duplicar classificadores em Lua, launchers ou aplicações. Launchers devem manter seus mecanismos nativos; o projeto classifica unidades que eles realmente criam.

A instalação foi migrada gradualmente para Python e biblioteca padrão. `src/setup_core/` contém CLI, subprocessos, filesystem, locks, manifestos, systemd, privilégios e transações. `src/setup.py` tem registry allowlisted de fases Python, dependências, fingerprints e confirmação individual por etapa. Exige execução manual em TTY; não possui `--auto-install` nem rollback global. Não colocá-lo em autostart.

## 3. Política aprovada e preservada

| Unidade | MemoryLow | Outras propriedades | Papel |
|---|---:|---|---|
| `user.slice` | 4 GiB | — | ancestral |
| `user-<UID>.slice` | 4 GiB | — | ancestral |
| `user@<UID>.service` | 4 GiB | — | user manager |
| `session.slice` | 1 GiB | `MemorySwapMax=0`, `CPUWeight=500` | sessão essencial |
| `session-graphical.slice` | 1 GiB | — | shell gráfico |
| `app.slice` | 2 GiB | monitor OOMD agregado | pai dos apps |
| `app-graphical.slice` | 1 GiB | — | apps comuns |
| `app-interactive.slice` | 1 GiB | `CPUWeight=300`, `IOWeight=300` | apps prioritários |

MemoryLow é proteção best-effort hierárquica, não reserva rígida nem limite. Não somar budgets pai/filho. Pesos de CPU/I/O são relativos entre irmãos sob contenção, não quotas.

OOMD: `app.slice` é o único monitor de pressão no ramo user; `ManagedOOMMemoryPressure=kill`, limite 60%, duração 10 s e swap `auto`. Demais slices/scopes ficam `auto/auto`; não criar monitores concorrentes. Interativos usam `ManagedOOMPreference=avoid` (não é imunidade); comuns usam `none`; Noctalia/Quickshell ficam fora de `app.slice`.

Políticas persistentes aprovadas:
- ZRAM: `min(ram / 2, 8192)` MiB, `lzo-rle`, prioridade 100, `discard=pages`; não reiniciar o zram ativo durante sessão.
- Sysctl/Udev: `vm.swappiness=1`, `vm.page-cluster=0`, `vm.watermark_boost_factor=0`, `vm.watermark_scale_factor=125`, `vm.dirty_background_bytes=67108864`, `vm.dirty_bytes=268435456`, `vm.dirty_writeback_centisecs=1500`.
- Fase 03 (swapfile Btrfs) permanece em `src/dangerous/`, manual e fora do runner.

Não reinstalar fases nem alterar valores como parte de migração/refatoração de código.

## 4. Fases e transações

| Fase | Código/estado |
|---|---|
| 01 | `src/01_session_slice.py`, Python, validada |
| 02 | `src/02_session_memory_low.py` + helper root estreito, Python, validada |
| 03 | `src/dangerous/03_btrfs_swapfile.sh`, manual/perigosa |
| 04 | `src/04_zram_memory_tuning.py` + helper, Python, validada |
| 05 | `src/05_memory_sysctl.py` + helper, Python, validada |
| 06 | `src/06_oomd_tuning.py`, Python, validada |
| 07 | `src/07_app_memory_slices.py`, Python, validada |
| 08 | `src/08_app_policy.py`, CLI Python especializado |
| 09 | sync do catálogo/scope pela fase 08, concluída no host |
| 10 | integração/validação de launchers, ainda não especificada/concluída |

Entradas Bash de instalação antigas e `setup.sh` são stubs fail-closed, não instaladores; ferramentas Bash soltas não pertencem ao registry.

Fases 01/02/04/05/06/07 usam transações com snapshots, manifestos/journals, locks, escrita atômica, validação e rollback limitado à identidade/estado que o componente prova possuir. Fase 07 usa `IdentityFileTransaction` (CREATE/KEEP).

Fase 08 usa `IdentityMutationTransaction` identity-v3 para CREATE/KEEP/UPDATE/REMOVE, operações fd-relative/no-follow, identidade device/inode, staging, journal, rotação de gerações, recovery e rollback vinculados à identidade. O manifesto e drop-ins são geridos transacionalmente. O estado legado content-only não foi adotado automaticamente por igualdade de conteúdo: a reancoragem exigiu operação interativa e confirmação literal `REANCORAR FASE08 LEGADO`, pois o journal legado não preservava inode. A migração foi concluída: manifesto IDENTITY_V3, journal COMMITTED, journal legado ausente e `sync --status`/`sync --dry-run` PASS (relatório 017).

**Não executar** `sync --install`, `sync --migrate-legacy`, `sync --rollback`, recovery, `--install` ou `--rollback` como testes. Não adotar/reconstruir estado legado por tentativa e erro. Mudanças futuras no catálogo exigem evidência, revisão de plano, CI e handoff próprio se houver ação host.

## 5. Catálogo atual

TOML versão 1, 11 aplicações, três grupos:

| Aplicativo | Grupo | Unidades explícitas |
|---|---|---|
| Chromium | graphical | `app-org.chromium.Chromium-.scope` |
| Dolphin | interactive | `app-Hyprland-dolphin@.service`; `app-org.kde.dolphin-.scope` |
| Firefox | graphical | `app-*.service` padrão; scope específico não observado |
| Ghostty | interactive | `app-Hyprland-ghostty@.service`; scope específico não observado |
| Kando | interactive | `app-Hyprland-kando@.service`; `app-menu.kando.Kando-.scope` |
| Kitty | interactive | `app-Hyprland-kitty@.service`; `kitty-.scope` |
| Noctalia | session_graphical | `app-Hyprland-noctalia@.service` |
| Qimgv | graphical | `app-qimgv@.service` |
| Quickshell | session_graphical | `app-Hyprland-qs@.service` |
| Rofi | interactive | `app-Hyprland-rofi@.service` |
| Vivaldi | graphical | `app-com.vivaldi.Vivaldi-.scope`; serviço via regra padrão |

`graphical`→`app-graphical.slice`/OOM none; `interactive`→`app-interactive.slice`/OOM avoid; `session_graphical`→`session-graphical.slice`/OOM none. Os quatro scopes adicionados com evidência foram Dolphin, Kitty, Vivaldi e variante observada de Chromium; Kando já tinha regra explícita.

Preflight fase 09: 4 CREATE / 9 KEEP / 1 UPDATE de manifesto / 0 REMOVE. Instalação host única e controlada: exit code 0, daemon-reload, journal COMMITTED e 13 drop-ins EXACT (relatório 019). Não adicionar regras para zerar contadores agregados.

## 6. Linha do tempo condensada dos registros antigos 001–082

### Fundação e migração (20–21/12)
- Estabelecida arquitetura de cgroups v2, slices, MemoryLow e OOMD.
- Criada `setup_core/`; fases 01, 02, 04, 05, 06 e 07 migradas gradualmente para Python, preservando política ativa. Helpers privilegiados usam destinos/operações fixos.
- Fase 02 coordena journals separados system/user; falhas parciais exigem rollback/recovery coordenado.
- Fase 08 levou à necessidade de identidade device/inode (não apenas hash/conteúdo), primitivas fd-relative/no-follow, transação identity-v3 e reancoragem KEEP recuperável. Testes de falha cobrem objetos com bytes iguais e inode diferente e interrupções em rollback/recovery.

### Catálogo e unidades (22–23/12)
- Coletor 012 observou scopes/serviços allowlisted e variantes por códigos fixos, sem preservar identidades dinâmicas. Snapshots mudaram ao longo do tempo: quatro scopes não classificados numa coleta, dois em outra.
- Matcher real comprovou quatro famílias de scopes (Dolphin, Kitty, Vivaldi, Chromium). Não generalizar por semelhança de prefixos.
- Preflight 014 e instalador 015 foram protegidos por gate de catálogo, manifesto/journal, conexão do user manager, TTY e snapshot. Um handoff antigo falhou antes de install por TypeError no gate; regressão garante que gate BLOCKED nunca chama instalação. A instalação posterior teve uma única chamada, 13 drop-ins EXACT e journal COMMITTED.

### Runtime e I/O (23–24/12)
- Coletor 016 cresceu para ler systemd, cgroup v2, OOMD, PSI, memory.events.low, reclaim/refault e contadores CPU/I/O. Estados por métrica: PASS/MISSING/UNAVAILABLE/INVALID/UNSAFE/OTHER. Janela ampliada a 60 s.
- Relatório runtime de 23/12: 18 unidades, memory.current/cpu.stat PASS 18/18; io.stat MISSING 18/18. Não significa ausência de I/O. Políticas/slices/OOMD alinhados, sem OOM.
- Coletor 017: controlador io disponível em ancestrais, mas sem propagação para filhos de `session.slice`, `app-graphical.slice` e `app-interactive.slice`. Não alterar manualmente `subtree_control`.
- Coletor 018: leitura de mountinfo, sysfs, Btrfs e `/proc/filesystems` (inclui nodev), exigindo topologia completa. Coletas iniciais UNKNOWN por backing não resolvido; a final reportou COMPLETE, um dispositivo e BFQ/IOCost AVAILABLE_INACTIVE. Não é SUPPORTED nem enforcement.
- Accounting (`IOAccounting`/`io.stat`) é distinto de enforcement (`IOWeight` aplicado por BFQ/IOCost ativo). `IOAccounting` não foi habilitado: propagação pode atingir toda a árvore do user manager e overhead não foi medido. Não ativar scheduler/IOCost/accounting sem projeto e autorização próprios.

### Dolphin/KIO e deltas por unidade (24/12)
- Coletor 019 observa `dolphin` e `kioworker` via `/proc`, allowlist, 60 s e saída agregada sem PID/PPID, nomes, paths, argv ou ambiente.
- Relatório 023: Dolphin 1 processo em 61/61 amostras; cinco workers externos em 305 observações. Ambos em `app-interactive.slice` e padrões já cadastrados. Dolphin: 7.875.588.096 bytes lidos e 7.867.625.472 escritos; workers externos: zero nos contadores de bytes de armazenamento. PPID direto 0/305 não prova ausência de relação funcional; contadores pai/filho podem se sobrepor. KIO local `file://` pode executar dentro de Dolphin; auditoria não identifica a operação nem prova enforcement de IOWeight.
- Coletor 016 passou a fazer duas varreduras allowlisted. Deltas só pareiam mesma unidade interna, `ControlGroup` e `InvocationID`; novas, encerradas, recriadas, grupo alterado ou identidade não verificada ficam em buckets separados. Ausência/reset nunca é zero.
- Último relatório 020: janela 60.011 ms; envelope de varreduras 60.262 ms; scans baseline/final e `unit_metric_interval_state` PASS. Quatro scopes + doze services pareadas (16/16), zero entradas/saídas/recriações/grupo alterado/identidade não verificada/resets. memory.current e CPU usage 16/16; io.stat PASS 4/16 e MISSING 12/16; throttling CPU disponível 4/16 e indisponível 12/16. Não inferir zero de indisponibilidade.
- Resultado global PASS; OOMD EXPECTED, um monitor de memória, nenhum swap monitor, sem OOM/oom_kill. memory.events.low e reclaim/refault avançaram; isso é observação, não benchmark nem prova de perda de responsividade. Quatro scopes não classificados no snapshot, sem identidade.

## 7. Evidências host e limites

| Evidência | Resultado | Limite |
|---|---|---|
| Fase 08 / estado privado | manutenção restrita do modo 0700; estado privado preservado; status/dry-run PASS | não é reinstalação |
| Transição identity-v3 | manifesto identity-v3, journal COMMITTED, legado ausente | conteúdo legado não prova identidade histórica |
| Fase 09 | 13 drop-ins EXACT; daemon-reload confirmado | não repetir install/rollback como teste |
| Runtime 60 s | propriedades/slices alinhadas; OOMD EXPECTED; reclaim/refault | observação, não benchmark |
| Capacidade I/O | topologia COMPLETE; BFQ/IOCost AVAILABLE_INACTIVE | sem controle proporcional ativo no dispositivo de referência |
| Dolphin/KIO | processo e workers em unidades/cgroup interativos catalogados | não identifica operação nem prova enforcement |
| Deltas por unidade | memória/CPU 16/16; I/O 4/16 | MISSING não equivale a zero nem ausência de I/O |

Relatórios preservados em `log/info/`:
- `019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt`.
- `020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt` (60,014 ms; 18 unidades; io.stat MISSING 18/18).
- `022_capacidade_controle_io_20261223T195905_484795Z.txt` (COMPLETE / AVAILABLE_INACTIVE).
- `023_auditar_kio_dolphin_20261224T221033_089592Z.txt`.
- `020_auditar_runtime_politica_apps_20261224T223252_443310Z.txt` (deltas por unidade).

Coletores 012–019: 012 snapshot de scopes; 014 preflight; 015 instalador único e condicionado fase 09; 016 auditoria runtime; 017 propagação IO; 018 capacidade por dispositivo; 019 Dolphin/KIO. PASS estrutural não significa todos contadores disponíveis nem enforcement.

## 8. Segurança e restrições

- Não sobrescrever arquivos desconhecidos, vendor-owned ou alterados externamente. Não adotar arquivos legados por igualdade de conteúdo sem identidade comprovada.
- Subprocessos Python usam argv, `shell=False`, timeout, ambiente mínimo e stdin fechado para leituras/modos não interativos. Não registrar `show-environment`, ambiente completo, paths privados, nomes/IDs dinâmicos, PIDs, argv, processos, conteúdo bruto ou identificadores de máquina.
- Coletores host são read-only quanto à configuração: usuário normal, sem sudo/Polkit/install/rollback/recovery/daemon-reload/start/stop/restart/set-property.
- Relatórios sanitizados ficam em `log/info/`; relatórios de migração em `log/migration/`. Não editar ou sobrescrever relatórios antigos; novas coletas recebem timestamp.
- MemoryLow não é limite rígido; OOM avoid não é imunidade; não somar pais/filhos.
- `IOWeight=300` permanece intenção portátil. Não trocar scheduler, ativar BFQ/IOCost ou habilitar IOAccounting sem estudo, evidência e autorização.
- Não criar carga artificial ou iniciar transferências/apps apenas para telemetria. 60 s não prova desempenho sustentado.
- Autostart externo Hyprland não foi verificado por este repositório; não declarar removido nem editar sem inspeção/autorização.
- Fase 03 não entra no runner. Runner não deve ir para autostart.

### NEXT.sh e commits

Agora não há comando host pendente: `NEXT.sh` deve permanecer ausente. Se etapa futura exigir ação host, preparar primeiro código/testes/docs; criar coletor sanitizado; publicar `NEXT.sh` no último commit antes de solicitar a execução; não fazer commits enquanto aguarda relatório. Sem ação host, remover `NEXT.sh` antes do commit.

Todos os commits em `main`. Escritas GitHub por volta do segundo zero de cada minuto de America/Sao_Paulo, sincronizadas com o pull do usuário por volta do segundo 30. Verificar HEAD e usar lease/expected SHA.

## 9. Pendências e próximo trabalho

1. **Próximo passo recomendado — avaliação prática de responsividade:** desenhar observação longa, representativa e não artificial de PSI CPU/memória, memory.events, reclaim/refault e swap; correlacionar com unidades/cgroups e experiência de responsividade durante uso simultâneo de apps comuns/interativos. Diferenciar snapshots e contadores; memory.current inclui cache e não é heap.
2. **Scopes sem identidade:** quatro no último snapshot; manter sem atribuição e sem padrões genéricos até existir fonte sanitizada estável.
3. **Ghostty/Firefox:** observar unidades/scopes pelos caminhos reais de lançamento; só adicionar regra se padrão for comprovado.
4. **IOAccounting:** avaliar alcance implícito e overhead do user manager em etapa separada e autorizada; não habilitar agora.
5. **Fase 10 / launchers:** definir integração só a partir de lacunas demonstradas por unidade/cgroup; preservar mecanismos nativos e TOML central, sem novo instalador/classificador duplicado.

## 10. Validação e estado do repositório

A consolidação do ciclo anterior foi publicada no commit `199656621c7b1ecdf4d2f5d6f4efb09165f73952` em `main`. A CI #217 passou nos jobs Python 3.12 e 3.14, com suíte completa, `compileall` e sintaxe Bash: [execução #217](https://github.com/RedHatDarrow/lixeira/actions/runs/51684794170).

Neste baseline: `PROJETO` resolvia para `setup/`; `NEXT.sh` estava ausente; TOML versão 1; logs originais preservados. A consolidação não exigiu coleta nem alteração do host.

## 11. Ciclo periódico de compactação do histórico

- Este arquivo `001_estado_consolidado_setup.md` é a consolidação-base do ciclo atual; ele não impede a existência de registros incrementais posteriores.
- Depois da compactação, cada etapa material gera um novo arquivo `002_nome.md`, `003_nome.md` etc. Use sequência numérica crescente e preserve os registros anteriores durante o ciclo.
- Na retomada, leia o 001 e todos os incrementais 002+ existentes em ordem numérica.
- Não atualize o 001 em cada etapa. Atualize-o somente quando uma nova compactação for necessária, incorporando as informações ainda relevantes do 001 anterior e dos incrementais.
- Após verificar que decisões, evidências, limitações, riscos e pendências foram incorporados, remova da árvore atual os registros incrementais absorvidos e reinicie a numeração em 002.
- O Git preserva os documentos e versões anteriores. Relatórios em `log/` permanecem separados e imutáveis.
- Não há quantidade fixa de arquivos ou periodicidade obrigatória; compacte quando volume, extensão ou redundância prejudicar a continuidade/contexto.

**Fim do estado consolidado.**
