# OBJETIVO

Este arquivo serve para apontar para o diretório certo, onde você lerá todos os arquivos.

1. Abra o link 'PROJETO' na raiz do repositório. O link aponta para o diretório que servirá de base para nosso projeto atual.
2. Vá, então, até o diretório 'docs' e leia todos arquivos dentro dele.
3. Comece por 'SPEC.md' dentro de 'docs', que contém as especificações do projeto atual.
4. Vá até o subdiretório 'stats', dentro de 'docs', que contém o status atual do projeto. Aquilo que já foi implementado de suas informações relacionadas.
5. Leia todos arquivos dentro de 'stats'. Os arquivos são numerados por prefixo. Leia-os na ordem. As informações podem ser incrementais, de modo que uma informação posterior sobrescreve uma anterior.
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
19. O comite com o 'NEXT.sh' deve estar no último comite antes de a IA/você falar interagir com o usuário para que ele não seja executado antes de uma modificação qualquer que você fizer.
20. NÃO ESQUEÇA! Sempre que necessário, atualize o arquio 'SPEC.md' se alguma mudança na especificação do projeto ocorreu, para que uma nova instância de IA leia e consiga implementa/seguir o projeto.
21. TAMBÉM, ao passo que o projeto, avança, e novas fases/passos são feitos, adicione um arquivo de status em 'docs/stats' especificando o que foi feito, o compasso do projeto, para uma nova instância de IA.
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
