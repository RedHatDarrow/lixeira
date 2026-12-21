# Registro de andamento 011 — validação automatizada da fase 04 (zram)

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit validado:** `9a99bff33d46d66c8ad6b2e2bbfbd0446b80129d`  
**Workflow:** `.github/workflows/validate-setup.yml`  
**Run:** `50729445891` (run 3)  
**Job:** `python-tests`, `156539703323`  
**Política ou configuração do host alterada:** não

## 1. Primeira execução e correção da descoberta

A primeira execução após a criação do workflow (run 2, commit `0220e1793f570d46bdf483ba1a7a4e4f5dda7d01`) compilou todos os diretórios Python com sucesso, mas a suíte iniciou com dois erros de importação: `test_core` e `test_filesystem` importavam `setup_core` sem que `setup/src` estivesse no `PYTHONPATH`. Os demais testes, inclusive todos os testes de fase 04, passaram nessa execução. A falha era do ambiente de descoberta, não de um teste funcional.

O workflow foi corrigido para executar a suíte com:

```yaml
env:
  PYTHONPATH: setup/src
run: python3 -m unittest discover -s setup/tests -v
```

## 2. Resultado confirmado

No run 3, associado ao commit `9a99bff33d46d66c8ad6b2e2bbfbd0446b80129d`:

- checkout do repositório: PASS;
- `python3 -m compileall -q setup/src setup/tests setup/tools`: PASS;
- `python3 -m unittest discover -s setup/tests -v` com `PYTHONPATH=setup/src`: PASS;
- resultado da suíte: **100 testes, OK**;
- testes da fase 04: **10/10 PASS**;
- job e workflow: `success`.

Os dez testes específicos da fase 04 exercitam:
1. igualdade byte a byte entre a política Python e o payload do helper;
2. parsing apenas das opções da seção `[zram0]`;
3. criação do arquivo e journal committed com identidade;
4. recusa de conteúdo divergente preexistente;
5. KEEP de arquivo exato sem reivindicação de ownership;
6. limpeza segura do staging quando a criação do journal falha;
7. preservação de destino externo criado em corrida no-replace e recuperação do staging;
8. preservação de substituição com conteúdo idêntico, mas inode diferente, mantendo journal `rollback_failed`;
9. rollback do arquivo exatamente criado pela transação;
10. rejeição de diretório de configuração symlink.

## 3. Limites

Esta execução ocorre no runner Ubuntu do GitHub Actions. Ela não demonstra o comportamento com o kernel, systemd, `zram-generator`, `/dev/zram0` ou configuração real do CachyOS do usuário. Nenhum `--status`, `--dry-run`, `--install` ou `--rollback` foi executado no host por este workflow. Não houve reboot, swapoff, daemon-reload, reset ou restart do zram ativo.

A validação restante no host é somente leitura e deverá executar a suíte/compilação, `04_zram_memory_tuning.py --status` e `--dry-run` por meio do próximo coletor numerado e `NEXT.sh`. A coleta deve registrar apenas estados sanitizados, sem hostname, usuário, HOME, caminhos pessoais, conteúdo de arquivos ou estatísticas que identifiquem o host. Não executar instalação ou rollback para validar a migração.

## 4. Estado resultante

A fase 04 está migrada e sua validação automatizada no repositório passou. A validação do gerador contra o ambiente real do host ainda está pendente. A fase 05 não deve ser migrada até que essa verificação somente leitura tenha sido revisada.

---

**Fim do registro 011.**
