# 045 — CI do relatório autossuficiente e regressão sem leitura de comm

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `30eaf751d869316ef0a1f60b562ed7b92bfe775e`.  
**Implementação:** commit `30eaf751d869316ef0a1f60b562ed7b92bfe775e`.  
**CI:** #296 — `52638870606`.

## Validação da implementação

A CI #296 concluiu com sucesso:
- Python 3.12: **563 testes aprovados**.
- Python 3.14: **563 testes aprovados**.
- `compileall`, sintaxe Bash e validação do entrypoint: PASS.

O relatório 027 agora contém detalhes anônimos por candidato, ligando ordinais locais à família/prefixo fixos, resultado da consulta, Slice/OOM categorizados e quantidade de processos. A saída do terminal foi removida do coletor; o relatório é a única evidência necessária para a revisão remota.

## Regressão de minimização de dados

O código deixou de consultar `/proc/PID/comm` e removeu o rótulo de processo da estrutura interna. O teste adicional torna `comm` ausente em um processo que deve ser associado, comprovando que a correlação funciona com cgroup e identidade PID/starttime sem depender desse dado.

A mudança de teste e a sincronização documental deste registro foram publicadas juntas; a CI #297 ainda está pendente.

## Próximo passo

Após CI #297 aprovada, publicar `NEXT.sh` como commit isolado final, executando somente o coletor 023. Não é necessário fechar AppManager, Desktop Plus ou qualquer serviço auxiliar. O usuário deverá sincronizar e enviar somente o relatório 027; nenhuma saída do terminal será solicitada. A prova mutável de `app-.scope` continua suspensa até a análise das políticas efetivas.
