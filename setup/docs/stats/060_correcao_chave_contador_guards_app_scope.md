# 060 — Correção da chave dos contadores de guards app-scope

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Base:** `main`, commit `c5cc2a5b12819c836a6e1ba8dddda18c7757f673`.

## Resultado da primeira CI do diagnóstico granular

A CI #320 (execução `52674202455`) passou por sintaxe Bash e `compileall`, mas falhou nos testes Python 3.12 e 3.14. Os três erros ocorreram na nova verificação granular: a função lia `existing_app_scope_guard_filename_present_total`, enquanto o esquema declarado usava `existing_app_scope_guard_dropinpaths_filename_present_total`. O resultado foi `KeyError`, sem falha de compilação.

## Correção

A referência da função foi alinhada à chave declarada e emitida pelo relatório. As regressões já cobrem a execução da verificação para:
- caminho esperado ausente;
- propriedades efetivas divergentes;
- mesmo nome de arquivo sob outro caminho;
- falha de consulta ao user manager;
- relatório agregado sem identidades ou caminhos.

A correção não altera o critério de aprovação, não relaxa a verificação dos guards e não muda limpeza, política OOMD ou regras de produção.

## Estado e próximo passo

A CI de reteste ainda está pendente. `NEXT.sh` continua ausente; só será publicado em commit isolado depois da aprovação nos dois runtimes. A nova coleta host continua necessária para determinar a causa real do FAIL do relatório 028 anterior.
