# Registro de andamento 053 — CI aprovada e coleta host da fase 07 preparada

**Data:** 22/12/2026  
**Branch:** `main`  
**Migração Python:** `4b6416e56873d918645e81f33ab555affe52d8f3`  
**Coletor Python:** `5c05b23dedef6a8a169334abe2c09a7c92168ee4`

## 1. Validação automatizada

A CI `50966482678` concluiu com sucesso os jobs Python 3.12 (`157341263035`) e Python 3.14 (`157341262710`). Cada ambiente executou **209 testes aprovados**. Também passaram `compileall` e `bash -n setup/src/07_app_memory_slices.sh`.

## 2. Escopo da próxima coleta

O coletor `tools/info/009_auditar_fase07_readonly.py`:
- compila fontes e executa a suíte completa;
- verifica sintaxe do stub Bash e política Kando;
- inspeciona os drop-ins da fase 07, o manifesto Bash FORMAT=2 e o manifesto Python por identidade;
- consulta propriedades systemd, cgroups `memory.low`/`io.weight` e pré-condições OOMD;
- executa somente `07_app_memory_slices.py --status` e `--dry-run`;
- compara snapshots de metadados antes/depois dos comandos para detectar mudanças em diretórios privados, logs, locks, manifestos, diretórios de drop-in e os próprios arquivos;
- registra apenas estados, códigos, contagens e identificadores/classificações sanitizadas.

O coletor não chama o runner central, `--install`, `--rollback`, Polkit, daemon-reload, unit start ou comandos que escrevam controles cgroup. A única escrita esperada é o novo relatório sanitizado em `setup/log/info/`.

## 3. Próxima ação no host

O commit final desta etapa inclui `NEXT.sh` na raiz, executável como usuário normal e protegido contra execução como root. Ele chama exclusivamente o coletor 009.

Sincronizar a branch `main` e executar `./NEXT.sh` na raiz do checkout. Não usar `sudo`. Não executar instalação, rollback nem o runner central. Depois, sincronizar o novo relatório `setup/log/info/007_fase07_auditoria_somente_leitura_*.txt` para a branch principal. Nenhum commit posterior será feito enquanto se aguarda essa coleta.

**Estado:** CI aprovada; coleta host read-only pendente; política instalada preservada e sem alterações.

---

**Fim do registro 053.**
