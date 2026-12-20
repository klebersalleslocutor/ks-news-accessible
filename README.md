# KS NEWS ACCESSIBLE

Complemento para o NVDA, o leitor de telas gratuito para Windows, que transforma sites de notícias em leitura simples e rápida, só pelo teclado e pela voz.

Criado por **Kleber Salles (KS)**, produtor e locutor de rádio de Pouso Alegre, Minas Gerais, Brasil. Desenvolvido com a ajuda do Muse, assistente de inteligência artificial, a partir das ideias, dos testes e do julgamento pelo ouvido do próprio KS.

## O que ele faz

- Agregador simples de notícias: você cadastra os sites que acompanha colando só o endereço normal da página inicial ou de uma editoria. Não precisa saber o endereço do feed RSS; se a página anunciar um feed, ele fica guardado só como reserva.
- As manchetes vêm da página cadastrada, na ordem dos destaques dela, com menu, rodapé, propaganda, jogos e horóscopo filtrados, e sem contagem de posição antes de cada manchete.
- Enter na manchete abre a matéria em texto limpo, em abas, com vários caminhos de extração para achar o corpo do texto em cada portal. A manchete onde você para na lista é pré-carregada em segundo plano, para abrir praticamente na hora.
- Notícias novas entram sozinhas ao focar o site, e dá para carregar notícias anteriores, mais antigas, em lotes.
- Copiar a notícia, salvar em arquivo de texto na pasta Downloads e trocar todas as teclas de atalho do complemento, função por função.
- Já vem com sites brasileiros cadastrados, como G1, BBC News Brasil, CNN Brasil, Metrópoles, Poder360, O Antagonista e GE Globo Esporte. Você pode excluir e cadastrar os seus.

## Os dois modos

### Janela principal, o modo padrão

Abre pelo menu do NVDA, em Ferramentas, na entrada KS NEWS ACCESSIBLE, ou de qualquer janela com **Control+Alt+Shift+I**, I de invisível. A mesma combinação fecha a janela e volta para o modo invisível.

- Setas passeiam pela lista de sites; Enter lista as manchetes do site.
- Enter na manchete abre a matéria em aba de texto limpo.
- **Control+Tab** percorre tudo que está aberto, em ciclo: a lista e cada matéria. **Control+Shift+Tab** faz o caminho contrário.
- **Control+F4** fecha a aba da matéria aberta, uma por vez, mesmo com muitas matérias abertas, anunciando só: aba fechada. Na lista, sem matéria em foco, fecha a janela principal anunciando o fechamento, sem apagar os sites cadastrados.
- **Escape** não fecha nada: só volta um passo por vez, da matéria para as manchetes e das manchetes para os sites, sem fechar o programa por acidente.
- **Tab** passeia pelos botões: Cadastrar sites, Copiar notícia, Salvar notícia, Notícias anteriores, Ajuda e Fechar.
- **F1** abre a ajuda com todas as teclas.

### Modo invisível, a segunda opção

Com a janela principal fechada, de qualquer janela do Windows, só pela voz:

- **Control+Shift+Alt+setas esquerda e direita**: troca de site cadastrado.
- **Control+Shift+Alt+setas para cima e para baixo**: passeia pelas manchetes.
- **Control+Shift+Alt+Enter**: abre a manchete atual em texto limpo.
- **Control+Shift+Alt+Q**: carrega notícias anteriores do site atual.
- **Control+Shift+Alt+F1**: abre a ajuda.
- **Control+Alt+Shift+I**: abre a janela principal.

## Instalação

Pela loja de complementos do NVDA: menu do NVDA, Ferramentas, Loja de complementos, aba de complementos disponíveis, procure por KS NEWS ACCESSIBLE e instale. As atualizações chegam pela própria loja.

Também dá para instalar manualmente pelo arquivo `.nvda-addon` da página de versões deste repositório. Instalando por cima de uma versão anterior, os seus sites cadastrados continuam guardados.

Requer NVDA 2026.1 ou mais novo. Testado até o NVDA 2026.3.

## Manual

O manual completo, em português simples, está em `doc/pt_BR/readme.txt` neste repositório e dentro do complemento, na ajuda com F1.

## Licença

Software livre, distribuído sob a licença GNU General Public License, versão 2, GPL-2.0. Veja o arquivo `LICENSE`.

---

# KS NEWS ACCESSIBLE (English)

An add-on for NVDA, the free screen reader for Windows, that turns news websites into simple, fast reading using only the keyboard and speech.

Created by **Kleber Salles (KS)**, a radio producer and announcer from Pouso Alegre, Minas Gerais, Brazil. Developed with the help of Muse, an artificial intelligence assistant, based on KS's own ideas, testing and judgment by ear.

## Features

- A simple news aggregator: register the sites you follow by pasting the normal address of the home page or a news section. No need to know the RSS feed address; if the page advertises a feed, it is kept only as a fallback.
- Headlines come from the registered page itself, in the order of its highlights, with menus, footers, ads, games and horoscopes filtered out, and no position counting before each headline.
- Pressing Enter on a headline opens the article as clean text, in tabs, with several extraction paths to find the article body on each portal. The headline you stop on is preloaded in the background, so it opens almost instantly.
- New stories are added automatically when you focus a site, and older stories can be loaded in batches.
- Copy the story, save it as a text file in the Downloads folder, and reassign every shortcut key of the add-on, function by function.
- Comes with Brazilian news sites pre-registered. You can remove them and register your own.
- The interface and documentation are in Brazilian Portuguese.

## The two modes

### Main window, the default mode

Open it from the NVDA menu, Tools, KS NEWS ACCESSIBLE, or from any window with **Control+Alt+Shift+I**, I for invisible. The same combination closes the window and returns to invisible mode.

- Arrow keys move through the site list; Enter lists the site's headlines.
- Enter on a headline opens the article as clean text in a tab.
- **Control+Tab** cycles through everything open: the list and each article. **Control+Shift+Tab** goes the other way.
- **Control+F4** closes the open article tab, one at a time, even with many articles open. On the list, with no article focused, it closes the main window and announces it, without deleting registered sites.
- **Escape** closes nothing: it only steps back one level at a time, article to headlines and headlines to sites, without closing the program by accident.
- **Tab** moves through the buttons: Register sites, Copy story, Save story, Older stories, Help and Close.
- **F1** opens help with all keys.

### Invisible mode, the second option

With the main window closed, from any Windows window, by speech only:

- **Control+Shift+Alt+Left and Right arrows**: switch registered site.
- **Control+Shift+Alt+Up and Down arrows**: move through headlines.
- **Control+Shift+Alt+Enter**: open the current headline as clean text.
- **Control+Shift+Alt+Q**: load older stories from the current site.
- **Control+Shift+Alt+F1**: open help.
- **Control+Alt+Shift+I**: open the main window.

## Installation

From the NVDA Add-on Store: NVDA menu, Tools, Add-on Store, available add-ons tab, search for KS NEWS ACCESSIBLE and install. Updates arrive through the store itself.

You can also install manually from the `.nvda-addon` file on this repository's releases page. Installing over a previous version keeps your registered sites.

Requires NVDA 2026.1 or newer. Tested up to NVDA 2026.3.

## License

Free software, distributed under the GNU General Public License, version 2, GPL-2.0. See the `LICENSE` file.
