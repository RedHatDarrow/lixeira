# Relatórios de informações do host

Pasta destinada exclusivamente aos relatórios sanitizados gerados por `setup/tools/info/`.

Cada execução cria um arquivo novo, numerado e com timestamp. Não editar relatórios para alterar conclusões. Os relatórios devem omitir identificadores, caminhos pessoais, conteúdo arbitrário de arquivos, processos/argumentos, variáveis de ambiente e credenciais.

São evidências temporais, não especificações e não substituem `docs/stats/`.
O coletor 006 gera `004_fase04_validacao_somente_leitura_<timestamp>.txt`, com estados de compilação, testes e modos somente leitura da fase 04. O relatório não contém os textos completos de stdout/stderr.

O coletor 007 gera `005_fase05_validacao_somente_leitura_<timestamp>.txt`, contendo somente estados, códigos de saída e contagens. stdout/stderr completos não são preservados.

O coletor 008 gera `006_fase05_diagnostico_somente_leitura_<timestamp>.txt`, contendo apenas os identificadores estáticos de testes, classes de exceção e códigos de causa allowlisted. Mensagens e tracebacks brutos são descartados. Também registra a versão major/minor do Python e uma categoria estrutural do journal root, sem conteúdo, valores, hashes ou metadados brutos.
