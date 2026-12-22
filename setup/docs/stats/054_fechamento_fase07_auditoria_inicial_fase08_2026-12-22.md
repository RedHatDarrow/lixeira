# Registro de andamento 054 — fechamento da fase 07 e auditoria inicial da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD-base:** `8f214c1a4930b4731617473bc3023ea5faba9ac8`  
**Relatório host:** `log/info/007_fase07_auditoria_somente_leitura_20261222T035453_032409Z.txt`  
**Resultado host da fase 07:** `RESULTADO_GLOBAL: PASS`

## 1. Fechamento da validação host da fase 07

A coleta executada no CachyOS em 22/12/2026 às 03:54:53 UTC confirma:

- Python 3.14.10; 54 fontes compiladas; zero falhas.
- Suíte completa: **209 testes, exit code 0**.
- Sintaxe do stub Bash: PASS.
- Catálogo Kando: grupo `interactive`, destino `app-interactive.slice`.
- Os três drop-ins da fase 07: `EXACT`.
- Manifesto Bash legado FORMAT=2: `VALID_COMMITTED`; não contém identidade device/inode.
- Manifesto Python por identidade: `ABSENT`, estado esperado porque não houve nova instalação/criação por essa transação.
- `07_app_memory_slices.py --status`: PASS.
- `07_app_memory_slices.py --dry-run`: PASS.
- Snapshot de estado somente leitura: `PASS`, sem mudanças observadas.
- Pré-condições runtime, OOMD, `memory.low` e `io.weight`: PASS.
- Drop-ins de serviço e scope do Kando: `EXACT`.

O relatório também registra `kando_legacy_scope_override=MISSING`. Isso é uma ausência observada da sobreposição legada da fase 08, não uma divergência dos dois drop-ins gerados. Nenhuma regra foi criada ou removida por essa coleta.

Nenhum install, rollback, Polkit, sudo/pkexec, daemon-reload, start de unidade, escrita persistente ou escrita de controle runtime foi executado. A política da fase 07 continua instalada e foi apenas verificada. O rollback do manifesto FORMAT=2 permanece bloqueado por falta de identidade de inode; não converter, limpar ou reivindicar esse manifesto.

O `NEXT.sh` temporário cumpriu sua única finalidade e é removido neste commit. Não há nova ação de host pendente para fechar a fase 07.

## 2. Auditoria estática inicial da fase 08

Arquivos revisados:
- `src/08_app_policy.py`;
- `data/app-policy.toml`;
- registro da fase no `src/setup.py`;
- testes de runner existentes.

A política declarada no TOML permanece inalterada: versão 1, dez aplicações e três grupos (`graphical`, `interactive`, `session_graphical`). A fase continua sendo uma ferramenta Python especializada, registrada depois da fase 07 e dependente dela. Seu CLI próprio inclui funções de catálogo (`list`, `groups`, `validate`, `units`, `add`, `remove`, `set-group`, `rename`, `add-unit`, `remove-unit`) e o conjunto `sync --dry-run/--status/--install/--rollback`. Esses comandos de gestão do catálogo devem ser preservados.

A revisão do código identificou as seguintes lacunas estáticas, ainda sem correção nesta etapa:

1. **Escritas privadas em modos de leitura.** O `main()` cria o diretório de estado e abre/cria o lock antes de despachar o comando. `sync_catalogue()` também assegura a criação do diretório de estado. Portanto, `sync --status` e `sync --dry-run` não alteram os drop-ins, mas podem criar estado privado/lock; ainda não cumprem um modelo estrito de leitura sem efeitos no filesystem.
2. **Journal sem identidade de objeto.** A transação customizada persiste snapshots `before_files`/`after_files` por conteúdo. O rollback valida conteúdo anterior/gerado, mas não associa cada objeto CREATE/UPDATE/REMOVE a device/inode. Uma substituição externa por outro arquivo de bytes idênticos não pode ser distinguida apenas pelos checks atuais.
3. **Fronteira de filesystem incompleta.** Há verificações de symlink e de caminhos relativos, mas `safe_read_file()` separa a verificação do symlink da leitura normal, e o escritor valida diretamente o diretório pai sem uma garantia uniforme de toda a cadeia de ancestrais/identidade do objeto. Isso requer uma revisão de TOCTOU, no-follow, ownership, modos, link count e recuperação.
4. **Cobertura específica ausente.** Não existe `tests/test_phase08.py` nesta árvore. `tests/test_runner.py` valida a presença/ordem/argumentos fixos no registry e o fingerprint, mas não cobre o parser do catálogo, precedência de padrões, geração de drop-ins, migração legada do Kando ou recuperação/rollback da transação.
5. **Integração não deve ser forçada.** A transação comum de identidade suporta CREATE/KEEP e não substitui sozinha as operações UPDATE/REMOVE usadas pela sincronização. A integração com `setup_core` exige estender ou compor uma transação que preserve snapshots anteriores, metadados e identidade dos objetos, sem eliminar os comandos especializados do catálogo.

A auditoria é estática: não executou a fase 08 no host, não chamou `sync --install` ou `sync --rollback`, e não alterou TOML, manifestos, drop-ins, systemd ou o catálogo. A ausência reportada do drop-in legado do Kando não autoriza criá-lo nem modificar a classificação existente.

## 3. Decisões e próxima sequência

- Encerrar formalmente a fase 07 com CI e coleta host PASS; preservar o estado aplicado sem reinstalação.
- Manter a fase 08 como utilitário especializado e conservar integralmente sua interface de catálogo.
- Antes de integrar `setup_core`, acrescentar testes dedicados para validação TOML, precedência service/scope, estado preexistente, arquivos legados, status/dry-run sem escrita, conflito, UPDATE/REMOVE, falhas parciais, rollback e substituições externas por inode diferente com conteúdo idêntico.
- Projetar uma transação apropriada para CREATE/KEEP/UPDATE/REMOVE. Não usar a transação CREATE/KEEP existente isoladamente para esse fluxo.
- Tornar os modos de leitura realmente livres de criação de diretório/lock, ou definir e validar um mecanismo de coordenação que não crie estado privado.
- Fortalecer leitura e escrita de caminhos com verificações no-follow e de identidade antes/depois, ancestry segura, metadados e tratamento de corrida.
- Só depois de CI aprovada, preparar coletor host sanitizado para `sync --status` e `sync --dry-run`. Não executar instalação/rollback para validar a refatoração.

**Estado:** fase 07 fechada no escopo de CI/host read-only; primeira auditoria da fase 08 registrada; implementação e catálogo da fase 08 ainda não alterados; `NEXT.sh` removido.

---

**Fim do registro 054.**
