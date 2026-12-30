# 002 — Plano do ensaio controlado de MemoryLow e systemd-oomd

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Branch/base:** main / `d4b27040a135f753cb61dab5427fa85a8fe18359`  
**Tipo:** planejamento técnico; sem código, instalação, alteração de política ou execução no host.  
**Estado:** desenho inicial; **não autorizado para execução**.

## 1. Objetivo e limites

Definir um ensaio reproduzível, limitado e abortável para avaliar separadamente:

1. se a proteção hierárquica `MemoryLow` produz o comportamento best-effort esperado durante reclaim;
2. se `systemd-oomd`, configurado com o limite vigente de pressão de memória (60% durante 10 s), identifica e encerra somente o workload descartável esperado.

Os cenários são independentes. Um resultado não substitui o outro. O ensaio não é benchmark, não mede responsividade gráfica e não autoriza alterar os valores existentes.

**Proibido nesta etapa:** gerar carga, executar stress-ng ou equivalente, escrever em `memory.reclaim`, iniciar um scope de pressão, mudar `MemoryLow`, mudar OOMD, ativar controladores ou fazer qualquer ação no host. Nenhuma carga artificial foi executada.

## 2. Política de referência que deve ser reproduzida

O ensaio deve partir dos valores atualmente aprovados, sem os reinterpretar como limites rígidos:

| Hierarquia | MemoryLow de referência |
|---|---:|
| `user.slice` | 4 GiB |
| `user-<UID>.slice` | 4 GiB |
| `user@<UID>.service` | 4 GiB |
| `session.slice` | 1 GiB |
| `session-graphical.slice` | 1 GiB |
| `app.slice` | 2 GiB |
| `app-graphical.slice` | 1 GiB |
| `app-interactive.slice` | 1 GiB |

A topologia OOMD de referência continua sendo um único monitor de pressão de memória em `app.slice`, com `ManagedOOMMemoryPressure=kill`, limite de 60%, duração de 10 s e `ManagedOOMSwap=auto`. Não deve existir monitor de swap no ramo de usuário nem monitor concorrente em slices descendentes. Slices e scopes comuns mantêm `auto/auto`; a preferência de aplicativos interativos continua `avoid`, que não representa imunidade.

`MemoryLow` é proteção best-effort, limitada pela hierarquia ancestral e sujeita a overcommit. Não é reserva rígida. Não somar valores de pais e filhos. A medição deve ler tanto propriedades systemd como os arquivos cgroup efetivos, incluindo `memory.low`.

## 3. Por que o ensaio não pode ocorrer no app.slice real

O host tem um monitor OOMD ativo em `app.slice`. O OOMD pode selecionar cgroups descendentes elegíveis e enviar SIGKILL a todos os processos do cgroup selecionado. Unidades descendentes com `ManagedOOMPreference=auto` podem continuar elegíveis. `avoid` apenas reduz a prioridade de seleção; não é exclusão. `omit` exclui o cgroup candidato, mas a preferência não é herdada automaticamente pelos cgroups filhos. Portanto, não existe garantia segura de que um workload temporário no `app.slice` real seria o único processo selecionável.

Também não se deve simular a pressão no ramo `user.slice`, `app.slice` ou em qualquer cgroup de sessão real. Um teste direto poderia afetar aplicações abertas, o shell gráfico ou serviços da sessão.

## 4. Arquitetura preferida de isolamento

Usar um **`systemd-nspawn` descartável**, iniciado como máquina/container com sistema operacional completo e PID 1 systemd próprio. O container terá sua própria instância de `systemd-oomd` e um user manager temporário, permitindo reproduzir a hierarquia `user.slice` → `user@UID.service` → `app.slice` sem colocar o workload de teste dentro do `app.slice` do desktop real.

O container deve:

- executar dentro do slice de máquinas do system manager (o nome efetivo deve ser descoberto, não presumido) e em um subtree delegado pelo host;
- ter `MemoryMax` externo inicial de **4 GiB**, `MemorySwapMax=0`, `CPUQuota=100%` e `TasksMax=128` como tetos iniciais de projeto; esses valores são provisórios e só podem ser aceitos após o preflight de memória e capacidade;
- iniciar a partir de uma imagem/rootfs local, confiável, verificável e descartável; não baixar ou instalar uma imagem automaticamente;
- usar rede privada/desativada, sem bind mounts graváveis do HOME, do estado do projeto ou de diretórios do host;
- não receber acesso gravável à árvore cgroup do host fora do subtree delegado;
- não acessar sockets/serviços do desktop real além do necessário para o próprio gerenciamento do container;
- ser encerrado e removido integralmente ao terminar cada cenário.

