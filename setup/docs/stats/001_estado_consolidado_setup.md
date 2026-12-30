# Estado consolidado do projeto setup

**Atualização:** 30/12/2026 (America/Sao_Paulo)  
**Branch:** main  
**Base incorporada:** 9917ec1a2db28be3c9d825279b90fdd87125fdb9  
**SPEC vigente:** versão 3.02  
**Compactação:** consolidação anterior + 78 incrementais (002–079).

> Esta é a referência operacional para continuar o projeto. A compactação preserva as decisões, evidências, limitações, correções importantes, riscos e pendências ainda relevantes. Tentativas intermediárias superadas e repetições de CI/handoff não são reproduzidas. Os commits e arquivos antigos continuam no histórico Git. Os relatórios operacionais de log/ permanecem separados e imutáveis.

## 1. Autoridade e protocolo

O README.md da raiz do repositório é o protocolo obrigatório e deve ser lido a cada etapa. O diretório canônico é setup/ (symlink PROJETO). A SPEC.md define a especificação normativa; data/app-policy.toml é a fonte única da política de aplicações; src/, tests/, tools/ e log/ demonstram implementação, validação e evidências.

Leia a SPEC integralmente, este 001 e todos os incrementais 002+ existentes antes de retomar. Depois desta compactação, docs/stats/ contém somente este 001. Cada nova etapa material cria o próximo incremental 002, 003 etc., sem sobrescrever anteriores. Quando volume ou redundância prejudicar a continuidade, incorpore no 001 somente as informações ainda relevantes, remova da árvore corrente os incrementais absorvidos e reinicie em 002. O histórico completo dos arquivos removidos permanece no Git. Relatórios em log/ não devem ser reescritos.

Não atualize a SPEC por mera atualização do diário. Altere-a somente quando houver mudança normativa, de arquitetura, contrato ou salvaguarda.

## 2. Objetivo e arquitetura

O projeto adapta seletivamente ideias de responsividade e gerenciamento de memória do Omarchy 4.6 ao CachyOS + Hyprland/UWSM. O objetivo não é apenas reduzir RAM: é preservar responsividade sob contenção de CPU/memória, proteger a sessão essencial, priorizar relativamente aplicativos interativos e permitir que aplicações comuns sejam candidatas do systemd-oomd sob pressão real.

A organização utiliza cgroups v2 e systemd slices. A classificação é centralizada em data/app-policy.toml e deve refletir as unidades systemd realmente criadas. Launchers preservam seus mecanismos nativos; não criar classificadores paralelos por launcher, atalho ou aplicação sem lacuna comprovada.

A instalação migrou gradualmente de Bash para Python e biblioteca padrão. src/setup_core/ centraliza CLI, subprocessos, filesystem, locks, snapshots, systemd, manifestos e transações. src/setup.py possui registry allowlisted de fases Python e exige execução manual/interativa; não é autostart nem instalador unattended. Entradas Bash antigas são stubs fail-closed, não instaladores ativos.

## 3. Host e capacidade de I/O

Host investigado: CachyOS/Hyprland, AMD Cezanne/Radeon Vega, aproximadamente 58 GiB de RAM nas informações registradas, cgroups v2 e systemd user manager. A prova técnica de app-*.scope foi executada com systemd CLI 263.

Os controladores vistos incluem cpuset, cpu, io, memory e pids; os habilitados na hierarquia observada incluem cpu, memory e pids. A presença do controlador io ou de io.stat não demonstra enforcement proporcional.

O usuário confirmou que a configuração/hardware atual não oferece controle/balanceamento proporcional funcional de I/O. A inspeção anterior encontrou BFQ/IOCost AVAILABLE_INACTIVE, não ativos. Portanto:
- PSI I/O e io.stat podem continuar como observação;
- accounting, contadores e pressão PSI são distintos de controle proporcional;
- não usar IOWeight como reação à PSI elevada neste host;
- não ativar BFQ, IOCost, IOAccounting ou subtree_control manualmente;
- manter IOWeight como intenção portátil, condicional a sistemas com enforcement proporcional efetivamente disponível.

A trilha de tuning de I/O está suspensa neste host. MISSING/UNAVAILABLE nunca deve ser convertido em zero.

## 4. Política de recursos preservada

| Unidade | MemoryLow | Outras propriedades | Papel |
|---|---:|---|---|
| user.slice | 4 GiB | — | ancestral |
| user-<UID>.slice | 4 GiB | — | ancestral do usuário |
| user@<UID>.service | 4 GiB | — | user manager |
| session.slice | 1 GiB | MemorySwapMax=0; CPUWeight=500 | sessão essencial |
| session-graphical.slice | 1 GiB | — | shell gráfico |
| app.slice | 2 GiB | monitor de memória systemd-oomd | ramo dos aplicativos |
| app-graphical.slice | 1 GiB | — | aplicações comuns |
| app-interactive.slice | 1 GiB | CPUWeight=300; IOWeight=300 condicional | aplicações interativas |

