# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python e o estado operacional consolidado do projeto Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa vigente — políticas, arquitetura, contratos, salvaguardas e plano de continuidade.
- [README-python-setup.md](README-python-setup.md): mapa da implementação, runner, transações e validação.
- [stats/001_estado_consolidado_setup.md](stats/001_estado_consolidado_setup.md): consolidação-base do ciclo atual; reúne o contexto duradouro após a compactação.
- `stats/002_*.md`, `003_*.md` etc.: registros incrementais de cada etapa material posterior à última compactação, lidos em ordem numérica e preservados até o próximo ciclo.
- [stats/004_resultado_coleta_runtime_5min_2026-12-24.md](stats/004_resultado_coleta_runtime_5min_2026-12-24.md): análise e encerramento da coleta runtime de cinco minutos.
- [stats/005_preparacao_avaliacao_responsividade.md](stats/005_preparacao_avaliacao_responsividade.md): metodologia e preparação da observação contínua de responsividade.
- [stats/006_validacao_ci_observacao_responsividade.md](stats/006_validacao_ci_observacao_responsividade.md): aprovação da CI #224 e correções documentais antes do handoff host.
- [stats/007_handoff_coleta_responsividade.md](stats/007_handoff_coleta_responsividade.md): publicação do NEXT.sh e instruções da coleta host interativa.
- [stats/008_analise_observacao_responsividade_2026-12-24.md](stats/008_analise_observacao_responsividade_2026-12-24.md): análise do relatório 024 e limites da evidência de PSI de I/O.
- [stats/009_preparacao_diagnostico_psi_io_unidades.md](stats/009_preparacao_diagnostico_psi_io_unidades.md): preparação do diagnóstico global/slices/unidades, sem execução host.
- [stats/010_handoff_diagnostico_psi_io_unidades.md](stats/010_handoff_diagnostico_psi_io_unidades.md): CI #228 aprovada e handoff host do coletor 021.
- [stats/011_analise_025_pressao_io_durante_carregamento_ia_local.md](stats/011_analise_025_pressao_io_durante_carregamento_ia_local.md): análise da coleta 025, concentração da PSI em um cgroup SERVICE INTERACTIVE e limites de atribuição ao carregamento de IA local.
- [stats/012_repriorizacao_pos_diagnostico_io.md](stats/012_repriorizacao_pos_diagnostico_io.md): decisão de suspender a trilha de I/O no host atual e priorizar a auditoria de Ghostty/Firefox por unidades e scopes reais.
- [stats/013_handoff_auditoria_ghostty_firefox.md](stats/013_handoff_auditoria_ghostty_firefox.md): handoff final do coletor 012 para observar unidades de Ghostty e Firefox com ambos abertos.
- [stats/014_resultado_auditoria_ghostty_firefox.md](stats/014_resultado_auditoria_ghostty_firefox.md): resultado da coleta host e preparação da regra Ghostty, mantendo Firefox sem inferência.
- [stats/015_correcao_ci_preflight_incremental.md](stats/015_correcao_ci_preflight_incremental.md): correção da fixture/textos do preflight após a primeira CI identificar expectativa histórica.
- [stats/016_correcao_renderer_e_pendencia.md](stats/016_correcao_renderer_e_pendencia.md): separação de linhas da interpretação do preflight e ordenação da pendência host.
- [stats/017_handoff_instalacao_scope_ghostty.md](stats/017_handoff_instalacao_scope_ghostty.md): handoff final do preflight, instalação incremental Ghostty e auditoria posterior.
- [stats/018_fechamento_ghostty_e_auditoria_firefox.md](stats/018_fechamento_ghostty_e_auditoria_firefox.md): fechamento da instalação Ghostty, análise das execuções repetidas e preparação da coleta Firefox por /proc.
- [stats/019_handoff_auditoria_firefox_proc.md](stats/019_handoff_auditoria_firefox_proc.md): CI #240 e handoff final do coletor Firefox.
- [stats/020_resultado_auditoria_firefox_proc.md](stats/020_resultado_auditoria_firefox_proc.md): análise das duas fotografias Firefox, confirmação da cobertura pelo drop-in genérico e encerramento do handoff.
- [stats/021_avaliacao_integracao_launchers.md](stats/021_avaliacao_integracao_launchers.md): conclusão da etapa 10, evidências cruzadas de unidades/cgroups dos launchers e decisão de não alterar os mecanismos nativos nem o catálogo.
- [stats/022_implementacao_auditoria_scopes_process_cgroups.md](stats/022_implementacao_auditoria_scopes_process_cgroups.md): implementação e contrato de privacidade da correlação read-only de scopes não classificados com processos; CI e handoff host pendentes.
- [stats/023_handoff_auditoria_scopes_process_cgroups.md](stats/023_handoff_auditoria_scopes_process_cgroups.md): CI #247 aprovada e publicação de NEXT.sh isolado para a coleta read-only no host; aguardar o relatório 027.
- [stats/024_correcao_symlink_next.md](stats/024_correcao_symlink_next.md): correção da validação do symlink PROJETO no NEXT.sh; a execução corrigida do coletor foi concluída e seu resultado está registrado em 025.
- [stats/025_regra_generica_scopes_app.md](stats/025_regra_generica_scopes_app.md): formaliza o padrão graphical para unidades app-*.service e app-*.scope, define o catálogo de exceções e registra a análise dos quatro scopes da auditoria 027; a validação técnica de app-.scope permanece como próxima etapa.
- [stats/026_preparacao_prova_dropin_app_scope.md](stats/026_preparacao_prova_dropin_app_scope.md): prepara ferramenta temporária para validar app-.scope.d, precedência interactive e controle fora de app-; CI #52503951304 aprovada (542 testes em Python 3.12/3.14), handoff host será publicado em NEXT.sh isolado.

