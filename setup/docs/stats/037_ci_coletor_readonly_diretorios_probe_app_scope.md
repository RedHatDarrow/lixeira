# CI aprovada — diagnóstico read-only dos diretórios da prova app-.scope

**Data:** 29/12/2026  
**Base de código:** e6990ff6606f90c0fca175f5cdc62e73b9327828.  
**Workflow:** [#276 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52585643841).

## Validação automatizada

A CI terminou com sucesso:
- Python 3.12: 551 testes aprovados.
- Python 3.14: 551 testes aprovados.
- compileall, sintaxe dos scripts Bash retidos e validação do entrypoint NEXT quando presente: aprovados.

Os testes incluem padrões positivos/negativos das três categorias dinâmicas, inspeção nofollow com comparação device/inode, presença por metadados dos arquivos-alvo, agregação sem nomes/paths/conteúdo e escrita privada do relatório.

## Escopo e limites

A CI não executa o coletor no host. O diretório reservado que bloqueou a prova 028 ainda não foi classificado; nenhum diretório ou arquivo foi removido/modificado. O relatório 029 ainda não existe.

## Próximo passo

Publicar NEXT.sh isolado para executar somente o coletor read-only 024. Revisar o relatório 029 antes de ajustar ou repetir qualquer prova de mutação. A implementação de app-.scope genérico continua condicionada ao relatório 028 com todos os testes funcionais, preservação e limpeza em PASS.
