# Status 013 — CI aprovada para auditoria de scopes transitórios

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit do coletor:** `f506442e3458bcebfe16d769c780abb9fa9d37d9`  
**CI:** workflow #105 (`51172357858`)  
**Estado:** CI PASS; handoff host a seguir; coleta ainda NÃO EXECUTADA.

## 1. Resultado da CI

Os dois jobs do workflow #105 terminaram com sucesso:
- Python 3.12 — PASS.
- Python 3.14 — PASS.

Em ambos passaram validação de sintaxe do `NEXT.sh` quando presente, sintaxe Bash legada da fase 07, compilação dos fontes Python e suíte completa de testes. A nova suíte dedicada do coletor 012 inclui 16 casos focados de allowlist, descarte de dados dinâmicos, comparação com o matcher de produção, comandos read-only, buckets de estado e escrita privada do relatório.

## 2. Estado do repositório

O commit `f506442` adicionou:
- `tools/info/012_auditar_scopes_transitorios_readonly.py`;
- `tests/test_info_collector_012.py`;
- SPEC v1.70, documentação de ferramentas e guia de implementação;
- status 012 com a preparação e o contrato do coletor.

O catálogo `data/app-policy.toml` não foi modificado. O root `NEXT.sh` continua ausente neste commit preparatório.

## 3. Próximo passo

Preparar um commit final contendo o `NEXT.sh` que invoca somente o coletor 012. Ele deve ser o último commit antes de solicitar execução local. Após esse handoff, não criar commits até receber e analisar o relatório `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`.

A execução deve ocorrer como usuário normal, na sessão gráfica habitual, sem sudo. Não executar instalação/rollback, reload, start/stop/restart, `set-property`, Polkit, runner central ou comandos que alterem política. Para capturar Ghostty, seguir o caminho via Rofi já conhecido, sem criar carga artificial.
