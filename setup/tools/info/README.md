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
- `009_auditar_fase07_readonly.py`: audita a fase 07 sem instalar nem reverter: compila em memória, executa a suíte, valida `bash -n`, lê o catálogo Kando, inspeciona os três drop-ins da fase 07 e o manifesto antigo, consulta propriedades systemd e compara `memory.low`/`io.weight` nos cgroups ativos. Só executa o Bash `--dry-run` após verificar symlinks, ownership e modos do diretório privado, log e lock que o script legado pode criar/modificar. Descarta mensagens e tracebacks; no máximo 12 falhas unittest são resumidas por identificador estático do teste e classe de exceção. Classes qualificadas por módulo e linhas indentadas também são reconhecidas, mas somente o nome final da classe é gravado. O relatório registra apenas a versão numérica do Python para comparar ambientes. Identificadores que não passam pela allowlist não são exibidos. O relatório grava estados/códigos sanitizados em `log/info/007_...`. O ambiente mínimo do subprocesso define explicitamente `XDG_RUNTIME_DIR` e `DBUS_SESSION_BUS_ADDRESS` para o UID corrente, sem herdar nem registrar o ambiente gráfico completo.
