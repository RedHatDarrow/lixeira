# Documentação do projeto

Esta pasta reúne a especificação normativa, o guia da implementação Python, o diário histórico consolidado e os arquivos numerados de status da migração Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação normativa; define políticas, contratos, arquitetura e salvaguardas.
- [README-python-setup.md](README-python-setup.md): mapa do código Python, componentes, CLI, runner e validação.
- [stats/001_sintese_consolidada_estado_projeto_2026-12-20.md](stats/001_sintese_consolidada_estado_projeto_2026-12-20.md): diário histórico consolidado dos registros antigos 001–072.
- [stats/002_status_fase08_preflight_2026-12-22.md](stats/002_status_fase08_preflight_2026-12-22.md): fotografia operacional da primeira coleta host da fase 08 e da correção diagnóstica aprovada.
- [stats/003_status_handoff_coleta_fase08_2026-12-22.md](stats/003_status_handoff_coleta_fase08_2026-12-22.md): aprovação documental do protocolo e instruções para a segunda coleta read-only.
- [stats/004_status_metadados_fase08_2026-12-22.md](stats/004_status_metadados_fase08_2026-12-22.md): resultado da segunda coleta host e justificativa da inspeção independente dos metadados privados.
- [stats/005_status_snapshot_coletor_2026-12-22.md](stats/005_status_snapshot_coletor_2026-12-22.md): revisão da janela de snapshot do coletor 011 e teste de ordenação.
- [stats/006_status_handoff_metadados_fase08_2026-12-22.md](stats/006_status_handoff_metadados_fase08_2026-12-22.md): instruções da coleta final somente leitura dos metadados privados.
- [stats/007_status_modo_privado_fase08_2026-12-22.md](stats/007_status_modo_privado_fase08_2026-12-22.md): evidência do coletor 011 e decisão de corrigir apenas o modo do diretório.
- [stats/008_status_parser_legado_fase08_2026-12-22.md](stats/008_status_parser_legado_fase08_2026-12-22.md): correção do parser para a saída OK do status legado da fase 08.
- [stats/009_status_fixture_parser_2026-12-22.md](stats/009_status_fixture_parser_2026-12-22.md): correção da fixture de teste para usar separadores de linha reais.
- [stats/010_status_handoff_correcao_fase08_2026-12-22.md](stats/010_status_handoff_correcao_fase08_2026-12-22.md): instruções para correção condicional do modo privado e auditoria status/dry-run.
- [stats/011_status_fase08_validacao_host_2026-12-22.md](stats/011_status_fase08_validacao_host_2026-12-22.md): resultado da manutenção restrita e da auditoria read-only final da fase 08.
- [stats/012_status_preparacao_auditoria_scopes_2026-12-22.md](stats/012_status_preparacao_auditoria_scopes_2026-12-22.md): contrato, allowlist e testes da auditoria de scopes; preparação antes da CI.
- [stats/013_status_ci_auditoria_scopes_2026-12-22.md](stats/013_status_ci_auditoria_scopes_2026-12-22.md): CI #105 aprovada em Python 3.12/3.14; handoff host preparado, auditoria pendente.
- [stats/014_status_handoff_auditoria_scopes_2026-12-22.md](stats/014_status_handoff_auditoria_scopes_2026-12-22.md): CI #105/#106 aprovadas e instrução final para coleta read-only via NEXT.sh.
- [stats/015_status_resultado_auditoria_scopes_2026-12-22.md](stats/015_status_resultado_auditoria_scopes_2026-12-22.md): fotografia host de scopes/serviços, candidatos de política e bloqueio de transição do estado legado.
- [stats/016_status_preparacao_migracao_legacy_identity_2026-12-22.md](stats/016_status_preparacao_migracao_legacy_identity_2026-12-22.md): desenho e implementação inicial do mecanismo opt-in de reancoragem, antes da CI.
- [stats/017_status_handoff_migracao_legacy_identity_2026-12-22.md](stats/017_status_handoff_migracao_legacy_identity_2026-12-22.md): CI #110 aprovada e handoff final para migração interativa + status/dry-run; host pendente.
- [stats/018_status_diagnostico_falha_migracao_legacy_2026-12-22.md](stats/018_status_diagnostico_falha_migracao_legacy_2026-12-22.md): registra a primeira tentativa host com exit 1 e define o diagnóstico somente leitura antes de qualquer nova migração.
- [stats/019_status_correcao_coletor_013_2026-12-22.md](stats/019_status_correcao_coletor_013_2026-12-22.md): registra a falha `AttributeError` na primeira execução do coletor, a correção por `lstat`, os testes e a CI #115 aprovada, antes do novo handoff.
- [stats/020_status_correcao_preflight_coletor_013_2026-12-22.md](stats/020_status_correcao_preflight_coletor_013_2026-12-22.md): registra o relatório 015, o falso `BLOCKED` causado pelo valor `EXACT_LEGACY_SCHEMA` e a correção do agregador antes da coleta read-only seguinte.
- [stats/021_status_handoff_transicao_legacy_identity_2026-12-22.md](stats/021_status_handoff_transicao_legacy_identity_2026-12-22.md): registra o relatório 016 PASS e o novo handoff TTY, com exit code preservado e verificação pós-migração somente leitura.
- [stats/022_status_consolidacao_transicao_identity_v3_2026-12-22.md](stats/022_status_consolidacao_transicao_identity_v3_2026-12-22.md): registra o resultado do relatório 017 produzido pelo NEXT.sh, consolida o estado identity-v3 e remove o entrypoint consumido.
- [stats/023_status_ci_consolidacao_identity_v3_2026-12-22.md](stats/023_status_ci_consolidacao_identity_v3_2026-12-22.md): registra a CI #125 aprovada para a consolidação, com 374 testes em Python 3.12 e 3.14.
- [stats/024_status_identificacao_variantes_scopes_2026-12-22.md](stats/024_status_identificacao_variantes_scopes_2026-12-22.md): registra a revisão do coletor de scopes para emitir códigos fixos de variantes, mantendo a coleta sanitizada e o catálogo sem alterações.
- [stats/025_status_ci_e_handoff_auditoria_scopes_2026-12-22.md](stats/025_status_ci_e_handoff_auditoria_scopes_2026-12-22.md): registra a CI #127 aprovada, o novo handoff somente leitura e as instruções para a coleta atualizada no host.
- [stats/026_status_auditoria_e_mapeamento_scopes_2026-12-22.md](stats/026_status_auditoria_e_mapeamento_scopes_2026-12-22.md): registra a nova fotografia host, o cadastro de quatro padrões comprovados no TOML e a validação dry-run ainda pendente.
- [stats/027_status_correcao_teste_catalogo_scopes_2026-12-22.md](stats/027_status_correcao_teste_catalogo_scopes_2026-12-22.md): registra a expectativa antiga no teste do coletor, a falha inicial da CI #129 e a correção para as quatro regras atuais.
- [stats/028_status_ci_correcao_e_preflight_scopes_2026-12-22.md](stats/028_status_ci_correcao_e_preflight_scopes_2026-12-22.md): registra CI #130 aprovada e o coletor read-only 014 para conferir o plano de sincronização do catálogo antes da instalação.
- [stats/029_status_contagem_dropins_preflight_scopes_2026-12-22.md](stats/029_status_contagem_dropins_preflight_scopes_2026-12-22.md): documenta a falha única da CI #131, a distinção entre 13 drop-ins desejados e o UPDATE do manifesto e a correção da asserção.
- [stats/030_status_ci_preflight_scopes_2026-12-22.md](stats/030_status_ci_preflight_scopes_2026-12-22.md): registra CI #132 aprovada e a preparação final do handoff somente leitura do plano de sincronização.