MemoryLow é proteção hierárquica best-effort, não reserva rígida nem limite. Não somar budgets de pais e filhos. CPUWeight/IOWeight são pesos relativos entre irmãos, não quotas; no host atual não presumir efeito proporcional do IOWeight.

Somente app.slice monitora pressão de memória no ramo de aplicações: ManagedOOMMemoryPressure=kill, limite 60%, duração 10 s, swap auto. Não criar monitores concorrentes nem monitor de swap. Aplicações interativas usam ManagedOOMPreference=avoid; comuns usam none. avoid não é imunidade. Noctalia e Quickshell ficam em session-graphical.slice, fora do ramo app.slice monitorado.

ZRAM e sysctl das fases 04/05 permanecem sob as políticas/manifestos existentes. A configuração documentada de ZRAM usa min(ram / 2, 8192) MiB, lzo-rle, prioridade 100 e discard=pages; os valores persistentes de sysctl/Udev estão na SPEC e na fase 05. Não reiniciar, resetar, redimensionar ou desabilitar zram ativo durante diagnóstico.

## 5. Fases e implementação

| Fase | Estado |
|---|---|
| 01 | session.slice: Python, instalada/validada |
| 02 | MemoryLow dos ancestrais/sessão: Python, instalada/validada |
| 03 | swapfile Btrfs: manual/perigosa em src/dangerous/, fora do runner |
| 04 | ZRAM: Python, instalada/validada |
| 05 | sysctl/Udev: Python, instalada/validada |
| 06 | systemd-oomd: Python, instalada/validada |
| 07 | app.slice e slices descendentes: Python, instalada/validada |
| 08 | catálogo/drop-ins de aplicações, transação identity-v3 |
| 09 | defaults genéricos app-*.service e app-*.scope: instalação host concluída e auditada |
| 10 | avaliação de launchers concluída; mecanismos nativos preservados, sem classificador duplicado |

As fases transacionais usam manifestos, snapshots, locks, staging, validação e rollback limitado à identidade/estado comprovado. A fase 08 usa IdentityMutationTransaction identity-v3, operações fd-relative/no-follow e identidade device/inode para CREATE/KEEP/UPDATE/REMOVE, journal, recovery e rollback. O manifesto atual é identity-v3 e o journal está COMMITTED. Não adotar estado legado por igualdade de conteúdo; bytes iguais não provam identidade.

Não executar sync --install, sync --rollback, sync --migrate-legacy, recovery ou instaladores como teste. A fase 09 já foi instalada; não repetir preflight/install nem a prova temporária mutável.

## 6. Catálogo de aplicações e regra genérica app-*

O catálogo atual é TOML versão 1, default_group=graphical, com 12 aplicações e três grupos:

| Grupo | Slice / OOM | Aplicativos |
|---|---|---|
| graphical | app-graphical.slice / none | AppManager, Chromium, Firefox, Qimgv, Vivaldi |
| interactive | app-interactive.slice / avoid | Dolphin, Ghostty, Kando, Kitty, Rofi |
| session_graphical | session-graphical.slice / none | Noctalia, Quickshell |

Os diretórios systemd app-.service.d e app-.scope.d fornecem defaults para unidades app-*.service e app-*.scope. Aplicativos comuns herdam graphical/none sem cadastro individual. Exceções específicas e unidades fora do prefixo continuam explícitas.

Scopes com política interativa específica: Dolphin (app-org.kde.dolphin-.scope), Ghostty (app-ghostty-surface-transient-.scope), Kando (app-menu.kando.Kando-.scope) e Kitty (kitty-.scope). Kitty usa prefixo próprio e não corresponde a app-*.scope. Serviços interativos de Dolphin, Ghostty, Kando, Kitty e Rofi continuam mapeados.

**Kando:** o antigo drop-in manual que apontava para session-graphical.slice foi removido pela migração identity-v3 da fase 08. Não recriá-lo. A política atual é app-interactive.slice / OOM avoid.

**AppManager:** não requer regra própria. O daemon foi identificado pela assinatura minimizada --background-update, que comprova apenas o modo de inicialização, não atividade de download/atualização. Seu scope app-* recebe o default graphical/none. Não adicionar app-com.github.AppManager- por inferência.

Desktop Plus também recebe o default por usar prefixo app-*. uruntime-FUSE do AppManager e tmux-spawn permanecem fora do prefixo e não devem ser movidos por inferência. generic_scope é fallback de política, não identidade funcional.

## 7. Fechamento da fase 09 e auditorias de scopes

