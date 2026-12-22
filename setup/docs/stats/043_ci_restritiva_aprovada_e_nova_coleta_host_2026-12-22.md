# Registro de andamento 043 — CI restritiva aprovada e nova coleta host

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit intermediário:** `ba8134e894d9d3394bf2db1b6f2878294a14cbc0`  
**Workflow:** `50945429959`

## 1. Validação automatizada

A CI executou a suíte completa sob `umask 077` e concluiu com sucesso:
- Python 3.12, job `157271574644`: sintaxe Bash PASS, compileall PASS e **176 testes, OK**;
- Python 3.14, job `157271575082`: sintaxe Bash PASS, compileall PASS e **176 testes, OK**.

Os fixtures corrigidos agora declaram explicitamente o modo `0644` necessário aos cenários simulados, sem depender do `umask` do processo. A execução da suíte sob `umask 077` confirma que os 176 testes continuam aprovados em ambas as versões.

## 2. Conclusão do diagnóstico

A nova coleta host anterior registrou quatro `ConflictError` em cenários que pressupunham modo `0644`, enquanto o código de produção compara deliberadamente também os metadados. O coletor não registrou o valor efetivo do `umask` do host, portanto não atribuímos um valor específico à máquina. A falha era reproduzível por fixtures dependentes do modo de criação; a CI restritiva agora demonstra que a correção torna os testes independentes dessa configuração.

Nenhum código de produção em `setup_core/transaction.py` ou `src/01_session_slice.py` precisou ser alterado. A política instalada da fase 07 e os seus três drop-ins permanecem inalterados.

## 3. Preparação final para nova auditoria host

Este commit reintroduz `NEXT.sh` somente depois da CI aprovada. O entrypoint:
- recusa execução como root;
- verifica que o coletor 009 existe e não é symlink;
- executa exclusivamente `setup/tools/info/009_auditar_fase07_readonly.py`;
- não chama o runner central, `--install` ou `--rollback`.

Após sincronizar `main`, executar na raiz do repositório, como usuário normal:

~~~bash
./NEXT.sh
~~~

O relatório sanitizado deverá registrar os 176 testes, a versão do Python e os checks da fase 07. O dry-run legado ainda pode criar/ajustar somente o diretório privado de estado, gravar seu log e abrir/truncar o lock, depois do preflight seguro. Não executar `07_app_memory_slices.sh --install`, `--rollback` nem o runner central.

Não haverá novos commits enquanto se aguarda essa coleta. Após o relatório chegar em `setup/log/info/`, confirmar que os quatro testes agora passam no host e reavaliar somente eventuais divergências remanescentes.

**Estado:** CI Python 3.12/3.14 PASS sob `umask 077`; fixtures corrigidos; host revalidação pendente; nenhuma política ou configuração instalada alterada.

---

**Fim do registro 043.**
