# Status 005 — Fase 08: revisão da janela de snapshot do coletor 011

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD de referência:** `7e336844cae5f1f4b25479793a3b422ad1fd3f20`  
**CI anterior:** workflow #94 (`51161461603`), 324 testes PASS em Python 3.12 e 324 em Python 3.14.

## Revisão

A revisão estática do coletor `011_inspecionar_metadados_fase08_readonly.py` encontrou que o snapshot inicial e o final eram obtidos consecutivamente, depois das inspeções. Essa sequência não envolvia as verificações realizadas e, portanto, não demonstrava que a coleta inteira preservou o estado observado.

## Correção

- O snapshot inicial agora ocorre antes da compilação e da suíte de testes.
- A inspeção de ancestry, do diretório privado e dos três arquivos privados ocorre dentro dessa janela.
- O snapshot final é coletado após todas as verificações.
- Foi adicionado um teste que verifica explicitamente a ordem: snapshot inicial, compilação, testes, ancestry, diretório, arquivos e snapshot final.

A alteração não amplia o escopo do coletor: ele continua sem abrir conteúdo privado, sem executar comandos da fase 08, sem alterar permissões/ownership e sem invocar systemd, Polkit ou sudo.

## Estado

Esta revisão é uma etapa preparatória de qualidade do diagnóstico. A nova matriz CI é obrigatória antes de adicionar o `NEXT.sh` e solicitar a coleta host. Nenhuma alteração no host foi realizada; não executar `chmod`, `chown`, sync install/rollback ou runner central.
