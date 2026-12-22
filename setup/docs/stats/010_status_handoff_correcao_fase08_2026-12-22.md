# Status 010 — Fase 08: handoff final da correção restrita e auditoria

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD base:** `6e9d5f0a03001adc7906d2869157f27bbcbb716a`  
**Manutenção:** `tools/maintenance/001_reparar_modo_diretorio_fase08.py`  
**Auditoria seguinte:** `tools/info/010_auditar_fase08_readonly.py`

## CI aprovada

- Workflow #98 (`51165813202`): 329 testes PASS em Python 3.12 e 329 em Python 3.14; inclui os quatro testes da manutenção restrita.
- Workflow #99 (`51166036882`): remoção do `NEXT.sh` anterior aprovada nos dois jobs.
- Workflow #101 (`51166763538`): 330 testes PASS em Python 3.12 e 330 em Python 3.14; inclui a regressão do marcador legado `OK`.

## Execução solicitada

O commit final adiciona `NEXT.sh` executável na raiz. Execute a partir da raiz do repositório:

```bash
./NEXT.sh
```

Como usuário normal, sem `sudo`.

## Ordem e limites

1. A manutenção revalida ancestry, symlinks, owner, modo, metadados do manifesto/journal legado e ausência do journal identity-v3. Somente se tudo corresponder à evidência revisada, aplica `fchmod(0700)` ao descritor do diretório privado.
2. A ferramenta verifica identidade do diretório e invariância dos metadados dos arquivos internos, e grava um relatório sanitizado `012_fase08_modo_privado_<timestamp>.txt`.
3. Somente se a manutenção concluir com sucesso, `NEXT.sh` executa o coletor 010, que roda compilação/testes e apenas `sync --status` e `sync --dry-run`, com snapshots antes/depois.

Não há `chown`, chmod recursivo, alteração de conteúdo, instalação, rollback, systemd, Polkit, sudo ou execução do runner central. Se as pré-condições mudarem, a manutenção aborta sem tentar corrigir. Nenhum commit será feito enquanto os relatórios host estiverem pendentes.
