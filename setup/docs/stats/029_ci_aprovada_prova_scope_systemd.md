# CI aprovada e preparação do novo handoff app-.scope

**Data:** 29/12/2026  
**Base:** commit `d4fea591e45def8b6484ab5896e3e1b864c85f5b` em `main`.  
**Workflow:** [#263 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52520718706).

## Validação automatizada

A execução #52520718706 terminou com `success`. Os dois jobs foram aprovados:

- Python 3.12: 547 testes, compileall e verificações Bash PASS.
- Python 3.14: 547 testes, compileall e verificações Bash PASS.
- O passo de sintaxe do `NEXT.sh` também passou com a ausência intencional do arquivo durante a pré-validação.

As exceções exibidas em alguns testes de rollback são falhas simuladas e esperadas pelas fixtures; os testes correspondentes terminaram em `ok`, e a suíte completa aprovou.

## Escopo e limites

A CI valida compilação, testes e sintaxe. Não executa a prova no host nem demonstra a aplicação dos drop-ins no user manager real. A regra genérica `app-.scope` continua sem validação funcional.

O commit de preparação removeu `NEXT.sh`. Nenhum comando host, drop-in temporário ou política persistente foi executado ou alterado por esta etapa.

## Próximo passo

Publicar um commit final contendo somente o novo `NEXT.sh`, após as mudanças de código e documentação já aprovadas. Depois da sincronização local, executar `./NEXT.sh` em terminal TTY, como usuário normal, e digitar exatamente `TESTAR SCOPES APP` quando solicitado. Não usar sudo nem abrir/fechar aplicativos durante a prova. A implementação produtiva só será autorizada por um relatório 028 com todos os checks funcionais e de limpeza em PASS.
