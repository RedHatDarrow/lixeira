# 028 — CI da correção de expectativa e preflight read-only dos scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Correção validada:** `f475b81416f989561dae6a6cb2c8c2c92f728213`.  
**CI da correção:** [workflow #130 — run 51223800534](https://github.com/RedHatDarrow/lixeira/actions/runs/51223800534).

## CI da correção

<badge color="success">CI aprovada</badge>

Os dois jobs passaram:
- Python 3.12: 379 testes — PASS.
- Python 3.14: 379 testes — PASS.
- compileall, sintaxe Bash e validação do entrypoint — PASS.

O teste do coletor 012 agora confere Kando, Dolphin, Kitty, Vivaldi e Chromium pelo matcher real e usa somente sufixos sintéticos.

## Coletor de preflight criado

Foi adicionado `tools/info/014_preflight_catalogo_scopes_readonly.py` com testes isolados. Ele valida os quatro padrões scope do catálogo, executa somente `sync --status` e `sync --dry-run`, resume o plano com contagens fixas e compara snapshots do catálogo, manifesto, journal, drop-ins e diretórios envolvidos. O relatório previsto é `log/info/018_fase09_preflight_catalogo_scopes_<timestamp>.txt`.

Contrato de plano esperado: 4 CREATE, 9 KEEP, 1 UPDATE do manifesto, 0 REMOVE. Qualquer divergência será `REVIEW_REQUIRED`, não autorização para aplicar.

## Limites e estado

- Nenhum comando de host foi executado nesta etapa.
- Nenhum drop-in, slice, propriedade runtime ou unidade foi alterado.
- `NEXT.sh` permanece ausente depois de consumir o handoff anterior.
- A CI do novo coletor ainda precisa passar; somente depois será publicado o handoff.
- O preflight não instala nem recarrega systemd; a instalação identity-v3 terá handoff separado após revisão do relatório.