- [stats/027_correcao_preflight_prova_app_scope.md](stats/027_correcao_preflight_prova_app_scope.md): correção de causas de bloqueio e semântica do preflight da prova temporária.
- [stats/028_correcao_compatibilidade_systemd_prova_scope.md](stats/028_correcao_compatibilidade_systemd_prova_scope.md): compatibilidade mínima systemd CLI >=248.
- [stats/029_ci_aprovada_prova_scope_systemd.md](stats/029_ci_aprovada_prova_scope_systemd.md): aprovação da CI para compatibilidade e preparação do handoff.
- [stats/030_confirmacao_prova_scope_terminal_controlador.md](stats/030_confirmacao_prova_scope_terminal_controlador.md): revisão do requisito de confirmação interativa da prova.
- [stats/031_ci_confirmacao_terminal_controlador.md](stats/031_ci_confirmacao_terminal_controlador.md): validação automatizada da revisão do fluxo de confirmação.
- [stats/032_remocao_confirmacao_textual_prova_app_scope.md](stats/032_remocao_confirmacao_textual_prova_app_scope.md): remoção da confirmação redundante; execução explícita do NEXT como autorização.
- [stats/033_ci_remocao_confirmacao_textual_prova_app_scope.md](stats/033_ci_remocao_confirmacao_textual_prova_app_scope.md): CI da simplificação do fluxo da prova.
- [stats/034_diagnostico_diretorios_prova_app_scope.md](stats/034_diagnostico_diretorios_prova_app_scope.md): coleta read-only para identificar a entrada não vazia em app-.scope.d.
- [stats/035_correcao_ci_coletor_diretorios_probe_app_scope.md](stats/035_correcao_ci_coletor_diretorios_probe_app_scope.md): correções do coletor de inspeção read-only.
- [stats/036_correcao_ci_anchor_regex_coletor_app_scope.md](stats/036_correcao_ci_anchor_regex_coletor_app_scope.md): ajuste das âncoras de validação e regressões do coletor.
- [stats/037_ci_coletor_readonly_diretorios_probe_app_scope.md](stats/037_ci_coletor_readonly_diretorios_probe_app_scope.md): CI aprovada para a inspeção read-only dos diretórios da prova.
- [stats/038_correcao_prova_app_scope_preservar_oomd.md](stats/038_correcao_prova_app_scope_preservar_oomd.md): preservação estrita do drop-in OOMD legítimo da fase 06.
- [stats/039_diagnostico_scopes_app_scope_bloqueadores.md](stats/039_diagnostico_scopes_app_scope_bloqueadores.md): análise do bloqueio host 028 e diagnóstico local efêmero dos scopes que impedem a prova.
- [stats/040_ci_diagnostico_scopes_app_scope_bloqueadores.md](stats/040_ci_diagnostico_scopes_app_scope_bloqueadores.md): aprovação da CI #284 (558 testes nos dois runtimes) e preparação do handoff host isolado.
- [stats/041_coleta_politica_efetiva_scopes_nao_classificados.md](stats/041_coleta_politica_efetiva_scopes_nao_classificados.md): ampliação do coletor 023 para consultar Slice/ManagedOOMPreference de scopes não classificados, com relatório agregado e detalhes somente no terminal local.
- [stats/042_ci_coletor_politica_scopes_e_handoff.md](stats/042_ci_coletor_politica_scopes_e_handoff.md): CI #290 aprovada para o coletor e CI #291 para a documentação; prepara o handoff read-only final.
- [stats/043_diagnostico_falhas_consulta_scopes.md](stats/043_diagnostico_falhas_consulta_scopes.md): discrimina falhas systemd no coletor 023 e apresenta a unidade/motivo somente no terminal local.
- [stats/044_relatorio_autossuficiente_scopes.md](stats/044_relatorio_autossuficiente_scopes.md): torna o relatório 027 autossuficiente por candidato, com categorias fixas e sem dependência da saída terminal.
- [stats/045_ci_relatorio_autossuficiente_scopes.md](stats/045_ci_relatorio_autossuficiente_scopes.md): registra CI #296 aprovada e a regressão adicional que garante a correlação sem leitura de `comm`; CI #297 pendente.
- [stats/046_ci_regressao_sem_comm_e_handoff.md](stats/046_ci_regressao_sem_comm_e_handoff.md): CI #297 aprovada com 563 testes nos dois runtimes; registra o resultado antes da CI documental #298 e do handoff final.
- [stats/047_classificacao_origem_executavel_appimage.md](stats/047_classificacao_origem_executavel_appimage.md): análise do relatório 027 e extensão sanitizada do coletor para classificar a origem executável AppImage sem armazenar caminho/basename; CI #301 aprovada.
- [stats/048_correcao_nomenclatura_appimageupdate.md](stats/048_correcao_nomenclatura_appimageupdate.md): corrige a nomenclatura documentada da GUI AppImageUpdate e da CLI appimageupdatetool conforme as fontes oficiais.
- [stats/049_identificacao_daemon_background_appmanager.md](stats/049_identificacao_daemon_background_appmanager.md): analisa a coleta 027 de 30/12/2026 e a assinatura upstream do daemon AppManager; prepara a identificação sanitizada de `--background-update` sem armazenar argv.
- [stats/050_correcao_ci_leitura_cmdline_appmanager.md](stats/050_correcao_ci_leitura_cmdline_appmanager.md): registra as falhas da CI #305 e corrige fixtures NUL, processo sem argv[1] e privacidade da saída; CI de reteste pendente.
- [stats/051_ci_aprovada_identificacao_daemon_appmanager.md](stats/051_ci_aprovada_identificacao_daemon_appmanager.md): registra a CI #306 aprovada nos dois runtimes para a leitura minimizada da assinatura de daemon AppManager; NEXT.sh isolado será o handoff host seguinte.
- [stats/052_appmanager_scope_especifico.md](stats/052_appmanager_scope_especifico.md): identifica o daemon no candidato 02, deriva o scope do desktop ID oficial e registra a regra específica no catálogo, sem ativar app-.scope global.
- [stats/053_correcao_ci_catalogo_appmanager.md](stats/053_correcao_ci_catalogo_appmanager.md): corrige duas expectativas de testes reveladas pela CI #310; sem alteração adicional na regra de produção ou no host.
- [stats/054_ci_aprovada_appmanager_e_handoff_install.md](stats/054_ci_aprovada_appmanager_e_handoff_install.md): registra a CI #311 aprovada e prepara o handoff para instalar a regra específica com dry-run obrigatório e auditoria 013; sem reiniciar AppManager.
- [stats/055_preservacao_scopes_ativos_prova_app_scope.md](stats/055_preservacao_scopes_ativos_prova_app_scope.md): substitui o bloqueio de scopes ativos por guards temporários exatos, sem encerrar aplicativos; mantém a regra genérica de produção inativa até a prova 028 passar.
- [stats/056_ci_guards_e_pager_prova_app_scope.md](stats/056_ci_guards_e_pager_prova_app_scope.md): registra a CI #314 (575 testes em Python 3.12 e 3.14) e a revisão final do comando de enumeração com --no-pager; CI da pequena regressão ainda pendente.
- [stats/057_ci_pager_e_enumeração_integral_scopes.md](stats/057_ci_pager_e_enumeração_integral_scopes.md): registra a CI #315 (576 testes por runtime) e adiciona --full à listagem para preservar nomes longos de unidades no snapshot; CI da regressão pendente.
- [stats/058_ci_aprovada_prova_generica_app_scope.md](stats/058_ci_aprovada_prova_generica_app_scope.md): registra a CI #316 aprovada (576 testes por runtime) e prepara o handoff isolado para a prova temporária 002; ainda sem alteração de política no host.
- [stats/059_diagnostico_granular_guards_app_scope.md](stats/059_diagnostico_granular_guards_app_scope.md): adiciona diagnóstico agregado para separar falhas de consulta/propriedades de falhas de carregamento ou representação dos guards, sem relaxar a prova.
- [stats/060_correcao_chave_contador_guards_app_scope.md](stats/060_correcao_chave_contador_guards_app_scope.md): corrige a chave de um contador revelada pela primeira CI do diagnóstico granular e registra a correção fail-closed.
- [stats/061_diagnostico_contexto_guard_app_scope.md](stats/061_diagnostico_contexto_guard_app_scope.md): amplia a investigação do único guard ausente, correlacionando-o com identidade do arquivo e metadados fixos da unidade, sem persistir nomes ou caminhos.
- [stats/062_guard_transient_path_scope.md](stats/062_guard_transient_path_scope.md): direciona guards de scopes transitórios para a árvore runtime do respectivo FragmentPath e preserva a validação exata/limpeza por identidade.
- [stats/063_prova_isolada_nome_escapado_app_scope.md](stats/063_prova_isolada_nome_escapado_app_scope.md): registra o segundo relatório 028 FAIL e prepara um scope temporário com ID escapado para isolar a descoberta dos drop-ins genérico e específico no systemd.
- [stats/064_correcao_sintaxe_prova_nome_escapado.md](stats/064_correcao_sintaxe_prova_nome_escapado.md): registra a falha de sintaxe da CI #329, a correção de indentação e o novo gate de CI antes do handoff.
- [stats/065_restaurar_snapshot_scope_escapado.md](stats/065_restaurar_snapshot_scope_escapado.md): registra a restauração da variável `escaped_snapshot`, necessária para criar o guard do scope de controle.
- [stats/066_ci331_prova_nome_escapado.md](stats/066_ci331_prova_nome_escapado.md): registra a aprovação da CI #331 para a prova com quatro scopes, incluindo o controle de nome escapado.
- [stats/067_registro_cache_dropin_guard_scope.md](stats/067_registro_cache_dropin_guard_scope.md): explica o cache de caminhos do systemd, o registro pelo set-property com valor OOM inalterado e a limpeza do seed/guard por device/inode.
- [stats/068_correcao_ci334_regressao_transient.md](stats/068_correcao_ci334_regressao_transient.md): registra a correção da declaração duplicada e do escape literal na fixture transient após a falha de sintaxe da CI #334.
- [stats/069_ci337_cache_dropin_scope_aprovado.md](stats/069_ci337_cache_dropin_scope_aprovado.md): registra a aprovação da prova com registro do cache pelo próprio systemd, 586 testes em cada runtime e a pendência da reprodução host.
- [stats/070_correcao_parse_dropinpaths_shell_quoted.md](stats/070_correcao_parse_dropinpaths_shell_quoted.md): registra a falha host 028, a correção de parsing shell-quoted com `shlex` e os gates ainda pendentes.
- [stats/071_implementacao_generica_app_scope.md](stats/071_implementacao_generica_app_scope.md): registra a prova host 028 aprovada e a implementação do default app-*.scope, preservando Kando/Dolphin/Ghostty/Kitty; instalação host pendente de CI e handoff final.
- [stats/072_correcao_integracao_generic_scope_ci342.md](stats/072_correcao_integracao_generic_scope_ci342.md): separa fallback de política (generic_scope) de identidade funcional no coletor 023 e alinha a fixture de interpretação do preflight.
- [stats/073_handoff_instalacao_generica_app_scope.md](stats/073_handoff_instalacao_generica_app_scope.md): CI #343 aprovada e NEXT.sh isolado para preflight, instalação guardada e auditoria posterior no host.

