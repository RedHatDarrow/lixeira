# Registro de andamento 049 — recuperação persistente da ativação no rollback

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `7e5cb2062ad5ccfe5804fe9ea6f2732d75f19ff2`

## 1. Falha potencial encontrada

A transação por identidade já preservava o journal quando a remoção de arquivos era seguida por falha no callback de daemon-reload/start. Contudo, numa nova tentativa, os alvos poderiam já estar ausentes; sem um marcador persistente, o rollback não saberia que a ativação ainda precisava ser repetida.

## 2. Correção

Quando os metadados da transação declaram `activation_required=true`, o journal passa a gravar `activation_pending` antes da remoção dos arquivos caso um alvo CREATE esteja presente. O marcador só é limpo e persistido depois que o callback de ativação retorna com sucesso. Uma recuperação subsequente repete a ativação mesmo que todos os arquivos já tenham sido removidos. O componente que não exige ativação não recebe o comportamento automaticamente.

## 3. Teste

Novo teste simula falha da primeira ativação de rollback, verifica que `activation_pending` sobrevive no manifesto e prova que uma segunda tentativa executa o callback novamente antes de remover o journal. A suíte aumenta de 189 para 190 testes. CI pendente; nenhuma alteração no host ou na fase 07 foi executada.

**Estado:** retry de ativação persistido no journal; CI pendente.

---

**Fim do registro 049.**
