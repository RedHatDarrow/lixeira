# Documentação do projeto

Esta pasta reúne as especificações, decisões, instruções e registros históricos da migração Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação mestre normativa e documento de continuidade do projeto. Deve ser lido integralmente antes de qualquer nova implementação.
- [README-python-setup.md](README-python-setup.md): estrutura atual do código Python, comandos do runner e validação.
- [stats/](stats/): diário técnico incremental e obrigatório do projeto. Cada passo material recebe um novo arquivo Markdown com prefixo numérico sequencial (`001_`, `002_`, `003_`...). Os registros descrevem o que foi feito, detalhes da implementação, decisões, validações, evidências, limitações, riscos, estado resultante e continuidade.
  - [001_sintese_consolidada_estado_projeto_2026-12-20.md](stats/001_sintese_consolidada_estado_projeto_2026-12-20.md): baseline histórico que consolidou os registros anteriores; preservar sem reescrita.
  - [002_politica_status_incremental_2026-12-20.md](stats/002_politica_status_incremental_2026-12-20.md): define a política incremental obrigatória e revoga as antigas instruções de status único existentes no registro 001.
  - [003_auditoria_completa_e_correcao_documentacao_2026-12-21.md](stats/003_auditoria_completa_e_correcao_documentacao_2026-12-21.md): auditoria integral da árvore e correção da documentação interna.
  - [004_coletor_fase01_e_relatorios_log_info_2026-12-21.md](stats/004_coletor_fase01_e_relatorios_log_info_2026-12-21.md): cria o coletor sanitizado da fase 01, integra-o ao `NEXT.sh` e separa os relatórios `tools/info/` em `log/info/`.
  - [005_correcao_indice_stats_2026-12-21.md](stats/005_correcao_indice_stats_2026-12-21.md): corrige a ausência do link do registro 004 neste índice.
  - [006_diagnostico_fase01_user_control_2026-12-21.md](stats/006_diagnostico_fase01_user_control_2026-12-21.md): registra a validação sanitizada da fase 01 e o diagnóstico das camadas `user.control` de `session.slice`.
  - [007_correcao_coleta_user_control_2026-12-21.md](stats/007_correcao_coleta_user_control_2026-12-21.md): corrige a limitação do diagnóstico anterior e amplia a identificação das origens `user.control` carregadas pelo systemd.
  - [008_correcao_contagem_user_control_2026-12-21.md](stats/008_correcao_contagem_user_control_2026-12-21.md): corrige a contagem das raízes `user.control` reconhecidas pelo coletor 004, preservando os registros anteriores.
  - [009_fechamento_fase01_e_auditoria_fase04_2026-12-21.md](stats/009_fechamento_fase01_e_auditoria_fase04_2026-12-21.md): encerra a investigação `user.control` da fase 01 com o relatório 003 e registra os bloqueios de segurança da migração da fase 04.
  - [010_migracao_fase04_python_zram_2026-12-21.md](stats/010_migracao_fase04_python_zram_2026-12-21.md): migra a fase 04 para Python, integra o runner e documenta a validação automatizada e as limitações de validação no host.
  - [011_validacao_ci_fase04_zram_2026-12-21.md](stats/011_validacao_ci_fase04_zram_2026-12-21.md): registra compileall e a suíte completa aprovados no GitHub Actions, corrigindo a descoberta dos módulos `setup_core`.
  - [012_validacao_host_fase04_zram_2026-12-21.md](stats/012_validacao_host_fase04_zram_2026-12-21.md): cria o coletor 006 e o `NEXT.sh` para compilar, testar e executar somente `--status`/`--dry-run` no host, com relatório sanitizado pendente.
  - [013_validacao_ci_coletor006_fase04_2026-12-21.md](stats/013_validacao_ci_coletor006_fase04_2026-12-21.md): confirma compileall e 106 testes aprovados no CI após adicionar o coletor sanitizado e seus testes.
  - [014_fechamento_fase04_auditoria_fase05_2026-12-21.md](stats/014_fechamento_fase04_auditoria_fase05_2026-12-21.md): encerra a validação host da fase 04 com dois relatórios PASS, remove `NEXT.sh` e documenta a auditoria/bloqueios de segurança da fase 05.
  - [015_migracao_fase05_python_sysctl_udev_2026-12-21.md](stats/015_migracao_fase05_python_sysctl_udev_2026-12-21.md): migra a fase 05 para Python, helper root fixo e journal por inode; CI e validação host somente leitura pendentes.
  - [016_correcao_primeiro_ci_fase05_2026-12-21.md](stats/016_correcao_primeiro_ci_fase05_2026-12-21.md): registra compileall aprovado e nove falhas na primeira execução CI; corrige o parser do journal e a asserção da política; rerun pendente.
  - [017_validacao_ci_fase05_2026-12-21.md](stats/017_validacao_ci_fase05_2026-12-21.md): registra o CI rerun aprovado, com compileall e 121 testes, incluindo a transação da fase 05.
  - [018_preparacao_validacao_host_fase05_2026-12-21.md](stats/018_preparacao_validacao_host_fase05_2026-12-21.md): prepara o coletor 007 e o NEXT.sh para validação host somente leitura.
  - [019_correcao_next_sh_e_validacao_sintaxe_2026-12-21.md](stats/019_correcao_next_sh_e_validacao_sintaxe_2026-12-21.md): corrige o quoting do NEXT.sh e acrescenta bash -n ao CI.
  - [020_validacao_ci_next_sh_fase05_2026-12-21.md](stats/020_validacao_ci_next_sh_fase05_2026-12-21.md): registra `bash -n`, compileall e 128 testes aprovados no CI após a correção do NEXT.sh.
  - [021_diagnostico_fase05_falha_host_2026-12-21.md](stats/021_diagnostico_fase05_falha_host_2026-12-21.md): registra o relatório host com 46 fontes compiladas, mas 128 testes e as duas verificações da fase 05 reprovados; prepara diagnóstico sanitizado 008.
  - [022_validacao_ci_diagnostico_fase05_2026-12-21.md](stats/022_validacao_ci_diagnostico_fase05_2026-12-21.md): confirma `bash -n`, compileall e 134 testes aprovados para o coletor diagnóstico 008.
  - [023_correcao_nameerror_coletor008_2026-12-21.md](stats/023_correcao_nameerror_coletor008_2026-12-21.md): corrige a ausência do guard de symlinks na gravação do relatório 006 e adiciona testes de regressão; CI aprovada no registro 024.
  - [024_validacao_ci_correcao_coletor008_2026-12-21.md](stats/024_validacao_ci_correcao_coletor008_2026-12-21.md): confirma `bash -n`, compileall e 138 testes aprovados após a correção do coletor 008.
  - [025_diagnostico_formato_journal_root_fase05_2026-12-21.md](stats/025_diagnostico_formato_journal_root_fase05_2026-12-21.md): registra a falha do journal e amplia o coletor para identificar, sem expor conteúdo, o formato legado Bash e as classes de exceção dos testes.
  - [026_correcao_escapes_coletor008_2026-12-21.md](stats/026_correcao_escapes_coletor008_2026-12-21.md): corrige os escapes de newline nas verificações do formato legado e suas fixtures, preservando o relatório sanitizado.
  - [027_validacao_ci_diagnostico_journal_fase05_2026-12-21.md](stats/027_validacao_ci_diagnostico_journal_fase05_2026-12-21.md): registra a aprovação CI da classificação estrutural do journal e dos 143 testes.
  - [028_compatibilidade_journal_legado_fase05_2026-12-21.md](stats/028_compatibilidade_journal_legado_fase05_2026-12-21.md): reconhece de forma estrita o journal Bash formato 2 em status/dry-run e install no-op; bloqueia rollback legado sem identidade inode.
  - [029_correcao_testes_compatibilidade_journal_2026-12-21.md](stats/029_correcao_testes_compatibilidade_journal_2026-12-21.md): corrige import ausente de logging e escapes das fixtures do journal legado; CI de compatibilidade será repetida.
  - [030_validacao_ci_compatibilidade_journal_fase05_2026-12-21.md](stats/030_validacao_ci_compatibilidade_journal_fase05_2026-12-21.md): confirma bash -n, compileall e 153 testes aprovados para a compatibilidade do journal Bash formato 2.
  - [031_fechamento_validacao_fase05_auditoria_fase07_2026-12-21.md](stats/031_fechamento_validacao_fase05_auditoria_fase07_2026-12-21.md): fecha a validação host da fase 05, distingue relatórios repetidos por timestamp e registra a auditoria de segurança da fase 07 e seu coletor somente leitura.
  - [032_validacao_ci_coletor009_fase07_2026-12-22.md](stats/032_validacao_ci_coletor009_fase07_2026-12-22.md): registra a CI do coletor 009, incluindo sintaxe Bash da fase 07, compileall e 172 testes aprovados; a validação host continua pendente.
  - [033_correcao_ambiente_systemd_coletor009_2026-12-22.md](stats/033_correcao_ambiente_systemd_coletor009_2026-12-22.md): corrige o ambiente mínimo do coletor 009 para fornecer o runtime e o barramento D-Bus do user manager; acrescenta teste de regressão e prepara nova coleta host.
  - [034_ci_correcao_coletor009_e_preparacao_host_2026-12-22.md](stats/034_ci_correcao_coletor009_e_preparacao_host_2026-12-22.md): registra os 173 testes aprovados após a correção do ambiente D-Bus e a preparação final do NEXT.sh para a nova coleta sanitizada no CachyOS.
  - [035_diagnostico_unittest_coletor009_fase07_2026-12-22.md](stats/035_diagnostico_unittest_coletor009_fase07_2026-12-22.md): registra a auditoria host da fase 07 com pré-requisitos/runtime PASS, a falha da suíte no CachyOS e a ampliação sanitizada do coletor para identificar testes sem divulgar tracebacks.
  - [036_correcao_escapes_diagnostico_coletor009_2026-12-22.md](stats/036_correcao_escapes_diagnostico_coletor009_2026-12-22.md): registra a falha de dois testes na primeira CI da instrumentação diagnóstica e corrige os escapes da regex e das fixtures unittest.
  - [037_validacao_ci_diagnostico_coletor009_fase07_2026-12-22.md](stats/037_validacao_ci_diagnostico_coletor009_fase07_2026-12-22.md): confirma a CI aprovada da instrumentação sanitizada, com 176 testes, compileall e verificações Bash concluídos, e prepara a nova coleta host.
  - [038_diagnostico_python314_fase01_e_matriz_ci_2026-12-22.md](stats/038_diagnostico_python314_fase01_e_matriz_ci_2026-12-22.md): registra os quatro erros da suíte host, corrige a extração sanitizada das classes de exceção qualificadas e amplia a CI para Python 3.12/3.14.
  - [039_correcao_escapes_regex_python314_ci_2026-12-22.md](stats/039_correcao_escapes_regex_python314_ci_2026-12-22.md): corrige escapes duplicados na regex e na asserção do relatório; registra que os quatro testes problemáticos do host passaram nos jobs Python 3.12 e 3.14.
  - [040_validacao_matriz_python312_314_preparacao_host_2026-12-22.md](stats/040_validacao_matriz_python312_314_preparacao_host_2026-12-22.md): confirma 176 testes aprovados em Python 3.12 e 3.14, incluindo os quatro testes que falharam somente no CachyOS, e prepara coleta final das classes de exceção no host.
  - [041_ci_documentacao_e_preparacao_coleta_host_fase07_2026-12-22.md](stats/041_ci_documentacao_e_preparacao_coleta_host_fase07_2026-12-22.md): confirma a CI da documentação em Python 3.12/3.14 e prepara o NEXT.sh final para uma coleta que identifique as classes de exceção no CachyOS.
  - [042_correcao_testes_umask_restritivo_2026-12-22.md](stats/042_correcao_testes_umask_restritivo_2026-12-22.md): identifica a dependência dos fixtures em permissões implícitas do umask, fixa os modos esperados e torna a CI restritiva para validar os testes sem alterar código de produção.
  - [043_ci_restritiva_aprovada_e_nova_coleta_host_2026-12-22.md](stats/043_ci_restritiva_aprovada_e_nova_coleta_host_2026-12-22.md): registra a aprovação dos 176 testes em Python 3.12/3.14 sob umask 077 e prepara o NEXT.sh final para a revalidação somente leitura no host.







- Antes de continuar o projeto, leia **todos** os arquivos existentes em `stats/`, em ordem numérica. Um registro posterior pode atualizar explicitamente uma informação anterior, mas não apaga nem substitui o histórico. O histórico Git é complementar e nunca substitui esses registros. Toda etapa material deve acrescentar um novo arquivo numerado e incluí-lo no mesmo commit das alterações que documenta.

Os coletores em [../tools/migration/](../tools/migration/) gravam relatórios em [../log/migration/](../log/migration/). Os coletores de informações do host em [../tools/info/](../tools/info/) gravam relatórios sanitizados em [../log/info/](../log/info/). Não misturar as duas categorias. Os relatórios são evidências geradas pelos scripts; não devem ser consumidos pelo runner nem editados para simular uma execução diferente.

Os documentos em `stats/`, os relatórios operacionais em `../log/migration/` e os relatórios sanitizados em `../log/info/` preservam o contexto histórico. Os relatórios de info devem omitir identificadores e dados privados por construção. Caminhos em relatórios de migração podem refletir estruturas antigas; consulte o README de implementação para os caminhos atuais. Nunca inclua senhas, tokens ou dados de autenticação.
