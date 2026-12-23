# 071 — CI aprovada para o catálogo nodev e preparação do quinto handoff

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Implementação:** `69b6d5707452dcd99ecfbd557b9cbe245b4f87c3`.  
**Correção de teste:** `b21c01254b7b6c94212d506492e161650c7be930`.  
**CI inicial:** #193 (`51421152165`).  
**CI aprovada:** #194 (`51421600987`).

## Falha da primeira CI

A CI #193 compilou os fontes e validou a sintaxe Bash, mas a suíte falhou
nos dois runtimes no teste
`test_nodev_filesystem_catalog_parser_is_strict_and_does_not_classify_fuseblk`.
A string fixture usava escapes de newline duplicados e entregava uma única
linha literal ao parser. Nenhum erro de produção foi identificado.

## Correção e validação

A fixture foi substituída por uma composição explícita de cinco linhas,
e o teste agora valida a contagem de `splitlines()` antes de chamar o
parser. A correção alterou somente
`tests/test_info_collector_018.py`.

A CI #194 concluiu com sucesso:
- Python 3.12: 470 testes aprovados;
- Python 3.14: 470 testes aprovados;
- `compileall`: PASS;
- sintaxe do `NEXT.sh`, quando presente: PASS;
- sintaxe de todos os scripts Bash mantidos: PASS.

## Próximo handoff

O `NEXT.sh` permanece ausente nesta etapa. Depois deste registro
documental e de sua CI, será publicado um novo `NEXT.sh` como commit
isolado final. Ele executará somente
`tools/info/018_diagnosticar_capacidade_io_readonly.py`, como usuário
normal e sem sudo.

A quinta coleta verificará se a montagem local não resolvida na coleta
anterior consta como filesystem `nodev` em `/proc/filesystems`. O novo
catálogo é consumido somente em memória; o relatório contém estado e
contagens, não nomes de filesystem. Caso o catálogo falhe na leitura ou
validação, o coletor mantém topologia incompleta e capacidade UNKNOWN.

## Limites

Nenhum scheduler, IOCost, IOAccounting, controlador, cgroup, unidade,
slice, IOWeight, catálogo de aplicativos ou política foi alterado. O
`NEXT.sh` será o último commit antes de solicitar a coleta host, e
nenhum commit adicional será publicado até a sincronização e revisão do
relatório.
