# CI aprovada para a confirmação via terminal controlador

**Data:** 29/12/2026  
**Base:** commit 6be3db437f3b228657be218603740c5e0045e7d1 em main.  
**Workflow:** [#267 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52575843420).

## Validação automatizada

A CI #52575843420 terminou com success nos dois jobs:
- Python 3.12: 551 testes aprovados.
- Python 3.14: 551 testes aprovados.
- compileall e verificações de sintaxe Bash aprovados.

A suíte inclui testes para stdin redirecionado com TTY controlador válido, stdout não interativo, ausência/descritor inválido de /dev/tty, leitura da confirmação pelo terminal controlador e EOF bloqueado.

## Escopo e limites

A CI não executa o coletor no host. O comportamento real do user manager e a aplicação dos drop-ins de prefixo em scopes permanecem sem comprovação. O relatório 028 anterior foi bloqueado antes de qualquer artefato por INTERACTIVE_STDIN_REQUIRED.

O commit de correção removeu NEXT.sh durante a preparação. Não houve execução host nem alteração de catálogo, política persistente, drop-ins, scopes ou aplicativos.

## Próximo passo

Após a CI desta atualização documental, publicar um commit final contendo somente NEXT.sh. A execução seguinte deve ser feita com saída visível e terminal controlador disponível. O stdin pode estar redirecionado; a confirmação literal TESTAR SCOPES APP será lida de /dev/tty. Somente PASS em todos os testes funcionais, preservação e limpeza permite implementar a regra genérica app-.scope.
