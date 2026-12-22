# Registro de andamento 072 — proteção da migração Kando e preflight da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `41eeb1ee40ab21e3203e04d6184f9e5b2f84f2c6`  
**Status:** proteção adicional adicionada; CI da integração pendente; nenhuma operação no host executada

## 1. Migração do override legado Kando

A remoção do arquivo legado Kando agora exige duas condições simultâneas:
- caminho fixo histórico;
- conteúdo exato conhecido;
- catálogo atual contém a regra de scope substituta em `app-menu.kando.Kando-.scope.d/90-cachyos-app-policy.conf`.

O gate é aplicado tanto ao install quanto ao dry-run. Se o arquivo legado existir mas a regra substituta não estiver no plano gerado a partir do TOML, o sync falha sem remover ou alterar o objeto. O teste de migração agora inclui a aplicação Kando e o mapeamento explícito da scope. A ausência do override legado continua sem gerar criação.

## 2. Preflight

Aplicativos em grupos não padrão sem service/scope mapeada agora bloqueiam install antes da criação do diretório privado de estado. O dry-run permanece capaz de reportar pendências sem escrita.

## 3. Harness de testes

A importação dinâmica do script phase08 foi registrada em sys.modules antes da execução do loader, para que decorators/dataclasses e imports do módulo resolvam o namespace de forma consistente. O teste de rollback agora valida conteúdo restaurado e mantém o caminho para sincronização seguinte.

## 4. Continuidade

- Aguardar CI Python 3.12/3.14 para a integração phase08 e correções 071/072.
- Revisar o estado do workflow e corrigir falhas do harness/integração antes de qualquer coletor host.
- Não executar sync install/rollback no CachyOS; não criar NEXT.sh nesta fase.

**Estado:** gate de regra substituta Kando e preflight de pending adicionados; nenhum TOML/host modificado; CI pendente.

---

**Fim do registro 072.**
