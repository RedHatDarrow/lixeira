# Registro de andamento 012 — preparação da validação somente leitura da fase 04

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `c3c6e2ebaad78b06c400ff831fd8246b634ba6a2`  
**Natureza:** coletor sanitizado e execução controlada de diagnósticos no host  
**Alteração de configuração do sistema:** nenhuma  
**Instalação/rollback/reboot/daemon-reload:** não executados

## 1. Contexto

A fase 04 passou na validação automatizada do GitHub Actions: compileall e 100 testes passaram no run 3, incluindo os dez testes específicos da fase. O runner Ubuntu não valida a presença real do `zram-generator`, o algoritmo suportado pelo kernel, a atividade de `/dev/zram0` ou o merged config do CachyOS. Por isso, resta executar somente modos de leitura no host antes de considerar a migração encerrada ou iniciar a fase 05.

## 2. Coletor 006

Novo arquivo: `tools/info/006_validar_fase04_readonly.py`.

Ações permitidas:
- compila em memória os arquivos Python de `src/`, `tests/` e `tools/`, sem criar `__pycache__` ou arquivos `.pyc`;
- executa a suíte completa via `unittest`, usando `PYTHONPATH=src`;
- executa `src/04_zram_memory_tuning.py --status`;
- executa `src/04_zram_memory_tuning.py --dry-run`;
- descarta integralmente stdout/stderr e conserva apenas estados, códigos e contagens sanitizadas;
- grava relatório exclusivo em modo 0600, prefixo `004_fase04_validacao_somente_leitura_<timestamp>.txt`.

O coletor não registra nome/UID/GID, hostname, HOME, caminhos pessoais, conteúdo de arquivos, linhas de comando ou estatísticas detalhadas do dispositivo. A classificação `NOT_INSTALLED` para `--status` é registrada quando o próprio componente informa que a configuração aprovada está ausente; isso não provoca instalação automática. O `--dry-run` continua sendo executado para verificar o gerador com overlay temporário.

Os comandos de diagnóstico podem criar logs/locks locais sob o diretório privado do projeto e diretórios temporários de teste/gerador. Não alteram arquivos de configuração persistentes do sistema.

## 3. Limites rígidos

O coletor não executa nem permite:
- `--install` ou `--rollback`;
- `pkexec`, `sudo` ou helper privilegiado;
- `systemctl daemon-reload`, restart ou set-property;
- `swapoff`, reset, resize, stop, restart ou alteração do zram ativo;
- reboot.

O único arquivo novo do coletor é o relatório sanitizado sob `log/info/`. O wrapper temporário `NEXT.sh` deve ser removido depois que o relatório for publicado e revisado, antes do commit que encerrar esta coleta.

## 4. Como executar no host

Após atualizar o checkout, na raiz do repositório:

```bash
git pull --ff-only
./NEXT.sh
```

Executar como usuário normal, sem `sudo`. Depois, publicar o relatório gerado em `setup/log/info/` no branch `main`. Não executar nenhum outro modo da fase 04 para validar a migração.

## 5. Estado e continuidade

- CI: compileall PASS; 100 testes PASS no run 3.
- Fase 04: código Python/helper e runner migrados; testes automatizados aprovados; validação real do host pendente.
- Fase 01: investigação `user.control` encerrada no escopo temporal do relatório 003.
- Fase 05: não iniciar até revisar o relatório 004 da fase 04.
- `NEXT.sh`: presente temporariamente para esta coleta; remover após revisar o relatório.

---

**Fim do registro 012.**
