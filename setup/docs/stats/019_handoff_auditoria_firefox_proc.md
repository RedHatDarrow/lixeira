# 019 — Handoff da auditoria read-only de processos Firefox

**Data:** 28/12/2026 (America/Sao_Paulo)  
**Base de implementação:** `b0aa041434bdeefe1f71355b5a6cb17deda32b3b`  
**CI da implementação:** #240 — sucesso em Python 3.12 e 3.14.

## Validação

O coletor 022 e seus oito testes específicos passaram localmente. A CI #240 passou na matriz Python 3.12/3.14, incluindo a suíte completa, compileall e sintaxe Bash. A revisão final tornou a allowlist de processo estritamente exata: somente `comm == "firefox"` ou `comm == "firefox-bin"`; espaços e diferenças de maiúsculas não são normalizados.

## Execução no host

O `NEXT.sh` foi publicado como último commit do handoff. Execute `./NEXT.sh` como usuário normal, sem sudo, em terminal interativo. Abra Firefox pelo caminho habitual antes da execução e mantenha-o aberto durante a coleta. O script valida o symlink `PROJETO -> setup/`, os caminhos, Python e TTY, e executa exclusivamente `022_auditar_firefox_proc_cgroups_readonly.py`.

A fotografia lê somente `/proc/PID/comm`, `stat` e `cgroup` dos processos do UID atual. Os nomes exatos das unidades associadas aparecem somente no terminal local, sem PID ou caminho completo, para permitir a identificação visual de um template real. Esses nomes não são gravados. O relatório esperado é `setup/log/info/026_auditar_firefox_proc_cgroups_<timestamp>.txt`, contendo apenas buckets fixos e contagens sanitizadas.

Não fechar, iniciar ou reiniciar processos pelo coletor; ele próprio não controla processos, unidades, cgroups ou configurações. Zero correspondências significa somente que nenhum processo com comm allowlisted foi visto nessa fotografia. Firefox permanece no grupo graphical e o TOML não deve ser alterado até a revisão da evidência. Não publicar commits adicionais enquanto o relatório host estiver pendente.
