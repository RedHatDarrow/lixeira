# 047 — Handoff da coleta runtime após melhoria da telemetria

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**HEAD de base:** `e40fb9b771eb8793204372f0f9438950ecc272e4`.  
**Etapa:** publicação do handoff somente leitura para validar a telemetria runtime atualizada no computador.

## Pré-condições validadas

- CI #51340542179, commit `e67eb838`: PASS, 427 testes em Python 3.12 e 427 em Python 3.14; compileall e sintaxe Bash PASS.
- CI #51340770004, commit documental posterior: PASS, 427 testes em Python 3.12 e 427 em Python 3.14; compileall e sintaxe Bash PASS.
- O coletor 016, seus testes e a SPEC 2.03 estão publicados na `main`.
- A fase 09 e as políticas instaladas não precisam ser reinstaladas.

## Handoff publicado

O `NEXT.sh` da raiz:

- exige execução como usuário normal e recusa root/sudo;
- valida que `PROJETO` resolve para a pasta `setup/` esperada;
- valida o arquivo do coletor;
- executa somente `python3 setup/tools/info/016_auditar_runtime_politica_apps_readonly.py`;
- não invoca instaladores, status/dry-run de fases, systemctl para controle, daemon-reload, Polkit ou sudo.

O relatório sanitizado esperado será criado em `setup/log/info/020_auditar_runtime_politica_apps_<timestamp>.txt`.

## Salvaguardas e sincronização

- Nenhum catálogo TOML, drop-in, unidade, propriedade systemd, slice, cgroup ou configuração persistente é alterado.
- O relatório deve ser revisado antes de qualquer decisão sobre política, scopes ou KIO.
- Este é o último commit antes da execução no host. Não publicar novos commits nem alterar/remover o `NEXT.sh` até a coleta ser executada e seu relatório ser disponibilizado para revisão.
- Após a revisão do relatório, o handoff consumido será removido em commit próprio; qualquer investigação posterior de scopes/KIO continuará separada.