A pasta `stats/` mantém o diário 001 e novos arquivos `NNN_status_<assunto>_<data>.md` para cada etapa material, iniciando em 002. Todos devem ser lidos integralmente em ordem numérica. Não sobrescrever, apagar ou renumerar status anteriores; uma etapa posterior recebe um novo arquivo. Não criar subpastas de registros.

Os relatórios ficam separados: `tools/migration/` grava em `log/migration/`; coletores sanitizados em `tools/info/` gravam em `log/info/`. Não editar relatórios antigos nem incluir credenciais/dados pessoais.
- [stats/031_status_preparacao_instalacao_scopes_2026-12-22.md](stats/031_status_preparacao_instalacao_scopes_2026-12-22.md): registra o preflight host PASS e a preparação do instalador transacional com pós-verificação sanitizada; CI e handoff de instalação ainda pendentes.
- [stats/032_status_ci_instalador_scopes_2026-12-22.md](stats/032_status_ci_instalador_scopes_2026-12-22.md): registra a CI #139 aprovada para o instalador 015, o gate de conexão com user manager e a preparação do último handoff.
- [stats/033_status_correcao_typeerror_instalador_scopes_2026-12-23.md](stats/033_status_correcao_typeerror_instalador_scopes_2026-12-23.md): identifica a chamada incompleta do gate, confirma que a tentativa parou antes de sync --install e registra a regressão que bloqueia instalação quando o gate falha.
- [stats/034_status_ci_correcao_gate_instalador_scopes_2026-12-23.md](stats/034_status_ci_correcao_gate_instalador_scopes_2026-12-23.md): registra a CI #142 aprovada, 403 testes por versão e o teste que garante que gate BLOCKED nunca chama sync --install.
- [stats/035_status_resultado_instalacao_scopes_2026-12-23.md](stats/035_status_resultado_instalacao_scopes_2026-12-23.md): registra a execução host bem-sucedida da fase 09, a pós-verificação dos 13 drop-ins e o encerramento do handoff.
- [stats/036_status_aposentadoria_instaladores_bash_2026-12-23.md](stats/036_status_aposentadoria_instaladores_bash_2026-12-23.md): registra a retirada dos instaladores Bash duplicados, o runner Python-only, a neutralização da fase 06 e as ferramentas shell preservadas.
- [stats/037_status_ci_aposentadoria_bash_2026-12-23.md](stats/037_status_ci_aposentadoria_bash_2026-12-23.md): registra CI #51255630239 aprovada, com 405 testes em Python 3.12/3.14, compileall e sintaxe Bash PASS.
- [stats/038_status_preparacao_auditoria_runtime_politica_2026-12-23.md](stats/038_status_preparacao_auditoria_runtime_politica_2026-12-23.md): define e implementa a coleta runtime somente leitura/sanitizada da política instalada, sem alterar o catálogo ou as configurações.