A pasta `stats/` segue um ciclo periódico de compactação do histórico: quando os registros incrementais acumularem volume ou redundância excessivos, suas informações ainda relevantes serão incorporadas ao 001; os incrementais absorvidos serão removidos da árvore corrente e a sequência recomeçará em 002. O histórico antigo permanece no Git. Os relatórios de migração e validação ficam em `../log/migration/`; os relatórios sanitizados de coleta host ficam em `../log/info/`. São evidências datadas e não devem ser reescritos.

- [stats/027_correcao_preflight_prova_app_scope.md](stats/027_correcao_preflight_prova_app_scope.md): registra as duas tentativas 028 bloqueadas, corrige detecção de comandos/TTY e limpeza NOT_REQUIRED; CI #52516453270 aprovada (546 testes em Python 3.12/3.14), nova prova host pendente.
- [stats/028_correcao_compatibilidade_systemd_prova_scope.md](stats/028_correcao_compatibilidade_systemd_prova_scope.md): corrige o bloqueio excessivo por igualdade com systemd 262; o preflight passa a aceitar systemd CLI >=248 e registrar a versão detectada, mantendo a prova efetiva pendente.

- [stats/029_ci_aprovada_prova_scope_systemd.md](stats/029_ci_aprovada_prova_scope_systemd.md): registra CI #52520718706 (#263), com 547 testes em Python 3.12/3.14, compileall e sintaxe Bash aprovados; prepara novo NEXT.sh isolado, sem validação host ainda.

