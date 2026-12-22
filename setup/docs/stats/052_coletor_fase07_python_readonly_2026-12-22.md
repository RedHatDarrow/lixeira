# Registro de andamento 052 — coletor 009 para a fase 07 Python somente leitura

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** commit `4b6416e56873d918645e81f33ab555affe52d8f3`  
**Validação CI:** pendente

## 1. Mudança do alvo

O coletor 009 agora verifica a sintaxe do stub Bash, mas executa somente o componente Python `07_app_memory_slices.py` nos modos `--status` e `--dry-run`. Não chama o runner central, `--install`, `--rollback`, Polkit, reload ou start.

## 2. Estado privado e prova de não escrita

Antes/depois dos dois subprocessos, o coletor captura metadados de diretórios e arquivos da fase: diretório de estado, manifestos, logs/locks, diretórios de transação/lock, diretórios de drop-in e os três drop-ins. A coleta só pode resultar em PASS se os snapshots forem idênticos. O relatório distingue o manifesto legado FORMAT=2 do manifesto Python por identidade e não expõe conteúdo.

A leitura do manifesto Python é limitada a 4 MiB, exige arquivo regular privado, proprietário/grupo, modo 0600 e link count 1, usa abertura no-follow e valida apenas schema/componente/tipo/estado. Nenhum payload, caminho ou dado arbitrário é registrado.

## 3. Testes e documentação

Os testes do coletor agora cobrem manifesto Python, rejeição de hardlink/schema inválido, snapshots de estado e falha global quando status ou integridade de snapshot falha. README dos coletores e README de relatórios foram atualizados.

## 4. Pendências

Executar CI Python 3.12/3.14 com compilação, Bash syntax e suíte completa. Se aprovada, preparar o último commit com `NEXT.sh` apontando apenas para `tools/info/009_auditar_fase07_readonly.py`. O usuário executará esse coletor como usuário normal; não executar instalação nem rollback. Nenhum comando foi executado no CachyOS durante esta etapa.

**Estado:** coletor atualizado; CI pendente; `NEXT.sh` ainda ausente.

---

**Fim do registro 052.**
