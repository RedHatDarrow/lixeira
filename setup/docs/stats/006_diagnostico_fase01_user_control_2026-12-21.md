# Registro de andamento 006 — diagnóstico das camadas user.control da fase 01

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `690732d643f90c801affda0601dcd9e9ea8381c6`  
**Natureza:** investigação somente leitura e cobertura de diagnóstico  
**Política de memória/CPU alterada:** não  
**Comandos mutáveis executados no host:** não

## 1. Contexto e evidência

O relatório `log/info/001_fase01_session_slice_20261221T033434_440441Z.txt` foi gerado no host. Ele registra que `session.slice` estava carregado/ativo, `NeedDaemonReload=no`, `MemorySwapMax=0`, `CPUWeight=500`, e que os arquivos cgroup `memory.swap.max` e `cpu.weight` apresentavam os valores esperados. Também registra 79 testes aprovados, compilação em memória de 32 arquivos Python e sucesso dos modos `--status` e `--dry-run` das fases 01/02 (`FINAL_RESULT=PASS`).

Esse relatório valida o estado observado e os caminhos de diagnóstico; não comprova o caminho de instalação/rollback ao vivo nem identifica por si só a origem de cada propriedade efetiva.

A revisão histórica encontrou uma diferença entre as implementações:
- O Bash legado escrevia o drop-in persistente, executava `daemon-reload` e depois `systemctl --user set-property --runtime session.slice MemorySwapMax=0 CPUWeight=500`.
- A fase 01 Python mantém somente o drop-in persistente sob `FileTransaction`, executa `daemon-reload` e valida systemd/cgroup. Não cria nem remove configuração runtime fora do manifesto transacional.

A documentação do systemd separa `~/.config/systemd/user.control` (configuração persistente criada pela API D-Bus) de `$XDG_RUNTIME_DIR/systemd/user.control` (configuração runtime). `set-property --runtime` aplica as mudanças imediatamente e limita sua persistência até o próximo reboot. Portanto, é necessário distinguir essas camadas antes de concluir que os valores atuais vêm exclusivamente do drop-in Python ou decidir sobre compatibilidade/limpeza.

## 2. Implementação desta etapa

Foi criado `tools/info/004_inspectar_fase01_runtime_user_control.py`, coletor numerado de escopo mínimo. Ele:
- consulta apenas `systemctl --user show` para `session.slice`, incluindo estado, valores efetivos e `DropInPaths`;
- classifica os caminhos reportados em configuração de usuário persistente, `user.control` persistente, `user.control` runtime e configuração de usuário runtime;
- lê somente drop-ins `user.control` que o próprio systemd lista, validando arquivo regular, tamanho e ausência de symlinks;
- verifica em memória se declarações de `MemorySwapMax` e `CPUWeight` correspondem à política aprovada;
- não registra caminhos completos, nome/UID/GID, hostname, conteúdo de arquivos ou dados de ambiente;
- não executa `set-property`, `daemon-reload`, restart, install, rollback, sudo ou pkexec;
- cria um novo relatório sanitizado em `log/info/002_fase01_runtime_user_control_<timestamp>.txt`, preservando resultados anteriores.

O `NEXT.sh` foi atualizado para delegar exclusivamente a esse coletor. Foi adicionado `tests/test_info_collector.py`, com quatro testes para classificação dos caminhos, parsing limitado à seção `[Slice]`, detecção de valor divergente e recusa de symlinks.

## 3. Validação realizada nesta etapa

- Compilação sintática do coletor com `compile()`: **PASS**.
- Sintaxe do wrapper `NEXT.sh` com `bash -n`: **PASS**.
- Quatro testes isolados do coletor: **PASS**.
- A suíte completa do projeto não foi reexecutada neste ambiente; a referência mais recente no host continua sendo o relatório 001, que registra 79 testes aprovados antes da inclusão dos quatro novos testes.
- O coletor 004 ainda não foi executado no host; não existe ainda relatório 002 resultante desta etapa.

## 4. Decisão e pendências

Nenhum drop-in, propriedade systemd ou arquivo do host foi alterado ou removido. Não se conclui que exista override runtime ativo; isso será determinado pelo novo relatório. Mesmo que a coleta encontre um arquivo runtime, sua presença não autoriza remoção automática: primeiro será necessário confirmar conteúdo/ordem de precedência e definir ownership/rollback que não apague configurações de terceiros.

**Próxima ação no host:** atualizar o checkout da branch `main`, executar `./NEXT.sh` como usuário normal (sem sudo) e publicar o novo arquivo de `log/info/` para revisão. O wrapper não instala políticas e não chama o runner.

---

**Fim do registro 006.**
