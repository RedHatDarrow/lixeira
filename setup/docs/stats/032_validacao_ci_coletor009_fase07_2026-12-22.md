# Registro de andamento 032 — CI aprovada do coletor de auditoria da fase 07

**Data:** 22/12/2026  
**Branch:** main  
**Commit validado:** 4432b2b26687f17d893fc3c8c458a76ee4ebe422  
**Workflow run:** 50932130446  
**Job:** python-tests — 157226872503  
**Resultado:** success

## Resultado da CI

O GitHub Actions concluiu com sucesso as verificações do coletor sanitizado 009 e dos testes da auditoria da fase 07:

- `bash -n NEXT.sh`: PASS.
- `bash -n setup/src/07_app_memory_slices.sh`: PASS.
- Compilação de `setup/src`, `setup/tests` e `setup/tools`: PASS.
- Suíte completa: **172 testes, OK**.

A suíte inclui os testes do coletor 009: parsing estrito do manifesto Bash legado, classificação de divergências sanitizada, proteção dos diretórios privados de estado/log/lock, inspeção dos arquivos, política Kando, propriedades e cgroups, e privacidade do relatório.

## Limites da evidência

A CI valida sintaxe, compilação e testes isolados em Ubuntu. Não valida as propriedades reais do user manager, os arquivos cgroup ativos, o estado dos drop-ins no CachyOS nem o manifesto que existe no host. A coleta host do relatório 007 ainda está pendente.

O commit também preserva o `NEXT.sh` na raiz para a próxima etapa. O usuário deve sincronizar `main` e executar esse script como usuário normal. O coletor não executa install/rollback, não usa sudo/Polkit, não escreve configurações persistentes nem altera recursos runtime do systemd. Seu `--dry-run` Bash legado pode criar o diretório privado de estado, gravar o log e truncar/recriar o lock; o preflight verifica esses destinos antes de autorizar essa chamada e a pula quando encontrar condições inseguras.

A validação host da fase 05 permanece aprovada conforme o registro 031. Nenhum install ou rollback da fase 07 foi executado.

## Próxima etapa

Após a coleta host, revisar todos os relatórios `007_fase07_auditoria_somente_leitura_*.txt` pela hora de coleta em UTC, mantendo arquivos de execuções anteriores como histórico. Só então decidir os passos de migração Python da fase 07. A política permanece app.slice 2 GiB, filhos graphical/interactive 1 GiB e interactive CPUWeight/IOWeight 300; não habilitar BFQ/IOCost nem alterar scheduler.

---

**Fim do registro 032.**
