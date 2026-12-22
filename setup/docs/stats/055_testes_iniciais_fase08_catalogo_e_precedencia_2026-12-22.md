# Registro de andamento 055 — testes iniciais isolados da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `ef9b11ba29f98824d89a43f98101db54f37fcefc`  
**Validação CI:** pendente

## 1. Escopo

Foi adicionada a suíte `tests/test_phase08.py` para testar as partes determinísticas da ferramenta `src/08_app_policy.py` sem chamar systemd, daemon-reload, instalação ou rollback no host.

## 2. Cobertura adicionada

A suíte cobre:
- leitura do catálogo real e os mapeamentos de serviço/scope do Kando;
- aceitação/rejeição de padrões exact/template/prefix e curingas;
- sobreposição hierárquica de prefixos e recusa de ambiguidade template/prefix em grupos distintos;
- precedência entre prefix, template e unidade exata, além de colisão de melhor correspondência;
- geração da regra genérica e dos overrides específicos, com verificação de group mapping;
- identificação de aplicações prioritárias sem unidade;
- round-trip de renderização TOML;
- rejeição de symlink, TOML inválido e traversal;
- conflitos com destinos desconhecidos e arquivos gerenciados alterados;
- remoção prevista de arquivos que saíram do catálogo e validação exata do arquivo legado do Kando.

Todos os testes usam fixtures e diretórios temporários. Nenhuma configuração instalada, catálogo, manifesto real, unidade systemd ou cgroup é alterado.

## 3. Limites atuais

Esta é a primeira camada de testes da fase 08, não a validação final do componente. Permanecem sem cobertura transacional:
- escrita CREATE/UPDATE/REMOVE e journal;
- rollback com prova de identidade device/inode;
- recuperação após falha entre gravação, reload e commit;
- substituição externa por novo inode com conteúdo idêntico;
- garantia de que status/dry-run não criam diretórios privados nem arquivos de lock;
- corridas de symlink/ancestry e verificações no-follow.

A `IdentityFileTransaction` atual continua inadequada como substituta isolada porque cobre CREATE/KEEP, enquanto o sync da fase 08 precisa UPDATE/REMOVE. O CLI de catálogo e `data/app-policy.toml` permanecem inalterados.

## 4. Próxima etapa

1. Executar a nova matriz CI e corrigir somente falhas demonstradas pelos testes.
2. Ampliar testes de transação antes de alterar produção.
3. Desenhar uma transação que associe a identidade do objeto antes/depois a cada operação e preserve snapshots anteriores para rollback condicional.
4. Separar o fluxo de leitura do lock/estado persistente sem enfraquecer a serialização das operações de escrita.

**Estado:** primeira suíte dedicada adicionada; CI pendente; nenhuma instalação/rollback ou interação com host realizada; fase 08 ainda não modificada em produção.

---

**Fim do registro 055.**
