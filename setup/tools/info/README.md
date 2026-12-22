# Coletores de informações do host

Coletores numerados, de escopo mínimo e somente leitura em relação à configuração do sistema.

- Scripts numerados sequencialmente: `001_`, `002_`, `003_`...
- Relatórios gerados exclusivamente em `setup/log/info/`, com prefixo numérico e timestamp. Cada execução cria novo arquivo.
- Executar como usuário normal; usar allowlist, stdin fechado, timeouts, vetores de argumentos e ambiente mínimo.
- Não registrar nome/UID/GID, hostname, caminhos pessoais, ambiente, processos/argumentos, identificadores da máquina, conteúdo arbitrário de arquivos ou credenciais.
- Efeitos adicionais dos componentes chamados em modo diagnóstico devem ser limitados e documentados.
- Na dúvida sobre privacidade, não coletar.

## Coletores

- `001_estado_fase02.py`: classificação dos cinco drop-ins aprovados e valores MemoryLow efetivos. Grava em `log/info/`.
- `002_hyprland_setup_autostart.py`: busca em allowlist por referências ao autostart legado; symlinks são ignorados. Grava em `log/info/`.
- `003_validar_fase01_session_slice.py`: propriedades session.slice, drop-in sanitizado e valores cgroup; executa testes, compilação em memória e somente status/dry-run das fases 01/02. Não instala, reverte, recarrega/reinicia unidades nem usa set-property. Grava em `log/info/`.
- `004_inspectar_fase01_runtime_user_control.py`: primeira inspeção dos `DropInPaths` de `session.slice`, comparando raízes `user.control` com XDG paths do processo coletor. O relatório revelou três caminhos não classificados; não usar seus zeros nas raízes conhecidas como prova de ausência de overrides.
- `005_validar_fase01_user_control_paths.py`: inspeciona todos os `DropInPaths` que contenham `user.control`, inclusive origens fora dos XDG paths esperados. Valida tipo, tamanho e symlinks, sem imprimir caminhos ou conteúdo; não altera arquivos, propriedades ou unidades. Grava em `log/info/`.

- `006_validar_fase04_readonly.py`: compila os fontes Python em memória, executa a suíte completa e os modos `--status`/`--dry-run` da fase 04. Descarta stdout/stderr; registra apenas estados sanitizados em `log/info/`. Pode criar logs/locks locais e diretórios temporários; não chama pkexec, install, rollback, daemon-reload, reboot ou comandos de controle do zram.
- `007_validar_fase05_readonly.py`: compila fontes, testes e ferramentas Python em memória, executa a suíte completa e somente `05_memory_sysctl.py --status`/`--dry-run`. Descarta stdout/stderr e gera relatório sanitizado em `log/info/`; não chama Polkit, install, rollback, sysctl de escrita, Udev reload/trigger ou controles do zram.
- `008_diagnosticar_fase05.py`: repete a suíte e os dois modos somente leitura da fase 05; extrai apenas identificadores estáticos de testes, classes de exceção e códigos de causa conhecidos. Não preserva mensagens ou tracebacks; não instala, reverte, chama Polkit, escreve sysctl, recarrega/dispara Udev ou controla zram. Faz também uma classificação estrutural do journal root com leitura limitada, sem registrar conteúdo, hash, valores ou metadados.
- `009_auditar_fase07_readonly.py`: audita a fase 07 Python sem instalar nem reverter: compila em memória, executa a suíte, valida `bash -n` do stub Bash, lê o catálogo Kando, inspeciona os três drop-ins, os manifestos Bash/Python, consulta propriedades systemd e compara `memory.low`/`io.weight` nos cgroups ativos. Executa `07_app_memory_slices.py --status` e `--dry-run` com stdin fechado e ambiente mínimo; não invoca o Bash legado em modo de execução. Inspeciona os caminhos privados e compara snapshots de metadados antes/depois para confirmar que estado, logs, locks, manifestos, diretórios e drop-ins não foram criados/modificados. Descarta mensagens e tracebacks; no máximo 12 falhas unittest são resumidas por identificador estático do teste e classe de exceção. Classes qualificadas por módulo e linhas indentadas também são reconhecidas, mas somente o nome final da classe é gravado. O relatório registra a versão numérica do Python, o status, o dry-run e os estados dos manifestos, sem saída bruta. O ambiente mínimo define explicitamente `XDG_RUNTIME_DIR` e `DBUS_SESSION_BUS_ADDRESS`, sem herdar nem registrar o ambiente gráfico completo.
- `010_auditar_fase08_readonly.py`: compila em memória, executa a suíte completa e somente `08_app_policy.py sync --status`/`--dry-run`; verifica o diretório privado e a ancestry sem seguir symlinks, captura snapshots antes/depois de catálogo, manifesto, journal, diretórios e drop-ins. Descarta toda saída bruta e grava apenas estados, contagens, IDs estáticos de testes e tipos de exceção em `log/info/`; não instala, reverte, chama systemctl, Polkit ou sudo.
