# Registro de andamento 039 — correção dos escapes do extrator Python 3.14

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `65f6a05c4028b3a5021ad5ff927e365c97c9bda5`  
**Workflow:** `50943211114`  
**Jobs:** Python 3.12 (`157264196485`) e Python 3.14 (`157264196039`) — ambos falharam

## 1. Evidência da matriz

Os dois jobs instalaram seus interpretadores com sucesso e concluíram a sintaxe Bash e compileall. Cada suíte executou 176 testes e falhou apenas nos dois testes novos do coletor:
- `test_unittest_issue_parser_extracts_static_identifiers_and_exception_types`;
- `test_unittest_issue_report_is_bounded_and_excludes_tracebacks`.

Os quatro casos que estavam falhando no relatório host anterior terminaram como `ok` nas duas versões da matriz:
- recuperação PREPARED em `test_core`;
- rollback de arquivo legado exato na fase 01;
- status da fase 01 sem manifesto legado;
- status da fase 01 com divergência efetiva do cgroup.

Isso não reproduz uma falha genérica do Python 3.14. Ainda existe uma divergência específica do ambiente CachyOS a investigar; a classe de exceção real desses quatro erros ainda não foi capturada pelo relatório host.

## 2. Causa da CI

Na serialização anterior dos arquivos Python, as expressões regulares ficaram com barras invertidas duplicadas:
- o parser não reconhecia namespace/indentação na classe de exceção;
- a asserção de `python_runtime` tratava `\\d` e `\\.` como caracteres literais, e não como classes/escapes da regex.

A correção agora deixa uma única barra invertida em cada expressão Python raw string:
- `^[ 	]*` aceita indentação;
- `(?:module\\.)*` aceita qualificadores de módulo;
- o grupo capturado continua sendo somente o nome final da classe;
- `\d+\.\d+\.\d+` valida o campo da versão sem capturar ou registrar outros dados.

Nenhum código de produção da transação ou da fase 01 foi alterado.

## 3. Segurança e estado

O parser continua registrando exclusivamente identificadores de testes allowlisted e nomes de classes de exceção. Mensagens, tracebacks, caminhos, nomes de usuário e ambiente completo continuam excluídos. O campo `python_runtime` contém somente major.minor.patch.

`NEXT.sh` permanece ausente durante a validação intermediária. Nenhuma operação host, instalação, rollback, Polkit, mudança de systemd/cgroup, sysctl, Udev ou zram foi executada nesta etapa.

## 4. Continuidade

Repetir a matriz Python 3.12/3.14, as duas verificações Bash e compileall. Após CI PASS, preparar o commit final que restaura `NEXT.sh` e aguardar nova coleta host. Só depois de capturar as classes das exceções do CachyOS decidir se é necessária uma correção em `setup_core/transaction.py`, `01_session_slice.py` ou nos testes/fixtures do host.

**Estado:** escapes corrigidos; CI pendente; exceções host ainda não classificadas.

---

**Fim do registro 039.**
