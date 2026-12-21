# Registro de andamento 027 — CI aprovada para o diagnóstico estrutural do journal

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit validado:** `acb8bfc4f353539b238781c7a3d6396a013d0e76`  
**Workflow run:** `50926540226`  
**Job:** `python-tests` — `157207963002`  
**Resultado:** success

## Resultado CI

O workflow concluiu com sucesso:

- `bash -n NEXT.sh`: PASS.
- Compilação dos fontes em `setup/src`, `setup/tests` e `setup/tools`: PASS.
- Suíte completa: **143 testes, OK**.

A correção dos escapes do cabeçalho `FORMAT=2` e das fixtures foi incluída no commit validado. O classificador estrutural e a extração de classes de exceção passaram na suíte.

## Escopo

O coletor 008 executa a leitura do journal somente como usuário normal, com limite de tamanho, `O_NOFOLLOW`, verificação de identidade do descritor e classificação por códigos fixos. Nenhum conteúdo ou valor será registrado. A operação não converte, remove, substitui ou reescreve o journal.

A documentação foi ajustada para descrever somente os campos efetivamente emitidos pelo relatório; não há campo de versão do Python.

## Próxima etapa

Após sincronizar `main`, executar `bash NEXT.sh` como usuário normal. O próximo relatório 006 deverá identificar a categoria estrutural do journal e as classes de exceção dos quatro testes que falharam na execução anterior.

Somente depois dessa evidência será decidido se é apropriado reconhecer o journal legado no modo de leitura ou se ele requer recuperação manual específica. Não executar `--install` nem `--rollback`. A fase 07 permanece bloqueada.

A SPEC não foi alterada: não houve mudança de política funcional.

---

**Fim do registro 027.**
