# Registro de andamento 016 — correção da primeira execução CI da fase 05

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit validado:** `09d13db3e7d802ab0b2b1b28dfd4b5a2672e3cd5`  
**Workflow:** `.github/workflows/validate-setup.yml`  
**Resultado da primeira execução:** falhou na suíte; compilação aprovada

## 1. Resultado observado

O workflow executou:

- `python3 -m compileall -q setup/src setup/tests setup/tools`: PASS.
- `python3 -m unittest discover -s setup/tests -v` com `PYTHONPATH=setup/src`: FAIL.
- Total executado: 121 testes; nove falhas (oito erros e uma asserção falha).

## 2. Causas e correções

**Oito erros no helper:** `SystemPolicyTransaction._read_manifest()` carregava o conteúdo JSON em `journal`, mas a validação de identidade de CREATE consultava por engano `data["state"]`, sendo `data` os bytes lidos do arquivo. Isso gerou `TypeError` quando a transação era retomada ou validada. Corrigido para consultar `journal["state"]`.

**Uma falha no teste da política:** o payload contém um comentário dizendo que `vm.vfs_cache_pressure=50` deve permanecer inalterado. A asserção procurava o nome em qualquer byte do arquivo e, portanto, confundia comentário com diretiva. Corrigida para remover comentários e verificar somente diretivas ativas.

As correções estão preparadas em blobs para um commit seguinte:
- helper: `1c3191a176be8ffa2cf7e269b50baee853dc3619`;
- teste: `c4c7b71bf3ec70c1051c3652dc342701ee012b2e`.

Este registro documenta a primeira falha de forma transparente; não declara o CI aprovado. O workflow precisa ser executado novamente após incorporar esses dois blobs.

## 3. Limites de segurança

Nenhum comando host foi executado. Não foram chamados `--status`, `--dry-run`, `--install` ou `--rollback`; nenhum Polkit, sysctl, Udev, daemon-reload ou controle do zram foi executado. A configuração persistente e os valores runtime do usuário permanecem intocados.

## 4. Próximo passo

Commitar as duas correções no branch `main`, repetir o GitHub Actions e só então preparar a validação host somente leitura. A fase 07 permanece bloqueada até o resultado host da fase 05.

---

**Fim do registro 016.**
