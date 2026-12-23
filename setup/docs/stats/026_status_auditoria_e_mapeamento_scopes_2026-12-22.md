# 026 — Auditoria atual e cadastro de scopes comprovados

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Relatório host:** `log/info/013_auditar_scopes_transitorios_20261223T015332_081454Z.txt`.  
**Commit-base:** `1dfa94a2ff9812a754e8c91cd2af0c214b18d594`.

## Resultado da fotografia host

A coleta foi concluída com `RESULTADO_GLOBAL: PASS`, ambiente do user manager READY, catálogo válido, scans de scope/serviço PASS e zero falhas nas consultas individuais.

Foram observados:
- Dolphin: um scope em `app.slice/none`; dois serviços em `app-interactive.slice/avoid`, explicitamente alinhados.
- Kitty: dois scopes em `app-interactive.slice/none`; serviço em interactive/avoid, alinhado.
- Vivaldi: um scope em `app.slice/none`; serviço no grupo padrão graphical, alinhado.
- Chromium: um scope da variante `ORG_CHROMIUM_CAPITALIZED` em `app.slice/none`.
- Kando: um scope e um serviço em interactive/avoid, alinhados.
- Ghostty/Firefox: nenhum match allowlisted carregado nesta fotografia.
- Três scopes não reconhecidos descartados individualmente.

O coletor não enumera processos KIO. A fotografia não identifica o worker de transferência e não permite afirmar cobertura total de Dolphin.

## Mudança na fonte de verdade

Foram adicionados quatro padrões de scope:
- `app-org.kde.dolphin-.scope` → Dolphin / interactive.
- `kitty-.scope` → Kitty / interactive.
- `app-com.vivaldi.Vivaldi-.scope` → Vivaldi / graphical.
- `app-org.chromium.Chromium-.scope` → Chromium / graphical.

Chromium passa a ser a 11ª aplicação do catálogo. Os grupos e seus valores não mudaram. A escolha de grupo reutiliza a política aprovada para os serviços Dolphin/Kitty e o grupo padrão de navegadores. Nenhum prefixo genérico `app-.scope` foi criado.

## Testes e limites

Foi adicionado teste que carrega o TOML real, usa `select_matching_pattern()` para resolver exemplos sintéticos dos quatro padrões e confirma o Slice/ManagedOOMPreference dos quatro drop-ins gerados.

- O TOML e os testes foram alterados.
- Nenhum drop-in, slice ou propriedade runtime foi alterado.
- Nenhum `sync --install`, rollback ou daemon-reload foi executado.
- A CI da atualização está pendente.
- A validação host `sync --status`/`sync --dry-run` será preparada separadamente e deve apresentar quatro CREATE e atualização do manifesto identity-v3.
- Ghostty, Firefox e KIO permanecem sem regra adicional.

## Próxima etapa

Aprovar a CI em Python 3.12/3.14. Em seguida, preparar um coletor sanitizado read-only para validar o plano de sync no host. A instalação real exigirá novo handoff após revisão desse plano.