O nspawn com PID 1 systemd precisa de um subtree cgroup delegado. O systemd interno não pode gerir cgroups fora desse subtree. A delegação, os controladores disponíveis e os caminhos efetivos devem ser provados antes da carga. O funcionamento completo do nspawn requer privilégios; qualquer futura implementação deve usar um mecanismo de sistema estritamente limitado a uma imagem e argumentos fixos, revisado separadamente. Não transformar o coletor read-only em um comando privilegiado genérico, nem recorrer a shell `sudo`/Polkit dentro do coletor.

### Gate obrigatório de isolamento no host

Antes de iniciar o container, consultar a topologia real com `oomctl dump`, `systemctl show` e cgroups. O cgroup da máquina e todos os seus ancestrais devem estar fora de qualquer árvore monitorada pelo OOMD do host. Se `machine.slice` (ou o slice efetivamente usado) ou algum ancestral aparecer como monitor de memória/swap, o teste é **BLOCKED**.

Após iniciar sem carga, comprovar:
- PID 1 e systemd-oomd próprios dentro do container;
- subtree delegado e controlador `memory` efetivamente disponível;
- separação entre o cgroup da máquina e os ramos `user.slice`/`app.slice` do host;
- ausência de monitor OOMD do host abrangendo o cgroup da máquina;
- topologia de OOMD interna compatível com o cenário em execução.

Não confiar em `ManagedOOMPreference=omit` para compensar uma topologia inadequada. Se qualquer uma dessas propriedades não puder ser demonstrada, encerrar e classificar INCONCLUSIVE; não fazer fallback para pressão direta no host.

## 5. Cenário A — verificar MemoryLow por reclaim controlado

Este cenário é executado em uma instância descartável separada, com OOMD interno desativado/não monitorando o workload. Não há kill de processo previsto.

1. Reproduzir os valores ancestrais e os `MemoryLow` de app da tabela.
2. Criar dois workloads pequenos, isolados e comparáveis dentro de `app.slice`: um em `app-interactive.slice` (MemoryLow=1 GiB) e outro em uma slice temporária de controle sem MemoryLow (0). O cgroup de controle existe somente dentro do container e não altera o catálogo do host.
3. Carregar páginas de arquivo regulares, limpas e recuperáveis nos dois workloads. Confirmar que as páginas estão cobradas nos cgroups esperados e aparecem como memória de arquivo em `memory.stat`; não usar tmpfs/shmem nem depender de páginas anônimas trocadas.
4. Capturar baseline de `memory.current`, `memory.low`, `memory.events`, `memory.events.local`, `memory.stat` e PSI.
5. Fazer pedidos pequenos e limitados de reclaim **somente no arquivo `memory.reclaim` do cgroup de teste `app.slice`**, com teto agregado de reclaim bem abaixo do limite externo do container. Nunca escrever em `memory.reclaim` na raiz do host ou em cgroups reais.
6. Comparar a redução de memória dos dois filhos e os contadores de reclaim/refault. Repetir somente se o primeiro pedido tiver telemetria íntegra e o limite de segurança continuar respeitado.

O objetivo é observar reclaim preferencial nas páginas não protegidas, mantendo maior proteção relativa às páginas ainda abaixo do limite efetivo de `MemoryLow`. O kernel pode reclaimar quantidade maior ou menor do que a pedida; `memory.reclaim` pode retornar EAGAIN e não representa um sinal PSI. Se não houver diferença mensurável, ou se o kernel reclaimar menos do que o necessário para uma comparação válida, o resultado é INCONCLUSIVE — não aumentar a carga até obter um PASS.

## 6. Cenário B — verificar systemd-oomd isoladamente

Este cenário usa uma **nova instância limpa** do mesmo rootfs descartável. Não reutilizar o container depois do teste de reclaim.

