# Status 002 — Fase 08: primeiro preflight host e diagnóstico do estado privado

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD de referência:** `9f54929f21d547dcb9027b4c348483342b542261`  
**Coleta:** `log/info/010_fase08_auditoria_somente_leitura_20261222T195741_327622Z.txt`

## Situação observada

A primeira coleta host compilou 61 fontes Python, sem falhas, e executou 319 testes no Python 3.14.10, todos aprovados. A ancestry do diretório de estado foi classificada como segura e os snapshots antes/depois permaneceram idênticos.

O diretório privado `~/.local/state/hypr-setup/app-policy` foi classificado como `UNSAFE_METADATA`. O contrato de produção exige que esse diretório pertença ao usuário que executa o componente e tenha modo exato `0700`. O relatório inicial não permite saber qual dessas condições divergiu.

**`sync --status` e `sync --dry-run` não foram executados.** O preflight do coletor os impediu de iniciar, mas a primeira versão registrou `ERROR`; isso era uma classificação incorreta do coletor, não uma falha observada nos comandos da fase 08.

## Correção diagnóstica aprovada

O coletor `010_auditar_fase08_readonly.py` foi atualizado para:
- reportar owner como `EXPECTED` ou `OTHER`, sem UID;
- reportar modo como `EXACT_0700` ou `OTHER`, sem valores numéricos;
- distinguir bloqueios do preflight com `NOT_RUN` e um código de gate;
- preservar a regra de não executar subprocessos quando o estado privado for inseguro.

A matriz GitHub Actions #90 (`51156753406`) passou com 321 testes no Python 3.12 e 321 no Python 3.14. Os novos testes cobrem owner divergente, modo divergente, divergência simultânea e classificação de comandos não iniciados.

## Salvaguardas e decisões

Nenhuma permissão ou ownership do host foi alterada. A coleta não escreveu configurações persistentes, não recarregou systemd e não chamou install, rollback, Polkit ou sudo. Os arquivos de política da fase 08 e o catálogo TOML permanecem inalterados.

Não executar `chmod` ou `chown` com base no relatório anterior: primeiro identificar qual atributo diverge no novo relatório. Não executar `sync --install` nem `sync --rollback`.

## Próximo passo

Preparar o commit final com `NEXT.sh` como último commit antes da nova coleta. Executar `./NEXT.sh` da raiz do repositório como usuário normal. Revisar o novo relatório antes de qualquer ação sobre o diretório privado ou a instalação da fase 08.
