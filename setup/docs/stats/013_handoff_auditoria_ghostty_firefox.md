# 013 — Handoff da auditoria de unidades Ghostty e Firefox

**Data:** 25/12/2026 (America/Sao_Paulo)  
**Branch/base:** `main` / `e2580bff969b84c137cb03cdc82e93e649fdadc1`  
**CI da atualização documental:** #232 — sucesso (513 testes em Python 3.12 e 513 em Python 3.14; compileall e sintaxe Bash PASS).  
**Tipo:** handoff read-only; aguardando execução no host.

## Handoff publicado

O `NEXT.sh` da raiz valida o link `PROJETO -> setup/`, rejeita execução como root e exige terminal interativo. Ele solicita que Ghostty e Firefox sejam abertos pelos caminhos habituais e permaneçam abertos; depois executa somente `tools/info/012_auditar_scopes_transitorios_readonly.py` como usuário normal.

O coletor consulta unidades carregadas no systemd do usuário e produz um relatório sanitizado em `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`. A coleta não inicia, encerra, reinicia ou move aplicações; não altera TOML, slices, cgroups, controladores, pesos, scheduler, propriedades systemd ou configurações persistentes. O relatório não conserva nomes dinâmicos, IDs, PIDs, caminhos de cgroup, argumentos, descrições ou ambiente.

## Instruções de execução

Na raiz do repositório, executar manualmente:

```bash
./NEXT.sh
```

Manter Ghostty e Firefox abertos durante a fotografia. Não é necessário fechar/reiniciar aplicativos nem gerar carga artificial. Se uma família continuar com contagem zero, interpretar apenas como ausência de unidade correspondente na fotografia, não como prova de que o aplicativo nunca usa unidades/scopes.

## Critérios após a coleta

- Confirmar os grupos/slices e `ManagedOOMPreference` observados para cada família.
- Se padrões existentes forem correspondentes, não alterar o catálogo.
- Se houver unidade real não coberta ou divergência, documentar a evidência antes de propor ajuste; não inferir nomes a partir da contagem de scopes não classificados.
- Preservar mecanismos nativos de launchers e o catálogo TOML como classificador central.

## Estado e restrição do protocolo

O `NEXT.sh` é o último commit antes da intervenção do usuário. Não criar commits posteriores enquanto a execução e a análise do relatório estiverem pendentes. Nenhuma ação no host foi executada pela IA nesta etapa; o relatório ainda não existe.
