# 072 — Correção da integração generic_scope após CI #342

**Data:** 30/12/2026. **Branch:** main. **Commit-base:** 2094f18a228df56d95c49c726d3db1843ef0ab64. **CI:** #342, execução 52787364581.

## Falha identificada

A CI #342 falhou nos dois runtimes depois que o auditor 012 passou a reconhecer nomes app-*.scope sem padrão específico como família generic_scope.

O coletor 023 usa o classificador 012 como parte de sua triagem, mas tem outra finalidade: investigar scopes que não possuem identidade funcional conhecida e correlacioná-los com processos/cgroups. Ao tratar qualquer família diferente de None como allowlisted, passou a descartar generic_scope. Isso causou duas falhas e um erro nos testes 023. O teste do renderer 014 também ainda esperava uma frase de interpretação anterior à implementação das quatro exceções.

## Correção

- O coletor 023 considera None e generic_scope como candidatos à investigação de identidade. Famílias específicas continuam contadas como conhecidas. Fallback de política não equivale a identidade de aplicativo.
- A expectativa do teste 014 foi atualizada para a linha de interpretação emitida: Dolphin, Ghostty, Kando e Kitty são as quatro exceções; demais unidades app-* sem exceção usam graphical.
- README de ferramentas, guia Python e SPEC explicitam a diferença entre classificação de política e identificação funcional.

## Limites

A mudança não afeta o fallback DEFAULT_SCOPE do auditor 012 ou da auditoria runtime 016. Não altera o catálogo, a regra Kando, a política da fase 06 ou qualquer configuração host. NEXT.sh permanece ausente. Nova CI completa obrigatória antes de publicar o handoff de instalação.