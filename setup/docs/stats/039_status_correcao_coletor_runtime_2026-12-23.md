# 039 — Correção e ampliação da auditoria de runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Base:** `14ab6c6385d0292189e2aaab685582fa8c0ab6da`.  
**CI inicial:** [workflow #51257921194](https://github.com/RedHatDarrow/lixeira/actions/runs/51257921194).

## Diagnóstico da primeira CI

A compilação Python e a verificação sintática dos scripts Bash passaram nos
dois ambientes. A suíte apontou dois problemas no novo módulo de testes:
- a comparação de política das slices ainda estava inline em `query_slice`,
  embora o teste já esperasse uma função pura para ela;
- o teste Qimgv esperava a regra de serviço padrão, mas o catálogo possui uma
  regra de template explícita, corretamente selecionada pelo matcher real.

A revisão adicional do fluxo encontrou que a segunda consulta (serviços)
substituía o dicionário agregado da primeira (scopes). A junção agora atualiza
somente as chaves do tipo consultado, com regressão que prova que os dois
resultados permanecem presentes.

## Escopo runtime ampliado

A coleta passa a incluir a hierarquia da fase 02: MemoryLow de 4 GiB em
`user.slice`, `user-UID.slice` e `user@UID.service`; 1 GiB em
`session.slice` e `session-graphical.slice`. O caminho/UID são usados apenas
durante as consultas e comparações, nunca no relatório. As duas slices de
sessão são medidas junto à árvore de aplicativos.

## Alterações

- Extraída a função pura `expected_slice_state()` e reutilizada por
  `query_slice()`.
- Testes do matcher distinguem serviço com template explícito (Qimgv) de
  serviço coberto somente pelo grupo padrão.
- Agregação de scopes e serviços corrigida e protegida por teste.
- Comparação system manager/cgroup da hierarquia de 4 GiB incluída, além da
  slice `session.slice`.

## Segurança e estado

A coleta continua estritamente somente leitura, sem phase08 status/dry-run,
instalação, rollback, recovery, daemon-reload, Polkit ou controle de unidades.
Não alterou TOML, drop-ins ou política instalada. CI corrigida e handoff host
permanecem pendentes; `NEXT.sh` não será publicado antes da CI aprovada.
