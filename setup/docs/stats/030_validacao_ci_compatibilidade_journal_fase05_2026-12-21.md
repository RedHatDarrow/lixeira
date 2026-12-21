# Registro de andamento 030 — CI aprovada para compatibilidade do journal legado da fase 05

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit validado:** `c65401202717bef6500b8281d2a5f2eeeeef4ad6`  
**Workflow run:** `50928730271`  
**Job:** `python-tests` — `157215383310`  
**Resultado:** success

## Resultado CI

O GitHub Actions concluiu com sucesso:

- `bash -n NEXT.sh`: PASS.
- Compilação dos fontes em `setup/src`, `setup/tests` e `setup/tools`: PASS.
- Suíte completa: **153 testes, OK**.

A primeira execução no commit anterior, run `50928407400`, tinha executado 153 testes, mas falhou em dez casos devido a dois problemas nos próprios testes novos: ausência do import `logging` e fixtures com escapes de newline duplicados. O registro 029 documenta a correção. Não foi necessário alterar código de produção nessa correção.

Os dez testes da classe `LegacyPhase05ManifestTests` passaram no rerun. Cobrem parsing dos 20 campos, hashes atuais, flags CREATE/KEEP, valores-alvo, estado PREPARED, exigência dos dois destinos exatos, aceitação em status, bloqueio de rollback antes do helper e install no-op.

## Limites da evidência

A CI comprova os caminhos simulados e a compilação no GitHub Actions. Ainda não comprova que o journal real e os arquivos efetivos no CachyOS passem pelos novos checks de compatibilidade. Os relatórios host anteriores classificaram o journal como `LEGACY_FORMAT_2_VALID_COMMITTED`, mas a repetição de `--status` e `--dry-run` com a implementação nova continua pendente.

Nenhum comando mutável foi executado no host. O journal, os arquivos sysctl/Udev, o estado runtime, o Udev e o zram permanecem sem alterações por esta etapa.

## Próxima etapa

O `NEXT.sh` foi mantido no tree deste commit. Após sincronizar `main`, executar `bash NEXT.sh` como usuário normal, sem `sudo`. O coletor repetirá a suíte e os modos somente leitura `--status` e `--dry-run`; deverá registrar PASS apenas se as verificações reais de política, merged sysctl, Udev, runtime e identidade do zram terminarem corretamente.

Não executar `--install` ou `--rollback`. O rollback legado é intencionalmente bloqueado porque o formato Bash não contém device/inode. A fase 07 permanece bloqueada até recebermos o novo relatório host com resultado global PASS.

A SPEC permanece na versão 1.29: o contrato de compatibilidade foi estabelecido no registro 028 e não mudou neste passo; esta etapa apenas confirma a CI.

---

**Fim do registro 030.**
