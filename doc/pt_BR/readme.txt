KS NEWS ACCESSIBLE 0.2.7 para NVDA
Agregador simples de notícias, com janela própria e modo invisível.
As manchetes vêm da página que você cadastrou, a inicial ou a editoria,
na ordem dos destaques dela. O feed RSS só entra como reserva.
Feito para Kleber Salles (KS).

A ideia nova desta versão: o modo principal é uma janela própria, com
lista de sites e manchetes só com as setas. O modo invisível, de passear
pelas manchetes de qualquer janela só pela voz, continua como segunda
opção, com teclas novas. As antigas Insert mais Alt saíram.

COMO INSTALAR
Instale o arquivo ksNewsAccessible-0.2.7.nvda-addon pelo NVDA e
reinicie o NVDA. Instalando por cima da versão anterior, os seus
sites cadastrados continuam guardados. Já vêm cadastrados: G1, BBC News Brasil, CNN Brasil, Metrópoles,
Poder360, O Antagonista e GE Globo Esporte. Para quem já tinha sites
cadastrados, o GE entra uma única vez ao atualizar, sem apagar
cadastro nenhum; se você excluir o GE depois, ele não volta sozinho. Você pode excluir e cadastrar os seus.

ABRIR A JANELA PRINCIPAL
Pelo menu do NVDA, em Ferramentas, na entrada KS NEWS ACCESSIBLE,
dando Enter nela.
Ou de qualquer janela, com Control mais Alt mais Shift mais I, I de invisível. A mesma
combinação fecha a janela e volta para o modo invisível, anunciando
Modo invisível. Em muitos teclados, o AltGr do lado direito da barra de
espaço funciona como Control mais Alt, então Shift mais AltGr mais I
pode abrir e fechar a janela do mesmo jeito. O padrão gravado é
Control mais Alt mais Shift mais I, I de invisível. As matérias abertas ficam guardadas enquanto o NVDA
estiver aberto: ao reabrir a janela, você volta para onde estava.

NA JANELA PRINCIPAL
Setas para baixo e para cima passeiam pela lista, sem contagem.
Na lista de sites, Enter lista as manchetes do site escolhido. Se ainda
não tinha buscado, ele anuncia que está carregando. Ao entrar num site,
ele verifica sozinho, em segundo plano, se saiu notícia nova: se saiu,
coloca no topo, avisa quantas entraram e você continua na mesma
manchete. Essa verificação espera pelo menos três minutos entre uma e
outra no mesmo site, para não travar nem falar demais.
Na lista de manchetes, Enter abre a matéria em texto limpo, numa aba,
com o foco já no texto. Ao ficar pronta, ele anuncia quantos parágrafos
e cerca de quantas palavras vieram. A seleção da lista fica guardada:
voltando para as manchetes, você está na mesma manchete.
Control mais Tab percorre tudo que está aberto, em ciclo: a lista, a
matéria 1, a matéria 2, a matéria 3, e de volta para a lista. Control
mais Shift mais Tab faz o caminho contrário. Ele anuncia o número
certo e o título de cada matéria, e anuncia a lista ao voltar para ela.
Control mais F4 fecha a aba da matéria que está aberta, uma por vez,
mesmo com muitas matérias abertas. Ele anuncia só: aba fechada, sem
repetir o título da notícia. Fechando a última aba, você volta para a
lista de manchetes. Com o foco na lista, sem matéria em foco, Control
mais F4 fecha a janela principal, anunciando o fechamento, sem apagar
os sites cadastrados.
Control mais C copia a notícia. Na matéria, copia o texto inteiro, ou
só a parte selecionada. Na lista de manchetes, copia o título, o site
e o link.
Escape não fecha nada: só volta um passo por vez, da matéria para as
manchetes e das manchetes para os sites. Nos sites, ele só avisa que
você já está na lista de sites, sem fechar o programa por acidente.
Para fechar a janela, use Control mais F4 na lista, o botão Fechar,
o Alt mais F4 ou Control mais Alt mais Shift mais I para o modo
invisível.
F1 abre a ajuda com todas as teclas. Escape fecha a ajuda.
Tab passeia pelos botões: Cadastrar sites, Copiar notícia, Salvar
notícia, Notícias anteriores, Ajuda e Fechar. Os atalhos dos botões são
Alt mais C para cadastrar sites, Alt mais N para copiar notícia, Alt
mais S para salvar notícia, Alt mais A para notícias anteriores, Alt
mais J para ajuda e Alt mais F para fechar.
Salvar notícia guarda o texto num arquivo de texto na pasta Downloads,
com o título da notícia como nome do arquivo, e anuncia o nome salvo.
Na lista de manchetes, salva o título, o site, o resumo quando houver
e o link. Se já existir arquivo com o mesmo nome, ele salva com um
número no fim, sem apagar o anterior.
Notícias anteriores carrega manchetes mais antigas do site aberto,
acrescentando no fim da lista sem perder onde você estava, e anuncia
quantas entraram. Aperte de novo para trazer mais um lote. Quando o
site não tiver mais notícias anteriores para entregar, ele avisa.

