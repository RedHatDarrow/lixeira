# 003 — Reconciliação documental da SPEC 3.03

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Branch:** `main`  
**Base:** `29b53de005bb0dd697569846d4e15d51d4f854f4`  
**Escopo:** somente documentação; nenhuma alteração de código, catálogo, política ou host.

## 1. Objetivo

Alinhar a SPEC normativa e o índice de documentação com o estado consolidado em `stats/001`, o plano posterior `stats/002`, o catálogo atual e as evidências já sincronizadas em `log/info/`. Preservar o conteúdo histórico datado sem apresentá-lo como estado vigente.

## 2. Reconciliações realizadas

- Atualizada a SPEC de 3.02 para 3.03.
- Substituído o inventário rígido e desatualizado da árvore em §3.3 por um mapa dos domínios atuais e das suas responsabilidades. Corrigida a descrição do diário: 001 é a base e 002+ são incrementais; 001 não é sobrescrito a cada etapa.
- §8.3 agora distingue a prova temporária da instalação persistente. Registra o preflight 018, a instalação 019, journal identity-v3 COMMITTED, os 13 drop-ins EXACT e as auditorias pós-instalação.
- Atualizado o inventário §11: catálogo com 12 aplicações/3 grupos, quatro exceções explícitas de scope; sincronização genérica app-*.service/app-*.scope concluída.
- Reescrita a descrição §11.7 da fase 08 para refletir catálogo, geração e evidências vigentes; retirada a falsa pendência de sincronização Ghostty.
- Corrigido §16.1: 13 drop-ins no estado atual; item da observação de 900 s marcado concluído com as limitações reais do relatório 024; adicionado o plano do ensaio MemoryLow/OOMD como desenho, ainda não autorizado para execução.
- Atualizado §16.3: Ghostty já integrado à geração instalada; Firefox recebe o fallback genérico para app-*; Desktop Plus e AppManager daemon recebem graphical/none; FUSE AppManager e TMUX continuam fora do prefixo.
- Reescrito §16.4 para separar a observação concluída dos próximos ensaios: preflight read-only isolado de MemoryLow/OOMD, e desenho futuro independente para CPUWeight.
- Atualizado `docs/README.md` para listar 001, 002 e 003 e descrever corretamente o estado do diário.

## 3. Histórico preservado

Registros históricos de handoffs e resultados intermediários (inclusive a geração Ghostty com 14 drop-ins) foram mantidos sem reescrita. Eles descrevem corretamente o estado observado na época. A SPEC agora diferencia esses eventos da geração vigente de 13 drop-ins.

## 4. Segurança e execução

- Nenhum comando de host foi executado.
- Nenhuma política, configuração systemd/cgroup, catálogo TOML ou processo foi alterado.
- Nenhum coletor foi executado.
- `NEXT.sh` permanece ausente; esta etapa não exige handoff host.
- Nenhuma carga artificial, container ou teste OOMD foi iniciado.
- O plano 002 permanece não autorizado para execução até completar revisão técnica, testes, CI e todos os gates de isolamento.

## 5. Validação

Revisão documental automatizada por correspondência de trechos: as alegações vigentes de 11 aplicações, Ghostty pendente e observação pós-scopes pendente foram removidas das seções correntes; as contagens atuais foram alinhadas em 13 drop-ins. Os relatos históricos datados foram preservados intencionalmente. A CI do commit desta reconciliação será a validação automatizada do repositório; nenhuma execução local de teste ou comando de host foi necessária para esta etapa documental.

**Próximo registro material:** `004`.
