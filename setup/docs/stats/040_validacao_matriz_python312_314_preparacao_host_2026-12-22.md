# Registro de andamento 040 — matriz Python 3.12/3.14 aprovada e preparação da coleta host

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit validado:** `6f9b1f7c8ff37fbacd85d3a1cec45d34ed4983fa`  
**Workflow:** `50943498883`

## 1. Evidência de CI

A matriz do GitHub Actions concluiu com sucesso em ambas as versões:
- Python 3.12, job `157265172189`: Bash syntax PASS, compileall PASS e **176 testes, OK**;
- Python 3.14, job `157265172758`: Bash syntax PASS, compileall PASS e **176 testes, OK**.

Os quatro testes apontados como ERROR no relatório CachyOS de 01:11:32 UTC foram executados como `ok` em ambos os jobs:
- recuperação de transação PREPARED em `test_core`;
- rollback de arquivo legado exato na fase 01;
- status da fase 01 sem manifesto Python;
- status da fase 01 com divergência efetiva do cgroup.

Portanto, a falha não se reproduz no GitHub Actions usando Python 3.14.10. Não é correto atribuí-la genericamente ao interpretador 3.14. A divergência permanece restrita ao host CachyOS e ainda exige captura das classes de exceção concretas.

## 2. Instrumentação diagnóstica validada

O coletor `tools/info/009_auditar_fase07_readonly.py`:
- reconhece cabeçalhos unittest allowlisted;
- aceita linhas de exceção indentadas e nomes qualificados por módulo;
- grava apenas o nome final da classe de exceção, sem mensagens ou traceback;
- registra a versão numérica do Python em `python_runtime`;
- limita a saída a 12 identificadores de teste e conta os omitidos.

Os testes de regressão cobrem qualificadores `setup_core.errors` e `builtins`, indentação, exclusão de mensagens/caminhos e o campo de versão. A primeira matriz havia falhado somente nesses dois testes novos por escapes duplicados; o registro 039 preserva esse resultado e a correção. A matriz atual confirma os 176 testes em ambas as versões.

Nenhuma correção foi aplicada a `setup_core/transaction.py` ou `src/01_session_slice.py`: os quatro testes passam no CI e não há ainda uma classe de exceção host que justifique mudança de produção.

## 3. Estado funcional da fase 07

O relatório host `log/info/007_fase07_auditoria_somente_leitura_20261222T011132_859375Z.txt` continua sendo a evidência de host mais recente. Ele confirma:
- três drop-ins da fase 07 EXACT;
- manifesto FORMAT=2 VALID_COMMITTED, ainda sem device/inode;
- dry-run legado PASS e private-state preflight PASS;
- user manager, OOMD, memory.low e io.weight PASS;
- catálogo e drop-ins Kando coerentes.

O resultado global permanece FAIL somente devido aos quatro erros unittest. Essa falha de testes não é uma falha comprovada da política instalada; os checks efetivos da fase 07 passaram.

## 4. Segurança e continuidade

Não houve install, rollback, Polkit, sudo, mudança de drop-ins, manifesto, sysctl, Udev, zram, systemd, daemon-reload ou controle runtime. O dry-run legado pode atualizar apenas os logs/locks privados já descritos no relatório.

O próximo passo é executar novamente o coletor 009 como usuário comum, para que o novo relatório registre as classes de exceção qualificadas desses quatro testes. Só depois dessa evidência será escolhida uma correção para o ambiente CachyOS, se necessária. A migração Python da fase 07 continua bloqueada até a suíte no host passar ou as falhas serem explicadas e corrigidas sem mascaramento.

Este é um commit intermediário sem `NEXT.sh`. O entrypoint será reintroduzido apenas depois da CI deste commit e no último commit antes da intervenção do usuário.

**Estado:** matriz Python 3.12/3.14 PASS; 176 testes em cada; coleta host com classes das exceções pendente; política funcional inalterada.

---

**Fim do registro 040.**
