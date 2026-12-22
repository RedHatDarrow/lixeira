# Registro de andamento 037 — CI aprovada e preparação da coleta host da fase 07

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit validado:** `41ba4ce4365482cf5b1d0854597b64b8ad0f0566`  
**Workflow:** `50941895734`  
**Job:** `157259803709`

## 1. Validação automatizada

A CI concluiu com `success`:

- sintaxe de `NEXT.sh` condicional: etapa passou; o arquivo estava ausente neste commit intermediário;
- sintaxe do Bash legado da fase 07: PASS;
- `compileall` de `setup/src`, `setup/tests` e `setup/tools`: PASS;
- suíte completa: **176 testes, OK**.

O primeiro commit da instrumentação teve duas falhas nos testes novos, documentadas em 036. A correção dos escapes foi validada por esta execução; a suíte anterior e os três testes de privacidade/limite da nova instrumentação passaram.

## 2. Preparação host

O commit atual reintroduz `NEXT.sh` na raiz, apontando exclusivamente para `setup/tools/info/009_auditar_fase07_readonly.py`. O script recusa execução como root e não recebe argumentos para modos de instalação ou rollback.

A próxima coleta deverá fornecer no relatório `unittest_issue_count` e até 12 entradas com identificador seguro do teste e classe de exceção. Mensagens, tracebacks, caminhos locais e saída bruta não são registrados.

O coletor executa testes, compilação em memória, `bash -n`, consultas systemd/cgroup/OOMD e o `--dry-run` do Bash legado apenas após o preflight do diretório privado. Esse dry-run pode criar/ajustar o estado privado, gravar o log e abrir/truncar o lock local. O coletor grava um novo relatório privado em `setup/log/info/`.

## 3. Limites operacionais

O usuário deve sincronizar `main` e executar `./NEXT.sh` como usuário normal, sem `sudo`. Não executar `07_app_memory_slices.sh --install`, `--rollback`, nem o runner central. Nenhuma configuração foi alterada por esta etapa.

Não fazer commits enquanto se aguarda a nova coleta. Depois de recebê-la, analisar primeiro a identidade sanitizada de cada falha e somente então decidir a migração da fase 07. O manifesto Bash legado continua sem identidade de device/inode; rollback por conteúdo apenas permanece bloqueado.

**Estado:** CI aprovada; coleta host diagnóstica pendente; política funcional preservada.

---

**Fim do registro 037.**
