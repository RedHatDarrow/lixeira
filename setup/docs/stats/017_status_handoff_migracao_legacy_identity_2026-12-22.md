# Status 017 — CI aprovada e handoff para migração legacy→identity-v3

**Data:** 22/12/2026  
**Branch:** main  
**Commit de implementação:** 4408acd4343ecbe5682fa158a62084ea3825f536  
**CI:** workflow #110 (51184140972), PASS em Python 3.12 e 3.14.  
**Estado:** código aprovado; handoff host publicado a seguir; migração host NÃO EXECUTADA.

## 1. Validação CI

A CI #110 passou nos dois jobs:
- Python 3.12 — PASS.
- Python 3.14 — PASS.

Em ambos foram aprovados syntax check do NEXT entrypoint quando presente, sintaxe Bash legada fase07, compilação de todos os fontes e suíte completa de testes sob umask restritivo.

## 2. Contrato do mecanismo

A CLI adiciona sync --migrate-legacy, um modo separado de --install. Requer TTY em stdin/stdout e a frase exata REANCORAR FASE08 LEGADO, após um aviso sobre o limite histórico: o journal content-only antigo não registrou inode, então não se pode provar que um objeto com bytes idênticos nunca foi substituído antes da migração.

A ação valida novamente o estado legado exato, manifesto conhecido, arquivos privados 0600 sem symlink/hardlink, drop-ins exatos 0644 e catálogo unchanged. A transação é limitada a KEEP dos drop-ins, UPDATE do manifesto e REMOVE do journal legado para backup privado. Não chama systemd, Polkit, sudo, install, rollback ou runner.

O verificador identity-v3 reconhece somente o REMOVE do caminho privado fixo do journal antigo e compara a identidade do backup com o registro no journal. Um caminho externo inesperado ou backup alterado falha fechado.

A geração inicial de migração é reversível por sync --rollback: restaura manifesto e journal legados, mantendo o conteúdo/inode dos drop-ins. Depois de uma geração normal identity-v3 ser confirmada, a retenção/limpeza do transactor segue o ciclo normal.

## 3. Instrução do handoff

Na raiz do repositório, execute ./NEXT.sh como usuário normal, em terminal interativo. A CLI apresenta o risco e pede a frase literal; a execução só continua se a pessoa a digitar exatamente.

Se a migração retornar sucesso, o script executa somente sync --status e sync --dry-run; não há daemon-reload, alteração de drop-in ou política. O relatório sanitizado esperado é setup/log/info/014_fase08_migracao_identity_<timestamp>.txt, contendo apenas resultado/exit codes.

Não executar install/rollback manual, systemd, Polkit, sudo ou o runner central. Não alterar data/app-policy.toml. Não haverá novos commits enquanto o relatório host estiver pendente.