- [stats/030_confirmacao_prova_scope_terminal_controlador.md](stats/030_confirmacao_prova_scope_terminal_controlador.md): trata o bloqueio INTERACTIVE_STDIN_REQUIRED usando /dev/tty para a confirmação, sem dispensar terminal controlador; CI e nova prova host pendentes.

- [stats/031_ci_confirmacao_terminal_controlador.md](stats/031_ci_confirmacao_terminal_controlador.md): registra CI #52575843420 (#267), com 551 testes em Python 3.12/3.14, compileall e sintaxe Bash aprovados; a prova host permanece pendente.

- [stats/032_remocao_confirmacao_textual_prova_app_scope.md](stats/032_remocao_confirmacao_textual_prova_app_scope.md): remove a frase redundante e a exigência de TTY da prova app-.scope; mantém os gates técnicos, CI e execução host pendentes.

- [stats/033_ci_remocao_confirmacao_textual_prova_app_scope.md](stats/033_ci_remocao_confirmacao_textual_prova_app_scope.md): registra CI #270 aprovada (547 testes em Python 3.12/3.14) para remoção da confirmação redundante; a prova host ainda aguarda o novo handoff.

- [stats/034_diagnostico_diretorios_prova_app_scope.md](stats/034_diagnostico_diretorios_prova_app_scope.md): registra o relatório 028 BLOCKED por diretório não vazio e prepara inspeção sanitizada somente leitura antes de nova tentativa.

