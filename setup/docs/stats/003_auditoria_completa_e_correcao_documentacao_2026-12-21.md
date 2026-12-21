# Registro de andamento 003 — auditoria completa e alinhamento da documentação

**Data:** 21/12/2026  
**Projeto:** `setup/` — repositório `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `97451c23f3e13e125e6acce1a3c9db8e4f9b6ad6`  
**Natureza:** auditoria documental e técnica de continuidade; correção da documentação interna  
**Código de instalação alterado:** não  
**Políticas do sistema alteradas:** não  
**Comandos executados no host:** não

---

## 1. Objetivo e ponto de partida

Esta etapa retomou o projeto seguindo a ordem de leitura definida no `README.md` da raiz. A auditoria partiu do commit `97451c23f3e13e125e6acce1a3c9db8e4f9b6ad6`, cuja alteração imediatamente anterior apenas acrescentou ao README raiz a exigência explícita de usar sempre o branch principal (`main`/`master`).

O symlink `PROJETO` na raiz foi lido como objeto Git e seu destino confirmado como `setup/`. A raiz canônica permanece `setup/`.

## 2. Leitura realizada

A árvore recursiva do commit-base foi consultada e não estava truncada. Todos os arquivos versionados do projeto foram lidos nas categorias exigidas:

### 2.1 Raiz e documentação

- README.md da raiz, incluindo a regra atualizada de branch principal.
- Symlink PROJETO, destino `setup/`.
- .gitignore e NEXT.sh da raiz.
- `setup/docs/SPEC.md`, versão 1.14 antes desta etapa, integralmente.
- `setup/docs/README.md` e `setup/docs/README-python-setup.md`, integralmente.
- Todos os registros de `setup/docs/stats/`: 001 e 002, em ordem numérica.

### 2.2 Código em src

Foram inspecionados integralmente os arquivos presentes em `setup/src/`:

- `01_session_slice.py` e o stub Bash `01_session_slice.sh`;
- `02_session_memory_low.py`, `02_session_memory_low_helper.py` e o stub Bash `02_session_memory_low.sh`;
- `04_zram_memory_tuning.sh`;
- `05_memory_sysctl.sh`;
- `06_oomd_tuning.py` e a implementação Bash legada `06_oomd_tuning.sh`;
- `07_app_memory_slices.sh`;
- `08_app_policy.py`;
- `setup.py` e o stub `setup.sh`;
- todos os módulos de `setup_core/`: `__init__.py`, `app.py`, `cli.py`, `errors.py`, `filesystem.py`, `locking.py`, `logging_config.py`, `manifest.py`, `privilege.py`, `process.py`, `systemd.py` e `transaction.py`;
- `dangerous/03_btrfs_swapfile.sh`, mantido como operação manual perigosa e fora do runner.

### 2.3 Logs, testes, ferramentas e dados

- Todos os 11 relatórios existentes em `setup/log/migration/`, inclusive nomes com prefixos numéricos repetidos.
- Todos os sete arquivos em `setup/tests/`: core, filesystem, fases 01, 02 e 06, process e runner.
- Todos os arquivos em `setup/tools/`, incluindo ferramentas de diagnóstico, coletores `info/`, coletores `migration/` e seus READMEs.
- `setup/data/app-policy.toml`, fonte de verdade do catálogo da fase 08.

A leitura foi feita diretamente dos objetos/arquivos do commit-base. Nenhum script de coleta ou instalação foi executado durante esta auditoria.

## 3. Correção documental realizada

### 3.1 `setup/docs/README.md`

O documento ainda afirmava que `stats/001_sintese_consolidada...` era o único status e que as versões anteriores deveriam ser recuperadas pelo Git. Essa instrução contradizia a SPEC 1.14, o README raiz e o registro 002.

O texto foi substituído por uma descrição da pasta `stats/` como diário técnico incremental e obrigatório. O README interno agora identifica os registros 001, 002 e 003, explica sua finalidade, exige a leitura de todos em ordem numérica, esclarece que o histórico Git é complementar e exige um novo registro numerado no mesmo commit para cada etapa material.

### 3.2 `setup/docs/SPEC.md`

A SPEC foi atualizada da versão 1.14 para 1.15, com data de 21/12/2026, exclusivamente para representar a sequência incremental atual de `docs/stats/` e deixar claro que novos registros numerados continuarão sendo acrescentados. Nenhum contrato de instalação, política de memória, valor cgroup, regra de segurança ou comportamento do runner foi alterado.

## 4. Estado de validação comprovado pelos relatórios existentes

Esta auditoria não repetiu os testes. Ela leu e correlacionou os relatórios versionados:

- Os relatórios 006 registram 40 testes aprovados e `compileall` aprovado para a base/runner naquele estágio.
- O relatório `007_validacao_fase02_python_20261221T002132Z.txt` registra uma primeira execução completa com 16 erros de teste no helper de fase 02, causados por acesso incorreto ao módulo carregado; no mesmo relatório, a execução posterior dos 23 testes focados, da suíte completa de 66 testes, `compileall`, `--status` e `--dry-run` foi aprovada.
- O relatório `007_validacao_fase02_python_20261221T003156Z.txt` registra a repetição limpa com 61 testes aprovados, compilação aprovada e fase 02 `--status`/`--dry-run` aprovados.
- O relatório `008_validacao_fase02_recovery_20261221T021721Z.txt` registra 23 testes específicos de recuperação, suíte completa de 66 testes, `compileall`, fase 02 `--status` e `--dry-run` aprovados.

Os relatórios 007/008 não registram instalação ou rollback no host. Testes com mocks e dry-run não são evidência de instalação real.

## 5. Pendência prioritária: paridade de aplicação em runtime da fase 01

A migração `01_session_slice.sh` → `01_session_slice.py` ainda aguarda a validação somente leitura de host prevista no `NEXT.sh`. Durante a auditoria foi identificado um ponto funcional que precisa ser resolvido antes de aceitar a paridade da migração:

1. O Bash antigo gravava o drop-in persistente e executava `systemctl --user --no-pager daemon-reload`.
2. Em seguida, aplicava explicitamente os valores na unidade já ativa com `systemctl --user --no-pager set-property --runtime session.slice MemorySwapMax=0 CPUWeight=500`.
3. A implementação Python instala o arquivo via `FileTransaction`, usando apenas `user.daemon_reload` como callback de ativação, e depois verifica os valores efetivos em `systemctl show` e nos arquivos cgroup `memory.swap.max` e `cpu.weight`. Não executa o equivalente a `set-property --runtime`.
4. Os testes de `test_phase01.py` usam `FakeSystemd.daemon_reload()` para simular a atualização dos arquivos cgroup ao reler o drop-in. Isso valida o fluxo simulado, não prova o comportamento do systemd real.

A documentação oficial diferencia explicitamente as operações: a página do systemd 262 diz que `set-property` aplica imediatamente propriedades de controle de recursos; a página `systemd.unit` explica que, após `daemon-reload`, a configuração de unidade é substituída, mas pode não entrar em vigor imediatamente:

- https://www.freedesktop.org/software/systemd/man/262/systemctl.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html

**Conclusão:** existe uma lacuna de evidência e de possível paridade. Não se declara que a implementação Python está definitivamente errada, mas também não se pode presumir que `daemon-reload` sozinho reproduz o efeito imediato do Bash. A próxima revisão deve determinar o comportamento efetivo de `session.slice` no systemd 262 e desenhar uma forma transacional de aplicação/restauração que preserve o baseline anterior e não deixe overrides runtime órfãos. Não adicionar simplesmente `set-property --runtime` sem especificar como o rollback restaura o valor efetivo anterior.

Nenhum `--install`, `--rollback`, `set-property`, reload adicional ou alteração de configuração foi executado para investigar isso.

## 6. Outra divergência identificada para revisão futura

O arquivo `src/07_app_memory_slices.sh` contém comentários que dizem que Kando pertence a `app-graphical.slice` (incluindo a descrição do destino da fase 08), enquanto `data/app-policy.toml` classifica Kando no grupo/caminho interativo. Antes de migrar a fase 07 ou atualizar comentários, conferir o conteúdo atual do catálogo, a implementação da fase 08 e o estado efetivo do scope; não inferir que os comentários legados representam a política vigente.

## 7. NEXT.sh e ações no host

O `NEXT.sh` raiz continua presente e foi inspecionado. Seu conteúdo executa somente a suíte completa de testes, `python -m compileall -q src`, fase 01 `--status`/`--dry-run` e fase 02 `--status`/`--dry-run`. Não executa `--install`, `--auto-install`, `--rollback` ou alterações em propriedades runtime.

Essa validação local ainda está pendente; por isso o NEXT.sh não foi removido nesta etapa. Ele não foi executado pela IA. Quando o usuário o executar, registrar o resultado fielmente e decidir a correção necessária antes de avançar a migração 01.

## 8. Estado final e próximo passo

- **Documentação:** a descrição interna de `docs/stats/` foi alinhada à política incremental; SPEC agora é 1.15.
- **Histórico:** 001 e 002 foram preservados; este arquivo é 003. O próximo prefixo disponível é 004.
- **Código:** nenhum instalador ou teste foi alterado nesta etapa.
- **Fase 02:** os relatórios registrados confirmam as validações descritas na seção 4.
- **Fase 01:** migração Python implementada, ainda aguardando validação somente leitura no host e revisão da paridade de ativação imediata.
- **Fase 03:** permanece perigosa/manual e fora do runner.
- **Fases 04, 05 e 07:** permanecem implementações Bash legadas; nenhuma foi migrada durante esta etapa.
- **Próximo trabalho técnico recomendado:** investigar e resolver a paridade runtime da fase 01 com transação e rollback seguros; só depois usar o NEXT.sh no host e aceitar a migração se testes e evidência efetiva estiverem consistentes.

---

**Fim do registro 003.**
