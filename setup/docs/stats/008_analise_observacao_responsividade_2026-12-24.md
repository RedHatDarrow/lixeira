# 008 — Análise da observação contínua de responsividade

**Data:** 24/12/2026 (America/Sao_Paulo)  
**Branch/base:** main / 699cb2044b54c358818fa27eaf04b4f2c14bed2e  
**Relatório:** log/info/024_observar_responsividade_20261225T023850_279862Z.txt  
**Tipo:** análise de evidência host read-only; nenhuma configuração ou política alterada.

## Integridade da coleta

O relatório 024 tem 735 linhas e 152.055 caracteres. A janela solicitada
foi de 900 segundos, intervalo de 10 segundos, janela efetiva de 900.014 ms,
91 ciclos e 546 linhas (seis grupos). Não houve intervalo perdido. O estado
foi COMPLETE, com user manager READY, catálogo PASS, cgroup v2 READY,
pré/pós-política ALIGNED, raiz estável e OOMD EXPECTED (um monitor de
memória, zero de swap). Todas as seis slices e os três ancestrais passaram
nas consultas e verificações.

Nenhum marcador subjetivo foi registrado (0 total), e nenhuma entrada
inválida foi recebida. Portanto, a coleta não documenta se o usuário
percebeu atraso ou travamento.

## Pressão de I/O

Medianas das médias móveis io.pressure avg10, calculadas sobre 91 amostras
por grupo, em porcentagem:

| Grupo | some | full |
|---|---:|---:|
| ROOT | 85,58 | 81,72 |
| SESSION | 92,49 | 91,51 |
| APP | 81,14 | 77,72 |
| APP_GRAPHICAL | 0,00 | 0,00 |
| APP_INTERACTIVE | 95,13 | 95,13 |
| SESSION_GRAPHICAL | 0,00 | 0,00 |

Os deltas cumulativos PSI na janela correspondem aproximadamente a:
ROOT 85,3% some / 81,4% full; SESSION 90,6% / 89,5%; APP 81,5% /
78,4%; APP_INTERACTIVE 95,4% / 95,3%. APP_GRAPHICAL e SESSION_GRAPHICAL
ficaram próximos de zero. Os valores de full altos representam períodos
em que todas as tarefas não ociosas daquele escopo estavam simultaneamente
paradas por I/O; não são volume de bytes nem throughput.

## CPU, memória e eventos

PSI CPU acumulada foi pequena: ROOT 0,783 s, APP 0,576 s, SESSION 0,221 s,
APP_GRAPHICAL 0,571 s, APP_INTERACTIVE 0,073 s e SESSION_GRAPHICAL 0,111 s
de some em 900 s. PSI de memória também foi pequena: ROOT 0,861 s,
APP 1,002 s, APP_GRAPHICAL 1,310 s, APP_INTERACTIVE 0,051 s,
SESSION 0,026 s e SESSION_GRAPHICAL 0,009 s. Não houve incrementos
hierárquicos de high/max/OOM/OOM kill. memory.events.low avançou
11.317 no agregado hierárquico da raiz/session, mas esses valores de pais
incluem descendentes; o contador local em SESSION_GRAPHICAL avançou 324.
Não somar pais e filhos.

Os deltas de memory.stat permaneceram expressos em páginas:
ROOT pgscan 3.415.424, pgsteal 3.260.347 e refault_file 4.285.654;
APP pgscan 3.261.353, pgsteal 3.109.748 e refault_file 4.275.667;
APP_GRAPHICAL pgscan 2.613.144, pgsteal 2.465.281 e refault_file
4.260.909. Não foi feita conversão para bytes.

io.stat esteve PASS em ROOT, SESSION, APP, APP_GRAPHICAL e
APP_INTERACTIVE; ficou MISSING em SESSION_GRAPHICAL nas 91 amostras.
Ausência não foi tratada como zero. Os deltas de I/O entre grupos
hierárquicos podem se sobrepor e não devem ser somados.

## Conclusão e limites

A evidência localiza pressão de I/O agregada principalmente em
APP_INTERACTIVE, SESSION e APP, enquanto APP_GRAPHICAL e SESSION_GRAPHICAL
tiveram PSI I/O baixa. Não identifica qual unidade, aplicação, operação
ou dispositivo gerou a espera. O relatório não coletou PSI global
/proc/pressure, nem PSI I/O por unidade. Nenhum marcador subjetivo foi
registrado; portanto, não demonstra que a espera se traduziu em lentidão
percebida.

Não há justificativa para alterar IOWeight, scheduler, BFQ/IOCost,
IOAccounting, controladores, MemoryLow, OOMD ou catálogo. A próxima etapa
é comparar PSI global com slices e unidades allowlisted, preservando
privacidade e sem produzir carga artificial.