1. Configurar no container a topologia OOMD de referência: somente `app.slice` como monitor de memória; 60% por 10 s; swap `auto`; sem monitor de swap no ramo do usuário.
2. Criar uma sessão/user manager temporário e manter supervisor, shell e telemetria fora de `app.slice`.
3. Criar exatamente um serviço workload descartável, em `app-graphical.slice`, com um único processo e identidade de cgroup estável. Confirmar que ele é o único cgroup folha elegível com carga na árvore monitorada.
4. Aplicar limites internos provisórios ao workload: `MemoryHigh=1.25 GiB` e `MemoryMax=1.75 GiB`, sujeitos a revisão após medir o consumo basal do container. O teto externo de 4 GiB continua sendo a última barreira. Esses valores nunca devem ser aumentados automaticamente.
5. Começar por uma execução com `systemd-oomd --dry-run` (suportado desde systemd 262), que registra a seleção pretendida sem enviar SIGKILL. O threshold de 60%/10 s não deve ser reduzido para forçar o resultado.
6. Somente se o dry-run indicar exclusivamente o workload esperado, repetir em outro container limpo com OOMD ativo. O workload pode alocar memória anônima de forma gradual e determinística, sem processos-filhos, até a pressão necessária ou o limite de segurança.
7. Interromper ao atingir o timeout predefinido se OOMD não selecionar o workload. Não elevar limites nem continuar até o kernel OOM para “forçar” uma conclusão.

O PASS exige que o OOMD interno selecione e encerre somente o cgroup folha do workload, depois de satisfazer o threshold configurado; supervisor e demais serviços devem continuar ativos. Se o kernel atingir `memory.max`/OOM antes do OOMD, ou se outro cgroup for selecionado, o cenário é FAIL e deve ser interrompido. Se o threshold não for atingido dentro dos limites, o resultado é INCONCLUSIVE.

## 7. Pré-condições e limites de segurança

Um futuro preflight read-only deve verificar, imediatamente antes do ensaio:

- cgroups v2 unificado, controlador memory e arquivos PSI/cgroup necessários;
- `systemd-nspawn`, `machinectl`, `oomctl`, systemd host compatível e imagem/rootfs já existente e confiável;
- suporte à delegação real do subtree e funcionamento do systemd dentro do container;
- `systemd-oomd` do host ativo e topologia que **não** monitore o cgroup da máquina nem qualquer ancestral desse cgroup;
- política e caminhos MemoryLow/OOMD do host sem drift em relação ao baseline conhecido;
- `MemAvailable` suficiente: proposta inicial é exigir pelo menos quatro vezes o `MemoryMax` externo e nunca menos de 16 GiB disponíveis; o threshold definitivo deve ser validado com uma coleta atual, não inferido de relatórios antigos;
- PSI de memória do host estável por uma janela basal de 60 s, sem eventos OOM/oom_kill novos, sem crescimento anormal do swap e sem outra pressão relevante;
- espaço em disco suficiente para rootfs/overlay temporário, sem consumir o espaço reservado do sistema.

Qualquer ausência, erro, métrica MISSING/UNAVAILABLE essencial, drift de política, memória disponível abaixo do limite, PSI de memória elevada, imagem não verificável, delegated subtree incompleto ou topologia OOMD ambígua bloqueia o teste. Não presumir zero para leitura ausente.

### Aborto imediato durante o ensaio

- O host ou a sessão apresenta lentidão perceptível, falha de telemetria ou pressão de memória fora do envelope pré-aprovado.
- PSI global de memória ultrapassa os guardrails definidos no preflight por duas amostras consecutivas.
- `MemAvailable` cai abaixo do piso, o uso do container aproxima-se do limite externo, ou o swap/contadores do host mostram comportamento inesperado.
- OOM/oom_kill ocorre no host, fora do workload descartável, ou o OOMD do host passa a monitorar o cgroup da máquina.
- O OOMD interno tenta selecionar outro cgroup, o workload perde sua identidade de cgroup, surge um processo inesperado, ou a hierarquia diverge.
- O usuário interrompe o ensaio, a máquina/container deixa de responder, ou qualquer requisito de isolamento deixa de ser comprovável.

O aborto deve parar somente o workload/container descartável; não deve executar stop/kill em unidades do desktop nem alterar políticas host.

## 8. Telemetria mínima e privacidade

Registrar snapshots antes, durante e depois, somente com grupos e identificadores fixos/sanitizados:

- hierarquia e valores systemd/cgroup de `MemoryLow`, incluindo `memory.low` efetivo;
- `memory.current`, `memory.peak`, `memory.high`, `memory.max`, `memory.swap.current`;
- `memory.events` e `memory.events.local` (low/high/max/oom/oom_kill);
- `memory.stat` (file, anon, shmem, pgscan, pgsteal, workingset_refault_file);
- PSI memory some/full (avg10/avg60/avg300/total);
- estado, limites e candidatos do OOMD via `oomctl dump`, com saída reduzida a categorias fixas;
- `MemAvailable`, PSI de memória do host, swap e eventos OOM do cgroup externo da máquina.

