# 023 — CI da consolidação Identity V3

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Commit validado:** `26cf183ccb09bc7fe07fde594e3c0d4d465c15ce`.  
**Workflow:** [Validate setup project — execução #125](https://github.com/RedHatDarrow/lixeira/actions/runs/51219201063).

## Resultado

<badge color="success">CI aprovada</badge>

Os dois jobs terminaram com sucesso:

| Ambiente | Suíte completa | Compilação Python | Sintaxe Bash/entrypoint |
|---|---:|---|---|
| Python 3.12 | 374 testes — PASS | PASS | PASS |
| Python 3.14 | 374 testes — PASS | PASS | PASS |

Os logs de ambos os jobs registram `Ran 374 tests` e `OK`. Também passaram as etapas de compilação de todas as fontes Python, validação de sintaxe do stub legado da fase 07 e validação do entrypoint raiz. Como `NEXT.sh` foi intencionalmente removido, a etapa do workflow verificou corretamente o caso de entrypoint ausente.

## Estado consolidado

- O relatório 017 continua sendo a evidência primária da migração executada pelo `NEXT.sh`; este status não substitui nem reinterpreta aquele relatório.
- A SPEC está na versão 1.81 e o índice documental aponta para os status 001–023.
- `NEXT.sh` permanece ausente: não há coleta ou comando de host pendente nesta etapa.
- `data/app-policy.toml`, os drop-ins e as configurações/runtime do sistema não foram alterados.
- Os status anteriores, inclusive 022, permanecem imutáveis.

## Próxima continuidade

A transição legacy→identity-v3 e sua consolidação automatizada estão encerradas. Retomar a revisão da fase 09 sobre scopes e serviços transitórios. Usar o relatório 013 apenas como fotografia temporal e exigir evidência atual por unidade antes de alterar o catálogo; Chromium, Dolphin/KIO e Ghostty continuam sem mapeamento novo confirmado.