MODO INVISÍVEL, COM A JANELA FECHADA
Control mais Shift mais Alt mais seta direita: próximo site cadastrado.
Ele anuncia o nome do site e a manchete onde você parou nele, sem
contagem. Ao focar o site, ele verifica sozinho se saiu notícia nova,
do mesmo jeito da janela. Passando do último site, volta ao primeiro
e avisa.
Control mais Shift mais Alt mais seta esquerda: site anterior. Passando
do primeiro, volta ao último e avisa.
Control mais Shift mais Alt mais seta para baixo: próxima manchete,
lida direto, sem contagem de posição.
Control mais Shift mais Alt mais seta para cima: manchete anterior.
Nas manchetes não dá volta: na última, ele anuncia que é a última e
fica nela, lembrando a tecla de notícias anteriores. Na primeira,
anuncia que é a primeira.
Control mais Shift mais Alt mais Enter: abre a manchete atual em texto
limpo, na janela do complemento, em aba.
Control mais Shift mais Alt mais Q: carrega notícias anteriores, mais
antigas, do site atual.
Control mais Shift mais Alt mais F1: abre a ajuda.
Control mais Alt mais Shift mais I, I de invisível: abre a janela principal.
Com a janela principal aberta, essas combinações não navegam por trás:
ele avisa Janela aberta, use as setas na lista. Dentro da janela, a
navegação é com as setas sozinhas.

CADASTRAR SITES
Na janela principal, o botão Cadastrar sites, ou Alt mais C, abre a
lista de sites cadastrados. Não há mais tecla global para o cadastro.
Adicionar site, Editar site e Excluir site cuidam do cadastro. Delete
também exclui o site selecionado, com confirmação. Escape fecha.
Alt mais A: adicionar site. Alt mais E: editar site. Alt mais X:
excluir site. Alt mais T: teclas de atalho. Alt mais F: fechar o
cadastro.
Para adicionar, dê um nome e cole o endereço da página inicial ou de
uma editoria de notícias, por exemplo a página de notícias da cidade.
As manchetes vêm dessa página exata, na ordem dos destaques dela, com
menu, rodapé, propaganda, jogos e horóscopo filtrados. Você não precisa
saber o endereço do RSS: se a página anunciar um feed, ele fica guardado
só como reserva. A reserva só aparece se a página falhar, render poucas
manchetes (aí ela completa a lista, sem repetir e com a página primeiro)
ou para trazer notícias anteriores.
Se você colar direto o endereço de um feed RSS, ele continua sendo a
fonte daquele site.
Só não salva se nem a página nem a reserva renderem manchetes, e aí ele
conta o que tentou. Nesse caso, tente colar o endereço de uma editoria
de notícias do site em vez da página inicial.
Os sites ficam guardados num arquivo chamado ksNewsFeedSites.json, na
pasta de configuração do NVDA.

TROCAR AS TECLAS DE ATALHO
Na janela de cadastro de sites, o botão Teclas de atalho, ou Alt
mais T, abre a lista das funções com a tecla atual de cada uma,
incluindo abrir e fechar a janela principal. Escolha a função com as
setas, aperte Alterar tecla e pressione a nova combinação. Se a
combinação já for de outra função do complemento, ele recusa e diz de
quem é, sem alterar nada. Escape cancela a captura. O botão Restaurar
padrões volta todas as teclas ao mapa desta versão. As alterações ficam
guardadas pelo próprio NVDA e também aparecem no menu do NVDA, em
Preferências, Definir comandos, categoria KS NEWS ACCESSIBLE. Quem
tinha trocado alguma tecla na versão anterior continua com a tecla
trocada valendo, junto do novo padrão. Quem não mexer usa as teclas
desta versão.

LIMITES HONESTOS
As manchetes são os destaques da página cadastrada, então podem vir
misturadas com destaques antigos que o site mantém na página, e a
verificação de notícias novas relê essa página. Se a página de um site
não abrir ou render poucas manchetes, o feed reserva cobre ou completa. Site que só mostra notícia depois de entrar com conta, ou que
monta a página só com programas no navegador, pode não render
manchetes; aí ele avisa o que tentou.
Abrir a matéria tenta vários caminhos, porque cada site guarda
o texto de um jeito: os dados estruturados da página, o bloco do corpo
da matéria, o bloco com mais texto corrido, a versão simplificada da
página e, por último, o resumo do feed. Se a primeira tentativa vier
vazia ou falhar, ele tenta de novo sozinho antes de desistir. Mesmo
assim, algumas matérias podem não abrir em texto limpo, por assinatura
ou verificação do site. Nesse caso a aba nunca fica vazia: mostra o
título, o resumo quando houver, o motivo com o endereço e o link da
matéria.
As manchetes e as matérias abertas ficam guardadas só na memória
enquanto o NVDA estiver aberto. Ao reiniciar o NVDA, a primeira
navegação busca de novo.
Este complemento é simples de propósito: sem marcações, sem pauta, sem
editorias e sem histórico.

Se alguma coisa falhar, anote o anúncio exato do NVDA e me mande, que a
gente corrige a partir dele.

Novidade da 0.2.7: a tecla Control mais W saiu e não fecha mais aba nem janela. Fechar aba fica só no Control mais F4, uma por vez e, na lista, o Control mais F4 fecha a janela; o Escape só volta um passo, sem fechar o programa por acidente. A 0.2.5 era a versão de publicação na loja de complementos do NVDA, sem mudança de uso em relação à 0.2.4. na 0.2.4 a matéria da manchete onde você para na lista é pré-carregada em segundo plano, para abrir na hora ao dar Enter. A abertura ficou mais rápida também em páginas grandes de portal e em matérias curtas.
