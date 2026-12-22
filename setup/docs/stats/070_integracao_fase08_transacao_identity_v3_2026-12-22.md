# Registro de andamento 070 — integração da fase 08 ao transactor identity-v3

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `c7ad10ffd919f14e50decb98b7e90f30f0fc65ea`  
**Status:** integração implementada; CI pendente; nenhuma operação no host executada

## 1. Integração de escrita/rollback

A fase 08 passa a usar `IdentityMutationTransaction` para os drop-ins e para o manifesto aplicado. O transactor é a única fonte de identidade por objeto e de rollback. O novo journal fica em `identity-transaction.json`; o manifesto recebe `transaction_kind=identity-mutation-v3`. `last-transaction.json` é somente leitura para reconhecer o formato antigo e não é mais gerado.

O plano é derivado da geração ativa:
- CREATE quando o destino não existe e não há identidade anterior;
- KEEP quando device/inode/owner/mode/conteúdo correspondem ao objeto gerenciado e payload desejado;
- UPDATE quando o objeto gerenciado ainda corresponde à identidade registrada, mas seu payload precisa mudar;
- REMOVE quando um drop-in gerenciado deixa de pertencer à política.
- O manifesto é CREATE/KEEP/UPDATE no mesmo conjunto de requests da política.

Um arquivo existente sem identidade no journal não é adotado, mesmo quando seu conteúdo coincide com o desejado. Substituições externas, remoções externas, hardlinks, symlinks e objetos desconhecidos interrompem a operação sem sobrescrever o alvo.

Os callbacks de daemon-reload e validação efetiva permanecem acoplados à transação. O rollback automático do transactor restaura manifesto e arquivos juntos.

## 2. Estado legado

Manifestos/transações sem marcador identity-v3 permanecem legados:
- status pode reportar o estado sem escrita;
- install só é no-op quando hash do catálogo, manifesto, todos os drop-ins atuais, snapshot COMMITTED e ausência do Kando legado coincidem exatamente;
- qualquer diferença em legado bloqueia install/dry-run; não há conversão, adoção ou limpeza inferida por conteúdo;
- rollback legado é recusado por ausência de identidade device/inode.
- inconsistência entre journal v3 e manifesto, ou coexistência de journal novo e transação antiga, falha fechada.

O override Kando só pode ser removido na primeira sincronização identity-v3 quando o caminho fixo e o conteúdo são exatamente os valores históricos conhecidos. Conteúdo diferente é preservado; ausência não gera criação.

## 3. CLI, catálogo e modos de leitura

Os subcomandos de catálogo e as opções sync foram preservados. A fonte TOML não foi alterada. Status não cria diretório nem lock persistente; dry-run com estado ausente planeja apenas leitura, e dry-run com estado identity-v3 usa o planner do transactor. Primeira instalação cria o diretório de estado privado com modo 0700; os diretórios de drop-in são criados pelo transactor por stages dirfd/no-follow.

## 4. Testes adicionados

A suíte específica cresceu de 23 para 30 testes, com sete novos casos:
- primeira instalação e prova de que o manifesto também está no journal v3;
- segunda geração com UPDATE e rollback para o payload anterior;
- estado legado exato aceito como no-op sem conversão;
- recusa de rollback legado;
- drift legado bloqueando install sem sobrescrever;
- recusa de adotar drop-in exato não gerenciado;
- remoção transacional do Kando apenas com payload exato;
- dry-run sem criação do diretório de estado (a suíte recebe os casos listados como novos; o total exato é conferido na CI).

A CI Python 3.12/3.14 desta integração está pendente. Não houve execução local de sync install/rollback, daemon-reload, alteração de arquivos de usuário ou operação no host.

## 5. Continuidade

1. Corrigir falhas encontradas pela CI até a matriz Python 3.12/3.14 passar.
2. Fazer auditoria estática após o primeiro ciclo CI para remover/encapsular funções path-based antigas que não estejam mais no caminho de sync.
3. Preparar coletor sanitizado somente leitura para sync status/dry-run no CachyOS.
4. Só depois do relatório host, revisar o estado real e fechar eventual diferença legacy; nunca executar install/rollback real como teste.
5. Preservar o TOML e a ausência observada do Kando legacy; não criar override ausente.

**Estado:** integração phase08 identity-v3 e testes temporários adicionados; CI pendente; host não consultado nesta etapa; nenhum install/rollback executado.

---

**Fim do registro 070.**
