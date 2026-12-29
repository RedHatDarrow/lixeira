# 017 — Handoff host da sincronização incremental Ghostty

**Base validada:** commit `2e23d9c91d3484effca94efd48ee7d31f6248243`  
**CI:** run `52421755471`, workflow #237, conclusão SUCCESS.  
**Matriz:** Python 3.12 — 513 testes; Python 3.14 — 513 testes; compileall e sintaxe Bash PASS.

## Sequência de execução

O `NEXT.sh` da raiz foi publicado como último commit desta etapa. Execute `./NEXT.sh` como usuário normal, em terminal interativo diferente do Ghostty (por exemplo, Kitty). O script valida o symlink `PROJETO -> setup/`, os caminhos dos três coletores, python3 e TTY.

1. Executa `014_preflight_catalogo_scopes_readonly.py`, somente leitura. O contrato esperado é exatamente `CREATE=1, KEEP=13, UPDATE=1, REMOVE=0`. Se o preflight não terminar com PASS, o `set -e` interrompe o script e o instalador não é chamado. O relatório esperado é 018.
2. Executa `015_instalar_catalogo_scopes.py` uma vez. O coletor repete os gates identity-v3, confirma catálogo de 11 aplicações/seis regras de scope/14 drop-ins, journal e snapshots, consulta o user manager e exige terminal interativo. Somente com todos os gates READY chama `sync --install`, que cria o drop-in Ghostty e atualiza o manifesto. Se algum gate ou a pós-verificação falhar, o script para. O relatório esperado é 019.
3. Após PASS da instalação, o usuário fecha e reabre manualmente todas as janelas do Ghostty pelo caminho habitual. Mantém o terminal que executa NEXT.sh e confirma no prompt para iniciar `012_auditar_scopes_transitorios_readonly.py`, somente leitura. O relatório esperado é 013. Firefox pode permanecer aberto; nenhuma regra será inferida para ele sem uma unidade real observada.

O script não inicia, encerra, reinicia ou move aplicativos. A reabertura do Ghostty é manual porque scopes já carregados não são movidos retroativamente. Não execute o script em uma janela do Ghostty que será fechada; use outro terminal. Retorne/sincronize os relatórios 018, 019 e 013. Não publique commits adicionais até a análise dessas evidências host.
