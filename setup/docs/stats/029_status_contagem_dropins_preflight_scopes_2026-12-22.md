# 029 — Correção da contagem de drop-ins do preflight

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Commit analisado:** `9839accdce4073c19f87833eb8035c0ef694b9c7`.  
**CI inicial:** [workflow #131 — run 51224398248](https://github.com/RedHatDarrow/lixeira/actions/runs/51224398248).

## Resultado da CI inicial

Ambos os jobs executaram 391 testes e falharam em uma única asserção:
- `test_repository_catalogue_has_the_four_audited_scope_mappings`;
- expectativa registrada: 14 arquivos em `build_desired()`;
- resultado real: 13 arquivos, em Python 3.12 e 3.14.

A compilação Python e as verificações de sintaxe Bash/entrypoint passaram. A falha é uma contagem incorreta no teste, não uma divergência do catálogo nem da geração de produção.

## Contagem correta

O catálogo produz 13 drop-ins: nove já gerenciados e quatro novos padrões de scope. O manifesto identity-v3 não faz parte desse dicionário; sua atualização é a operação separada `UPDATE` do plano transacional.

O plano host esperado continua sendo:
`CREATE=4, KEEP=9, UPDATE=1, REMOVE=0`.

## Correção

A asserção do teste foi ajustada para `len(desired) == 13`. O coletor e o código de produção não foram modificados. A CI do commit de correção ainda está pendente.

## Estado

- Nenhum comando host foi executado.
- Nenhum drop-in, slice, propriedade ou unidade foi alterado.
- `NEXT.sh` permanece ausente.
- Não publicar o handoff antes do reteste aprovado.
