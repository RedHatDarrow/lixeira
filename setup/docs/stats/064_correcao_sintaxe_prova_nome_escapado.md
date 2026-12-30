# Correção de sintaxe da prova de nome escapado

**Data:** 30/12/2026. **Branch:** `main`. **Base:** revisão `2f9db302619321761a9d96d9bdde310259c9095f`.

## Evidência da CI #329

A execução `52694153878` falhou nos dois jobs, Python 3.12 e Python 3.14, antes da execução dos testes. O `compileall` reportou `SyntaxError: expected 'except' or 'finally' block` na linha da mensagem de controle escapado: a linha `print` estava um nível de indentação acima dos outros comandos que pertencem ao bloco `try`.

## Correção

A mensagem foi alinhada ao bloco `try`. Também foi removida uma variável local declarada/atribuída mas não utilizada. A notação documental do identificador escapado permanece `\x2d`, com uma única barra invertida literal, sem alterar a string Python que gera o ID.

## Escopo preservado

Nenhum comportamento da prova foi relaxado. O controle de nome escapado continua obrigatório e verifica os drop-ins genérico e específico, identidade do guard e propriedades iniciais de Slice/OOM. Nenhum catálogo, política de produção, drop-in OOMD ou arquivo do host é alterado. O `NEXT.sh` permanece ausente até a CI completa aprovar esta revisão.
