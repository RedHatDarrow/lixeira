# OBJETIVO

Este arquivo serve para apontar para o diretório certo, onde você lerá todos os arquivos.

1. Abra o link 'PROJETO' na raiz do repositório. O link aponta para o diretório que servirá de base para nosso projeto atual.
2. Vá, então, até o diretório 'docs' e leia todos arquivos dentro dele.
3. Comece por 'SPEC.md' dentro de 'docs', que contém as especificações do projeto atual.
4. Vá até 'docs/stats/' e leia primeiro '001_estado_consolidado_setup.md', que é a consolidação-base do ciclo atual: decisões, marcos, evidências, riscos, pendências e próximo passo. Em seguida, leia todos os registros incrementais existentes (002, 003, 004...) em ordem numérica.
5. Leia integralmente o 001 e todos os registros incrementais 002+ presentes. O 001 não é o único arquivo permanente: após cada consolidação, novas etapas materiais voltam a ser registradas em arquivos numerados sequencialmente. O histórico de ciclos anteriores permanece no Git e os relatórios operacionais originais continuam em 'log/'.
6. Volte ao diretório 'PROJETO' e leia todos os arquivos de código fonte dentro do subdiretório 'src'.
7. Depois do código fonte, leia qualquer outro arquivo dentro do diretório 'src' que ainda não tenha lido.
8. Agora vá até o diretório 'log' dentro de 'PROJETO' e leia todos os arquivos. Os arquivos são numerados por prefixo. Leia-os na ordem. As informações podem ser incrementais, de modo que uma informação posterior sobrescreve uma anterior.
9. Leia todos arquivos dentro do diretório 'tests', que está dentro de 'PROJETO'.
10. Leia todos arquivos dentro do diretório 'tools', que está dentro de 'PROJETO'.
11. Leia todos arquivos dentro do diretório 'data', que está dentro de 'PROJETO'.
12. Por fim leia todos outros arquivos dentro de 'PROJETOS' ou qualquer um de seus subdiretórios que ainda não tenha sido lido, de modo que todos os arquivos tenham sido lidos.
13. Compreenda o 'PROJETO' como um todo e ofereça ao usuário o próximo passo do desenvolvimento do projeto.
14. Havendo necessidade de informações do sistema do usuário, crie um script coletor de informações dentro do diretório 'tools', dentro do subdiretório 'info', numerado, somente leitura, que não exponha de forma nenhuma informações privadas do usuário. Na dúvida, pergunte ao usuário. O script gerará informações para dentro da pasta 'log/info' que é subpasta de 'PROJETO'. Então a IA poderá acessar essas informações através do github.
15. Na raiz do repositório, havendo a necessidade de executar algum script de coleta de dados, ou qualquer que seja a necessidade de execução de comandos no sistema do usuário, deverá ser criado um script chamado 'NEXT.sh' contento todos os comandos necessários, logando qualquer eventual informação necessária para  past 'log'. Crie arquivos de log numerados.
16. Não havendo necessidade de executar comandos, o script 'NEXT.sh' deve, OBRIGATORIAMENTE, SER APAGADO antes do comite!
17. Faça um comite sempre que algo mudar no repositório. USE SEMPRE o branch 'MAIN' o 'MASTER', ou seja o branch principal. 
18. As suas interações de escrita, ou seja, qualquer leitura está fora, com o github, devem ocorrer por volta do segundo zero(0) de cada minuto, seja qual for o minuto do horário que você fizer. Meu script de 'pull' trabalha aproximadamente ao trinta(30) segundos de cada minuto. Essa sincronização é necessária para que não haja conflitos.
19. O comite com o 'NEXT.sh' deve estar no último comite antes de a IA/você falar interagir com o usuário para que ele não seja executado antes de uma modificação qualquer que você fizer. Veja suas próprias palavras abaixo de 1 a 5:
  Regra que vou aplicar daqui em diante
  1. Sem necessidade de interação com o host: NEXT.sh fica ausente. Deve ser removido antes do commit.
  2. Com necessidade de interação: preparo primeiro todas as alterações, testes e documentação sem NEXT.sh.
  3. Último commit antes de solicitar sua intervenção: adiciono o NEXT.sh, já apontando para o coletor definitivo.
  4. Não faço commits posteriores enquanto aguardo sua execução e envio dos resultados.
  5. Se a coleta revelar a necessidade de outra etapa no host, repito o mesmo procedimento.
20. NÃO ESQUEÇA! Sempre que necessário, atualize o arquio 'SPEC.md' se alguma mudança na especificação do projeto ocorreu, para que uma nova instância de IA leia e consiga implementa/seguir o projeto.
21. TAMBÉM, ao passo que o projeto avança, registre cada etapa material em um novo arquivo incremental em 'docs/stats/', usando a próxima numeração sequencial (002, 003, 004...). Não sobrescreva registros incrementais anteriores. Periodicamente, quando o volume ou a redundância tornar a leitura onerosa, faça um ciclo de compactação: incorpore no '001_estado_consolidado_setup.md' as informações ainda relevantes do 001 e de todos os incrementais; depois remova da árvore atual os incrementais já absorvidos e reinicie a sequência em 002. O histórico completo permanece recuperável no Git. O 001 é a consolidação-base do ciclo, não um arquivo que deve ser atualizado a cada etapa.
22. O 'README.md' da raiz é nosso protocolo de trabalho, não uma sugestão de leitura. Execute-o a cada passo que tomar em nosso projeto.
23. O ato de não seguir o protocolo estabelecido neste arquivo('README.md') significa comprometer a qualidade e a confiabilidade da continuidade do projeto.

$> tree
├── README.md
├── PROJETO
    ├── data
    ├── docs
    │   └── stats
    ├── log
    │   └── info
    ├── src
    ├── tests
    └── tools
        └── info
