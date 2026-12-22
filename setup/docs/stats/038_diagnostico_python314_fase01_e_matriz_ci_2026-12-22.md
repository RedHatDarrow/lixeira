# Registro de andamento 038 — diagnóstico dos erros host e validação Python 3.14

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `e0b4a7b7408f38272ea55312b14acae4bd658020`  
**Relatório host:** `log/info/007_fase07_auditoria_somente_leitura_20261222T011132_859375Z.txt`

## 1. Evidência host mais recente

A coleta das 01:11:32 UTC confirma:
- Python sources: 50 compilados, zero falhas;
- Bash fase 07: sintaxe PASS;
- catálogo Kando: PASS;
- drop-ins app.slice, app-graphical.slice e app-interactive.slice: EXACT;
- manifesto fase 07: VALID_COMMITTED; ainda sem device/inode;
- dry-run fase 07: PASS;
- preflight privado: PASS;
- user manager/runtime: PASS;
- OOMD: PASS;
- memory.low e io.weight reais: PASS;
- drop-ins Kando service/scope: EXACT; override legado: MISSING;
- unittest: 176 testes, exit code 1, quatro ERROR.

Os quatro identificadores são:
1. `test_core.TransactionTests.test_prepared_transaction_can_be_recovered_after_interruption`;
2. `test_phase01.Phase01Tests.test_existing_exact_legacy_file_is_kept_by_rollback`;
3. `test_phase01.Phase01Tests.test_status_accepts_exact_legacy_file_without_claiming_ownership`;
4. `test_phase01.Phase01Tests.test_status_rejects_effective_cgroup_mismatch`.

A classe de exceção veio como UNKNOWN, pois o parser sanitizado reconhecia apenas o nome simples no início da linha. É provável que o formato do traceback do host use nome qualificado pelo módulo e/ou indentação; isso ainda será confirmado pela próxima coleta. Não registrar mensagens nem tracebacks brutos.

## 2. Alterações desta etapa

- `tools/info/009_auditar_fase07_readonly.py`: o extrator agora aceita classe de exceção qualificada por um ou mais módulos e linha indentada; grava somente o identificador final da classe. O relatório inclui `python_runtime` no formato major.minor.patch, sem outros dados do ambiente.
- `tests/test_info_collector_009.py`: fixtures cobrem nomes como `setup_core.errors.PermissionError`, `builtins.AssertionError`, indentação e a presença do campo de versão sanitizado.
- `.github/workflows/validate-setup.yml`: a suíte agora executa em matriz Python 3.12 e 3.14, além das verificações Bash e compileall. Isso permite comparar o runtime local 3.14 com a geração usada anteriormente pelo CI.
- documentação em `tools/info/README.md`, `log/info/README.md`, `docs/README-python-setup.md` e índice `docs/README.md` atualizada.

Nenhum código de produção da transação ou fase 01 foi alterado: a classe de exceção concreta e a causa precisam ser confirmadas antes de modificar o mecanismo compartilhado.

## 3. Estado do host e limites de segurança

A política funcional da fase 07 continua íntegra segundo os checks de leitura; os quatro erros da suíte estão em testes compartilhados/de fase 01 e não são uma falha do dry-run da fase 07.

Não houve instalação, rollback, Polkit, sudo, alteração de drop-ins, manifesto, sysctl, Udev, zram, systemd, daemon-reload ou controle de cgroup. O dry-run da fase 07 pode continuar criando/ajustando estado privado, gravando log e abrindo/truncando o lock local, conforme o preflight seguro.

## 4. Próxima sequência

1. Aguardar a CI da matriz Python 3.12/3.14.
2. Se Python 3.14 reproduzir os quatro casos, corrigir a causa real com testes específicos; não mascarar ou pular os testes.
3. Se ambos passarem, restaurar `NEXT.sh` em commit final e realizar uma coleta host curta para confirmar as classes de exceção no formato corrigido.
4. Só iniciar a migração da fase 07 após resolver os quatro erros e revalidar a suíte completa; preservar manifesto legado e os três drop-ins sem reinstalação.

`NEXT.sh` foi removido deste commit intermediário e só será reintroduzido depois do CI PASS. Não fazer commits depois do commit final com NEXT enquanto se aguarda a próxima coleta.

**Estado:** diagnóstico identificado por teste; tipo de exceção pendente de extração; matriz CI pendente; nenhuma mudança de política.

---

**Fim do registro 038.**
