# 004 — Resultado da coleta runtime com janela de cinco minutos

**Data:** 24/12/2026 (America/Sao_Paulo)  
**Branch/base:** \`main\` / \`d7b200f601575fcf7714345d5f6f38a68fe23828\`  
**Relatório:** \`log/info/020_auditar_runtime_politica_apps_20261225T002219_012050Z.txt\`  
**Coleta:** 24/12/2026 às 21:22:19 (America/Sao_Paulo) / 25/12/2026 às 00:22:19 UTC  
**Tipo:** validação host read-only e encerramento do handoff 016.

## Execução e integridade

O \`NEXT.sh\` publicado no commit anterior executou exclusivamente o coletor
\`016_auditar_runtime_politica_apps_readonly.py --duration-seconds 300\`, como
usuário normal. O relatório registrou:

- alvo solicitado: 300 s;
- janela efetiva dos snapshots: 300.011 ms;
- envelope das varreduras de unidades: 300.292 ms;
- ambiente do user manager, catálogo, cgroup v2 e raiz cgroup: READY/PASS;
- \`RESULTADO_GLOBAL: PASS\`.

As seis slices, seus caminhos e valores efetivos permaneceram alinhados ao
catálogo/contrato. Os três ancestrais do system manager mantiveram
\`MemoryLow=4294967296\` bytes (4 GiB), tanto na propriedade systemd quanto
no cgroup. O OOMD permaneceu em topologia EXPECTED: um monitor de memória,
nenhum monitor de swap.

## Memória, reclaim e pressão

O \`memory.current\` do user manager caiu de 38.950.948.864 para
33.917.214.720 bytes (delta de -5.033.734.144 bytes). Em \`app.slice\`,
caiu de 37.887.868.928 para 32.849.256.448 bytes (delta de
-5.038.612.480 bytes). A maior queda observada entre os grupos de apps foi
em \`app-graphical.slice\`: -4.666.126.336 bytes; em
\`app-interactive.slice\`, -233.848.832 bytes. No fim da janela, o swap
corrente foi 214.118.400 bytes no user manager e 212.680.704 bytes em
\`app.slice\`.

Na hierarquia do user manager, \`memory.events.low\` avançou 2.309 eventos;
o contador local correspondente permaneceu em zero. Em
\`session-graphical.slice\`, o contador hierárquico avançou 530 e o local
107. Os ramos \`app.slice\`, \`app-graphical.slice\` e
\`app-interactive.slice\` não registraram incremento de \`low\`. Não houve
incremento de \`high\`, \`max\`, \`oom\` ou \`oom_kill\`. Contadores de
\`memory.events\` dos ancestrais incluem descendentes: não somar pais e
filhos nem interpretar o total como eventos independentes.

Os contadores cumulativos de \`memory.stat\` no user manager avançaram:

| Contador | Delta |
|---|---:|
| \`pgscan\` | 5.141.764 páginas |
| \`pgsteal\` | 5.045.527 páginas |
| \`pgscan_kswapd\` | 5.139.046 páginas |
| \`pgsteal_kswapd\` | 5.042.809 páginas |
| \`pgscan_direct\` / \`pgsteal_direct\` | 2.718 / 2.718 páginas |
| \`workingset_refault_file\` | 3.366.292 páginas |
| \`workingset_refault_anon\` | 1 página |

Esses números são contadores de páginas, não bytes; não foi aplicada
conversão por tamanho de página. A maior parte da atividade observada
esteve em \`app.slice\` e \`app-graphical.slice\`. O resultado demonstra
reclaim/refault relevante durante a janela, mas não prova lentidão
perceptível, thrashing prejudicial ou falha de política.

As médias PSI de memória terminaram em 0,0 nos campos \`avg10\`,
\`avg60\` e \`avg300\`; os totais cumulativos ainda avançaram
39.574 µs (\`some\`) e 37.391 µs (\`full\`) no user-manager service.
Em PSI de CPU, \`some.avg300\` terminou em 0,14 no user manager e 0,10
em \`app.slice\`; \`full.avg300\` terminou em 0,0 em ambos. As médias são
fotografias de janelas móveis no momento de cada leitura; os campos
\`total_delta_usec\` são deltas cumulativos da janela. Não equivalem a
uma medição direta de latência percebida pelo usuário.

## Unidades e disponibilidade das métricas

As varreduras baseline/final de scopes e services passaram, assim como
\`unit_metric_interval_state\`. Na varredura final havia 18 unidades ativas:
cinco scopes reconhecidos e treze services reconhecidos. Dezessete unidades
foram pareadas por \`InvocationID\` e \`ControlGroup\`; uma unidade de
service do bucket graphical apareceu apenas na varredura final. Não houve
unidades pareadas encerradas, recriadas, com grupo alterado ou identidade
não verificada. As métricas \`memory.current\` e \`cpu.stat\` foram lidas
nas 18 unidades ativas.

\`io.stat\` permaneceu MISSING nas 18/18 unidades ativas; por isso não houve
deltas de I/O por unidade nas 17 identidades pareadas. MISSING não significa
zero I/O nem ausência de atividade de armazenamento. Essa limitação é
coerente com a propagação já diagnosticada do controlador IO, e não altera
a conclusão independente sobre capacidade BFQ/IOCost. Os deltas por unidade
também não devem ser somados aos deltas hierárquicos das slices.

Quatro scopes permaneceram não classificados. O coletor não preserva suas
identidades e esta coleta não fornece evidência para atribuí-los ou criar
regras genéricas no catálogo. Todos os serviços/scopes reconhecidos ficaram
alinhados, sem divergências de política.

## Conclusão e limites

A coleta de cinco minutos confirma integridade estrutural, alinhamento das
políticas e ausência de eventos OOM/OOM kill. Ao mesmo tempo, evidencia
atividade relevante de reclaim/refault, alguma pressão CPU em PSI e
indisponibilidade persistente de \`io.stat\` no nível das unidades. O
relatório não contém medida de latência de interface, tempo de resposta
de aplicativos ou avaliação subjetiva da responsividade. Portanto, não
permite concluir que o desktop ficou lento nem que a política resolveu
ou causou qualquer degradação.

Nenhuma configuração, catálogo, drop-in, slice, unidade, propriedade,
controlador, peso, cgroup ou política foi alterada. Não há justificativa
nesta amostra para modificar MemoryLow, limites/thresholds de OOMD,
IOWeight, IOAccounting, BFQ ou IOCost. \`IOWeight=300\` permanece a
intenção portátil documentada; enforcement proporcional de I/O não foi
demonstrado.

O próximo trabalho recomendado continua sendo uma avaliação observacional
de responsividade durante uso cotidiano representativo, correlacionando
PSI, reclaim/refault, swap e unidades com uma anotação explícita do usuário
sobre eventual degradação. Não iniciar cargas artificiais nem inferir
experiência do usuário apenas por counters.

## Encerramento do handoff

O \`NEXT.sh\` foi consumido por esta coleta e não há outra ação de host
pendente nesta etapa. O arquivo deve permanecer ausente antes do commit
de encerramento. Relatório original preservado em \`log/info/\`; nenhum
relatório operacional foi editado.
