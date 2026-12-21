# Documentação do projeto

Esta pasta reúne as especificações, decisões, instruções e registros históricos da migração Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação mestre normativa e documento de continuidade do projeto. Deve ser lido integralmente antes de qualquer nova implementação.
- [README-python-setup.md](README-python-setup.md): estrutura atual do código Python, comandos do runner e validação.
- [stats/](stats/): diário técnico incremental e obrigatório do projeto. Cada passo material recebe um novo arquivo Markdown com prefixo numérico sequencial (`001_`, `002_`, `003_`...). Os registros descrevem o que foi feito, detalhes da implementação, decisões, validações, evidências, limitações, riscos, estado resultante e continuidade.
  - [001_sintese_consolidada_estado_projeto_2026-12-20.md](stats/001_sintese_consolidada_estado_projeto_2026-12-20.md): baseline histórico que consolidou os registros anteriores; preservar sem reescrita.
  - [002_politica_status_incremental_2026-12-20.md](stats/002_politica_status_incremental_2026-12-20.md): define a política incremental obrigatória e revoga as antigas instruções de status único existentes no registro 001.
  - [003_auditoria_completa_e_correcao_documentacao_2026-12-21.md](stats/003_auditoria_completa_e_correcao_documentacao_2026-12-21.md): auditoria integral da árvore e correção da documentação interna.
- Antes de continuar o projeto, leia **todos** os arquivos existentes em `stats/`, em ordem numérica. Um registro posterior pode atualizar explicitamente uma informação anterior, mas não apaga nem substitui o histórico. O histórico Git é complementar e nunca substitui esses registros. Toda etapa material deve acrescentar um novo arquivo numerado e incluí-lo no mesmo commit das alterações que documenta.

Os relatórios operacionais produzidos pelos coletores em [../tools/migration/](../tools/migration/) e [../tools/info/](../tools/info/) devem ser gravados em [../log/migration/](../log/migration/), não nesta pasta. Esses relatórios são evidências geradas pelos scripts; não devem ser consumidos pelo runner nem editados para simular uma execução diferente.

Os documentos em `stats/` e os relatórios em `../log/migration/` preservam o contexto histórico de cada etapa. Caminhos citados neles podem refletir a estrutura existente quando foram escritos; consulte o README de implementação para os caminhos atuais. Revise os relatórios antes de publicá-los ou compartilhá-los: eles podem conter nomes de unidades, caminhos locais, identificadores de usuário, processos ou estado do sistema. Nunca inclua senhas, tokens ou dados de autenticação.
