# Coletores de migração

Esta pasta contém scripts de coleta usados durante a migração e validação do instalador.

## Estrutura atual

Os coletores ficam em `setup/tools/migration/` e os componentes que eles
inspecionam ficam em `setup/src/`:

- Runner Python: `../../src/setup.py`.
- Fase 06: `../../src/06_oomd_tuning.py`.
- Biblioteca compartilhada: `../../src/setup_core/`.
- Testes: `../../tests/`.
- Catálogo da fase 08: `../../data/app-policy.toml`.
- Relatórios gerados: `../../log/migration/`.

Os caminhos acima são relativos a esta pasta. A raiz do projeto setup é
`setup/`; ela contém `src/`, `data/`, `tests/`, `tools/`, `docs/` e
`log/` como diretórios irmãos.

## Convenção

- Um script por etapa de coleta, com prefixo numérico: `NNN_<ação>_<alvo>.py`.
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

## Coletores

### 001 — estado CachyOS / fase 06

`001_coletar_estado_cachyos_fase06.py` coleta o ambiente, estado systemd/cgroups/OOMD, drop-ins e manifesto da fase 06. Também executa `../../src/06_oomd_tuning.py --status` e `--dry-run` como o usuário normal. Esses modos não alteram a configuração do sistema, mas o próprio componente grava seus logs e usa o lock habitual em `~/.local/state/hypr-setup/`.

### 002 — testes Python / caminhos OOMD externos

`002_validar_base_python_e_oomd.py` compila os arquivos Python em memória, executa `unittest`, valida os CLIs de ajuda, repete `--status` e `--dry-run` da fase 06 e identifica a origem/estado dos UIDs externos listados pelo `oomctl dump`. A inspeção de cgroups limita-se aos caminhos citados pelo próprio OOMD.

### 003 — runner Python no host real

`003_validar_runner_setup.py` executa `../../src/setup.py --status` e `--dry-run` como usuário normal. Não chama a instalação interativa (sem argumentos ou com `--install`) nem `--auto-install`; pode atualizar somente logs, lock e metadados privados do runner. O modo status/dry-run percorre apenas fases que oferecem esse modo com segurança.
