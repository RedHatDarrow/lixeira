# 073 — Handoff final para instalação da regra genérica app-*.scope

**Data:** 30/12/2026. **Branch:** main. **Implementação:** 2094f18a228df56d95c49c726d3db1843ef0ab64. **Correção:** 4a590a5023e9ad4768d3212ccbda06d8e287b3be. **CI:** #343, execução 52788265645.

## CI

A CI #343 aprovou os dois jobs: 589 testes em Python 3.12 e 589 em Python 3.14, compileall e sintaxe Bash PASS. A correção mantém generic_scope como fallback de política para 012/016 e como candidato sem identidade para a auditoria de processos/cgroups 023.

## NEXT.sh final

O NEXT.sh foi publicado isoladamente como último commit antes da execução host. Ele valida o symlink PROJETO, a árvore setup/, usuário normal, terminal interativo e existência das ferramentas. Executa em ordem:

1. 014_preflight_catalogo_scopes_readonly.py — valida catálogo, manifesto, snapshot e plano, sem instalar.
2. 015_instalar_catalogo_scopes.py — repete os gates, chama sync --install no máximo uma vez e faz pós-verificação read-only.
3. 012_auditar_scopes_transitorios_readonly.py — fotografia sanitizada das unidades após a sincronização.

O script usa Python com -B, não chama sudo/Polkit, não pede confirmação digitada e não encerra/reinicia aplicativos.

## Plano e preservações

- CREATE=1: drop-in genérico app-.scope.
- KEEP=12: drop-ins existentes mantidos.
- UPDATE=1: manifesto identity-v3.
- REMOVE=2: regras gráficas específicas antigas de Chromium e Vivaldi.
- AppManager não é remoção: não estava no manifesto instalado.
- Total final esperado: 13 drop-ins gerenciados.
- O drop-in OOMD da fase 06 deve permanecer intacto.

Unidades app-* que já estiverem carregadas podem manter Slice/OOM anteriores até serem recriadas naturalmente. O script não fecha nem reinicia aplicações.

## Relatórios e estado

Relatórios esperados em setup/log/info/: 018_fase09_preflight_catalogo_scopes_*, 019_fase09_instalacao_catalogo_scopes_* e 013_auditar_scopes_transitorios_*. A instalação host ainda não foi executada. Após publicar este handoff, não fazer novos commits até receber e analisar os relatórios.