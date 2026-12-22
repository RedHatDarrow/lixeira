# Registro de andamento 046 — endurecimento da transação por identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `8715dcb8c9b1cfde38c16d5cadb9b3513ec6c369`

## 1. Revisão após a primeira CI

A primeira implementação da `IdentityFileTransaction` passou nos 184 testes em Python 3.12 e 3.14. A revisão adicional identificou dois contratos que mereciam testes explícitos antes da integração na fase 07:
- uma transação COMMITTED precisa rejeitar um payload desejado que mudou, mesmo quando o objeto atualmente instalado continua intacto;
- a criação de diretório não deve aplicar `chmod(path)` posterior, nem impor um modo diferente daquele permitido pelo umask do processo.

## 2. Correções

- `_verify_existing_transaction()` agora compara hash, tamanho e modo do payload solicitado contra o registro tanto dos objetos CREATE como dos KEEP preexistentes. Uma nova versão de política não será tratada como no-op silencioso.
- A criação de diretórios não altera permissões depois de `mkdir`; o modo efetivo é capturado no journal e será exigido no rollback.
- A transação marca que pode haver efeito persistente imediatamente antes do hard-link no-replace. Se uma falha ocorrer antes de qualquer tentativa de criar o destino, o rollback não chama callback de reload/validação; depois da tentativa, os callbacks de recuperação são executados.

## 3. Cobertura adicional

Foram adicionados três testes:
- mudança do payload desejado após COMMITTED é recusada, preservando arquivo e journal;
- diretório criado sob `umask 077` recebe o modo efetivo e tem sua identidade registrada/removida;
- falha na validação posterior ao CREATE ativa o reload de rollback e valida o estado restaurado.

A suíte aumenta de 184 para 187 testes. CI pendente. Nenhum código da fase 07, catálogo, manifesto Bash ou estado do host foi alterado. `NEXT.sh` segue ausente.

**Estado:** revisão de identidade/transação endurecida; CI pendente; migração fase 07 ainda não integrada.

---

**Fim do registro 046.**
