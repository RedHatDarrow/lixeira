# Registro de andamento 042 — correção dos testes dependentes do umask

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `e6218a62a9648b173224bec8a2f4dae2ac686dea`  
**Relatório host:** `log/info/007_fase07_auditoria_somente_leitura_20261222T012332_812204Z.txt`

## 1. Evidência da nova coleta

O relatório de 01:23:32 UTC, executado com Python 3.14.10, registra:
- 50 fontes Python compiladas, sem falhas;
- sintaxe Bash da fase 07: PASS;
- suíte com 176 testes e exit code 1;
- quatro erros classificados como `ConflictError`: recuperação de transação PREPARED e três cenários de arquivo legado/status da fase 01;
- catálogo Kando, três drop-ins da fase 07, manifesto legado, dry-run, preflights, OOMD e valores ativos de `memory.low`/`io.weight`: PASS.

A coleta anterior não registrava a classe das exceções; esta execução confirma que os quatro erros têm a mesma classe. A CI anterior passou os quatro casos em Python 3.12 e 3.14, portanto a falha não indica incompatibilidade geral do Python 3.14.

## 2. Diagnóstico no código

A revisão dos quatro cenários identificou uma hipótese consistente e localizada nos fixtures:
- `FileSnapshot` inclui o modo do arquivo na igualdade. O teste de recuperação cria o estado esperado com modo `0644`, mas materializa o arquivo parcial via `Path.write_bytes()`, cujo modo inicial depende do `umask`.
- A fase 01 exige explicitamente modo `0644` em `check_target_metadata()`. Os cenários de arquivo legado criavam os drop-ins com `Path.write_text()` sem fixar o modo.
- Sob um `umask` restritivo, esses arquivos podem nascer como `0600`. A transação/status os rejeita com `ConflictError`, corretamente, pois seus metadados não correspondem ao cenário de teste.

O relatório host não contém o valor do `umask`; portanto, seu valor efetivo não é afirmado neste registro. A dependência implícita dos fixtures, porém, está presente no código e explica a assinatura comum dos quatro erros. A CI será deliberadamente executada com `umask 077` para verificar a correção sob essa condição.

## 3. Alterações desta etapa

- `tests/test_core.py`: o arquivo parcial do cenário de recuperação recebe modo explícito `0644` antes do rollback.
- `tests/test_phase01.py`: os fixtures que representam drop-ins legados exatos recebem modo explícito `0644`. O teste que deliberadamente verifica modo incorreto continua alterando o arquivo para `0600`.
- `.github/workflows/validate-setup.yml`: a suíte completa passa a rodar após `umask 077`, detectando novas dependências acidentais do modo de criação padrão.
- `docs/README-python-setup.md` e este índice registram a causa provável, a correção restrita aos testes e os limites da evidência.

Nenhum código de produção em `setup_core/transaction.py` ou `src/01_session_slice.py` foi alterado. Nenhuma política, catálogo, drop-in ou estado do host foi modificado.

## 4. Validação e continuidade

A CI em Python 3.12 e 3.14, agora sob `umask 077`, ainda está pendente. Se aprovada, o passo seguinte será preparar o commit final com `NEXT.sh` apontando apenas para o coletor sanitizado 009 e solicitar nova auditoria host. A coleta deverá confirmar os 176 testes aprovados, mantendo os checks da fase 07 e sem executar instalação ou rollback.

Este commit intermediário remove `NEXT.sh`; ele será restaurado somente no último commit antes da nova intervenção do usuário. Não executar `07_app_memory_slices.sh --install`, `--rollback` nem o runner central.

**Estado:** hipótese fortemente sustentada pela implementação e pela assinatura dos erros; correção apenas em fixtures; CI restritiva pendente; política funcional inalterada.

---

**Fim do registro 042.**
