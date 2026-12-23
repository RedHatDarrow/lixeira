# 033 — Correção do TypeError no gate de instalação dos scopes

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Handoff executado:** bb3f40d4665154ea7e8273ee0ee9c6ceffba4175.  
**Relatório:** nenhum relatório 019 foi criado.

## Diagnóstico

A execução host de ./NEXT.sh terminou com TypeError. A causa foi identificada no coletor 015: collect() chamava install_gate_state() sem fornecer o argumento obrigatório manager_connection_state, embora a consulta read-only ao user manager já tivesse sido feita.

A exceção ocorreu antes da condição que chama sync --install. Assim, o comando de instalação não foi invocado; não houve transação identity-v3 nem daemon-reload nesta tentativa. A ausência de relatório 019 foi confirmada na árvore versionada. Não repetir o NEXT antigo.

## Correção e regressão

- A chamada de install_gate_state() dentro de collect() agora recebe manager_connection_state.
- Foi adicionado teste de fluxo que simula os pré-requisitos e faz a consulta do user manager falhar.
- O teste exige gate BLOCKED, install_attempted: NO, saída da instalação vazia e somente duas chamadas read-only (sync --status e sync --dry-run), sem qualquer chamada sync --install.
- O NEXT.sh consumido foi removido neste commit; não há handoff host ativo enquanto a correção aguarda CI.

**Estado:** correção e teste preparados; CI pendente. Após CI PASS, registrar o resultado e publicar novo NEXT.sh como último commit, apontando para o coletor corrigido.
