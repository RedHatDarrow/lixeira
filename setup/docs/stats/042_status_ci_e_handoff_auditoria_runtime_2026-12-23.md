# 042 — CI aprovada e handoff final da auditoria de runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Commit de código validado:** `54b76387d1fc0a75a3195a40c0df17232b647977`.  
**GitHub Actions:** [workflow #51258818234](https://github.com/RedHatDarrow/lixeira/actions/runs/51258818234).

## Validação automatizada

<badge>PASS</badge> Os dois jobs concluíram com sucesso:

- Python 3.12: 423 testes aprovados.
- Python 3.14: 423 testes aprovados.
- `compileall`: PASS.
- Verificação de sintaxe dos scripts Bash retidos: PASS.

A suíte cobre os parsers allowlisted, validação de caminhos cgroup sem symlinks,
comparação das propriedades efetivas, consultas aos três ancestrais do system
manager, agregação independente de scopes/serviços e redação dos dados privados.

## Escopo da coleta

O coletor verifica MemoryLow de 4 GiB em `user.slice`,
`user-UID.slice` e `user@UID.service`; 1 GiB em `session.slice` e
`session-graphical.slice`; slices `app.slice`, `app-graphical.slice` e
`app-interactive.slice`; topologia OOMD; unidades do catálogo; memória,
swap, PSI, eventos, CPU/throttling e I/O agregados.

A janela curta de amostragem calcula deltas de contadores. O relatório omite
nomes de unidades, PIDs, UIDs, caminhos cgroup, identificadores de dispositivo,
argumentos, conteúdo bruto e valores do ambiente.

## Handoff host

O commit atual adiciona `NEXT.sh` na raiz. Execute, a partir da raiz do
repositório, como usuário normal e em terminal interativo:

```bash
./NEXT.sh
```

Não use sudo. O script chama somente o coletor Python. O relatório sanitizado
será gravado em `setup/log/info/020_auditar_runtime_politica_apps_<timestamp>.txt`.
Caso o processo retorne código 1 com `RESULTADO_GLOBAL: REVIEW_REQUIRED`, o
relatório ainda é válido para análise; compartilhe-o mesmo assim.

Nenhuma instalação, rollback, recovery, daemon-reload, Polkit ou controle de
unidades é executado. Nenhuma configuração, política, catálogo, drop-in ou
cgroup é alterado. Depois deste commit, não haverá novas alterações até a
revisão do relatório host.
