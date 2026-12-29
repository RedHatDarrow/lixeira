# 046 — CI aprovada da regressão sem comm e preparação do handoff

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `6070232853b62701d89d66ac095cb72abbf3b140`.  
**Implementação do relatório:** `30eaf751d869316ef0a1f60b562ed7b92bfe775e`.  
**CI de implementação:** #296 — `52638870606`.  
**CI da regressão/documentação:** #297 — `52639278154`.

## Validação

A CI #296 aprovou a implementação do relatório autossuficiente:
- Python 3.12: 563 testes.
- Python 3.14: 563 testes.
- `compileall`, sintaxe Bash e validação de NEXT: PASS.

A CI #297 aprovou a regressão de minimização de dados e sincronização dos guias:
- Python 3.12: **563 testes aprovados**.
- Python 3.14: **563 testes aprovados**.
- `compileall`, sintaxe Bash e validação do entrypoint: PASS.

A nova fixture remove `/proc/PID/comm` de um processo que deve ser associado ao scope. A correlação continua aprovada por cgroup e identidade PID/starttime, comprovando que o coletor não depende desse rótulo.

## Handoff

O coletor 023 não imprime unidades ou nomes de processos no terminal. Ele grava no relatório 027, por candidato, ordinal local, família/prefixo allowlisted, estado da consulta, Slice/OOM em buckets e quantidade de processos associados. Falhas de consulta permanecem `REVIEW_REQUIRED`, mas são ligadas ao candidato por categoria fixa, sem nome ou saída bruta.

A etapa de documentação desta aprovação será validada pela CI #298. Depois disso, publicar apenas o `NEXT.sh` em commit isolado final; ele chamará exclusivamente o coletor 023. O usuário não precisa encerrar AppManager, Desktop Plus ou serviços auxiliares e deverá sincronizar/enviar somente o relatório 027, sem copiar saída do terminal. Não haverá commits depois do NEXT final enquanto a coleta host estiver pendente.

A prova mutável `002_validar_dropin_app_scope.py` continua suspensa até a análise das políticas efetivas de todos os scopes e a demonstração de preservação.
