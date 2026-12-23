# 055 — Resultado do diagnóstico read-only do controlador IO

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de coleta:** `2c9b28f989640b128c757468c7b58e757c6112db`.  
**Relatório:** `log/info/021_diagnosticar_io_controller_20261223T142753_036337Z.txt`.  
**CI da sincronização:** [#51356118627](https://github.com/RedHatDarrow/lixeira/actions/runs/51356118627).  
**Etapa:** análise do coletor 017 e encerramento do handoff.

## Resultado da coleta

- Coletado às 11:27:53 local.
- Pré-condições: user manager READY, catálogo PASS, raiz do user manager READY, cgroup v2 READY.
- Leituras de `cgroup.controllers` e `cgroup.subtree_control`: PASS nos nove destinos fixos.
- Scopes: quatro correspondentes, quatro ativos, quatro pais imediatos verificados, nenhuma falha.
- Serviços: 14 correspondentes, nove ativos e cinco inativos; os nove ativos tiveram pais verificados, nenhuma falha.
- Total de unidades ativas catalogadas com pai verificado: 13.
- Resultado global PASS.

## Propagação encontrada

| Nível | IO disponível | IO habilitado para filhos | Unidades ativas abaixo |
|---|---:|---:|---:|
| Raiz cgroup v2 | Sim | Sim | — |
| user.slice | Sim | Sim | — |
| Slice do UID | Sim | Sim | — |
| user@UID.service | Sim | Sim | — |
| session.slice | Sim | Não | — |
| session-graphical.slice | Não | Não | 2 |
| app.slice | Sim | Sim | — |
| app-graphical.slice | Sim | Não | 6 |
| app-interactive.slice | Sim | Não | 5 |

A propagação do ramo session para em `session.slice`: o filho
`session-graphical.slice` não recebe o controlador como disponível.
No ramo app, `app.slice` disponibiliza e habilita IO para as duas slices
filhas, mas elas não habilitam IO para os cgroups das unidades.

## Interpretação

O padrão explica a ausência de `io.stat` nas unidades catalogadas da
coleta runtime anterior. Não significa que não houve I/O. A diferença
entre 14 unidades ativas no relatório 020 anterior e 13 nesta coleta é
temporal e não permite inferir falha ou tendência.

A configuração existente de IOWeight no nível das slices não é invalidada
por este resultado. Em particular, `app.slice` habilita IO para os filhos,
portanto a hierarquia pode aplicar pesos entre `app-graphical.slice` e
`app-interactive.slice`. O diagnóstico não mediu a influência efetiva
do peso em um dispositivo sob carga e não demonstrou accounting
individual para os cgroups abaixo dessas slices.

O kernel define `cgroup.controllers` como a lista dos controladores
disponíveis e `cgroup.subtree_control` como os habilitados para distribuir
recursos aos filhos imediatos; habilitar um controlador cria as interfaces
nos filhos. Referência:
https://docs.kernel.org/admin-guide/cgroup-v2.html

A documentação do systemd descreve `IOAccounting=` como opção suportada
para ligar a contabilidade de bloco e propagar a necessidade de accounting
para unidades relacionadas na hierarquia. Essa é uma via possível a
avaliar separadamente; não foi aplicada nem testada neste status.
Referência:
https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html

## Privacidade, integridade e CI

O relatório não preserva nomes de unidade, IDs/PIDs, descrições, argumentos,
caminhos, dispositivos, conteúdos brutos ou valores de ambiente. A coleta
não executou comandos do system manager/root, não escreveu em
`cgroup.subtree_control`, não habilitou/desabilitou controladores e não
alterou IOWeight, unidades, cgroups, drop-ins, catálogo ou políticas.

A CI do commit que sincronizou o relatório terminou com sucesso:
439 testes em Python 3.12 e 439 em Python 3.14, compileall e sintaxe Bash
PASS. Não houve alteração funcional do código nesta etapa.

## Encerramento e continuidade

O handoff do coletor 017 foi consumido. O `NEXT.sh` foi removido neste
commit; não há outra execução host pendente.

Próxima avaliação: estudar `IOAccounting=` no systemd e determinar a
configuração mínima para disponibilizar accounting nos filhos das slices,
sem editar diretamente `cgroup.subtree_control`. Avaliar compatibilidade
com as unidades/slices atuais, herança, overhead e efeitos sobre os pesos.
Não aplicar mudança persistente/runtime sem etapa de dry-run, revisão e
autorização específicas.

Permanecem separadas as pendências de identificação dos dois scopes não
classificados, investigação de KIO durante transferência real do Dolphin,
observação de Ghostty/Firefox por seus caminhos reais de lançamento e
amostragem mais longa sob uso representativo.
