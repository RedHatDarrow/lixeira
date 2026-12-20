# Documentação do projeto

Esta pasta reúne as especificações, decisões, instruções e registros históricos da migração Omarchy → CachyOS + Hyprland.

- [SPEC.md](SPEC.md): especificação mestre normativa e documento de continuidade do projeto. Deve ser lido integralmente antes de qualquer nova implementação.
- [README-python-setup.md](README-python-setup.md): estrutura atual do código Python, comandos do runner e validação.
- [stats/](stats/): registros cronológicos de decisões, implementação, auditoria e estado do projeto.

Os relatórios operacionais produzidos pelos coletores em [../tools/migration/](../tools/migration/) devem ser gravados em [../log/migration/](../log/migration/), não nesta pasta. Esses relatórios são evidências geradas pelos scripts; não devem ser consumidos pelo runner nem editados para simular uma execução diferente.

Os documentos em `stats/` e os relatórios em `../log/migration/` preservam o contexto histórico de cada etapa. Caminhos citados neles podem refletir a estrutura existente quando foram escritos; consulte o README de implementação para os caminhos atuais. Revise os relatórios antes de publicá-los ou compartilhá-los: eles podem conter nomes de unidades, caminhos locais, identificadores de usuário, processos ou estado do sistema. Nunca inclua senhas, tokens ou dados de autenticação.
