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
- `004_inspectar_fase01_runtime_user_control.py`: classifica os `DropInPaths` de `session.slice` em caminhos conhecidos e inspeciona apenas drop-ins `user.control` reportados pelo systemd, sem imprimir caminhos ou conteúdo. Distingue configuração persistente e runtime. Não altera arquivos, propriedades ou unidades. Grava em `log/info/`.
