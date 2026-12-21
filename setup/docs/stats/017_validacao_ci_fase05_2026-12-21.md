# Registro de andamento 017 — CI aprovado da fase 05 (sysctl/Udev)

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit validado:** `a1b4540748005ee6464b185d4a034b78f3501419`  
**Workflow:** `.github/workflows/validate-setup.yml`  
**Run:** `50738595416`  
**Job:** `python-tests`, `156568364005`  
**Resultado do job:** success

## 1. Primeira execução

A primeira execução, no commit anterior, concluiu compileall, mas a suíte reportou 9 falhas:
- oito erros de parser no helper: a validação de um journal usava por engano a variável de bytes `data` em vez do objeto JSON `journal`;
- uma asserção de teste procurava o nome `vm.vfs_cache_pressure` no payload inteiro e contava também o comentário que explica a preservação do valor.

As duas causas foram corrigidas. O histórico da falha está preservado no registro 016.

## 2. Resultado do rerun

No commit `a1b4540748005ee6464b185d4a034b78f3501419`:
- checkout: PASS;
- `python3 -m compileall -q setup/src setup/tests setup/tools`: PASS;
- suíte completa com `PYTHONPATH=setup/src`: PASS;
- total: **121 testes, OK**;
- testes novos da fase 05: **13**, todos PASS;
- testes de runner/fingerprint/stub da fase 05: PASS;
- job `python-tests`: success.

Os testes específicos cobrem payload fixo, parsing do merged sysctl, CREATE/KEEP, conflito preexistente, symlink, EEXIST, PREPARED recovery, substituição de inode, rollback parcial, restauração runtime condicional e reload Udev.

## 3. Limites

A execução ocorreu no GitHub Actions (Ubuntu), não no CachyOS do usuário. Ela não comprova o resultado real de `udevadm verify`, merged sysctl.d, a ordem real dos arquivos Udev ou a atividade/identidade de `/dev/zram0` no host. Nenhum modo `--status`, `--dry-run`, `--install` ou `--rollback` foi executado no host por este workflow. Não houve alteração em sysctls, Udev, arquivos persistentes ou zram.

A validação restante no host deve ser somente leitura, por coletor numerado e `NEXT.sh`, executando compilação em memória, testes, `05_memory_sysctl.py --status` e `--dry-run`. Não executar instalação ou rollback para testar a migração.

## 4. Estado

- Fase 04: CI e dois relatórios host PASS; fechada.
- Fase 05: Python implementado; CI aprovado (121 testes); host status/dry-run pendentes.
- Fase 07: bloqueada até revisar o relatório host da fase 05.
- Configuração persistente da fase 05: não foi tocada e deve ser KEEP.

---

**Fim do registro 017.**
