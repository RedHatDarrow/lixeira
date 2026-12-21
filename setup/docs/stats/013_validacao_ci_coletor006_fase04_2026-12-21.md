# Registro de andamento 013 — validação CI do coletor 006 e fase 04

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit validado:** `2cdf15365d8c73e5ad037d541d1dbe7abbccd58d`  
**Workflow:** `.github/workflows/validate-setup.yml`  
**Run:** `50730314803` (run 5)  
**Job:** `python-tests`, `156542446885`  
**Resultado do job:** success

## 1. Validação

- Checkout: PASS.
- `python3 -m compileall -q setup/src setup/tests setup/tools`: PASS.
- `python3 -m unittest discover -s setup/tests -v`, com `PYTHONPATH=setup/src`: PASS.
- Total: **106 testes, OK**.
- Transação da fase 04: **10 testes PASS**.
- Coletor 006: **6 testes PASS**.

Os seis testes novos validam compilação em memória sem `__pycache__`, estado status aprovado, classificação explícita de configuração ausente, classificação genérica sem expor stdout/stderr, tratamento de timeout/falha de execução e leitura da contagem de testes.

## 2. Escopo da prova

Esta execução comprova que o código e os testes do coletor compilam e passam no runner Ubuntu do GitHub Actions. Não comprova o resultado de `--status` ou `--dry-run` no CachyOS real, nem confirma que o gerador e o dispositivo estejam presentes/ativos. O coletor 006 não foi executado no host por esta pipeline.

O relatório host esperado permanece `log/info/004_fase04_validacao_somente_leitura_*.txt`. O wrapper raiz `NEXT.sh` permanece intencionalmente presente para a coleta pendente. Executá-lo como usuário normal, sem `sudo`, depois de `git pull --ff-only`. Não executar install, rollback, reboot, daemon-reload ou controles do zram.

## 3. Estado

- CI da migração fase 04 e do coletor: aprovado.
- Validação real no CachyOS: pendente.
- Fase 05: bloqueada até analisar o relatório 004.
- Nenhuma alteração persistente do host foi feita por esta validação.

---

**Fim do registro 013.**