A regra genérica foi instalada após prova técnica temporária e CI. O preflight 014, a transação guarded 015 e auditorias 012/013 foram concluídos. A transação terminou com exit code 0, daemon-reload confirmado, journal identity-v3 COMMITTED e 13 drop-ins EXACT; sem drop-ins ausentes/alterados e sem avisos de unidades carregadas que exigissem reinício. Nenhum aplicativo foi encerrado ou reiniciado.

A auditoria pós-instalação terminou PASS. Dois scopes foram classificados como generic_scope e alinhados em app-graphical.slice/none. scope_unclassified_total=2 refere-se a outros dois scopes sem família reconhecida, não inclui os generic_scope. Não atribuir identidade ou alterar catálogo com base nesses contadores.

A auditoria 023 correlacionou cinco candidatos: cinco consultas systemd PASS e nove associações processo/cgroup, sem falhas. Desktop Plus e o daemon AppManager (ambos prefixo app-) estavam em app-graphical.slice/none. OTHER, TMUX e runtime FUSE permaneceram nas categorias/slices observadas. Não os mover.

Relatórios principais preservados:
- log/info/018_fase09_preflight_catalogo_scopes_20261230T161929_471056Z.txt — plano CREATE=1/KEEP=12/UPDATE=1/REMOVE=2.
- log/info/019_fase09_instalacao_catalogo_scopes_20261230T161930_326339Z.txt — instalação e identidade dos drop-ins.
- log/info/013_auditar_scopes_transitorios_20261230T161930_469197Z.txt — auditoria pós-instalação.
- log/info/027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt — correlação sanitizada de processos/cgroups.

A fase 09 está encerrada. Não repetir instalação/prova. Unidades já carregadas antes de uma sincronização não são movidas retroativamente; só investigar esse aspecto se surgir evidência nova.

## 8. Outras decisões históricas que permanecem relevantes

- Coletores de runtime passaram a observar PSI CPU/memória/I/O, memory.events e memory.events.local, memory.stat (reclaim/refault), cpu.stat, io.stat e estado efetivo das unidades/slices. MISSING, UNAVAILABLE, INVALID e UNSAFE permanecem distintos de zero.
- Medições anteriores de runtime de 60 s e 5 min são observacionais, não benchmarks. Contadores de pais/filhos não podem ser somados como cargas independentes.
- A auditoria Dolphin/KIO confirmou processos nas unidades/cgroups interativos, mas não identificou a operação KIO nem provou enforcement de IOWeight. Não inferir causalidade por PPID, contadores sobrepostos ou coincidência temporal.
- Auditorias Ghostty/Firefox e avaliação de launchers verificaram unidades/scopes reais. Preservar mecanismos nativos; classificar a unidade systemd realmente criada.
- Investigação AppImage/AppManager usa classificação minimizada de origem/modo daemon. Não persistir nomes dinâmicos, PIDs, caminhos, argv, ambiente ou saída bruta.
- A prova de app-.scope exigiu preservação dos scopes ativos, identidade device/inode, parser de DropInPaths shell-quoted e tratamento de diretórios transient/cache do systemd. A prova passou antes da instalação produtiva; não reabrir essa investigação sem nova evidência.

Os relatórios completos permanecem em log/info/ e log/migration/. log/info/README.md é o índice operacional. Não copiar relatórios brutos para este 001 quando uma referência e conclusão forem suficientes.

## 9. Última observação de responsividade

O handoff 078 foi consumido. Relatório: log/info/024_observar_responsividade_20261230T172848_535206Z.txt.

O coletor read-only 020 completou 900 s, intervalo de 10 s, 91 ciclos, 546 amostras em seis grupos, zero intervalos perdidos e DURATION_REACHED. Catálogo, política, cgroups, caminhos das slices e topologia OOMD passaram antes/depois. Havia um monitor de pressão de memória e nenhum monitor de swap.

- CPU: PSI baixa ou nula na maior parte dos grupos; nenhum delta de throttling.
- Memória: PSI nula ou residual; sem incremento em memory.events low/high/max/oom/oom_kill e sem deltas relevantes de pgscan, pgsteal ou workingset_refault.
- I/O: PSI persistentemente elevada em ROOT, APP e principalmente APP_INTERACTIVE; APP_GRAPHICAL, SESSION e SESSION_GRAPHICAL baixas ou nulas.
- io.stat: MISSING em SESSION_GRAPHICAL durante toda a janela; isso não é zero.
- Percepção: nenhum marcador voluntário 0–3 foi registrado. Não é possível concluir que a interface esteve responsiva nem lenta.

APP descende de ROOT; APP_GRAPHICAL e APP_INTERACTIVE descendem de APP. Não somar deltas de pai/filho nem tratá-los como trabalhos independentes. PSI de I/O não identifica processo causador nem prova impacto percebido.

