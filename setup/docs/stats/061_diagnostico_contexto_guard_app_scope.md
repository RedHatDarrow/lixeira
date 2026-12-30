# 061 — Diagnóstico contextual do guard ausente em app-scope

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Relatório host:** `log/info/028_validar_dropin_generico_app_scope_20261230T044118_815059Z.txt`.  
**Base:** `main`, commit `c295404731537231fc5812d6d356639cf48ed7de`.

## Evidência

A coleta terminou em `FAIL` depois do preflight. Os cinco guards foram consultados sem falha; quatro caminhos exatos apareceram em `DropInPaths` e um não apareceu. Não houve divergência de identidade, estado, Slice ou ManagedOOMPreference nas consultas. A limpeza dos arquivos/diretórios temporários, o reload final, a preservação dos scopes e a preservação do drop-in OOMD da fase 06 terminaram em PASS.

A evidência não identifica qual unidade corresponde ao caminho ausente nem informa `FragmentPath`, `UnitFileState`, estado de reload ou aliases. Portanto, a causa-raiz continua **não determinada**. Não é válido atribuí-la a Desktop Plus, AppManager, nome escapado ou unidade transient por hipótese.

## Investigação adicional

A documentação systemd 263 inclui `.scope` entre os tipos de unidade e descreve o carregamento de drop-ins por unidade/prefixo como parte da configuração comum: https://www.freedesktop.org/software/systemd/man/263/systemd.unit.html. A interface D-Bus da unidade expõe `FragmentPath`, `SourcePath`, `DropInPaths`, `UnitFileState`, `NeedDaemonReload` e `Names`: https://github.com/systemd/systemd/blob/main/src/core/dbus-unit.c.

A prova 002 passa a recolher, somente para o diagnóstico em memória, esses metadados adicionais e a identidade device/inode do guard criado. Para o guard ausente, o relatório conserva apenas contadores fixos:
- nome da unidade com ou sem sequência de escape;
- `FragmentPath` vazio, na árvore de configuração do usuário, na árvore transient do usuário ou em outra origem;
- `UnitFileState` transient/não-transient/indisponível;
- `NeedDaemonReload` sim/não/indisponível;
- unidade com nome único ou aliases;
- arquivo temporário presente com inode esperado, ausente ou com identidade divergente.

Nenhum nome, caminho, propriedade efetiva, conteúdo de drop-in ou saída bruta do systemd é persistido. A identidade do arquivo é validada por lstat, tipo regular, owner, link count e device/inode.

## Salvaguardas e estado

A decisão permanece fail-closed: um guard não listado exatamente em `DropInPaths` reprova a prova. Os novos metadados não transformam FAIL em PASS nem autorizam ignorar um scope existente. A limpeza continua removendo somente os artefatos criados pela própria execução e validando device/inode.

- `NEXT.sh` foi removido durante a preparação; será publicado novamente somente em commit isolado após CI aprovada.
- Nenhuma regra global `app-.scope` foi ativada.
- `data/app-policy.toml`, fase 08 e drop-ins persistentes permanecem inalterados.
- CI e nova coleta host ainda pendentes.

**Próximo passo:** validar testes e sintaxe na CI; depois publicar um novo handoff isolado para repetir a prova 002 e obter os contadores contextuais. Não encerrar aplicativos e não alterar manualmente scopes ou drop-ins.
