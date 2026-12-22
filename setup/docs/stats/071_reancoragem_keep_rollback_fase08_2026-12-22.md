# Registro de andamento 071 — reancoragem identity-safe após rollback da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `7e038c707231d74b444a9f4cb1f1c3ed254e33d6`  
**Status:** correção de integração adicionada; CI pendente; nenhuma operação no host executada

## 1. Problema identificado na integração

O transactor v3, após confirmar uma nova geração e limpar os backups supersedidos, mantém somente o ponto de rollback dos arquivos atuais. Um rollback bem-sucedido remove o journal da geração revertida. Para uma aplicação genérica, isso cumpre a semântica de restaurar o payload anterior; para a fase 08, porém, o manifesto restaurado ainda tem marcador identity-v3 e os arquivos antigos continuam gerenciados. Remover o journal deixaria o manifesto sem a prova de inode e bloquearia futuras sincronizações.

## 2. Reancoragem KEEP

O adaptador phase08 agora captura a geração ativa antes do rollback e constrói uma lista KEEP a partir de seus campos before:
- KEEP e UPDATE anteriores usam a identidade before do objeto;
- REMOVE usa a identidade before do backup que será restaurado;
- CREATE não tinha objeto anterior e não entra na reancoragem;
- o override Kando legado é excluído, pois era externo e não pertencia à política gerenciada.

Depois de restaurar os arquivos e executar daemon-reload, o adaptador cria uma nova geração identity-v3 que contém apenas KEEP desses objetos restaurados. Ela não altera os arquivos nem executa nova ativação. Assim o manifesto e os drop-ins continuam sob gestão por inode e novas sincronizações podem prosseguir.

Se a geração ativa já contém apenas KEEP e não possui diretórios criados, rollback é tratado como no-op: não apaga o journal que ancora os arquivos. O rollback da primeira instalação continua removendo todos os objetos CREATE e o manifesto, deixando o estado sem gestão.

## 3. Testes

O teste de update/rollback agora valida:
- conteúdo anterior restaurado;
- manifesto restaurado ao estado anterior;
- journal novo em estado COMMITTED, com operações somente KEEP;
- uma sincronização subsequente aceita a política restaurada.

Foi adicionado cenário de rollback em geração KEEP-only, que deve preservar o journal e o manifesto. A contagem total da suíte phase08 será confirmada pela CI.

## 4. Continuidade

- CI Python 3.12/3.14 da integração e da reancoragem pendente.
- Após CI, fazer revisão estática das funções path-based antigas que ficaram fora do caminho novo, mantendo somente compatibilidade estritamente necessária.
- Preparar coletor host sanitizado apenas para status/dry-run; não instalar nem reverter no CachyOS nesta etapa.

**Estado:** reancoragem KEEP após rollback adicionada; teste de rollback KEEP-only adicionado; CI pendente; sem execução no host.

---

**Fim do registro 071.**
