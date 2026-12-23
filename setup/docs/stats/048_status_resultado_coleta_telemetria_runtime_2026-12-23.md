# 048 — Resultado da coleta da telemetria runtime ampliada

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Relatório host:** `log/info/020_auditar_runtime_politica_apps_20261223T135454_224563Z.txt`.  
**Commit-base:** `937d161fb4fe6577793e4fc9c3263e93ccdcbf1c`.  
**Etapa:** análise da coleta read-only após a melhoria do coletor 016 e encerramento do handoff consumido.

## Resultado geral e política

- Relatório coletado às 10:54:54 locais; janela de 3010 ms.
- user manager READY, catálogo PASS, cgroup v2 READY e raiz do cgroup READY.
- Resultado global PASS para a verificação de propriedades e topologia.
- As seis slices e os três ancestrais do system manager ficaram alinhados.
- OOMD PASS/EXPECTED, um monitor de memória e nenhum monitor de swap.
- Scans de scopes/serviços PASS, sem falhas de consulta nem divergências de política.
- Nenhuma configuração, unidade, propriedade, cgroup, política persistente ou estado runtime foi alterado.

## Telemetria por unidade

Foram observadas 14 unidades ativas catalogadas: quatro scopes e dez serviços.

| Métrica | Resultado |
|---|---:|
| `memory.current` | PASS em 14/14 |
| `cpu.stat` | PASS em 14/14 |
| `io.stat` | MISSING em 14/14 |
| `cgroup_read_failed` | 14 |

As 14 falhas agregadas são exatamente as 14 leituras MISSING de `io.stat`. Os totais de I/O por unidade não são utilizáveis; valores zero no agregado não significam ausência de atividade de I/O. Nos snapshots de slice, `io.stat` estava disponível em root, session, app, app-graphical e app-interactive, e indisponível em session-graphical.

## Novas métricas

- CPU PSI e `memory.stat` tiveram leitura PASS nas slices e nos ancestrais amostrados.
- `memory.events.low` permaneceu com delta zero.
- pgscan/pgsteal e workingset refault não tiveram aumento na janela de 3,01 s.
- CPU PSI permaneceu baixo nesta fotografia; a janela curta não permite concluir sobre desempenho sustentado.
- Um scope foi contado como não classificado nesta fotografia. O contador anterior de dois scopes vinha de outra coleta temporal e não identifica unidades individuais.

## Interpretação e limite técnico

A documentação do cgroup v2 estabelece que as interfaces de um controlador são expostas nos cgroups filhos quando o controlador está habilitado pelo pai em `cgroup.subtree_control`. A disponibilidade do controlador deve ser observada em `cgroup.controllers`. O padrão de `io.stat` disponível em algumas slices e ausente nas unidades filhas é compatível com IO não habilitado nos pais imediatos, mas essa causa ainda não foi verificada no host.

Uma próxima coleta read-only poderá ler `cgroup.controllers` e `cgroup.subtree_control` nos pais das unidades para confirmar a disponibilidade/habilitação. Não habilitar o controlador, não alterar `IOWeight` e não editar drop-ins/configurações durante essa investigação.

## Privacidade e encerramento do handoff

- Nomes de unidades, IDs dinâmicos, PIDs, caminhos cgroup, dispositivos, saídas brutas e valores de ambiente não aparecem no relatório.
- O relatório registra as garantias de privacidade como NO para dados privados e alteração de configuração/runtime.
- O `NEXT.sh` utilizado foi consumido e removido antes deste commit.
- Não há comando host pendente desta coleta.

## Próximos trabalhos

1. Investigar o scope não classificado com coleta sanitizada, sem inventar regra genérica.
2. Diagnosticar a disponibilidade do controlador IO nos pais das unidades por `cgroup.controllers`/`cgroup.subtree_control`, somente leitura.
3. Investigar KIO durante uma transferência real do Dolphin.
4. Observar Ghostty e Firefox pelos caminhos reais de lançamento.
5. Após as investigações, realizar amostragem mais longa e representativa do desktop.
