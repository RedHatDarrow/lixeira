# 011 — Análise do diagnóstico de PSI de I/O durante carregamento de IA local

**Data:** 25/12/2026 (America/Sao_Paulo)  
**Branch/base:** `main` / `121e73d621aee3248109c2a191689d40652a7f7e`  
**Relatório:** `log/info/025_diagnosticar_psi_io_unidades_20261225T030655_381558Z.txt`  
**Coleta:** relatório gerado em 25/12/2026 às 03:06:55 UTC  
**CI do relatório:** #230 — sucesso.  
**Tipo:** análise de evidência host read-only; nenhuma política ou configuração alterada.

## Integridade, pré-condições e inventário

A coleta terminou com `RESULTADO_COLETA: COMPLETE`:
- duração-alvo de 600 s; janela efetiva de 600.012 ms;
- 61 ciclos, intervalo de 10 s e zero intervalos perdidos;
- user manager READY, catálogo PASS e cgroup v2 READY;
- pré/pós-política ALIGNED, raiz do cgroup estável;
- seis slices e três ancestrais consultados e alinhados;
- OOMD PASS/EXPECTED, um monitor de memória e nenhum de swap.

As varreduras de serviços/scopes passaram nas duas pontas. O inventário passou de 18 unidades ativas (23 correspondências) no baseline para 19 ativas (24 correspondências) na verificação final. Uma unidade SERVICE do grupo INTERACTIVE apareceu somente no estado final. Nas unidades pareadas não houve encerramento, recriação, mudança de grupo ou identidade não verificada. O coletor mantém o conjunto de cgroups do baseline fixo durante a janela; portanto, a unidade nova não foi amostrada continuamente.

Não houve marcadores subjetivos (0, 1, 2 ou 3) nem entradas inválidas. Isso significa que o relatório não contém observação direta da percepção de lentidão; não demonstra que o desktop esteve responsivo.

## PSI global

Valores em porcentagem. Mediana, P95 e máximo das 61 fotografias de `avg10`:

| Recurso global | some mediana | some P95 | some máximo | full mediana | full P95 | full máximo |
|---|---:|---:|---:|---:|---:|---:|
| CPU | 0,00 | 0,34 | 0,77 | N/A | N/A | N/A |
| Memória | 0,00 | 0,00 | 0,08 | 0,00 | 0,00 | 0,08 |
| I/O | 77,37 | 84,73 | 89,37 | 70,18 | 79,28 | 85,71 |

Todas as leituras globais passaram em 61/61 ciclos. A pressão global de I/O foi sustentada e elevada; CPU e memória permaneceram muito baixas na mesma janela. `full` de CPU é NOT_APPLICABLE, conforme a semântica do PSI.

## PSI de I/O nas slices

Valores em porcentagem para `io.pressure avg10`, calculados nas 61 amostras:

| Slice | some mediana | some P95 | some máximo | full mediana | full P95 | full máximo |
|---|---:|---:|---:|---:|---:|---:|
| ROOT | 76,96 | 85,09 | 88,96 | 70,19 | 80,73 | 85,85 |
| SESSION | 91,03 | 93,35 | 93,64 | 89,89 | 92,20 | 92,95 |
| APP | 65,24 | 78,26 | 84,63 | 61,52 | 72,48 | 81,37 |
| APP_GRAPHICAL | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| APP_INTERACTIVE | 94,03 | 99,00 | 99,00 | 93,46 | 99,00 | 99,00 |
| SESSION_GRAPHICAL | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |

Todas as leituras das seis slices passaram em 61/61 ciclos. A pressão observada fica concentrada no ramo INTERACTIVE e na hierarquia SESSION/APP; os ramos GRAPHICAL e SESSION_GRAPHICAL não mostram PSI I/O comparável. Os valores de pais e filhos se sobrepõem e não podem ser somados.

## PSI por unidade catalogada

