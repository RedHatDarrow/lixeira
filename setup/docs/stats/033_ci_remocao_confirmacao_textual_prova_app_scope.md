# CI aprovada — remoção da confirmação textual da prova app-.scope

**Data:** 29/12/2026  
**Base de código:** `570184e1f1adbc8c46ae00191e0877ee81246a27`.  
**Workflow:** [#270 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52579420473).

## Validação automatizada

A CI terminou com sucesso nos dois ambientes:
- Python 3.12: 547 testes aprovados.
- Python 3.14: 547 testes aprovados.
- `compileall`, sintaxe dos scripts Bash retidos e validação do entrypoint NEXT quando presente: aprovados.

O novo teste de preflight comprova, com dependências isoladas, que a prova não depende de TTY nem de confirmação digitada.

## Escopo e limites

A CI valida o código e a suíte automatizada, mas não executa o teste no host nem demonstra ainda como o user manager aplica drop-ins genéricos de prefixo a scopes.

Nenhum drop-in temporário, scope de teste, daemon-reload, catálogo ou política persistente foi alterado nesta etapa.

## Próximo passo

Publicar o root `NEXT.sh` em commit isolado final e executar a prova como usuário normal. A execução manual do script é suficiente; não haverá prompt ou frase adicional. A implementação produtiva de `app-.scope.d` depende de relatório 028 com todos os testes funcionais e de limpeza em PASS.
