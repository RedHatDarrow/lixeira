# Status 006 — Fase 08: handoff da inspeção dos metadados privados

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD base:** `39adf2362ecc916c419e769788607fb4166d56ec`  
**Coletor:** `tools/info/011_inspecionar_metadados_fase08_readonly.py`  
**CI do coletor corrigido:** workflow #95 (`51162193457`), 325 testes PASS em Python 3.12 e 325 em Python 3.14.

## Objetivo

Identificar, sem abrir conteúdo, se os metadados do manifesto identity-v3 e dos journals da fase 08 também precisam de correção. O relatório anterior apontou owner esperado e modo de diretório diferente de 0700, mas não conseguiu verificar os arquivos internos.

## O que a coleta fará

O `NEXT.sh` na raiz muda para `setup/` e executa somente o coletor 011. Ele compila os fontes Python em memória, roda a suíte completa, verifica ancestry, classifica por `lstat` os metadados de `manifest.json`, `identity-transaction.json` e `last-transaction.json`, e compara snapshots antes/depois que abrangem a coleta inteira.

Os estados são sanitizados. Nenhum conteúdo, hash, caminho absoluto, UID/GID ou valor numérico de modo é gravado no relatório.

## Execução solicitada

Na raiz do repositório, como usuário normal:

```bash
./NEXT.sh
```

Não usar `sudo`.

## Limites

A coleta não executa os modos `sync --status`, `sync --dry-run`, `sync --install` ou `sync --rollback`. Também não altera owner, permissões ou conteúdo; não chama systemd, Polkit, sudo ou o runner central.

**Não executar `chmod` ou `chown` ainda.** A decisão sobre o diretório e os arquivos privados será tomada somente depois de revisar o relatório. Nenhum commit será feito enquanto esta execução e o envio do resultado estiverem pendentes.
