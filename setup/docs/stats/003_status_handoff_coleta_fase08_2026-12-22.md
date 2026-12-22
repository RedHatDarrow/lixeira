# Status 003 — Fase 08: segunda coleta host read-only

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD base:** `2bfae8ff9a5937e3f9bf6bdb20cc82dcb45e7b28`  
**CI do coletor:** workflow #90 (`51156753406`), 321 testes PASS em Python 3.12 e 321 em Python 3.14.  
**CI da documentação:** workflow #91 (`51158280084`), 321 testes PASS em Python 3.12 e 321 em Python 3.14.

## Motivo da nova coleta

A primeira coleta foi interrompida pelo preflight do diretório privado `~/.local/state/hypr-setup/app-policy`. O relatório não separava owner e modo e classificava os subprocessos que não tinham sido iniciados como ERROR. Essa falha de diagnóstico foi corrigida e aprovada na CI.

## O que a segunda coleta vai medir

O coletor atualizado:
- classifica o owner do diretório como `EXPECTED` ou `OTHER`, sem expor UID;
- classifica o modo como `EXACT_0700` ou `OTHER`, sem expor valores numéricos;
- registra o gate do preflight;
- informa `NOT_RUN` quando o preflight bloqueia um comando, sem tratá-lo como falha do subprocesso;
- somente quando o preflight permitir, executa `08_app_policy.py sync --status` e `sync --dry-run`;
- compara os snapshots antes/depois e grava relatório sanitizado em `setup/log/info/`.

## Execução solicitada

O último commit antes desta solicitação contém `NEXT.sh` executável na raiz. A partir da raiz do repositório, executar:

```bash
./NEXT.sh
```

Executar como usuário normal. Não usar `sudo`.

## Limites e ações proibidas

O coletor não altera owner, permissões, catálogo, manifesto, journal ou drop-ins. Não executa `sync --install`, `sync --rollback`, systemctl, daemon-reload, Polkit, sudo ou o runner central.

Se o relatório indicar owner `OTHER` ou modo `OTHER`, não corrigir com `chown`/ `chmod` ainda. Primeiro revisar a evidência e decidir explicitamente como preservar o estado existente. A coleta não autoriza instalação da fase 08.

## Estado

A segunda coleta ainda não foi executada. Nenhuma instalação, reversão ou mudança persistente de política foi realizada.
