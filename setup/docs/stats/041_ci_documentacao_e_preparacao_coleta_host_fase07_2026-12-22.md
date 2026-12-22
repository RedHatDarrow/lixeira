# Registro de andamento 041 — CI final da documentação e preparação da coleta host

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit intermediário validado:** `fdbfa00c923b8711fe9150e6fd336b47a47efee9`  
**Workflow:** `50943806906`

## 1. CI do commit intermediário

A CI terminou com `success` nos dois jobs:
- Python 3.12 — job `157266197644`: sintaxe Bash PASS, compileall PASS e **176 testes, OK**;
- Python 3.14 — job `157266198154`: sintaxe Bash PASS, compileall PASS e **176 testes, OK**.

O commit intermediário continha apenas atualização documental e novo registro 040; `NEXT.sh` permaneceu ausente nele. A instrumentação foi validada no commit de código anterior `6f9b1f7` pela mesma matriz.

## 2. Preparação final

Este commit reintroduz o `NEXT.sh` executável na raiz. Ele:
- recusa execução com EUID 0;
- valida que `setup/tools/info/009_auditar_fase07_readonly.py` existe e não é symlink;
- executa exclusivamente esse coletor com Python 3;
- não aceita modo de instalação nem rollback.

A nova coleta registra `python_runtime` e, para os casos unittest reconhecidos, até 12 identificadores estáticos e o nome final da classe de exceção. Não registra mensagens, tracebacks, caminhos locais ou saída bruta.

## 3. Estado de host e limites

A coleta host mais recente continua sendo a de 01:11:32 UTC. Nela, os três drop-ins da fase 07, o manifesto legado, o dry-run, o user manager, OOMD e os valores ativos de memory.low/io.weight passaram. Quatro testes da suíte falharam no CachyOS, mas os mesmos quatro passaram no CI Python 3.12 e 3.14. A classe de exceção host ainda não está disponível; a nova coleta é necessária antes de atribuir causa ou alterar código de produção.

Nenhuma alteração de política funcional, drop-in, manifesto, systemd, cgroup, sysctl, Udev ou zram foi feita. Não houve install, rollback, Polkit ou sudo. O dry-run legado continua podendo atualizar apenas estado privado (log/lock) depois do preflight do coletor.

Após sincronizar `main`, o usuário deve executar `./NEXT.sh` como usuário normal, sem `sudo`. Não executar `07_app_memory_slices.sh --install`, `--rollback` nem o runner central.

**Estado:** CI intermediária PASS em ambas as versões; `NEXT.sh` final reintroduzido; coleta host pendente; nenhuma política modificada.

---

**Fim do registro 041.**
