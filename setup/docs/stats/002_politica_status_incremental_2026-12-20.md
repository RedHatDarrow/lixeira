# Registro de andamento 002 — política incremental obrigatória de docs/stats

**Data:** 20/12/2026  
**Projeto:** `setup/` — repositório `RedHatDarrow/lixeira`  
**Branch de referência:** `main`  
**Commit-base inspecionado:** `23491e09e716a6f68343e9b9ce4807546a0a91ff`  
**Natureza:** correção normativa/documental e governança de continuidade  
**Código-fonte alterado:** não  
**Execução no host:** não

---

## 1. Motivo e problema corrigido

A versão 1.13 da SPEC descrevia `docs/stats/` como se devesse conter um único arquivo de status consolidado. Essa regra contrariava o procedimento explícito do `README.md` da raiz do repositório, que determina que:

- os arquivos de `stats` sejam numerados por prefixo;
- todos sejam lidos em ordem;
- as informações possam ser incrementais, com registros posteriores atualizando informações anteriores;
- a cada avanço/fase/passo do projeto seja acrescentado um arquivo de status que descreva o que foi feito e o andamento.

A política anterior também transferia ao histórico Git a responsabilidade de preservar detalhes de continuidade. Isso é insuficiente: uma instância futura não deve precisar reconstruir por diffs decisões, resultados de testes, estado de validação, detalhes de implementação ou pendências que deveriam estar documentados no projeto.

## 2. Alterações realizadas

### 2.1 `setup/docs/SPEC.md`

A SPEC foi atualizada da versão 1.13 para 1.14, com data de 20/12/2026.

A nova política define `docs/stats/` como um diário técnico cronológico, incremental e obrigatório. Cada passo material recebe um arquivo Markdown novo, com prefixo numérico crescente e único. O documento de um passo deve descrever com precisão o que foi feito e seus detalhes, suficiente para que outra IA continue o projeto sem depender da memória da instância anterior.

Foram definidas estas obrigações:

1. Ler todos os registros existentes, em ordem numérica, antes de iniciar o trabalho.
2. Acrescentar um novo arquivo para cada mudança material, avanço, decisão aprovada, diagnóstico ou validação que altere o estado conhecido do projeto.
3. Preservar os arquivos anteriores. Não consolidar, apagar, renomear, sobrescrever nem editar retroativamente registros para substituir o histórico.
4. Explicitar quando um novo registro atualiza ou corrige informação anterior, identificando o assunto e o arquivo afetado.
5. Descrever o passo por arquivo/caminho e registrar detalhes técnicos relevantes: interfaces, funções, fluxos, valores, condições, invariantes, decisões, testes, comandos, resultados, evidências, limitações, riscos, estado final e próximo passo.
6. Separar claramente código implementado, testes/mocks, inspeção estática, dry-run, preparação e validação real no host. Não afirmar que algo foi instalado ou validado sem evidência correspondente.
7. Registrar também tentativas malsucedidas ou descobertas que alterem a continuidade, indicando o resultado e a retomada segura.
8. Incluir o novo registro no mesmo commit das mudanças que documenta. A ausência de registro completo bloqueia a conclusão/commit da etapa.
9. Atualizar a SPEC no mesmo commit quando o contrato normativo mudar. Mesmo sem alteração normativa, o registro em stats continua obrigatório para todo passo material.
10. Tratar o histórico Git e os arquivos de log como fontes complementares, nunca como substitutos de stats.

As instruções de retomada da SPEC foram corrigidas para exigir a leitura integral de todos os registros numerados, e a árvore documental foi atualizada para incluir este arquivo 002.

### 2.2 Relação com o arquivo 001

O arquivo `001_sintese_consolidada_estado_projeto_2026-12-20.md` foi preservado sem edição, para manter a integridade histórica.

Ele contém afirmações de que `stats/` deveria possuir apenas um documento e de que os registros incrementais não deveriam permanecer na árvore. Essas afirmações descrevem a política anterior e estão expressamente superadas pela SPEC 1.14 e por este registro 002. Não devem ser seguidas como instruções vigentes.

A partir deste passo, 001 é o baseline histórico; este arquivo 002 é o registro seguinte. Todo novo passo deve acrescentar 003, depois 004 e assim sucessivamente.

## 3. Escopo e arquivos

| Caminho | Alteração |
|---|---|
| `setup/docs/SPEC.md` | Atualizada para v1.14; substituída a regra de status único pela política incremental obrigatória; corrigidas as instruções de retomada e o plano de continuidade; adicionada revisão 1.14. |
| `setup/docs/stats/002_politica_status_incremental_2026-12-20.md` | Novo registro que documenta esta mudança normativa e o ponto de continuidade. |

Nenhum arquivo de `src/`, `tests/`, `tools/`, `data/` ou `log/` foi alterado neste passo.

## 4. Validação e limites

- Conferida a versão atual da instrução `README.md` na raiz do repositório.
- Conferida a SPEC 1.13 e identificadas todas as referências ativas a status único/consolidado e à leitura de somente um arquivo de stats.
- Conferida a árvore atual do repositório: antes deste passo, havia somente o arquivo 001 em `setup/docs/stats/`.
- A alteração é documental. Não foram executados testes de código, comandos no host, instalações, `--status`, `--dry-run` ou `--rollback`.
- A validação final deste registro consiste em conferir que a SPEC 1.14 e este arquivo 002 foram publicados juntos e que a branch `main` aponta para o commit resultante.

## 5. Estado após este passo

- **Política documental:** definida na SPEC 1.14; stats é um diário incremental obrigatório.
- **Histórico preservado:** arquivo 001 mantido intacto como baseline histórico; arquivo 002 documenta a correção da política.
- **Próximo prefixo:** `003_`.
- **Código e testes:** inalterados por esta tarefa.
- **Validação da fase 01:** continua pendente, conforme o registro anterior e o `NEXT.sh` já existente. Este passo não executou nem substituiu essa validação.

## 6. Instruções para a próxima instância

1. Ler o `README.md` da raiz e seguir a ordem integral de leitura que ele determina.
2. Ler integralmente a SPEC 1.14.
3. Ler todos os arquivos de `docs/stats/` em ordem numérica: 001 e depois 002. Não ignorar o 001 por conter uma regra antiga; usar 002 e a SPEC 1.14 como atualização explícita dessa regra.
4. Em qualquer novo passo material, criar um novo arquivo `003_...` em `docs/stats/`, com detalhes suficientes para continuidade, e incluí-lo no mesmo commit das alterações correspondentes.
5. Não executar a validação da fase 01 como parte deste registro; ela permanece uma pendência independente e deve ser tratada segundo as instruções vigentes do README e o conteúdo atual de `NEXT.sh`.

---

**Fim do registro 002.**
