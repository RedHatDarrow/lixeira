# 051 — CI aprovada para identificar o daemon AppManager

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** main, commit eb902cfe4146c3a2a5fe23a908a7bac3926793eb.  
**CI:** #306, execução 52657336763.  
**Tipo:** validação automatizada da extensão read-only; sem coleta ou alteração no host.

## Resultado

<https://github.com/RedHatDarrow/lixeira/actions/runs/52657336763>

A CI #306 foi concluída com sucesso nos dois jobs:

| Validação | Python 3.12 | Python 3.14 |
|---|---:|---:|
| Suíte completa | 570 aprovados | 570 aprovados |
| compileall | PASS | PASS |
| Sintaxe Bash | PASS | PASS |
| Validação condicional de NEXT.sh | PASS | PASS |

## O que foi validado

A extensão compara somente a assinatura de modo daemon do AppManager. O leitor descarta argv[0] byte a byte, compara argv[1] com a única opção allowlisted e consulta apenas um byte adicional para verificar que não há argumentos extras. Nenhum valor bruto é mantido ou persistido.

Um processo com apenas argv[0] é um caso válido e recebe NO. Conteúdo truncado/malformado permanece INVALID; mudanças entre as duas leituras recebem UNVERIFIED. O relatório contém apenas buckets fixos por candidato e globalmente, sem o token de argumento, caminhos, nomes, argv, PIDs ou starttimes.

O código upstream documenta que o daemon pode aguardar seu intervalo de verificação ou operar em modo de notificação. Portanto, YES identifica o modo de execução do daemon, mas não prova que um download/instalação esteja em andamento.

## Estado e próximo passo

- CI #305 falhou por defeitos nos fixtures/semântica do leitor e numa asserção de privacidade; as correções foram aplicadas e aprovadas em #306.
- Nenhuma coleta host foi feita neste passo. Nenhum TOML, drop-in, serviço, slice, cgroup ou política foi alterado.
- A prova mutável de app-.scope continua suspensa por EXISTING_APP_SCOPE_WOULD_CHANGE.
- NEXT.sh permanece ausente nesta etapa documental.
- Próxima etapa: criar NEXT.sh como commit único e final, chamando exclusivamente o coletor 023, e validar esse handoff na CI antes de solicitar a execução host.
