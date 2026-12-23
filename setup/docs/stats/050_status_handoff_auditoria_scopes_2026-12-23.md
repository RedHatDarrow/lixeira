# 050 — Handoff da auditoria sanitizada de scopes

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**HEAD de base:** `1c95ab25463320d3705ac9883eb926c922c9e54e`.  
**Etapa:** nova fotografia read-only de scopes e serviços transitórios após a auditoria runtime.

## Pré-condições

- Coleta runtime ampliada analisada no status 048.
- CI #51350404557 aprovada: 427 testes em Python 3.12 e 427 em Python 3.14, compileall e sintaxe Bash PASS.
- O coletor `tools/info/012_auditar_scopes_transitorios_readonly.py` e seus testes já existem e foram aprovados em CI anterior; não foram alterados nesta etapa.
- O scope não classificado do relatório 020 atual ainda não tem identidade conhecida. O contador é uma fotografia temporal.

## Handoff publicado

O `NEXT.sh` da raiz:

- recusa execução como root/sudo;
- valida que `PROJETO` resolve para a pasta canônica `setup/`;
- valida o arquivo do coletor;
- executa exclusivamente `python3 setup/tools/info/012_auditar_scopes_transitorios_readonly.py`;
- não inicia aplicativos, não cria carga artificial, não usa Polkit/sudo e não executa comandos de controle systemd.

O relatório sanitizado esperado será `setup/log/info/013_auditar_scopes_transitorios_<timestamp>.txt`. Ele preserva somente distribuições agregadas de famílias e variantes allowlisted, estado de alinhamento e contagem de unidades não reconhecidas. Nomes dinâmicos, IDs, PIDs, descrições, argumentos, caminhos e saídas brutas são descartados.

## Limites

- A auditoria só observa unidades systemd que correspondem às famílias/padrões allowlisted; não enumera processos KIO nem identifica um worker que não possua unidade observada.
- Unidades fora da allowlist continuam representadas somente pela contagem agregada de scopes não classificados.
- Nenhum padrão genérico será criado para zerar essa contagem.
- `data/app-policy.toml`, drop-ins, unidades, propriedades, slices, cgroups e políticas permanecem inalterados.
- O diagnóstico do `io.stat` ausente nas unidades é separado e não faz parte deste handoff.

## Sincronização

Este é o último commit antes da execução no host. Após a CI aprovada, atualizar a `main` local e executar `./NEXT.sh` como usuário normal, sem sudo. Não publicar outros commits nem modificar o `NEXT.sh` até que o relatório seja sincronizado e revisado. Após revisão, remover o handoff em commit próprio.
