# Registro de andamento 047 — validação estrita de manifesto e hardlinks na transação por identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `b63c970d1821abc3e0b2e226c7533076d8a3e283`

## 1. Endurecimento do journal

A `IdentityFileTransaction` agora lê o próprio manifesto sem delegar a leitura ao parser genérico: exige arquivo regular, dono/grupo do usuário atual, modo 0600, link count 1 e tamanho limitado a 4 MiB; abre com `O_NOFOLLOW`, compara device/inode/metadados antes e depois da leitura e valida schema, componente, estado, caminhos canônicos e registros.

## 2. Identidade e hardlinks

`ObjectIdentity.capture()` exige um link antes da promoção. Durante a promoção stage->target, verifica os dois caminhos apontando para o mesmo objeto com link count 2; depois da remoção do stage, confirma link count 1. Status, verificação e rollback recusam arquivos gerenciados com hardlinks externos. A recuperação PREPARED reconhece apenas os links stage/target já registrados e verifica seu número antes de removê-los.

A classificação CREATE/KEEP deixou de ler conteúdo arbitrariamente grande com `FileSnapshot.read_bytes()`; usa captura limitada, hash e metadados. KEEP continua não reivindicado.

## 3. Testes

Dois testes adicionais verificam rejeição de hardlink no próprio manifesto e preservação de arquivo gerenciado que recebeu um hardlink externo. A suíte passa de 187 para 189 testes. CI pendente. Nenhuma configuração do host, fase 07 ou manifesto Bash foi tocado; `NEXT.sh` permanece ausente.

**Estado:** journal/identidade mais estritos; CI pendente; integração funcional da fase 07 ainda não iniciada.

---

**Fim do registro 047.**
