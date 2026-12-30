# 053 — Correção dos testes da inclusão AppManager

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** main, commit `f351731f3a0ac918900712a19ba27b85aabca5a1`.  
**CI:** #310, execução 52661023745.  
**Tipo:** correção de fixtures e expectativas; sem alteração host.

## Resultado da CI #310

Os dois jobs, Python 3.12 e Python 3.14, falharam com as mesmas duas falhas. Sintaxe Bash e compileall passaram; a suíte executou 571 testes.

1. O teste de alinhamento do AppManager em `test_info_collector_012.py` tinha separadores de linha duplamente escapados no fixture. O parser recebeu uma única linha em vez das cinco propriedades systemd; o teste agora usa os escapes Python de newline corretos.
2. O preflight 014 ainda validava os totais anteriores à inclusão do AppManager. Os valores de catálogo foram atualizados de 11 para 12 aplicações, de 6 para 7 regras de scope e de 14 para 15 drop-ins desejados, incluindo a fixture de resumo.

As falhas não apontaram problema na regra específica `app-com.github.AppManager-.scope`, no matcher de produção ou na transação identity-v3. Não foi executado sync, daemon-reload, instalação ou qualquer comando no host.

## Estado

O commit corretivo atualiza somente fixtures/expectativas e documentação de estado. A CI de reteste ainda está pendente. O `NEXT.sh` permanece ausente até o código e a documentação passarem integralmente.