Não persistir nomes de unidades dinâmicas, PIDs, paths de cgroup, argv, ambiente, usernames, identificadores de máquina, conteúdo de arquivos ou saída bruta de comandos. Estados MISSING, UNAVAILABLE, INVALID, RESET e UNSAFE continuam distintos de zero.

## 9. Critérios de conclusão

| Cenário | PASS | FAIL | INCONCLUSIVE |
|---|---|---|---|
| MemoryLow | valores configurados/efetivos corretos e reclaim comparativo favorece o filho protegido, sem efeito adverso no host | política efetiva divergente, reclaim/oom inesperado ou efeito fora da árvore de teste | sem reclaim válido, diferença não mensurável, EAGAIN ou telemetria insuficiente |
| OOMD dry-run | somente o workload esperado seria selecionado | outro candidato é selecionado ou topologia diverge | threshold não alcançado ou logs insuficientes |
| OOMD ativo | somente workload descartável recebe SIGKILL; supervisor permanece e não ocorre kernel OOM | processo/unidade inesperada é selecionado, kernel OOM precede OOMD ou há impacto host | threshold não alcançado dentro dos limites, sem kill ou telemetria inconclusiva |

O PASS comprova somente o comportamento observado nesses cenários, nessa versão de kernel/systemd e com os limites usados. Não demonstra garantia de desempenho, ausência de OOM em outras cargas, nem imunidade das aplicações reais.

## 10. Limpeza e verificação final

Após cada cenário:
1. parar o workload descartável e comprovar que o processo/cgroup terminou;
2. desligar o container e confirmar que a máquina deixou de estar registrada;
3. confirmar que não há processos ou cgroups descendentes restantes no slice de máquinas;
4. remover apenas o rootfs/overlay temporário cuja identidade foi criada pelo próprio ensaio;
5. verificar que os drop-ins, catálogos, slices, pesos, MemoryLow, OOMD, controladores e processos do host permanecem inalterados;
6. confirmar ausência de novos eventos OOM/oom_kill no host e alinhamento do OOMD antes/depois;
7. gravar relatório sanitizado e encerrar o handoff.

Se a limpeza não puder provar identidade e remoção segura dos objetos temporários, preservar os objetos desconhecidos, marcar FAIL e exigir revisão manual — nunca remover por nome ou conteúdo presumido.

## 11. Próxima implementação e gates

A próxima etapa de código, ainda sem gerar pressão, deve ser um **preflight read-only** para avaliar os requisitos do host e a viabilidade do nspawn: versões/comandos, cgroup v2/controller memory, PSI, MemAvailable/swap, estado atual das políticas, topologia OOMD, slice de máquinas e existência/identidade da imagem local. O relatório deve ser sanitizado e não deve iniciar container, criar cgroups, baixar rootfs ou alterar configurações.

Depois da CI, uma etapa separada pode comprovar o boot de um container descartável sem workload, com limites externos e subtree delegado. Somente após essa prova e revisão dos resultados será possível preparar o handoff para os dois cenários de carga.

A sequência obrigatória é: desenho revisado → testes automatizados → CI aprovada → preflight read-only → prova de boot/delegação sem carga → dry-run do OOMD isolado → execução ativa isolada → análise e limpeza confirmada. Cada intervenção host terá seu próprio `NEXT.sh` como último commit do handoff; não haverá commits enquanto se aguarda o respectivo relatório.

**Decisão final desta etapa:** plano documentado; execução BLOCKED até que todos os gates acima sejam implementados e aprovados. Nenhuma política ou configuração host foi alterada.

## 12. Referências técnicas

- [Kernel Linux — Control Group v2: memory.low, memory.reclaim, memory.events e PSI](https://docs.kernel.org/admin-guide/cgroup-v2.html)
- [systemd — Control Group APIs and Delegation](https://systemd.io/CGROUP_DELEGATION/)
- [systemd 263 — systemd-nspawn](https://www.freedesktop.org/software/systemd/man/263/systemd-nspawn.html)
- [systemd 263 — systemd-oomd.service, incluindo --dry-run](https://www.freedesktop.org/software/systemd/man/263/systemd-oomd.service.html)
- [systemd 263 — systemd.resource-control: MemoryLow e ManagedOOMPreference](https://www.freedesktop.org/software/systemd/man/263/systemd.resource-control.html)

**Fim do plano 002.**