- [stats/035_correcao_ci_coletor_diretorios_probe_app_scope.md](stats/035_correcao_ci_coletor_diretorios_probe_app_scope.md): corrige os defeitos encontrados pela CI #274 no coletor read-only 024; nova CI pendente.

- [stats/036_correcao_ci_anchor_regex_coletor_app_scope.md](stats/036_correcao_ci_anchor_regex_coletor_app_scope.md): corrige o anchor final das regex dinâmicas e o alias de módulo dos testes após a CI #275.

- [stats/037_ci_coletor_readonly_diretorios_probe_app_scope.md](stats/037_ci_coletor_readonly_diretorios_probe_app_scope.md): registra CI #276 aprovada (551 testes em Python 3.12/3.14); falta executar o coletor no host.

- [stats/074_resultado_instalacao_generica_app_scope.md](stats/074_resultado_instalacao_generica_app_scope.md): registra a instalação host da regra genérica app-*.scope (13 drop-ins EXACT, journal COMMITTED) e a auditoria 013 PASS; distingue os dois generic_scope dos outros dois scopes sem identidade.

- [stats/075_preparacao_auditoria_identidade_scopes.md](stats/075_preparacao_auditoria_identidade_scopes.md): prepara o coletor 023 read-only para investigar os dois generic_scope e os outros dois scopes sem família; NEXT.sh ausente durante CI.

- [stats/076_handoff_auditoria_identidade_scopes_023.md](stats/076_handoff_auditoria_identidade_scopes_023.md): registra CI da preparação aprovada e o handoff final do coletor 023, que produz o relatório sanitizado 027 sem alterar o host.

- [stats/077_resultado_auditoria_identidade_scopes.md](stats/077_resultado_auditoria_identidade_scopes.md): registra que os dois scopes app-* genéricos (Desktop Plus e daemon AppManager) estão em graphical/none; mantém sem identidade um scope não-app e preserva TMUX/runtime FUSE. Define a observação prática de responsividade como próximo passo.

- [stats/078_handoff_observacao_responsividade_pos_scopes.md](stats/078_handoff_observacao_responsividade_pos_scopes.md): publica o handoff isolado para observação prática de responsividade pós-regra genérica, coletor 020, 900 s/10 s, relatório sanitizado 024.
