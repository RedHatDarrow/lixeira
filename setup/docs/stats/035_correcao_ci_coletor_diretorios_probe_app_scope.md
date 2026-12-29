# Correção do coletor read-only de diretórios da prova app-.scope

**Data:** 29/12/2026  
**Base:** commit 42aa19604249bfe4c6bb2177aa1d8b1a0eb307be.  
**CI inicial:** #274 (52583410600).

## Falhas encontradas

A CI #274 apontou regex dos diretórios dinâmicos com escape duplicado, que não reconhecia nomes válidos, e uma fixture que substituía SYSTEMD_DIR, mas mantinha HOME real e podia interromper a coleta antes dos estados esperados. A revisão também corrige a renderização do relatório para usar quebras de linha reais.

## Correção

- Regex corrigidas e cobertas por testes positivos das três categorias dinâmicas.
- Inspeção de diretórios usa O_NOFOLLOW, descritores e comparação device/inode.
- Diretórios filhos são abertos relativamente ao descritor pai.
- Os testes criam uma árvore HOME temporária completa e exercitam classificação, agregação/redação, symlinks e escrita privada.
- Nenhum conteúdo de arquivo é aberto; só metadados dos nomes-alvo esperados são consultados.

## Estado

CI da correção pendente. Nenhuma execução host foi feita pelo coletor 024; relatório 029 ainda não existe. Nenhum arquivo/diretório do host foi removido ou alterado.