**Decisão:** não alterar MemoryLow, pesos de CPU, preferências OOMD ou política com base nessa observação. Não fazer tuning de I/O neste host sem capacidade proporcional ativa. A regra app-*.scope permanece validada.

CI do commit que registrou o relatório 024: workflow #356, execução 52812842814, sucesso nos jobs Python 3.12 e 3.14, incluindo suíte completa, compileall, validação Bash e verificações de NEXT.sh.

## 10. Salvaguardas e execução no host

- Não sobrescrever arquivos desconhecidos, vendor-owned ou alterados externamente.
- Não adotar arquivos legados sem identidade comprovada.
- Coletores são read-only: usuário normal, sem sudo/Polkit, install, rollback, recovery, daemon-reload, start/stop/restart, set-property ou alteração de controladores.
- Relatórios devem ser sanitizados; não persistir PIDs, nomes dinâmicos, caminhos privados, argv, environ, identificadores de máquina, conteúdo bruto ou credenciais.
- Ausência/reset de métrica não é zero. Não criar carga artificial ou iniciar transferências/apps apenas para telemetria.
- Fase 03 continua manual/perigosa em src/dangerous/ e fora do runner. Não colocar runner em autostart.
- Não ajustar política apenas para zerar contadores agregados.

**NEXT.sh:** está ausente e deve continuar ausente enquanto não houver ação host. Se uma etapa futura exigir coleta/ação, preparar fonte, testes e documentação primeiro; publicar NEXT.sh como último commit antes da intervenção; não fazer commits enquanto se aguarda o relatório. O script deve chamar somente a ação/coletor validado.

**Git:** usar sempre main, verificar HEAD antes de escrever e atualizar a referência condicionada ao SHA esperado. Escritas devem ocorrer perto do segundo zero do minuto local; o pull do usuário ocorre aproximadamente no segundo 30. Fazer commit de toda mudança. Sem tarefa host pendente, remover NEXT.sh antes do commit.

## 11. Próximo trabalho

**Próximo passo imediato: projetar, não executar, um ensaio controlado para validar MemoryLow e systemd-oomd sob pressão de memória.** Nenhuma carga artificial foi executada na observação anterior. Não começar por stress-ng, benchmark, instalação ou alteração de valores.

O desenho deve resolver antes de qualquer execução:

1. Separar hipóteses: proteção best-effort de MemoryLow e seleção/atuação do systemd-oomd podem exigir cenários distintos.
2. Definir arquitetura isolada para workload descartável. Não gerar pressão dentro de app.slice com aplicativos reais até provar que o OOMD não poderá selecionar um aplicativo do usuário em vez do alvo descartável.
3. Fixar teto objetivo de memória, swap, CPU, duração e processos; obter uma coleta read-only atualizada imediatamente antes do teste.
4. Definir abortos imediatos: pressão fora do limite, OOM/oom_kill fora do alvo descartável, degradação da sessão, falha de isolamento, divergência de política, interrupção ou perda de telemetria.
5. Instrumentar antes/durante/depois: memory.current, memory.low e hierarquia efetiva, memory.events e memory.events.local, PSI memory some/full, reclaim/refault de memory.stat, swap, CPU, topologia/estado OOMD, cgroup do workload e limpeza.
6. Definir PASS/FAIL/INCONCLUSIVE sem confundir MemoryLow com reserva rígida, OOMD com garantia de matar um alvo escolhido ou ausência de OOM com prova de proteção.
7. Provar encerramento e remoção de todos os processos/scopes/artefatos temporários sem tocar em unidades/arquivos preexistentes.

Revisar o desenho contra SPEC, fases 02/06/07, transações e testes. Primeiro implementar testes/validações automatizadas; só publicar NEXT.sh depois de desenho seguro e CI aprovada. Não executar carga até a revisão terminar.

Não alterar agora MemoryLow ou OOMD. Não retomar tuning de I/O. Não criar exceção AppManager nem reabrir a fase app-*.scope.

## 12. Registro da compactação

Esta revisão incorpora a consolidação-base anterior e os 78 incrementais 002–079. Foram preservados o protocolo de compactação formalizado em 002; arquitetura e política vigentes; migração Python e identity-v3; auditorias de unidades/scopes e integração com launchers; separação entre fallback de política e identidade; provas/instalação genérica app-*.scope; limitações de I/O; relatório 024; decisão de não alterar política; e plano de concepção do ensaio MemoryLow/OOMD.

A compactação não alterou código, catálogo, política do host ou SPEC normativa. NEXT.sh permanece ausente. setup/docs/README.md passa a apontar somente para esta base. Os 78 incrementais são removidos da árvore corrente; o Git preserva seus conteúdos e histórico de commits. O próximo registro material começa em 002.

**Fim do estado consolidado.**
