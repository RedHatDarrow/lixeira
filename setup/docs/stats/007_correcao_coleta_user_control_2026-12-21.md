# Registro de andamento 007 — correção da coleta de proveniência user.control

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `b699a25a457651763778628b60f8cd53e17ae7e7`  
**Natureza:** correção de diagnóstico e ampliação de cobertura de coleta  
**Política funcional do sistema alterada:** não  
**Comandos mutáveis executados no host:** não

## 1. Evidência recebida e limite identificado

O relatório de host `log/info/002_fase01_runtime_user_control_20261221T035233_308198Z.txt` confirmou:

- `session.slice` carregado e ativo;
- `NeedDaemonReload=no`;
- `MemorySwapMax=0` e `CPUWeight=500`;
- zero arquivos classificados pelo coletor 004 nas três raízes `user.control` que ele reconheceu;
- três `DropInPaths` carregados não classificados como uma dessas raízes.

O resultado não era suficiente para concluir que não existia override `user.control`. O coletor 004 construía suas raízes a partir de `XDG_CONFIG_HOME` e `XDG_RUNTIME_DIR` do processo que o executava. O user manager pode ter sido iniciado com caminhos XDG diferentes; por isso, um drop-in `user.control` carregado a partir de outra raiz poderia aparecer entre os três desconhecidos.

A evidência de valores efetivos corretos permanece válida. O que não estava demonstrado era a proveniência completa desses valores.

## 2. Correção implementada

Foi criado `tools/info/005_validar_fase01_user_control_paths.py`. Diferentemente do coletor 004, ele:

- consulta `systemctl --user --no-pager show session.slice` para estado, valores efetivos e `DropInPaths`;
- decodifica escapes hexadecimais de caminho no formato `\xNN` antes da classificação;
- considera qualquer DropInPath absoluto que contenha o componente `user.control`, sem exigir que a raiz coincida com os XDG paths do processo coletor;
- classifica os caminhos como configuração XDG persistente, configuração persistente padrão, runtime esperado ou outra origem;
- lê somente arquivos `user.control` listados pelo systemd e destinados a `session.slice.d`; valida ausência de `..`, symlinks, arquivo regular e limite de 64 KiB;
- interpreta apenas chaves `MemorySwapMax` e `CPUWeight` dentro da seção `[Slice]`;
- não registra caminhos, conteúdo de arquivos, HOME, XDG paths, nome/UID/GID, hostname ou ambiente;
- não executa `set-property`, `daemon-reload`, restart, install, rollback, sudo ou pkexec;
- preserva relatórios antigos e cria novo relatório em `log/info/003_fase01_user_control_completo_<timestamp>.txt`, modo 0600.

O relatório distingue `ABSENT`, `EXPECTED`, `DIFFERENT`, `INCOMPLETE_UNSAFE_OR_UNREADABLE` e `UNAVAILABLE`. Uma origem `other_origin` é inspecionada quanto aos dois valores, mas não é assumida como pertencente ao projeto.

O `NEXT.sh` foi atualizado para chamar exclusivamente esse coletor. Foi adicionado `tests/test_info_collector_005.py`, com cinco testes: classificação das quatro origens, inspeção de arquivo em origem desconhecida, detecção de valor divergente, recusa de symlink e decodificação de escapes hexadecimais.

## 3. Validação realizada

Em um diretório temporário de teste, separado do checkout e do host:

- `py_compile` do coletor e dos testes: **PASS**;
- `unittest discover` dos cinco testes dedicados: **5/5 PASS**;
- `bash -n NEXT.sh`: **PASS**.

A suíte completa do projeto não foi reexecutada nesta etapa. O coletor 005 ainda não foi executado no host e ainda não existe relatório `003_fase01_user_control_completo_*.txt`.

## 4. Segurança e estado do host

Nenhum drop-in foi removido, criado ou alterado. Não houve reload, restart, `set-property`, instalação, rollback, chamada Polkit, sudo ou mudança dos valores da política.

O relatório 002 continua preservado como evidência histórica. Não se deve reinterpretá-lo como confirmação de ausência de override; o coletor 005 foi criado precisamente para eliminar a ambiguidade dos três DropInPaths não classificados.

**Próxima ação no host:** atualizar a branch `main`, executar `./NEXT.sh` como usuário normal (sem sudo) e publicar o novo relatório em `setup/log/info/`. Não executar instalação, rollback, limpeza nem `set-property` até a leitura desse relatório.

---

**Fim do registro 007.**
