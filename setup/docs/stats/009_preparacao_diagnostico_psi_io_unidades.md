# 009 — Preparação do diagnóstico de PSI de I/O global e por unidade

**Data:** 24/12/2026  
**Base:** 699cb2044b54c358818fa27eaf04b4f2c14bed2e  
**Estado:** código/testes/documentação preparados; CI e coleta host pendentes.

## Motivação

O relatório 024 mostrou PSI I/O persistentemente alta em APP_INTERACTIVE,
SESSION, APP e ROOT, mas quase nula em APP_GRAPHICAL e SESSION_GRAPHICAL.
Não trouxe PSI global de /proc nem PSI por unidade; também não teve
marcadores subjetivos. Não é possível localizar a unidade responsável nem
atribuir impacto percebido.

## Implementação

O coletor 021 compara PSI global de /proc/pressure/cpu, memory e io;
PSI io.pressure nas seis slices fixas; e PSI io.pressure nos cgroups das
unidades ativas reconhecidas pelo matcher real e catálogo TOML. Duração
padrão de 600 segundos, intervalo de 10 segundos, limites de 300–900 s
e 5–30 s.

As unidades são examinadas em duas pontas para registrar contagens de
baseline/final, entradas, saídas, recriações, mudanças de grupo e
identidades não verificadas. O intervalo usa somente cgroups ativos
allowlisted na varredura inicial. A identidade e os caminhos existem
somente em memória. Por tipo e grupo, o relatório emite estados de leitura,
mediana/P95/máximo de PSI avg10, P95/máximo de avg300 e contagens de
cgroups acima de limiares fixos; não conserva nomes de unidades ou IDs.

Cgroups repetidos por aliases são amostrados uma vez por tipo. Se o mesmo
cgroup aparecer com grupos de catálogo conflitantes, o destino recebe
OTHER e não é amostrado duas vezes. Valores hierárquicos/sobrepostos não
são somados. CPU full é NOT_APPLICABLE.

O terminal aceita marcadores opcionais 0–3 e q. Apenas categoria, tempo
e índice de amostra são preservados; texto livre é descartado. O coletor
não enumera processos/command lines, não resolve dispositivos e não
altera unidades, propriedades, cgroups, controladores, pesos, scheduler,
catálogo ou políticas.

## Próximo passo

Executar a CI completa em Python 3.12/3.14, compileall e Bash syntax.
Somente após aprovação, publicar NEXT.sh como último commit do handoff
para uma coleta de 10 minutos em uso cotidiano normal, sem carga artificial.
