# Registro de andamento 025 — diagnóstico do journal root e refinamento do coletor 008

**Data:** 21/12/2026  
**Branch:** `main`  
**HEAD-base:** `7c3977d27f9bf34dd20ea816ed4b0e29befa0d3c`  
**Estado da CI:** pendente neste commit

## Evidência host revisada

O relatório `log/info/006_fase05_diagnostico_somente_leitura_20261221T232332_378815Z.txt` registra:

- 138 testes, com quatro erros identificados.
- Os testes afetados são: recuperação de transação PREPARED em `test_core`, preservação de arquivo legado em rollback da fase 01, aceitação de arquivo legado em status da fase 01 e rejeição de divergência de cgroup no status da fase 01.
- A classe de exceção apareceu como `UNKNOWN` nos quatro casos; portanto, suas causas específicas continuam indeterminadas.
- Fase 05 `--status` e `--dry-run` falharam com `ROOT_JOURNAL_INVALID`.
- Não houve instalação, rollback, escrita persistente/runtime, ação Udev, controle do zram, chamada Polkit ou reload/restart.

## Análise do journal

O código Python da fase 05 emite `ROOT_JOURNAL_INVALID` somente quando o arquivo de journal existente passa pelas verificações de tipo, proprietário, modo e limite de tamanho, mas falha na decodificação UTF-8 ou JSON. Um journal com estrutura JSON válida, mas schema/política incompatível, recebe outro código.

O histórico da implementação Bash anterior foi consultado. Ela gravava no mesmo caminho `/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest` um journal textual linha a linha, iniciado por `FORMAT=2`, com estado, flags de criação, hashes e snapshots dos sete sysctls. A implementação Python atual passou a esperar JSON. Essa divergência é uma explicação provável para o código observado, mas o conteúdo real do arquivo ainda não foi lido/confirmado como formato legado.

Não alterar, apagar, substituir ou converter o journal. Sua função original de recuperação pode depender dele; o parser Python não fornece evidência suficiente para autorizar qualquer mutação.

## Refinamento do coletor 008

O coletor é ampliado para:

- Classificar o journal por leitura limitada, `O_NOFOLLOW`, verificação de identidade do descritor e categorias fixas: ausente/inseguro, UTF-8 inválido, JSON inválido, JSON válido ou estrutura antiga `FORMAT=2` validada/incompleta, diferenciando estado PREPARED/COMMITTED.
- Não registrar bytes, strings, caminhos internos, hashes, valores, owner, mode ou tamanho.
- Reconhecer tipos de exceção como `ExceptionGroup`, `SystemExit`, `KeyboardInterrupt` e `StopIteration`, sem preservar mensagens ou tracebacks.
- Registrar apenas a versão major/minor do Python para comparar o ambiente host com CI.

Testes novos exercitam o parser estrutural do formato antigo e a redução dos tipos de exceção. Nenhuma lógica de instalação/rollback da fase 05 é alterada.

## Próxima etapa

Após aprovação no GitHub Actions, executar `bash NEXT.sh` como usuário normal, após sincronizar `main`. Revisar o novo relatório 006 para confirmar se o journal é um formato legado íntegro ou um arquivo realmente inválido, e identificar os tipos de exceção dos testes. Só então decidir a compatibilidade/recuperação segura.

A fase 07 permanece bloqueada. A SPEC não foi alterada: nenhuma política funcional foi aprovada ou modificada nesta etapa.
