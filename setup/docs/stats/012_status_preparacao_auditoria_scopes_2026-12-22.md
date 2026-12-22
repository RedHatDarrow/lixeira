# Status 012 — Preparação da auditoria de scopes transitórios

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `bb42b3d8240eccf2d73851dc85f11735c60c84ea`  
**Coletor:** `tools/info/012_auditar_scopes_transitorios_readonly.py`  
**Testes:** `tests/test_info_collector_012.py`  
**Relatório esperado:** `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`  
**Estado:** preparação de código/documentação; coleta host pendente.

## 1. Evidência histórica relevante

Os registros legados do host mostram que a classificação do serviço principal não garante a classificação de scopes filhos ou transitórios:
- Dolphin: `app-org.kde.dolphin-<PID>.scope` foi observado em `app.slice`.
- Ghostty: `app-ghostty-surface-transient-<PID>.scope` foi observado em `app.slice` quando iniciado pelo caminho Rofi.
- Kitty: unidades `kitty-<PID>-<n>.scope` foram observadas como scopes independentes; a preferência do serviço principal não deve ser presumida como herdada.
- Vivaldi: `app-com.vivaldi.Vivaldi-<PID>.scope` foi observado em `app.slice`.
- Também foram observados scopes não relacionados (por exemplo, tmux e desktop-plus). Eles não devem ser associados a um aplicativo apenas por semelhança.

Esses dados são históricos, não descrevem o estado atual do host. O catálogo TOML permanece inalterado até que uma nova coleta seja revisada.

## 2. Contrato do coletor

O coletor 012 enumera `.scope` e `.service` carregados no gerenciador do usuário e retém apenas matches de padrões estáticos allowlisted para Dolphin, Ghostty, Kitty, Vivaldi, Chromium, Firefox, Kando e Rofi. Para cada unidade reconhecida consulta somente `Id`, `LoadState`, `ActiveState`, `Slice` e `ManagedOOMPreference`.

A classificação de política esperada usa `select_matching_pattern()` do código de produção `08_app_policy.py`; serviços `app-*.service` sem regra específica são comparados ao grupo padrão do catálogo. Scopes sem regra explícita são reportados como `UNDECLARED`, sem inferir uma política genérica para scopes.

O relatório contém apenas agregados por família: contagem, estado ativo/inativo/falho, distribuição por slice, preferência OOM, existência de regra explícita/default e alinhamento/divergência. Nomes dinâmicos, PIDs, descrições, caminhos de cgroup, conteúdo de propriedades fora da allowlist, comandos/argumentos de processos, variáveis de ambiente e nomes desconhecidos são descartados. Scopes não classificados contribuem apenas para uma contagem sem nomes.

A coleta não executa a fase 08, `sync --status`, `sync --dry-run`, install, rollback, Polkit, sudo, `daemon-reload`, start/stop/restart, `set-property`, comandos do runner, leitura de processos ou escrita em cgroups. A única escrita prevista é o novo relatório sanitizado em `log/info/`, modo 0600.

## 3. Casos a observar

A coleta representa somente as unidades carregadas no instante da execução. Para ampliar a chance de observar as famílias, executar na sessão gráfica habitual com as aplicações relevantes já abertas. O scope transitório do Ghostty depende do caminho histórico de lançamento via Rofi. Não criar transferências, carga artificial ou iniciar aplicações exclusivamente para produzir dados.

## 4. Validação e próximo passo

A suíte dedicada cobre padrões allowlisted, rejeição de nomes desconhecidos, descarte de descrições, normalização de propriedades, comparação com o matcher de produção, privacidade do relatório e comandos estritamente read-only. O CI desta preparação ainda precisa passar em Python 3.12 e 3.14.

Após CI aprovada, o commit final de handoff adicionará `NEXT.sh` como último commit antes da interação. Não haverá commits enquanto a coleta host estiver pendente. Depois de analisar o relatório 013, decidir separadamente quais scopes precisam entrar no catálogo; nenhuma mudança de política é autorizada por esta etapa.
