# 020 — Implementação da base Python

**Data:** 19/12/2026  
**Estado:** primeira implementação criada; testes isolados aprovados; ainda não executada no CachyOS real.

## Decisão de desenvolvimento

Todo o código anterior do diretório `setup/` é considerado material de desenvolvimento. Não há contrato de retrocompatibilidade com CLIs, wrappers, formatos de manifesto, hashes, estados de runner ou mecanismos de recuperação antigos. A nova implementação começa com uma base única e coerente.

As políticas funcionais já aprovadas nos registros 017 e 018 permanecem requisitos. Isso não implica compatibilidade com a implementação antiga.

## Entregáveis desta etapa

- `setup_core/cli.py`: contrato universal `--dry-run` (padrão), `--status`, `--install`, `--auto-install` e `--rollback`.
- `setup_core/logging_config.py`: logs por componente e `setup.log`; execução automática somente em arquivo.
- `setup_core/process.py`: subprocessos por vetor de argumentos, sem `shell=True`, com captura e registro de saída; `stdin` fechado em `--dry-run`, `--status` e `--auto-install`.
- `setup_core/filesystem.py`: snapshots de arquivos regulares, proteção contra symlinks e restauração atômica de conteúdo/permissões/proprietário/grupo.
- `setup_core/manifest.py` e `transaction.py`: journal PREPARED/COMMITTED/rollback_failed, snapshots anteriores, validação pós-ativação, rollback automático e recuperação de transações interrompidas.
- `setup_core/locking.py`: lock por componente com `fcntl`.
- `setup_core/systemd.py`: chamadas `systemctl --no-pager` e `oomctl --no-pager`.
- `setup_core/privilege.py`: `pkexec` interativo somente em `--install`/`--rollback`; nunca solicita elevação em `--auto-install`.
- `06_oomd_tuning.py`: primeira etapa migrada, preservando os valores funcionais e os três conteúdos aprovados de drop-ins.
- `setup.py`: runner com registro explícito, dependências, fingerprint das etapas/módulos/dados e conclusão por hash. Não descobre nem executa scripts Bash. O rollback global fica indisponível até existir um journal coordenando todas as etapas.
- `tests/`: testes automatizados para CLI, transações, recuperação, arquivos, subprocessos, logging, OOMD e contratos systemd.

## Transação

Cada componente mantém seu manifesto próprio em `~/.local/state/hypr-setup/transactions/`. A primeira instalação preserva o estado anterior de cada destino. O instalador não sobrescreve um arquivo preexistente e não gerenciado cujo conteúdo seja diferente do desejado. Em atualizações posteriores, somente arquivos registrados no próprio manifesto podem ser atualizados. Alterações externas bloqueiam a operação. O rollback restaura o estado inicial, incluindo arquivos que já existiam, em vez de simplesmente apagar destinos.

O manifesto novo usa `schema: 1`. Não existe migração de manifestos de versões anteriores.

## Runner

A lista de etapas fica centralizada em `setup.py`. A fase 06 está inicialmente registrada como manual e rejeita `--auto-install` direto. Ainda não há etapas automáticas: `setup.py --install` e `setup.py --auto-install` não alteram configuração nesta versão. Etapas antigas `.sh` não são descobertas nem chamadas; não há wrapper de compatibilidade. O runner não oferece rollback global sem um journal coordenado; o rollback continua disponível por componente.

## Validação

`python -m unittest discover -s tests -v`: aprovado (31 testes).  
`python -m compileall -q setup_core setup.py 06_oomd_tuning.py`: aprovado.  
Ajuda CLI de `setup.py` e `06_oomd_tuning.py`: validada.  
O CLI do runner não expõe `--rollback` global; o teste confirma que não inicia rollback parcial.

Os testes usam diretórios temporários e simulações. Não houve `daemon-reload`, instalação, rollback ou alteração de drop-ins no sistema real. `--auto-install` da fase 06 é recusado antes de qualquer consulta ao systemd, pois a política exige aprovação explícita.

## Próximos passos

1. Revisar a base e a política de privilégios.
2. Executar os testes de integração da fase 06 em ambiente controlado/CachyOS, começando por `--status` e `--dry-run`.
3. Migrar a fase 02 para o núcleo Python, incluindo helper privilegiado transacional via Polkit.
4. Migrar as fases 04 e 05 e, depois, a fase 07/08.
5. Só então ampliar o registro de etapas automáticas do runner.
