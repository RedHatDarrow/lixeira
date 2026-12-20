# OBJETIVO

Este arquivo serve para apontar para o diretório certo, onde você lerá todos os arquivos.

1. Abra o link 'PROJETO' na raiz do repositório. O link aponta para o diretório que servirá de base para nosso projeto atual.
2. Vá, então, até o diretório 'docs' e leia todos arquivos dentro dele.
3. Comece por 'SPEC.md' dentro de 'docs', que contém as especificaçõe do projeto atual.
4. Vá até o subdiretório 'stats', dentro de 'docs', que contém o status atual do projeto. Aquilo que já foi implementado de suas informações relacionadas.
5. Leia todos arquivos dentro de 'stats'. Os arquivos são numerados por prefixo. Leia-os na ordem. As informações podem ser incrementais, de modo que uma informação posterior sobreescreve uma anterior.
6. Volte ao diretório 'PROJETO' e leia todos os arquivos de código fonte dentro do subdiretório 'src'.
7. Despois do código fonte, leia qualquer outro arquivo dentro do diretório 'src' que ainda não tenha lido.
8. Agora vá até o diretório 'log' dentro de 'PROJETO' e leia todos os arquivos. Os arquivos são numerados por prefixo. Leia-os na ordem. As informações podem ser incrementais, de modo que uma informação posterior sobreescreve uma anterior.
9. Leia todos arquivos dentro do diretório 'tests', que está dentro de 'PROJETO'.
10. Leia todos arquivos dentro do diretório 'tools', que está dentro de 'PROJETO'.
11. Leia todos arquivos dentro do diretório 'data', que está dentro de 'PROJETO'.
12. Por fim leia todos outros arquivos dentro de 'PROJETOS' ou qualque um de seus subdiretórios que ainda não tenha sido lido, de modo que todos os arquivos tenham sido lidos.
13. Compreenda o 'PROJETO' como um todo e ofereça ao usuário o próximo passo do desenvolvimento do projeto.
14. Havendo necessidade de informações do sistema do usuário, crie um script dentro do diretório 'tools', dentro do subdiretório 'info', numerado, somente leitura, que não exponha de forma nenhuma informações privadas do usuário. Na dúvida, pergunte ao usuário. O script gerará informações para dentro da pasta 'log' que é supasta de 'PROJETO'. Então a IA poderá acessar essas informações através do github.
15. Na raiz do repositório, havendo a necessidade de executar algum script de coleta de dados, ou qualquer que seja a necessidade de execução de comandos no sistema do usuário, deverá ser criado um script chamado 'NEXT.sh' contento todos os comandos necessários. 
16. Não havendo nessecidade de executar comandos, o script 'NEXT.sh' deve, OBRIGATÓRIAMENTE, SER APAGADO antes do comite!
17. Faça um comite sempre que algo mudar no repositório.

$> tree -d
├── README.md
├── NEXT.sh
├── PROJETO
    ├── data
    ├── docs
    │   └── stats
    ├── log
    ├── src
    ├── tests
    └── tools
    │   └── info
