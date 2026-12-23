# Status 021 — Novo handoff TTY para transição legacy→identity-v3

**Data:** 22/12/2026  
**Branch:** main  
**Commit de preparação:** 66f854880e167f4d2aa5443d6eca5659d2303a9e  
**CI de preparação:** workflow #121 (run 51207558771), PASS em Python 3.12 e 3.14, 374 testes em cada versão.  
**Relatório analisado:** setup/log/info/016_fase08_diagnostico_falha_migracao_20261223T000427_606966Z.txt  
**Estado:** preflight PASS; código de migração e pós-verificação validados; NEXT.sh temporariamente ausente até o commit final do handoff; coleta host pendente.

## 1. Resultado do relatório 016

O relatório 016 confirmou:
- catálogo, ancestry, diretório e metadados privados: PASS;
- manifesto: EXACT_LEGACY_SCHEMA;
- journal legado presente e identity-v3 ausente;
- estado legado exato e captura das identidades privadas/drop-ins: PASS;
- plano exato com KEEP dos nove drop-ins, UPDATE do manifesto e REMOVE do journal legado: PASS;
- sync --status, sync --dry-run e snapshot: PASS;
- nenhum catálogo, drop-in, manifesto ou journal foi alterado pela coleta.

A causa do exit 1 do relatório 014 permanece desconhecida. O relatório 016 significa apenas que o estado atual pode ser submetido a uma nova decisão explícita; ele não executou nem autorizou por si a transição.

## 2. Revisão do caminho mutável

A revisão do código confirmou que _identity_matches_text() e _capture_private_state_identity() validam UID e GID atuais, hash, tamanho, modo, tipo e link count. A captura de cada drop-in usa DirectoryChain/no-follow e a transação registra a identidade do objeto atual.

A operação permanece limitada a KEEP dos nove drop-ins, UPDATE de manifest.json e REMOVE/backup de last-transaction.json. Não altera o TOML, não reescreve drop-ins, não chama systemd, Polkit, sudo, install ou runner central. A limitação histórica continua: o journal antigo não guardou inode; não há prova de continuidade desde sua criação. A confirmação literal é uma aceitação consciente desse risco.

## 3. Melhorias diagnósticas do handoff

A implementação agora classifica falhas da transação em códigos estáticos, sem imprimir mensagens ou paths no relatório. O código de causa aparece apenas no terminal local. O coletor 013:
- recebe o código de saída do comando interativo;
- verifica schema/estado do manifesto e journal, incluindo estados identity-v3 em enumeração uppercase;
- executa apenas sync --status e sync --dry-run;
- compara snapshots da fase somente leitura;
- registra o resultado em log/info/017_fase08_migracao_identity_<timestamp>.txt;
- não chama recover, rollback nem repete a migração.

O relatório distingue migração COMMITTED e verificada, legado ainda presente após falha, journal pendente e estado inconsistente. Quando existe tentativa mutável, o relatório não declara como inalterados os arquivos privados sem snapshot anterior àquela tentativa; só atesta que o próprio coletor não alterou o estado observado.

## 4. Validação de código

A CI #121 (run 51207558771) passou nos dois jobs:
- Python 3.12: compilação PASS; 374 testes PASS;
- Python 3.14: compilação PASS; 374 testes PASS.

A verificação de sintaxe do NEXT.sh também passou no commit de preparação; neste commit intermediário, o entrypoint é removido e será adicionado novamente apenas no último commit, depois da atualização final do handoff.

## 5. Execução solicitada e limites

Depois da CI do commit final, executar ./NEXT.sh na raiz do repositório, como usuário normal e em terminal real. O wrapper chama uma única vez python3 src/08_app_policy.py sync --migrate-legacy, sem pipes, e deixa a CLI apresentar o aviso e solicitar a frase exata:

REANCORAR FASE08 LEGADO

Não digitar a frase por automação. Se não desejar aceitar o risco histórico, responder de modo diferente; o CLI recusará sem migrar e o coletor ainda verificará o estado. Após qualquer resultado, o wrapper executa a pós-verificação read-only e grava o relatório 017.

Proibido nesta etapa: sync --install, sync --rollback, recover, systemd control/reload, Polkit, sudo ou editar data/app-policy.toml. Se o relatório indicar PREPARED, ROLLBACK_FAILED ou qualquer inconsistência, interromper e revisar; não iniciar recuperação automática. Nenhum commit será feito enquanto o resultado host estiver pendente.
