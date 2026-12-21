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
- Antes de continuar o projeto, leia **todos** os arquivos existentes em `stats/`, em ordem numérica. Um registro posterior pode atualizar explicitamente uma informação anterior, mas não apaga nem substitui o histórico. O histórico Git é complementar e nunca substitui esses registros. Toda etapa material deve acrescentar um novo arquivo numerado e incluí-lo no mesmo commit das alterações que documenta.

Os coletores em [../tools/migration/](../tools/migration/) gravam relatórios em [../log/migration/](../log/migration/). Os coletores de informações do host em [../tools/info/](../tools/info/) gravam relatórios sanitizados em [../log/info/](../log/info/). Não misturar as duas categorias. Os relatórios são evidências geradas pelos scripts; não devem ser consumidos pelo runner nem editados para simular uma execução diferente.

Os documentos em `stats/`, os relatórios operacionais em `../log/migration/` e os relatórios sanitizados em `../log/info/` preservam o contexto histórico. Os relatórios de info devem omitir identificadores e dados privados por construção. Caminhos em relatórios de migração podem refletir estruturas antigas; consulte o README de implementação para os caminhos atuais. Nunca inclua senhas, tokens ou dados de autenticação.
