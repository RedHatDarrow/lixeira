# Coletores de migração

Esta pasta contém scripts de coleta usados durante a migração e validação do instalador.

## Convenção

- Um script por etapa de coleta, com prefixo numérico: `NNN_coletar_<alvo>.py`.
- O script deve poder ser executado a partir de qualquer diretório.
- O destino do relatório deve ser resolvido relativamente ao diretório do próprio script, nunca pelo diretório de trabalho atual.
- Os relatórios correspondentes ficam em `../../log/migration/`, mantendo o prefixo numérico do coletor.
- Se um relatório de mesmo nome já existir, a nova execução deve preservar o anterior e criar um nome com timestamp.

## Segurança

- Executar como o usuário normal da sessão, não com `sudo`, salvo instrução explícita.
- Coletores são instrumentos de diagnóstico: não instalam, corrigem, apagam, reiniciam serviços nem executam `daemon-reload`.
- Preferir operações de leitura e comandos com vetores de argumentos, nunca shell montado por concatenação.
- Usar `--no-pager`, stdin fechado, timeouts e registrar códigos de saída.
- Não imprimir variáveis de ambiente completas, credenciais, tokens ou conteúdo de arquivos de autenticação.
- Quando um coletor chamar modos de diagnóstico de outro componente, documentar qualquer efeito colateral restrito a logs ou locks.

## Primeiro coletor

`001_coletar_estado_cachyos_fase06.py` coleta o ambiente, estado systemd/cgroups/OOMD, drop-ins e manifesto da fase 06. Também executa `06_oomd_tuning.py --status` e `--dry-run` como o usuário normal. Esses dois modos não alteram a configuração do sistema, mas o próprio componente grava seus logs e usa o lock habitual em `~/.local/state/hypr-setup/`.
