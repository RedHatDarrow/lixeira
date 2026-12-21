# Registro de andamento 004 — coletor da fase 01 e separação de log/info

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `5bd4d90053be7b1853c136ba299c023f21a11d04`  
**Natureza:** correção do protocolo de coleta, ferramenta diagnóstica e documentação  
**Instalação de políticas no host:** não executada  
**Rollback no host:** não executado  
**Execução do coletor nesta etapa:** não; depende do usuário executar `NEXT.sh`

---

## 1. Correção do erro de fluxo

O registro 003 indicou que o próximo passo seria executar `NEXT.sh`, mas não preparou o relatório de informações requerido pelo README raiz. O script estava executando diretamente testes, compilação e modos status/dry-run. Isso não entregava uma coleta estruturada e sanitizada no local esperado.

A regra foi alinhada de forma explícita:

- `setup/tools/migration/` → `setup/log/migration/`;
- `setup/tools/info/` → `setup/log/info/`.

A SPEC passa à versão 1.16 para registrar a separação. Os relatórios antigos em `log/migration/` foram preservados como evidências históricas; nenhum foi movido, sobrescrito ou editado.

## 2. Alterações implementadas

### 2.1 Novo coletor

Criado `setup/tools/info/003_validar_fase01_session_slice.py`.

O coletor examina versão do systemd, estado do user manager, propriedades relevantes de `session.slice` (LoadState, ActiveState, SubState, NeedDaemonReload, MemorySwapMax e CPUWeight), presença do drop-in na lista carregada, exatidão/tipo/owner/modo do arquivo, segurança dos diretórios, correspondência do ControlGroup com o root do user manager e valores efetivos `memory.swap.max` e `cpu.weight`.

Não grava ControlGroup real, caminhos pessoais, nome de usuário, UID/GID, hostname, listas de processos, argumentos, variáveis de ambiente ou conteúdo arbitrário de arquivos. Usa ambiente mínimo e stdin fechado.

Também executa a suíte `unittest`, compilação sintática em memória, fase 01 `--status`/`--dry-run` e fase 02 `--status`/`--dry-run`.

Não executa `--install`, `--auto-install`, `--rollback`, `daemon-reload`, `restart` ou `set-property`. Os modos status/dry-run podem gravar apenas logs e locks privados dos componentes; isso aparece no relatório.

Cada execução cria `001_fase01_session_slice_<timestamp>.txt` em `setup/log/info/`, modo 0600, preservando relatórios anteriores. O coletor não foi executado nesta etapa.

### 2.2 NEXT.sh

O `NEXT.sh` da raiz agora é um wrapper que chama `setup/tools/info/003_validar_fase01_session_slice.py`. A coleta e validação ficam centralizadas no coletor, e o resultado persistente é gravado em `setup/log/info/`.

### 2.3 Coletores existentes

Os coletores `001_estado_fase02.py` e `002_hyprland_setup_autostart.py` foram ajustados para gravar suas próximas execuções em `log/info/`. Relatórios antigos dessas coletas em `log/migration/` foram preservados como evidências históricas.

### 2.4 Documentação

Atualizados `docs/SPEC.md` para versão 1.16, `docs/README.md`, `docs/README-python-setup.md`, `tools/info/README.md` e `log/info/README.md`.

## 3. O que o relatório permitirá resolver

O relatório permitirá verificar, sem instalação, se o drop-in é exato e seguro, se systemd o carregou, se há reload pendente, quais valores o manager reporta, quais valores cgroup estão efetivos, se o ControlGroup corresponde à sessão esperada e se os testes/modos somente leitura passam no host.

Isso reduz a ambiguidade entre arquivo persistente, configuração carregada e valor efetivo. Não prova sozinho a origem temporal de um valor runtime nem resolve automaticamente a paridade de `set-property --runtime`; essa análise virá após a leitura da coleta real.

## 4. Segurança e efeitos colaterais

O coletor recusa execução como root; não herda o ambiente completo; não usa shell; fecha stdin; aplica timeouts; não imprime caminhos locais nem conteúdo de arquivos; recusa symlinks nos caminhos verificados; preserva relatórios anteriores e cria o relatório com modo 0600.

Os modos status/dry-run podem gravar logs e locks privados dos componentes, mas não alteram drop-ins, unidades ou propriedades efetivas do systemd.

Nenhuma instalação, rollback, alteração de configuração, daemon-reload ou comando com privilégio foi executado pela IA.

## 5. Próximo passo

Atualize o checkout local da branch principal e execute `./NEXT.sh` na raiz, sem sudo. O coletor criará arquivo novo em `setup/log/info/`. Depois, envie esse relatório para a branch `main`. A próxima revisão deverá ler o relatório real antes de decidir qualquer alteração na fase 01. O relatório em `log/info/` é o canal de evidência definido; saída terminal isolada não o substitui.

O próximo prefixo em `docs/stats/` será 005.

---

**Fim do registro 004.**
