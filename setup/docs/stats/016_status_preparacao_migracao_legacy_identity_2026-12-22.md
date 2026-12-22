# Status 016 — Preparação da transição explícita legacy→identity-v3

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `0bd1ed030322fdc0eaa5c25156a7ea73d0cc909a`  
**Arquivos:** `src/08_app_policy.py`, `tests/test_phase08.py`  
**Estado:** implementação/testes preparados; CI pendente; nenhuma execução no host.

## 1. Contrato da transição

A nova opção `sync --migrate-legacy` é separada de `--install` e exige TTY + confirmação literal `REANCORAR FASE08 LEGADO`. O aviso informa que o journal antigo não contém inode e que conteúdo idêntico não prova a identidade histórica dos objetos. A ação ancora apenas os inodes atuais depois de validar novamente o estado exato.

Pré-condições:
- estado privado existente, owner atual e modo 0700;
- manifesto e journal legado presentes, arquivos regulares, owner/group atuais, modo 0600 e link count 1;
- manifesto legado com conjunto de campos conhecido;
- catálogo e todos os drop-ins exatamente iguais ao estado content-only registrado;
- drop-ins owner/group atuais, modo 0644 e link count 1;
- ausência do journal identity-v3 e da regra experimental de prefixo.

Plano identity-v3:
- `KEEP` para todos os drop-ins; nenhum conteúdo, inode ou metadata é reescrito;
- `UPDATE` do manifesto, adicionando `transaction_kind=identity-mutation-v3` e preservando a descrição de política;
- `REMOVE` transacional do `last-transaction.json`, com backup no diretório privado.

A transação não chama systemd, daemon-reload, Polkit, sudo, install ou runner central. O catálogo não é modificado.

## 2. Integridade depois da migração

O verificador identity-v3 aceita um único alvo especial fora da raiz systemd: o registro REMOVE de `state/last-transaction.json`. Ele exige o caminho exato, parent identity igual ao diretório privado, backup name no formato gerado pelo transactor, caminho original ausente e backup com a identidade anterior exata. Qualquer outro alvo fora das raízes systemd/estado é recusado.

`sync --status` e `sync --dry-run` verificam esse backup enquanto a geração de migração continua ativa. A geração inicial pode ser revertida sem reancoragem KEEP: `sync --rollback` restaura o manifesto e o journal legados e remove o journal identity-v3. Depois de uma geração identity-v3 normal ser confirmada, a limpeza/rollback segue o ciclo comum do transactor.

## 3. Testes adicionados

A suíte temporária de fase 08 cobre:
- migração exata e verificação de que os drop-ins mantêm seus inodes;
- status e dry-run depois da migração;
- rollback que restaura o estado legado;
- recusa de drift no catálogo/drop-in e de metadados privados diferentes antes da confirmação;
- confirmação TTY e frase exata;
- detecção de substituição do backup legado por outro inode com os mesmos bytes;
- reconhecimento da nova opção pela CLI.

A CI Python 3.12/3.14 deste commit ainda precisa aprovar. Não executar a transição no host, não alterar `app-policy.toml` e não chamar install/rollback como teste. Após CI aprovada, publicar um handoff separado com `NEXT.sh` por último e sem commits enquanto aguarda o resultado do host.
