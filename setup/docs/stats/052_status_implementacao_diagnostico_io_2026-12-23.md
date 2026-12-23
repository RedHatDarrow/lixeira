# 052 — Implementação do diagnóstico read-only do controlador IO

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**HEAD de base:** `6b5b2983a3acd6d6089aa0d1f5170f13203af97c`.  
**Etapa:** implementação do coletor 017 e testes; CI e coleta host pendentes.

## Objetivo

Investigar a ausência de `io.stat` nas 14 unidades catalogadas do relatório
runtime 020. O escopo é exclusivamente leitura: identificar a disponibilidade
de IO nos ancestrais cgroup e nos pais imediatos das unidades ativas, sem
alterar o estado instalado.

## Implementação

- Criado `tools/info/017_diagnosticar_io_controller_readonly.py`.
- O coletor lê exclusivamente `cgroup.controllers` e
  `cgroup.subtree_control` por descritores read-only, com `O_NOFOLLOW`,
  caminhos fixos, validação de componentes e limite de bytes.
- A hierarquia observada é raiz cgroup v2, `user.slice`, slice do UID,
  `user@UID.service`, slices de sessão e slices de aplicativos.
- Consultas limitadas a `systemctl --user list-units/show`, para scopes e
  serviços reconhecidos pelo matcher real do catálogo da fase 08.
- O `ControlGroup` de cada unidade ativa é validado como filho direto da
  slice indicada pela propriedade `Slice`; resultados são agregados por
  tipo de unidade e categoria fixa de slice.
- O relatório `021_diagnosticar_io_controller_<timestamp>.txt` não contém
  nomes/IDs de unidades, PIDs, descrições, argumentos, caminhos, dispositivos,
  conteúdo bruto ou valores de ambiente.
- Não há escrita em cgroups, ativação/desativação de controladores, alteração
  de IOWeight, políticas, unidades, drop-ins ou catálogo; não há carga
  artificial nem inicialização de aplicativos.

## Validação local

- 12 testes isolados do novo coletor passaram no ambiente de desenvolvimento.
- `py_compile`/compilação do novo fonte passou.
- A CI completa do repositório ainda será executada após a publicação.
- Nenhuma coleta host foi feita; este commit não contém `NEXT.sh`.

## Próxima etapa

Após CI aprovada, publicar status de handoff e `NEXT.sh` em commit separado,
como último commit antes da execução no host. Não habilitar o controlador IO
nem alterar IOWeight com base apenas na hipótese anterior.