O resultado mais específico está em `SERVICE / INTERACTIVE`: havia três cgroups únicos no baseline, todos com leitura `io.pressure` PASS em todos os ciclos. Em cada uma das 61 amostras, exatamente um deles apresentou `full avg10 >= 90%` (e também >= 50%); os outros dois permaneceram abaixo de 50%.

Na distribuição dos três cgroups, por amostra:
- a mediana de `full avg10` ficou em 0%;
- o P95 entre unidades teve mediana de 99,49%, P95 de 99,74% e máximo de 99,81% ao longo dos ciclos;
- o P95 de `some avg10` teve mediana de 99,53%, P95 de 99,88% e máximo de 99,95%.

Isso aponta para um único cgroup de serviço interativo com bloqueio por I/O próximo de contínuo durante a janela, não para todos os serviços interativos. Os dois scopes INTERACTIVE, os oito serviços GRAPHICAL, os três scopes GRAPHICAL e os dois serviços SESSION_GRAPHICAL não apresentaram pressão semelhante. Os buckets sem unidades não representam métricas iguais a zero.

O relatório intencionalmente não registra nome de unidade, InvocationID, ControlGroup, processo, operação ou dispositivo. Assim, não é possível dizer qual serviço corresponde ao cgroup sob pressão. A unidade INTERACTIVE que apareceu apenas na varredura final também não pode ser associada retrospectivamente a esse cgroup.

## Relação com o carregamento da IA local e limites

Durante esta coleta, o usuário informou que estava carregando uma IA local. A coincidência temporal torna o carregamento um contexto plausível para a atividade de armazenamento, e a medição confirma pressão de I/O real no sistema e em um serviço interativo. Contudo, ela não prova que o cgroup quente seja o motor da IA: ele já pertencia ao conjunto baseline de três serviços INTERACTIVE, enquanto uma quarta unidade só apareceu na verificação final e ficou fora da amostragem contínua.

PSI mede tempo de tarefas bloqueadas, não bytes transferidos, throughput, dispositivo responsável ou latência de interface. A ausência de marcadores 0–3 também impede correlacionar os períodos de PSI com uma avaliação subjetiva registrada. A coleta não permite concluir causalidade entre o carregamento e uma eventual perda de responsividade.

## Integridade de política e encerramento

Nenhuma unidade foi iniciada/parada/reiniciada; nenhuma propriedade, cgroup, controlador, peso, scheduler, catálogo, configuração persistente/runtime ou política foi alterada. Nenhuma instalação, recuperação, rollback ou daemon-reload foi tentada. Os estados MISSING/UNAVAILABLE/INVALID/UNSAFE/OTHER continuam distintos e não são convertidos em zero.

O workflow #230 concluiu com sucesso nos jobs Python 3.12 e 3.14, incluindo testes, compileall e verificações de sintaxe. O relatório operacional permanece imutável em `log/info/`.

O handoff do coletor 021 foi consumido. Como não há ação host pendente, `NEXT.sh` deve ser removido neste encerramento.

## Próxima lacuna técnica

A próxima etapa deve localizar, sem gravar identidade no relatório, qual serviço corresponde ao cgroup INTERACTIVE com PSI elevada. A proposta é preparar um diagnóstico read-only que apresente a lista allowlisted somente no terminal local para escolha/identificação pelo usuário, mantenha nomes e caminhos apenas em memória e emita resultados persistidos com rótulos efêmeros/buckets. A amostragem deve contemplar unidades que surjam durante a janela, não apenas o conjunto do baseline. A execução deverá coincidir com um novo carregamento real da mesma IA e oferecer os marcadores subjetivos voluntários.

Essa etapa ainda não está implementada nem autorizada para execução. Antes de qualquer handoff: definir o contrato de privacidade, implementar testes, aprovar CI e só então publicar um NEXT.sh isolado. Nenhum ajuste de IOWeight, scheduler, BFQ/IOCost, IOAccounting, controladores, MemoryLow, OOMD ou catálogo é justificado por este relatório.
