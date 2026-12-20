# KS NEWS ACCESSIBLE para NVDA
# Agregador simples de notícias, criado para Kleber Salles (KS).
# A fonte principal é a página cadastrada (inicial ou editoria), na ordem
# dos destaques dela. Feed RSS só entra como reserva, quando a página falha
# ou rende poucas manchetes.
#
# Modo principal, janela própria (menu Ferramentas do NVDA ou
# Control+Alt+Shift+I): lista de sites só com setas, Enter lista as
# manchetes, Enter na manchete abre a matéria em aba. Control+Tab alterna
# entre a lista e as matérias, Control+F4 fecha uma aba
# por vez e Escape só volta um passo, sem fechar a janela. Botões com Tab: cadastrar
# sites, copiar notícia, salvar notícia, notícias anteriores e ajuda.
#
# Modo invisível, segunda opção, de qualquer janela do Windows, só pela
# voz, e só com a janela principal fechada:
#   Control+Shift+Alt+seta direita/esquerda: próximo/anterior site
#   Control+Shift+Alt+seta baixo/cima: próxima/anterior manchete
#   Control+Shift+Alt+Enter: abre a manchete em texto limpo, em aba
#   Control+Shift+Alt+Q: carrega notícias anteriores (mais antigas)
#   Control+Shift+Alt+F1: ajuda
#   Control+Alt+Shift+I: abre e fecha a janela principal
# Ao trocar de site, verifica sozinho se saiu leva nova de notícias.

import gzip
import html
import ipaddress
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import globalPluginHandler
import globalVars
import inputCore
import gui
import ui
import wx
from scriptHandler import script


ADDON_CATEGORY = "KS NEWS ACCESSIBLE"
MAX_MANCHETES = 100
LOTE_MANCHETES = 25  # quantas manchetes aparecem antes de pedir anteriores
ESPERA_VERIFICACAO = 180  # segundos entre checagens automáticas por site
TEMPO_ESPERA = 15
TEMPO_MATERIA = 10  # por tentativa ao abrir matéria
PRAZO_MATERIA = 30  # teto total da cascata de abertura
MINIMO_MANCHETES_PAGINA = 8  # abaixo disso, o feed reserva complementa

# Sites que já vêm cadastrados. A página é a fonte principal ("feed" guarda
# o endereço principal por compatibilidade) e o RSS fica só de reserva.
SITES_PADRAO = [
	{"nome": "G1", "endereco": "https://g1.globo.com/", "feed": "https://g1.globo.com/", "tipo": "pagina", "reserva_feed": "https://g1.globo.com/rss/g1/", "reserva_tipo": "rss"},
	{"nome": "BBC News Brasil", "endereco": "https://www.bbc.com/portuguese", "feed": "https://www.bbc.com/portuguese", "tipo": "pagina", "reserva_feed": "https://feeds.bbci.co.uk/portuguese/rss.xml", "reserva_tipo": "rss"},
	{"nome": "CNN Brasil", "endereco": "https://www.cnnbrasil.com.br/", "feed": "https://www.cnnbrasil.com.br/", "tipo": "pagina", "reserva_feed": "https://www.cnnbrasil.com.br/feed/", "reserva_tipo": "rss"},
	{"nome": "Metrópoles", "endereco": "https://www.metropoles.com/", "feed": "https://www.metropoles.com/", "tipo": "pagina", "reserva_feed": "https://www.metropoles.com/feed", "reserva_tipo": "rss"},
	{"nome": "Poder360", "endereco": "https://www.poder360.com.br/", "feed": "https://www.poder360.com.br/", "tipo": "pagina", "reserva_feed": "https://www.poder360.com.br/feed/", "reserva_tipo": "rss"},
	{"nome": "O Antagonista", "endereco": "https://oantagonista.com.br/", "feed": "https://oantagonista.com.br/", "tipo": "pagina", "reserva_feed": "https://oantagonista.com.br/feed/", "reserva_tipo": "rss"},
	{"nome": "GE Globo Esporte", "endereco": "https://ge.globo.com/", "feed": "https://ge.globo.com/", "tipo": "pagina"},
]


# ---------------------------------------------------------------------------
# Limpeza de texto para a voz (Eloquence)
# ---------------------------------------------------------------------------

def _sem_acentos(texto):
	texto = unicodedata.normalize("NFKD", texto or "")
	texto = "".join(c for c in texto if not unicodedata.combining(c))
	return texto.lower().strip()


def _limpar_simbolos(texto):
	"""Remove símbolos que atrapalham a Eloquence, mantendo acentos."""
	if not texto:
		return ""
	trocas = {
		"\u00a0": " ", "\u202f": " ", "\u200b": "", "\u200c": "",
		"\u200d": "", "\ufeff": "", "\ufffd": "", "\u00ad": "",
		"“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
		"‘": "'", "’": "'", "‚": "'",
		"—": " - ", "–": " - ", "−": "-", "…": "...",
		"•": "-", "·": "-", "►": "-", "▶": "-", "→": "-", "←": "-",
		"★": "", "☆": "", "✓": "", "✔": "", "✗": "", "✘": "",
	}
	for original, substituto in trocas.items():
		texto = texto.replace(original, substituto)
	limpos = []
	for caractere in texto:
		categoria = unicodedata.category(caractere)
		if categoria in ("Co", "Cn"):
			continue
		if categoria.startswith("C") and caractere not in "\n\t":
			continue
		if categoria in ("So", "Sk") and caractere not in "°":
			continue
		limpos.append(caractere)
	texto = "".join(limpos)
	texto = re.sub(r"(?<=\s)\?+(?=\s)", " ", texto)
	texto = re.sub(r"\?{2,}", "?", texto)
	texto = re.sub(r"!{2,}", "!", texto)
	texto = re.sub(r"\.{4,}", "...", texto)
	texto = re.sub(r"[ ]{2,}", " ", texto)
	return texto


def _texto_limpo(texto):
	"""Tira HTML, entidades e símbolos, e junta os espaços."""
	if not texto:
		return ""
	texto = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", texto)
	texto = re.sub(r"(?s)<[^>]+>", " ", texto)
	texto = html.unescape(texto)
	texto = _limpar_simbolos(texto)
	return " ".join(texto.split()).strip()


# ---------------------------------------------------------------------------
# Rede, com segurança básica e diagnóstico curto
# ---------------------------------------------------------------------------

class ErroBusca(Exception):
	"""Erro de busca já com mensagem pronta para anunciar."""


def _url_segura(url):
	try:
		partes = urllib.parse.urlparse(url)
	except ValueError:
		return False
	if partes.scheme not in ("http", "https") or not partes.hostname:
		return False
	servidor = partes.hostname.lower().rstrip(".")
	if servidor == "localhost" or servidor.endswith((".local", ".internal", ".lan")):
		return False
	try:
		endereco = ipaddress.ip_address(servidor)
	except ValueError:
		return True
	return not (
		endereco.is_private or endereco.is_loopback or endereco.is_link_local
		or endereco.is_multicast or endereco.is_reserved or endereco.is_unspecified
	)


class _RedirecionamentoSeguro(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not _url_segura(newurl):
			raise urllib.error.URLError("redirecionamento para endereço não permitido")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _baixar(url, limite=4_000_000, tempo=TEMPO_ESPERA):
	"""Baixa um endereço público. Devolve (bytes, url_final, tipo)."""
	if not _url_segura(url):
		raise ErroBusca("Este endereço não parece ser de um site público. Endereço: %s" % url)
	pedido = urllib.request.Request(
		url,
		headers={
			"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
			"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.5",
			"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5",
			"Accept-Encoding": "gzip",
		},
	)
	abridor = urllib.request.build_opener(_RedirecionamentoSeguro())
	try:
		with abridor.open(pedido, timeout=tempo) as resposta:
			url_final = resposta.geturl()
			if not _url_segura(url_final):
				raise ErroBusca("O site redirecionou para um endereço não permitido.")
			tipo = (resposta.headers.get_content_type() or "").lower()
			dados = resposta.read(limite + 1)
			if (resposta.headers.get("Content-Encoding") or "").lower() == "gzip":
				try:
					dados = gzip.decompress(dados)
				except Exception:
					pass
	except urllib.error.HTTPError as erro:
		tipo_erro = ""
		try:
			tipo_erro = (erro.headers.get_content_type() or "").lower()
		except Exception:
			pass
		raise ErroBusca(
			"O site respondeu com erro %s. Tipo da resposta: %s. "
			"Endereço final: %s"
			% (erro.code, tipo_erro or "desconhecido", erro.geturl() or url)
		)
	except ErroBusca:
		raise
	except Exception as erro:
		raise ErroBusca(
			"Não consegui falar com o site agora. Motivo: %s. Endereço: %s"
			% (str(erro)[:120], url)
		)
	if len(dados) > limite:
		raise ErroBusca("A página é grande demais para o complemento processar. Endereço: %s" % url)
	return dados, url_final, tipo


def _decodificar(dados):
	for codificacao in ("utf-8", "cp1252", "latin-1"):
		try:
			return dados.decode(codificacao)
		except (UnicodeDecodeError, LookupError):
			continue
	return dados.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Feed RSS 2.0 e Atom
# ---------------------------------------------------------------------------

def _nome_local(tag):
	return tag.rsplit("}", 1)[-1].lower() if tag else ""


def _filho_texto(elemento, nomes):
	for filho in elemento:
		if _nome_local(filho.tag) in nomes:
			texto = "".join(filho.itertext()).strip()
			if texto:
				return texto
	return ""


def _link_do_item(elemento):
	# RSS: <link>endereço</link>. Atom: <link href="..." rel="alternate"/>.
	reserva = ""
	for filho in elemento:
		if _nome_local(filho.tag) != "link":
			continue
		href = (filho.get("href") or "").strip()
		rel = (filho.get("rel") or "alternate").lower()
		if href and rel == "alternate":
			return href
		if href and not reserva:
			reserva = href
		texto = "".join(filho.itertext()).strip()
		if texto.startswith("http"):
			return texto
	return reserva


def analisar_feed(dados):
	"""Lê RSS ou Atom e devolve a lista de manchetes, na ordem do feed."""
	if isinstance(dados, str):
		dados = dados.encode("utf-8", errors="replace")
	# Tira espaços e marca de ordem de bytes antes do XML.
	dados = dados.lstrip(b"\xef\xbb\xbf \t\r\n")
	try:
		raiz = ET.fromstring(dados)
	except ET.ParseError:
		return []
	itens = []
	vistos = set()
	for elemento in raiz.iter():
		if _nome_local(elemento.tag) not in ("item", "entry"):
			continue
		titulo = _texto_limpo(_filho_texto(elemento, ("title",)))
		link = _link_do_item(elemento).strip()
		if not titulo or not link or not _url_segura(link):
			continue
		chave = link
		if chave in vistos:
			continue
		vistos.add(chave)
		resumo = _texto_limpo(
			_filho_texto(elemento, ("description", "summary", "content"))
		)
		data = _texto_limpo(
			_filho_texto(elemento, ("pubdate", "published", "updated", "date"))
		)
		itens.append({
			"titulo": titulo,
			"link": link,
			"resumo": resumo[:600],
			"data": data,
		})
		if len(itens) >= MAX_MANCHETES:
			break
	return itens


def analisar_wpjson(dados):
	"""Lê a lista de matérias do WordPress (/wp-json/wp/v2/posts)."""
	if isinstance(dados, bytes):
		dados = _decodificar(dados)
	try:
		lista = json.loads(dados)
	except (ValueError, TypeError):
		return []
	if not isinstance(lista, list):
		return []
	itens = []
	vistos = set()
	for post in lista:
		if not isinstance(post, dict):
			continue
		titulo_bruto = post.get("title")
		if isinstance(titulo_bruto, dict):
			titulo_bruto = titulo_bruto.get("rendered") or ""
		titulo = _texto_limpo(str(titulo_bruto or ""))
		link = str(post.get("link") or "").strip()
		if not titulo or not link or not _url_segura(link) or link in vistos:
			continue
		vistos.add(link)
		resumo_bruto = post.get("excerpt")
		if isinstance(resumo_bruto, dict):
			resumo_bruto = resumo_bruto.get("rendered") or ""
		itens.append({
			"titulo": titulo,
			"link": link,
			"resumo": _texto_limpo(str(resumo_bruto or ""))[:600],
			"data": _texto_limpo(str(post.get("date") or "")),
		})
		if len(itens) >= MAX_MANCHETES:
			break
	return itens


def analisar_sitemap(dados):
	"""Lê sitemap de notícias. Só entram itens com título legível."""
	if isinstance(dados, str):
		dados = dados.encode("utf-8", errors="replace")
	dados = dados.lstrip(b"\xef\xbb\xbf \t\r\n")
	try:
		raiz = ET.fromstring(dados)
	except ET.ParseError:
		return []
	itens = []
	vistos = set()
	for elemento in raiz.iter():
		if _nome_local(elemento.tag) != "url":
			continue
		link = ""
		titulo = ""
		data = ""
		for filho in elemento.iter():
			nome = _nome_local(filho.tag)
			texto = "".join(filho.itertext()).strip()
			if nome == "loc" and texto and not link:
				link = texto
			elif nome == "title" and texto and not titulo:
				titulo = _texto_limpo(texto)
			elif nome in ("publication_date", "lastmod") and texto and not data:
				data = _texto_limpo(texto)
		# Sem título legível não vira manchete: endereço sozinho não diz nada.
		if len(titulo) < 20 or len(titulo.split()) < 3:
			continue
		if not link or not _url_segura(link) or link in vistos:
			continue
		vistos.add(link)
		itens.append({"titulo": titulo, "link": link, "resumo": "", "data": data})
		if len(itens) >= MAX_MANCHETES:
			break
	# Mais recentes primeiro, quando a data permite comparar.
	if itens and all(item["data"] for item in itens):
		itens.sort(key=lambda item: item["data"], reverse=True)
	return itens


def _subsitemaps(dados, url_base):
	"""Se for índice de sitemaps, devolve os endereços filhos prováveis."""
	if isinstance(dados, str):
		dados = dados.encode("utf-8", errors="replace")
	try:
		raiz = ET.fromstring(dados.lstrip(b"\xef\xbb\xbf \t\r\n"))
	except ET.ParseError:
		return []
	if _nome_local(raiz.tag) != "sitemapindex":
		return []
	filhos = []
	for elemento in raiz.iter():
		if _nome_local(elemento.tag) != "loc":
			continue
		texto = "".join(elemento.itertext()).strip()
		if texto:
			filhos.append(urllib.parse.urljoin(url_base, texto))
	# Notícias primeiro; no máximo três filhos, para não martelar o site.
	filhos.sort(key=lambda u: 0 if re.search(r"news|noticia|post|artigo", u, re.I) else 1)
	return filhos[:3]


_PALAVRAS_MENU = {
	"inicio", "home", "menu", "entrar", "login", "assine", "assinatura",
	"busca", "buscar", "contato", "fale conosco", "quem somos",
	"politica de privacidade", "politica de cookies", "politica de compliance",
	"termos de uso", "anuncie", "anuncie conosco", "publicidade",
	"assine ja", "minha conta", "sair", "cadastre-se", "newsletter",
	"facebook", "instagram", "twitter", "youtube", "whatsapp",
	"ver mais", "leia mais", "saiba mais", "clique aqui", "voltar",
	"ultimas noticias", "mais lidas", "ao vivo", "videos", "fotos",
	"esportes", "politica", "economia", "brasil", "mundo", "cidades",
	"perguntas frequentes", "horoscopo de hoje", "horoscopo",
}

# Trechos de classe/id/role que indicam menu, rodapé ou propaganda, não
# manchete. "header" sozinho não entra: muito cartão de notícia usa a tag
# header dentro do article, e isso é destaque de verdade.
_MARCAS_NAVEGACAO = re.compile(
	r"(^|[-_\s])(nav|menu|footer|rodape|sidebar|publicidade|advert|banner|"
	r"social|newsletter|breadcrumb|topbar|header-menu|site-header|"
	r"horoscopo|jogos?|games?|cookie|paywall|assinatura)([-_\s]|$)",
	re.I,
)

_TAGS_VAZIAS = {
	"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
	"meta", "param", "source", "track", "wbr",
}


class _ExtratorLinks(HTMLParser):
	"""Links da página com texto, título e contexto, na ordem da página.

	Guarda se o link está em menu/rodapé/propaganda (contexto ruim), se o
	texto vem de um título h1 a h4 e o texto alternativo de imagem, para a
	extração escolher a melhor versão de cada manchete sem repetir título.
	"""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.links = []
		self._pilha = []  # (tag, contexto_ruim, eh_titulo)
		self._atual = None
		self._ignorar = 0

	def _contexto_ruim(self, tag, atributos):
		if tag in ("nav", "footer", "form"):
			return True
		role = (atributos.get("role") or "").lower()
		if role in ("navigation", "contentinfo", "banner", "search"):
			return True
		marcas = " ".join(
			str(atributos.get(nome) or "")
			for nome in ("class", "id", "aria-label")
		)
		if marcas and _MARCAS_NAVEGACAO.search(marcas):
			# Dentro de article/main, classe com "banner" pode ser o cartão
			# de destaque; só descarta fora do conteúdo principal.
			dentro_conteudo = any(t in ("article", "main") for t, _, _ in self._pilha)
			if not dentro_conteudo:
				return True
		return False

	def handle_starttag(self, tag, attrs):
		atributos = dict(attrs)
		if tag in ("script", "style", "noscript", "svg", "iframe", "template"):
			self._ignorar += 1
		ruim = any(item[1] for item in self._pilha) or self._contexto_ruim(tag, atributos)
		eh_titulo = tag in ("h1", "h2", "h3", "h4") or any(item[2] for item in self._pilha)
		if tag == "a" and not self._ignorar and self._atual is None:
			self._atual = {
				"href": atributos.get("href") or "",
				"partes": [],
				"titulo_attr": (atributos.get("title") or "").strip(),
				"aria": (atributos.get("aria-label") or "").strip(),
				"alt": "",
				"ruim": ruim,
				"titulo_html": eh_titulo,
			}
		elif tag == "img" and self._atual is not None and not self._ignorar:
			alt = (atributos.get("alt") or "").strip()
			if alt and not self._atual["alt"]:
				self._atual["alt"] = alt
		elif self._atual is not None and eh_titulo:
			self._atual["titulo_html"] = True
		if tag not in _TAGS_VAZIAS:
			self._pilha.append((tag, ruim, eh_titulo))

	def handle_startendtag(self, tag, attrs):
		if tag == "img" and self._atual is not None and not self._ignorar:
			alt = (dict(attrs).get("alt") or "").strip()
			if alt and not self._atual["alt"]:
				self._atual["alt"] = alt

	def handle_endtag(self, tag):
		if tag in ("script", "style", "noscript", "svg", "iframe", "template"):
			if self._ignorar:
				self._ignorar -= 1
		if tag == "a" and self._atual is not None:
			atual = self._atual
			atual["texto"] = " ".join(" ".join(atual.pop("partes")).split())
			if atual["href"] and (atual["texto"] or atual["titulo_attr"] or atual["aria"] or atual["alt"]):
				self.links.append(atual)
			self._atual = None
		# Desempilha até a tag fechada; HTML de portal nem sempre fecha tudo.
		for indice in range(len(self._pilha) - 1, -1, -1):
			if self._pilha[indice][0] == tag:
				del self._pilha[indice:]
				break

	def handle_data(self, dados):
		if self._atual is not None and not self._ignorar:
			self._atual["partes"].append(dados)


def _dominio_principal(servidor):
	partes = (servidor or "").lower().split(".")
	if len(partes) >= 3 and partes[-2] in ("com", "org", "net", "gov", "edu") and len(partes[-1]) == 2:
		return ".".join(partes[-3:])
	if len(partes) >= 2:
		return ".".join(partes[-2:])
	return servidor or ""


def _limpar_titulo_pagina(texto):
	"""Limpa o título de um cartão da página para a voz ler uma vez só."""
	titulo = _limpar_simbolos(html.unescape(texto or "")).strip(" -|")
	titulo = " ".join(titulo.split())
	# Prefixos de acessibilidade visual que não são a manchete.
	titulo = re.sub(
		r"^(imagem|foto|video|vídeo)\s+(representando|da|do|de)\s+(a\s+)?(materia|matéria|noticia|notícia)\s*:\s*",
		"", titulo, flags=re.I,
	)
	titulo = re.sub(r"^(visualizar|ler|abrir)\s+(noticia|notícia|materia|matéria)\s*[:\-]?\s+", "", titulo, flags=re.I)
	titulo = re.sub(r"^(video|vídeo)\s*,\s*", "", titulo, flags=re.I)
	titulo = re.sub(r",\s*duration\s+[\d:,.]+\s*$", "", titulo, flags=re.I)
	titulo = titulo.strip(" -|")
	# Título repetido duas vezes no mesmo link (title + texto visível).
	metade = len(titulo) // 2
	if metade > 12 and titulo[:metade].strip() == titulo[metade:].strip():
		titulo = titulo[:metade].strip()
	else:
		palavras = titulo.split()
		for corte in range(len(palavras) // 2, 2, -1):
			if palavras[:corte] == palavras[corte:corte * 2] and corte * 2 == len(palavras):
				titulo = " ".join(palavras[:corte])
				break
	return titulo.strip(" -|.")


def _chave_link(url):
	"""Chave de comparação de endereço, ignorando rastreio na consulta."""
	try:
		partes = urllib.parse.urlparse(url or "")
	except ValueError:
		return (url or "").strip().lower()
	caminho = (partes.path or "/").rstrip("/") or "/"
	consulta = ""
	# Endereço curto costuma guardar o id da matéria na consulta (?p=123).
	if len(caminho) < 12 and partes.query:
		consulta = "?" + partes.query
	return "%s://%s%s%s" % (
		partes.scheme.lower(), (partes.hostname or "").lower(), caminho, consulta,
	)


def _chave_titulo(titulo):
	return re.sub(r"[^a-z0-9]+", " ", _sem_acentos(titulo or "")).strip()


def _mesclar_manchetes(principais, complementares, limite=MAX_MANCHETES):
	"""Principais primeiro, na ordem delas; complementares só sem repetir."""
	itens = []
	links = set()
	titulos = set()
	for item in list(principais or []) + list(complementares or []):
		chave_link = _chave_link(item.get("link", ""))
		chave_titulo = _chave_titulo(item.get("titulo", ""))
		if not chave_link or chave_link in links:
			continue
		if chave_titulo and chave_titulo in titulos:
			continue
		links.add(chave_link)
		if chave_titulo:
			titulos.add(chave_titulo)
		itens.append(item)
		if len(itens) >= limite:
			break
	return itens


def extrair_manchetes_pagina(html_texto, url_base):
	"""Manchetes da página cadastrada, na ordem dos destaques dela.

	Descarta menu, rodapé, propaganda, editorias e jogos/horóscopo; quando o
	mesmo endereço aparece como foto e como título, fica a melhor versão do
	título, na posição do primeiro destaque.
	"""
	extrator = _ExtratorLinks()
	try:
		extrator.feed(html_texto or "")
		extrator.close()
	except Exception:
		pass
	dominio_base = _dominio_principal(urllib.parse.urlparse(url_base).hostname)
	candidatos = {}  # chave do link -> [posição, pontos, item]
	ordem = 0
	for link in extrator.links:
		if link.get("ruim"):
			continue
		url = urllib.parse.urljoin(url_base, (link.get("href") or "").strip())
		partes = urllib.parse.urlparse(url)
		if partes.scheme not in ("http", "https"):
			continue
		if _dominio_principal(partes.hostname) != dominio_base:
			continue
		caminho = partes.path or "/"
		if caminho in ("/", "") or len(caminho) < 8:
			continue
		if re.search(r"\.(jpg|jpeg|png|gif|svg|css|js|ico|mp4|mp3|pdf)$", caminho, re.I):
			continue
		if re.search(
			r"/(login|entrar|assine|assinatura|cadastro|busca|search|tag|tags|autor|autores|colunista|newsletter|contato|privacidade|termos|horoscopo|jogos|games|anuncie|quem-somos|podcasts?|videos?)/?$",
			caminho, re.I,
		):
			continue
		if re.search(r"/(horoscopo|jogos|games)/", caminho, re.I):
			continue
		# Melhor texto do link: visível, depois título/aria, depois alt.
		opcoes = [
			_limpar_titulo_pagina(link.get("texto")),
			_limpar_titulo_pagina(link.get("titulo_attr")),
			_limpar_titulo_pagina(link.get("aria")),
			_limpar_titulo_pagina(link.get("alt")),
		]
		titulo = ""
		fonte_titulo = 3
		for indice_opcao, opcao in enumerate(opcoes):
			if re.search(r"\.(jpg|jpeg|png|gif|webp)\b", opcao, re.I):
				continue  # crédito/nome de arquivo de foto não é manchete
			if len(opcao) >= 18 and len(opcao.split()) >= 3:
				titulo = opcao
				fonte_titulo = indice_opcao
				break
		if not titulo:
			titulo = max(opcoes, key=len)
		minimo = 18 if link.get("titulo_html") else 28
		if len(titulo) < minimo or len(titulo.split()) < (3 if link.get("titulo_html") else 4):
			continue
		chave_titulo = _sem_acentos(titulo)
		if chave_titulo in _PALAVRAS_MENU:
			continue
		if (
			chave_titulo[0].isdigit()
			or "clique para" in chave_titulo
			or "link para" in chave_titulo
			or chave_titulo.startswith(("acesse ", "saiba como ", "veja como se cadastrar", "jogo "))
		):
			continue
		segmentos = [trecho for trecho in caminho.split("/") if trecho]
		# Editoria/seção: caminho curto terminando em barra e título curto.
		if caminho.endswith("/") and len(segmentos) <= 3 and len(titulo) < 45 and not link.get("titulo_html"):
			continue
		if (
			caminho.endswith("/") and len(segmentos) <= 2 and len(titulo) < 45
			and segmentos and len(segmentos[-1]) < 28
		):
			continue
		url_limpa = urllib.parse.urlunparse(
			(partes.scheme, partes.netloc, partes.path, "", partes.query if len(caminho) < 12 else "", "")
		)
		pontos = 0
		if fonte_titulo <= 1:
			pontos += 3  # texto visível/título vence alt de foto do mesmo link
		elif fonte_titulo == 2:
			pontos += 1
		if link.get("titulo_html"):
			pontos += 4
		if 30 <= len(titulo) <= 160:
			pontos += 2
		if len(segmentos) >= 2 and len(segmentos[-1]) >= 18:
			pontos += 2  # endereço com cara de matéria, não de seção
		if re.search(r"\d{4,}|\.html?$", caminho, re.I):
			pontos += 1
		chave = _chave_link(url_limpa)
		ordem += 1
		if chave in candidatos:
			if pontos > candidatos[chave][1]:
				candidatos[chave][1] = pontos
				candidatos[chave][2] = {"titulo": titulo, "link": url_limpa, "resumo": "", "data": ""}
			continue
		candidatos[chave] = [ordem, pontos, {"titulo": titulo, "link": url_limpa, "resumo": "", "data": ""}]
	itens = [item for _, _, item in sorted(candidatos.values(), key=lambda valor: valor[0])]
	# Mesmo título em endereços diferentes (foto, vídeo, destaque repetido).
	return _mesclar_manchetes(itens, [], limite=80)


def buscar_manchetes(url_feed, tipo="rss", tempo=TEMPO_ESPERA):
	"""Busca manchetes conforme o tipo guardado do site."""
	dados, url_final, tipo_resposta = _baixar(url_feed, tempo=tempo)
	if tipo == "wpjson":
		itens = analisar_wpjson(dados)
	elif tipo == "sitemap":
		itens = analisar_sitemap(dados)
		if not itens:
			for filho in _subsitemaps(dados, url_final):
				if not _url_segura(filho):
					continue
				try:
					dados_filho, _, _ = _baixar(filho, tempo=tempo)
				except ErroBusca:
					continue
				itens = analisar_sitemap(dados_filho)
				if itens:
					break
	elif tipo == "pagina":
		itens = extrair_manchetes_pagina(_decodificar(dados), url_final)
	else:
		itens = analisar_feed(dados)
	if not itens:
		raise ErroBusca(
			"O endereço abriu, mas não achei manchetes nele. "
			"Endereço: %s. Tipo da resposta: %s."
			% (url_final, tipo_resposta or "desconhecido")
		)
	return itens


def _url_com_parametro(url, nome, valor):
	partes = urllib.parse.urlparse(url)
	consulta = dict(urllib.parse.parse_qsl(partes.query, keep_blank_values=True))
	consulta[nome] = str(valor)
	return urllib.parse.urlunparse(partes._replace(query=urllib.parse.urlencode(consulta)))


def buscar_manchetes_antigas(url_feed, tipo, pagina, links_conhecidos):
	"""Tenta a página seguinte de notícias antigas. Devolve só itens novos.

	WordPress (feed e JSON) pagina com paged/page; página inicial costuma
	aceitar /page/N/ ou ?page=N; sitemap de notícias junta os filhos do
	índice. Se nenhum caminho trouxer item novo, devolve lista vazia, que
	quem chama anuncia como fim das notícias anteriores.
	"""
	if pagina < 2:
		return []
	candidatos = []
	if tipo == "wpjson":
		candidatos = [_url_com_parametro(url_feed, "page", pagina)]
	elif tipo == "pagina":
		partes = urllib.parse.urlparse(url_feed)
		base = partes.path.rstrip("/")
		for caminho in ("/page/%d/" % pagina, "/pagina/%d/" % pagina):
			candidatos.append(urllib.parse.urlunparse(
				partes._replace(path=base + caminho, query="")))
		candidatos.append(_url_com_parametro(url_feed, "page", pagina))
		candidatos.append(_url_com_parametro(url_feed, "paged", pagina))
	elif tipo == "sitemap":
		if pagina > 2:
			return []
		try:
			dados, url_final, _ = _baixar(url_feed)
		except ErroBusca:
			return []
		itens = []
		for filho in _subsitemaps(dados, url_final):
			if not _url_segura(filho):
				continue
			try:
				dados_filho, _, _ = _baixar(filho)
			except ErroBusca:
				continue
			for item in analisar_sitemap(dados_filho):
				if item["link"] not in links_conhecidos:
					itens.append(item)
					links_conhecidos.add(item["link"])
		return itens
	else:  # rss
		candidatos = [
			_url_com_parametro(url_feed, "paged", pagina),
			_url_com_parametro(url_feed, "page", pagina),
		]
	for candidato in candidatos:
		try:
			dados, url_final, _ = _baixar(candidato)
		except ErroBusca:
			continue
		if tipo == "wpjson":
			itens = analisar_wpjson(dados)
		elif tipo == "pagina":
			itens = extrair_manchetes_pagina(_decodificar(dados), url_final)
		else:
			itens = analisar_feed(dados)
		novos = [i for i in itens if i["link"] not in links_conhecidos]
		if novos:
			return novos
	return []


def _parece_feed(url):
	"""O endereço colado já é um feed/sitemap/WordPress, não uma página?"""
	try:
		caminho = urllib.parse.urlparse(url or "").path.lower()
	except ValueError:
		return False
	return bool(re.search(
		r"(^|/)(feed|rss|atom|wp-json|sitemap[^/]*)(/|$|\.)|\.(xml|rss|atom)$",
		caminho,
	))


def buscar_manchetes_site(site, tempo=TEMPO_ESPERA):
	"""Manchetes do site: página cadastrada primeiro, feed só de reserva.

	Com manchetes suficientes da página, o feed nem é buscado: quem manda é
	o destaque da página. Página fraca é complementada pelo feed, sem
	repetir; página que falha cai para o feed guardado.
	"""
	tipo = site.get("tipo", "rss")
	erro_principal = None
	try:
		itens = buscar_manchetes(site["feed"], tipo=tipo, tempo=tempo)
	except ErroBusca as erro:
		itens = []
		erro_principal = erro
	if tipo != "pagina":
		if itens:
			return itens
		raise erro_principal or ErroBusca("Não achei manchetes neste site.")
	if len(itens) >= MINIMO_MANCHETES_PAGINA:
		return itens
	reserva = (site.get("reserva_feed") or "").strip()
	if reserva and reserva != site.get("feed"):
		try:
			itens_reserva = buscar_manchetes(
				reserva, tipo=site.get("reserva_tipo", "rss"), tempo=tempo,
			)
		except ErroBusca:
			itens_reserva = []
		mescladas = _mesclar_manchetes(itens, itens_reserva)
		if mescladas:
			return mescladas
	if itens:
		return itens
	raise erro_principal or ErroBusca(
		"A página cadastrada abriu, mas não achei manchetes nela. "
		"Endereço: %s" % site.get("feed", "")
	)


def buscar_manchetes_antigas_site(site, pagina, links_conhecidos):
	"""Notícias anteriores: paginação da página e, se não render, do feed."""
	conhecidos = {_chave_link(link) for link in links_conhecidos}
	itens = buscar_manchetes_antigas(
		site["feed"], site.get("tipo", "rss"), pagina, set(links_conhecidos),
	)
	itens = [i for i in itens if _chave_link(i["link"]) not in conhecidos]
	if itens:
		return _mesclar_manchetes(itens, [])
	reserva = (site.get("reserva_feed") or "").strip()
	if site.get("tipo") == "pagina" and reserva and reserva != site.get("feed"):
		itens = buscar_manchetes_antigas(
			reserva, site.get("reserva_tipo", "rss"), pagina, set(links_conhecidos),
		)
		itens = [i for i in itens if _chave_link(i["link"]) not in conhecidos]
		return _mesclar_manchetes(itens, [])
	return []


class _DescobridorFeed(HTMLParser):
	"""Procura o link de RSS/Atom anunciado na página do site."""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.candidatos = []

	def handle_starttag(self, tag, attrs):
		if tag != "link":
			return
		atributos = dict(attrs)
		rel = (atributos.get("rel") or "").lower()
		tipo = (atributos.get("type") or "").lower()
		href = (atributos.get("href") or "").strip()
		if not href:
			return
		parece_feed = (
			"rss" in tipo or "atom" in tipo or "xml" in tipo
			or re.search(r"(feed|rss|atom)", href, re.I)
		)
		if parece_feed and ("alternate" in rel or "feed" in rel):
			self.candidatos.append(href)


_CAMINHOS_FEED = (
	"feed", "rss", "feed.xml", "rss.xml", "atom.xml", "index.xml",
	"noticias/feed", "ultimas-noticias/feed", "feeds/posts/default",
)

_CAMINHOS_SITEMAP = ("news-sitemap.xml", "sitemap-news.xml", "sitemap.xml")


def _candidatos(endereco, caminhos, incluir_consulta_feed=False):
	"""Endereços candidatos na raiz e no caminho colado, sem repetir."""
	partes = urllib.parse.urlparse(endereco)
	raiz = "%s://%s/" % (partes.scheme, partes.netloc)
	bases = [raiz]
	caminho = partes.path or "/"
	if caminho not in ("/", ""):
		base_caminho = urllib.parse.urlunparse(
			(partes.scheme, partes.netloc, caminho.rstrip("/") + "/", "", "", "")
		)
		if base_caminho != raiz:
			bases.append(base_caminho)
	vistos = set()
	candidatos = []
	for base in bases:
		for trecho in caminhos:
			url = urllib.parse.urljoin(base, trecho)
			if url not in vistos and _url_segura(url):
				vistos.add(url)
				candidatos.append(url)
		if incluir_consulta_feed:
			url = base + "?feed=rss2"
			if url not in vistos and _url_segura(url):
				vistos.add(url)
				candidatos.append(url)
	return candidatos


def descobrir_feed(endereco):
	"""
	Cadastro a partir do endereço colado, com a página como fonte principal.

	Devolve (campos_do_site, manchetes, descrição). Colando a página inicial
	ou uma editoria, as manchetes vêm dela, na ordem dos destaques; o feed
	anunciado ou achado nos caminhos comuns fica guardado só como reserva,
	para complementar página fraca, cobrir falha da página e trazer
	notícias anteriores. Colando direto um feed, ele continua sendo a fonte.
	"""
	endereco = (endereco or "").strip()
	if not endereco:
		raise ErroBusca("Cole o endereço do site, de uma editoria ou do feed.")
	if "://" not in endereco:
		endereco = "https://" + endereco
	if not _url_segura(endereco):
		raise ErroBusca("Este endereço não parece ser de um site público. Endereço: %s" % endereco)
	tentados = set()
	dados_pagina = None
	url_pagina = endereco
	erro_pagina = None
	itens_pagina = []
	try:
		dados, url_final, tipo_resposta = _baixar(endereco)
		tentados.add(url_final)
		url_pagina = url_final
		itens_feed_direto = analisar_feed(dados)
		if itens_feed_direto and (
			_parece_feed(url_final)
			or "xml" in (tipo_resposta or "")
			or "rss" in (tipo_resposta or "")
			or "atom" in (tipo_resposta or "")
		):
			campos = {"feed": url_final, "tipo": "rss"}
			return campos, itens_feed_direto, "Você colou o feed direto, vou ler as manchetes dele"
		dados_pagina = dados
		itens_pagina = extrair_manchetes_pagina(_decodificar(dados), url_pagina)
	except ErroBusca as erro:
		erro_pagina = str(erro)

	def tentar(url, tipo, tempo=6):
		if url in tentados or not _url_segura(url):
			return None
		tentados.add(url)
		try:
			return buscar_manchetes(url, tipo=tipo, tempo=tempo)
		except ErroBusca:
			return None

	def procurar_reserva(profunda):
		"""Acha um feed para reserva. Devolve (url, tipo, itens) ou None."""
		# Feed anunciado na própria página cadastrada.
		if dados_pagina is not None:
			descobridor = _DescobridorFeed()
			try:
				descobridor.feed(_decodificar(dados_pagina))
			except Exception:
				pass
			for candidato in descobridor.candidatos:
				url_feed = urllib.parse.urljoin(url_pagina, candidato)
				itens = tentar(url_feed, "rss", tempo=10)
				if itens:
					return url_feed, "rss", itens
		if not profunda:
			return None
		for url_feed in _candidatos(endereco, _CAMINHOS_FEED, incluir_consulta_feed=True):
			itens = tentar(url_feed, "rss", tempo=4)
			if itens:
				return url_feed, "rss", itens
		for url_wp in _candidatos(
			endereco,
			("wp-json/wp/v2/posts?per_page=50", "?rest_route=/wp/v2/posts&per_page=50"),
		):
			itens = tentar(url_wp, "wpjson", tempo=6)
			if itens:
				return url_wp, "wpjson", itens
		for url_mapa in _candidatos(endereco, _CAMINHOS_SITEMAP):
			itens = tentar(url_mapa, "sitemap", tempo=6)
			if itens:
				return url_mapa, "sitemap", itens
		return None

	# Página forte: ela manda, feed anunciado fica só de reserva.
	if len(itens_pagina) >= MINIMO_MANCHETES_PAGINA:
		campos = {"feed": url_pagina, "tipo": "pagina"}
		descricao = "Vou ler as manchetes da página que você cadastrou, na ordem dos destaques dela"
		reserva = procurar_reserva(profunda=False)
		if reserva:
			campos["reserva_feed"], campos["reserva_tipo"] = reserva[0], reserva[1]
			descricao += ". O feed do site fica só de reserva"
		return campos, itens_pagina, descricao

	# Página fraca ou que não abriu: procura reserva para complementar/cobrir.
	reserva = procurar_reserva(profunda=True)
	if reserva:
		url_reserva, tipo_reserva, itens_reserva = reserva
		campos = {
			"feed": url_pagina, "tipo": "pagina",
			"reserva_feed": url_reserva, "reserva_tipo": tipo_reserva,
		}
		if itens_pagina:
			return (
				campos,
				_mesclar_manchetes(itens_pagina, itens_reserva),
				"A página que você cadastrou rendeu poucas manchetes, "
				"completei com o feed do site, sem repetir. A página continua primeiro",
			)
		return (
			campos, itens_reserva,
			"Não achei manchetes na página que você cadastrou agora, "
			"vou usar o feed do site e tentar a página de novo nas próximas buscas",
		)

	if len(itens_pagina) >= 3:
		campos = {"feed": url_pagina, "tipo": "pagina"}
		return (
			campos, itens_pagina,
			"Vou ler as manchetes da página que você cadastrou, na ordem dos destaques dela",
		)

	diagnostico = (
		"Não achei manchetes neste site. Tentei as manchetes da página que "
		"você cadastrou, o feed anunciado nela, os endereços comuns de feed, "
		"o sistema WordPress e o mapa de notícias. "
		"Confira se o endereço abre no navegador ou cole o endereço de uma "
		"editoria de notícias do site. Endereço: %s" % endereco
	)
	if erro_pagina:
		diagnostico += " A página também não abriu daqui: %s" % erro_pagina
	raise ErroBusca(diagnostico)


# ---------------------------------------------------------------------------
# Texto limpo da matéria, em cascata
#
# Cada site guarda o texto de um jeito: dados estruturados, article/main,
# div com classe própria (entry-content, corpoNoticia, divNoticia...),
# texto solto sem p, página montada por script com versão AMP, ou só o
# resumo do feed. A extração tenta cada caminho e aceita o primeiro com
# texto suficiente; nenhum degrau sozinho decide que a matéria não existe.
# ---------------------------------------------------------------------------

_MINIMO_TEXTO = 400  # caracteres de parágrafos reais para aceitar um degrau


class _No:
	"""Nó simples da página: tag, atributos e filhos (nós ou textos)."""

	__slots__ = ("tag", "atributos", "filhos", "pai", "_identificacao", "_fora")

	def __init__(self, tag, atributos, pai=None):
		self.tag = tag
		self.atributos = atributos
		self.filhos = []
		self.pai = pai
		self._identificacao = None
		self._fora = None

	def identificacao(self):
		# Calculada uma vez por nó: a extração consulta a identificação
		# de milhares de nós várias vezes na mesma página.
		if self._identificacao is None:
			self._identificacao = _sem_acentos(
				"%s %s" % (self.atributos.get("class", ""), self.atributos.get("id", ""))
			)
		return self._identificacao


class _ArvorePagina(HTMLParser):
	"""Monta a árvore da página e colhe título, JSON-LD e link AMP."""

	_VAZIAS = {
		"area", "base", "br", "col", "embed", "hr", "img", "input",
		"link", "meta", "param", "source", "track", "wbr",
	}
	# Tags que se fecham sozinhas quando outra igual abre (HTML solto).
	_FECHA_SOZINHA = {"p", "li", "tr", "td", "th", "option", "dt", "dd"}

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.raiz = _No("documento", {})
		self._pilha = [self.raiz]
		self.titulo_pagina = ""
		self.titulo_social = ""
		self.descricao = ""
		self.scripts_json = []
		self.url_amp = ""
		self._capturando_titulo = False
		self._capturando_json = False
		self._partes = []

	def handle_starttag(self, tag, attrs):
		atributos = dict(attrs)
		if tag == "title":
			self._capturando_titulo = True
			self._partes = []
		elif tag == "meta":
			propriedade = (atributos.get("property") or atributos.get("name") or "").lower()
			conteudo = (atributos.get("content") or "").strip()
			if propriedade in ("og:title", "twitter:title") and conteudo:
				self.titulo_social = conteudo
			elif propriedade in (
						"og:description", "twitter:description", "description"
				) and conteudo and len(conteudo) > len(self.descricao):
					self.descricao = conteudo
		elif tag == "link":
			rel = (atributos.get("rel") or "").lower()
			if "amphtml" in rel and atributos.get("href"):
				self.url_amp = atributos["href"].strip()
		elif tag == "script" and (atributos.get("type") or "").lower() in (
				"application/ld+json", "application/json"):
			self._capturando_json = True
			self._partes = []
		if tag in self._FECHA_SOZINHA and self._pilha[-1].tag == tag:
			self._pilha.pop()
		no = _No(tag, atributos, self._pilha[-1])
		self._pilha[-1].filhos.append(no)
		if tag == "br":
			no.filhos.append("\n")
		if tag not in self._VAZIAS:
			self._pilha.append(no)

	def handle_startendtag(self, tag, attrs):
		self.handle_starttag(tag, attrs)
		if tag not in self._VAZIAS and len(self._pilha) > 1:
			self._pilha.pop()

	def handle_endtag(self, tag):
		if tag == "title" and self._capturando_titulo:
			self.titulo_pagina = " ".join("".join(self._partes).split())
			self._capturando_titulo = False
			self._partes = []
		elif tag == "script" and self._capturando_json:
			self.scripts_json.append("".join(self._partes))
			self._capturando_json = False
			self._partes = []
		for indice in range(len(self._pilha) - 1, 0, -1):
			if self._pilha[indice].tag == tag:
				del self._pilha[indice:]
				break

	def handle_data(self, dados):
		if self._capturando_json or self._capturando_titulo:
			self._partes.append(dados)
		if dados.strip() or dados == "\n":
			self._pilha[-1].filhos.append(dados)


_TAGS_FORA = {
	"script", "style", "noscript", "svg", "nav", "header", "footer",
	"aside", "form", "button", "select", "textarea", "iframe", "input",
	"figure", "figcaption", "table",
}
# Blocos que nunca são o corpo da matéria, mesmo dentro do container certo.
_TERMOS_FORA = (
	"compartilh", "share", "social", "relacionad", "related", "comentario",
	"comment", "publicidade", "advert", "banner", "newsletter", "assine",
	"mais-lidas", "mais_lidas", "most-popular", "popular-news", "sidebar",
	"menu", "breadcrumb", "tags", "autor-box", "author-box", "creditos",
	"leia-tambem", "veja-tambem", "recomendad", "recommended", "swipe",
	"carousel", "anuncio", "cookie", "popup", "modal", "sharing",
)
# Containers prováveis do corpo, do mais específico ao mais genérico.
_TERMOS_CORPO = (
	"entry-content", "post-content", "article-content", "article-body",
	"story-body", "texto-materia", "corpo-materia", "corponoticia",
	"divnoticia", "containernoticia", "conteudo-materia", "materia-conteudo",
	"single-content", "p-content", "blog-details-desc", "news-content",
	"texto-noticia", "conteudo-noticia", "post-body", "article-text",
	"content-text", "mc-article", "article__content", "text-container",
	"body-text", "post-text", "materia__texto", "article__body",
	"materia-texto", "texto", "conteudo", "materia", "noticia", "article",
	"story", "post", "single", "details",
)

_LINHAS_LIXO = (
	"leia tambem", "veja tambem", "saiba mais", "compartilhe",
	"publicidade", "continua apos a publicidade", "assine",
	"todos os direitos reservados", "politica de privacidade",
	"termos de uso", "siga o", "siga a", "receba noticias",
	"clique aqui", "foto:", "imagem:", "reproducao", "divulgacao",
	"ouca esta materia", "ouca a materia", "tempo de leitura",
	"copyright", "utilizamos cookies", "usamos cookies", "este site usa cookies",
	"atualizado em", "publicado em", "por redacao", "da redacao",
)


def _fora_do_texto(no):
	if no._fora is not None:
		return no._fora
	resultado = _fora_do_texto_sem_cache(no)
	no._fora = resultado
	return resultado


def _fora_do_texto_sem_cache(no):
	if no.tag in _TAGS_FORA:
		return True
	identificacao = no.identificacao()
	# Termo curto só vale como palavra inteira da classe: "share" dentro
	# de is-highlight-shares e "publi" dentro de status-publish já
	# esconderam o corpo inteiro de matéria de verdade.
	if "swipe" in identificacao or "carousel" in identificacao:
		return True
	partes = set(re.split(r"[^a-z0-9]+", identificacao))
	for termo in _TERMOS_FORA:
		if len(termo) <= 7:
			if termo in partes:
				return True
		elif termo in identificacao:
			return True
	return False


def _texto_do_no(no, incluir_links=True):
	partes = []

	def visitar(atual):
		if isinstance(atual, str):
			partes.append(atual)
			return
		if _fora_do_texto(atual):
			return
		if atual.tag == "a" and not incluir_links:
			return
		for filho in atual.filhos:
			visitar(filho)
		if atual.tag in ("p", "div", "li", "h2", "h3", "blockquote", "br"):
			partes.append("\n")

	visitar(no)
	return "".join(partes)


def _limpar_paragrafos(brutos, titulo=""):
	selecionados = []
	vistos = set()
	titulo_norm = _sem_acentos(titulo).rstrip(".!:") if titulo else ""
	titulo_minusculo = titulo.lower() if titulo else "" 
	for bruto in brutos:
		bloco = _limpar_simbolos(html.unescape(bruto or "")).strip()
		bloco = " ".join(bloco.split())
		if len(bloco) < 40:
			continue
		comparacao = _sem_acentos(bloco).rstrip(".!:")
		if any(comparacao.startswith(lixo) for lixo in _LINHAS_LIXO):
			continue
		if titulo_norm and comparacao == titulo_norm:
			continue
		if titulo_minusculo and bloco.lower().startswith(titulo_minusculo) and len(bloco) > len(titulo) + 40:
			bloco = bloco[len(titulo):].strip(" -:")
		# Linha quase toda maiúscula e curta costuma ser chamada/menu.
		letras = [c for c in bloco if c.isalpha()]
		if letras and len(bloco) < 90 and sum(c.isupper() for c in letras) > 0.85 * len(letras):
			continue
		chave = _sem_acentos(bloco)
		if chave in vistos:
			continue
		vistos.add(chave)
		selecionados.append(bloco)
	return selecionados


def _paragrafos_do_no(no, titulo=""):
	"""Parágrafos de um container: p/h2/h3/li/blockquote e texto sem p."""
	brutos = []

	def tem_bloco(atual):
		if isinstance(atual, str) or _fora_do_texto(atual):
			return False
		if atual.tag in ("p", "h2", "h3", "li", "blockquote"):
			return True
		return any(tem_bloco(filho) for filho in atual.filhos)

	def visitar(atual):
		if isinstance(atual, str) or _fora_do_texto(atual):
			return
		if atual.tag in ("p", "h2", "h3", "li", "blockquote"):
			brutos.append(_texto_do_no(atual))
			return
		if atual.tag in ("div", "section", "article", "main", "span", "td"):
			# Texto corrido direto no div, separado por br, sem p dentro:
			# é o corpo em muito site regional antigo.
			direto = "".join(
				filho if isinstance(filho, str) else ("\n" if filho.tag == "br" else "")
				for filho in atual.filhos
			)
			if len(" ".join(direto.split())) >= 120 and not tem_bloco(atual):
				brutos.extend(direto.split("\n"))
				return
		for filho in atual.filhos:
			visitar(filho)

	visitar(no)
	return _limpar_paragrafos(brutos, titulo)


def _tamanho(paragrafos):
	return sum(len(p) for p in paragrafos)


def _todos_os_nos(raiz):
	pilha = [raiz]
	while pilha:
		no = pilha.pop()
		yield no
		for filho in reversed(no.filhos):
			if not isinstance(filho, str):
				pilha.append(filho)


def _proporcao_link(no):
	total = len(" ".join(_texto_do_no(no).split()))
	if not total:
		return 1.0
	links = 0
	for descendente in _todos_os_nos(no):
		if descendente.tag == "a":
			links += len(" ".join(_texto_do_no(descendente).split()))
	return min(1.0, links / total)


def _candidatos_corpo(raiz):
	"""Containers prováveis, ordenados por especificidade do nome."""
	achados = []
	for no in _todos_os_nos(raiz):
		if no.tag in ("documento", "html", "body"):
			continue
		if no.tag not in ("article", "main") and not (
				no.atributos.get("class") or no.atributos.get("id")):
			continue
		if _fora_do_texto(no):
			continue
		identificacao = no.identificacao()
		prioridade = None
		if no.tag in ("article", "main"):
			prioridade = 5
		for posicao, termo in enumerate(_TERMOS_CORPO):
			if termo in identificacao:
				prioridade = posicao if prioridade is None else min(prioridade, posicao)
				break
		if prioridade is not None:
			achados.append((prioridade, no))
	achados.sort(key=lambda item: item[0])
	return achados


def _por_densidade(raiz, titulo):
	"""Bloco com mais texto corrido e poucos links, estilo readability."""
	melhor = None
	melhor_pontos = 0
	for no in _todos_os_nos(raiz):
		if no.tag not in ("div", "section", "article", "main", "body"):
			continue
		if _fora_do_texto(no):
			continue
		paragrafos = _paragrafos_do_no(no, titulo)
		tamanho = _tamanho(paragrafos)
		if tamanho < _MINIMO_TEXTO:
			continue
		virgulas = sum(p.count(",") for p in paragrafos)
		proporcao = _proporcao_link(no)
		pontos = tamanho * (1 - proporcao) + virgulas * 25
		# Prefere o bloco menor entre os quase empatados: o corpo, não a
		# página inteira com menu e relacionados junto.
		if pontos > melhor_pontos * 1.15:
			melhor, melhor_pontos = paragrafos, pontos
	return melhor or []


def _texto_json_ld(scripts):
	melhor = ""
	titulo = ""

	def visitar(valor):
		nonlocal melhor, titulo
		if isinstance(valor, dict):
			corpo = valor.get("articleBody")
			if isinstance(corpo, str) and len(corpo) > len(melhor):
				melhor = corpo
				if isinstance(valor.get("headline"), str):
					titulo = valor["headline"]
			for item in valor.values():
				visitar(item)
		elif isinstance(valor, list):
			for item in valor:
				visitar(item)

	for script_json in scripts:
		# Script JSON gigante de portal (dados da página inteira) sem
		# corpo de matéria não é nem parseado: era o passo que mais
		# pesava em páginas grandes de GE e Terra.
		if "articleBody" not in script_json:
			continue
		try:
			visitar(json.loads(script_json))
		except (ValueError, TypeError):
			continue
		if len(melhor) >= _MINIMO_TEXTO:
			break
	return titulo, melhor


def extrair_texto_da_pagina(html_texto):
	"""Devolve (titulo, paragrafos, url_amp) pela cascata de extração."""
	arvore = _ArvorePagina()
	try:
		arvore.feed(html_texto or "")
		arvore.close()
	except Exception:
		pass
	titulo_json, corpo_json = _texto_json_ld(arvore.scripts_json)
	titulo = titulo_json or arvore.titulo_social or arvore.titulo_pagina
	titulo = _limpar_simbolos(html.unescape(titulo)).strip()
	if " | " in titulo:
		titulo = titulo.split(" | ")[0].strip()
	melhor = []

	def considerar(paragrafos):
		nonlocal melhor
		if _tamanho(paragrafos) > _tamanho(melhor):
			melhor = paragrafos
		return _tamanho(melhor) >= _MINIMO_TEXTO

	# 1. Dados estruturados.
	if corpo_json:
		corpo = _limpar_simbolos(html.unescape(corpo_json)).strip()
		paragrafos = [p.strip() for p in re.split(r"\n\s*\n", corpo) if p.strip()]
		if paragrafos and max(len(p) for p in paragrafos) > 900:
			paragrafos = [
				p.strip()
				for p in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú])", " ".join(paragrafos))
				if p.strip()
			]
			# Reagrupa frases soltas em parágrafos ouviveis.
			agrupados, atual = [], ""
			for frase in paragrafos:
				atual = (atual + " " + frase).strip()
				if len(atual) >= 280:
					agrupados.append(atual)
					atual = ""
			if atual:
				agrupados.append(atual)
			paragrafos = agrupados
		if considerar(_limpar_paragrafos(paragrafos, titulo)):
			return titulo, melhor, arvore.url_amp

	# 2. Containers prováveis pelo nome. Não basta o primeiro que passa
	# do mínimo: caixa de boas-vindas e resumo também passam. Vale o
	# melhor conjunto, com bônus pequeno para nome mais específico.
	avaliados = []
	for prioridade, no in _candidatos_corpo(arvore.raiz):
		paragrafos = _paragrafos_do_no(no, titulo)
		tamanho = _tamanho(paragrafos)
		if tamanho < 150:
			considerar(paragrafos)
			continue
		# Caminho rápido: container de nome bem específico, com texto
		# de sobra e poucos links, é o corpo. Aceitar na hora evita
		# avaliar todos os outros containers da página, que era o
		# trabalho repetido mais pesado em portal grande.
		if prioridade <= 24 and tamanho >= 1200 and _proporcao_link(no) < 0.3:
			considerar(paragrafos)
			return titulo, melhor, arvore.url_amp
		pontos = tamanho * (1 - _proporcao_link(no)) + max(0, 30 - prioridade) * 15
		avaliados.append((pontos, no, paragrafos))
	# Container que só envolve outro quase do mesmo tamanho traz junto
	# compartilhar e relacionados: fica o de dentro, mais limpo.
	def _ancestral(possivel, no):
		atual = no.pai
		while atual is not None:
			if atual is possivel:
				return True
			atual = atual.pai
		return False

	limpos = []
	for pontos, no, paragrafos in avaliados:
		envolvido = any(
			outro is not no and _ancestral(no, outro)
			and _tamanho(outros) >= 0.75 * _tamanho(paragrafos)
			for _p, outro, outros in avaliados
		)
		if not envolvido:
			limpos.append((pontos, paragrafos))
	if limpos:
		considerar(max(limpos, key=lambda item: item[0])[1])

	# 3. Densidade de texto corrido, só quando o container rendeu pouco:
	# é o passo mais pesado da extração e rodava em toda matéria.
	if _tamanho(melhor) < 1200:
		densidade = _por_densidade(arvore.raiz, titulo)
		if _tamanho(densidade) > _tamanho(melhor) * 1.8:
			considerar(densidade)
	if _tamanho(melhor) >= _MINIMO_TEXTO:
		return titulo, melhor, arvore.url_amp

	# 4. Página inteira, último recurso dentro deste HTML.
	if _tamanho(melhor) < _MINIMO_TEXTO:
		considerar(_paragrafos_do_no(arvore.raiz, titulo))
	# 5. Descrição da página, para a aba nunca ficar sem nada.
	if _tamanho(melhor) < 150 and arvore.descricao:
		considerar(_limpar_paragrafos([arvore.descricao], titulo))
	return titulo, melhor, arvore.url_amp


def _variantes_amp(url, url_amp_anunciada, url_final):
	variantes = []
	if url_amp_anunciada:
		variantes.append(urllib.parse.urljoin(url_final, url_amp_anunciada))
	partes = urllib.parse.urlparse(url)
	caminho = partes.path.rstrip("/")
	if caminho and not caminho.endswith("/amp"):
		variantes.append(urllib.parse.urlunparse(
			(partes.scheme, partes.netloc, caminho + "/amp", "", "", "")
		))
	consulta = urllib.parse.parse_qsl(partes.query)
	if ("output", "1") not in consulta:
		consulta.append(("output", "1"))
		variantes.append(urllib.parse.urlunparse(
			(partes.scheme, partes.netloc, partes.path, "",
			 urllib.parse.urlencode(consulta), "")
		))
	unicas = []
	for variante in variantes:
		if variante != url and variante not in unicas and _url_segura(variante):
			unicas.append(variante)
	return unicas


def buscar_texto_materia(url, resumo=""):
	"""Busca a matéria em cascata, com nova tentativa e diagnóstico.

	Devolve (titulo, paragrafos, origem), origem em "materia", "amp" ou
	"resumo". Nunca devolve vazio sem explicação: ou vem texto, ou vem o
	resumo do feed, ou ErroBusca com endereço final e quanto foi achado.
	"""
	tentativas = []
	melhor_titulo = ""
	melhor = []
	ultimo_erro = ""
	url_final = url
	tipo_final = ""
	inicio = time.time()

	def tentar(endereco):
		nonlocal melhor_titulo, melhor, ultimo_erro, url_final, tipo_final
		restante = PRAZO_MATERIA - (time.time() - inicio)
		if restante <= 2:
			ultimo_erro = "O site demorou demais para responder."
			return "", [], ""
		try:
			dados, final, tipo = _baixar(
				endereco, limite=3_000_000,
				tempo=max(4, min(TEMPO_MATERIA, restante)))
		except ErroBusca as erro:
			ultimo_erro = str(erro)
			tentativas.append(endereco)
			return "", [], ""
		url_final = final
		tipo_final = tipo
		tentativas.append(final)
		if tipo == "text/plain":
			texto = _decodificar(dados)
			paragrafos = _limpar_paragrafos(texto.split("\n\n"))
			return "", paragrafos, ""
		if tipo and tipo not in ("text/html", "application/xhtml+xml"):
			ultimo_erro = (
				"O link não abriu uma página de texto. Tipo da resposta: %s. "
				"Endereço: %s" % (tipo, final)
			)
			return "", [], ""
		titulo, paragrafos, url_amp = extrair_texto_da_pagina(_decodificar(dados))
		if _tamanho(paragrafos) > _tamanho(melhor):
			melhor_titulo, melhor = titulo, paragrafos
		return titulo, paragrafos, url_amp

	# Página normal. Segunda tentativa só se a primeira nem baixou
	# (falha transitória de rede/servidor): baixar a mesma página de
	# novo quando ela abriu mas rendeu pouco texto só fazia esperar.
	url_amp = ""
	_titulo, paragrafos, url_amp = tentar(url)
	if _tamanho(melhor) >= _MINIMO_TEXTO:
		return melhor_titulo, melhor, "materia"
	if not tentativas or tentativas[-1] == url and ultimo_erro:
		_titulo, paragrafos, url_amp = tentar(url)
		if _tamanho(melhor) >= _MINIMO_TEXTO:
			return melhor_titulo, melhor, "materia"

	# Texto curto mas real, com parágrafos de verdade, vale mais que
	# esperar variante AMP: matéria curta de portal abria devagar só
	# por não atingir o mínimo cheio.
	if _tamanho(melhor) >= 300 and len(melhor) >= 2:
		return melhor_titulo, melhor, "materia"

	# Versões AMP ou de impressão em paralelo, quando a página normal
	# não rendeu: em sequência, cada variante lenta somava a espera
	# da anterior. A primeira que render texto suficiente vence.
	variantes = _variantes_amp(url, url_amp, url_final)
	if variantes:
		resultados = []
		cadeado = threading.Lock()

		def tentar_variante(variante):
			_titulo_v, paragrafos_v, _amp_v = tentar(variante)
			with cadeado:
				resultados.append(paragrafos_v)

		fios = [
			threading.Thread(target=tentar_variante, args=(variante,),
							 daemon=True)
			for variante in variantes
		]
		for fio in fios:
			fio.start()
		prazo = time.time() + max(0, PRAZO_MATERIA - (time.time() - inicio))
		for fio in fios:
			fio.join(max(0, prazo - time.time()))
		if _tamanho(melhor) >= _MINIMO_TEXTO:
			return melhor_titulo, melhor, "amp"

	# Texto curto mas real vale mais que aba vazia.
	if _tamanho(melhor) >= 150:
		return melhor_titulo, melhor, "materia"

	# Resumo do feed ou do WordPress, deixando claro que é resumo.
	resumo = _texto_limpo(resumo or "")
	if len(resumo) >= 80:
		paragrafos = [
			"Não consegui o texto completo desta matéria. "
			"Segue o resumo que o site publica no feed:",
			resumo,
		]
		return melhor_titulo, paragrafos, "resumo"

	diagnostico = (
		"Não consegui encontrar o texto da matéria neste link, mesmo "
		"tentando pela versão simplificada da página. "
		"Texto achado: %d caracteres. Tipo da resposta: %s. "
		"Endereço final: %s."
		% (_tamanho(melhor), tipo_final or "desconhecido", url_final)
	)
	if ultimo_erro:
		diagnostico += " Último erro: %s" % ultimo_erro
	diagnostico += (
		" Pode ser página com assinatura, verificação ou só vídeo. "
		"Tente abrir de novo daqui a pouco ou pelo navegador."
	)
	raise ErroBusca(diagnostico)


# ---------------------------------------------------------------------------
# Sites cadastrados
# ---------------------------------------------------------------------------

def _caminho_sites():
	try:
		base = globalVars.appArgs.configPath
	except Exception:
		base = os.path.expanduser("~")
	return os.path.join(base, "ksNewsFeedSites.json")


def _caminho_migracao():
	try:
		base = globalVars.appArgs.configPath
	except Exception:
		base = os.path.expanduser("~")
	return os.path.join(base, "ksNewsFeedMigracao.json")


def _migracao_feita():
	try:
		with open(_caminho_migracao(), "r", encoding="utf-8") as arquivo:
			dados = json.load(arquivo)
		return int(dados.get("versao", 0)) >= 1
	except Exception:
		return False


def _marcar_migracao():
	try:
		with open(_caminho_migracao(), "w", encoding="utf-8") as arquivo:
			json.dump({"versao": 1}, arquivo)
	except Exception:
		pass


def _eh_ge(site):
	for campo in ("endereco", "feed"):
		try:
			servidor = urllib.parse.urlparse(site.get(campo) or "").hostname or ""
		except ValueError:
			servidor = ""
		if servidor.lower() == "ge.globo.com":
			return True
	return _sem_acentos(site.get("nome") or "") in (
		"ge globo esporte", "globo esporte", "ge")


def carregar_sites():
	caminho = _caminho_sites()
	if not os.path.exists(caminho):
		# Instalacao nova: o GE ja vem nos padroes. Marca a migracao para
		# ele nao voltar sozinho se a pessoa excluir depois.
		_marcar_migracao()
		return [dict(site) for site in SITES_PADRAO]
	try:
		with open(caminho, "r", encoding="utf-8") as arquivo:
			dados = json.load(arquivo)
	except Exception:
		return [dict(site) for site in SITES_PADRAO]
	sites = []
	if isinstance(dados, list):
		for item in dados:
			if not isinstance(item, dict):
				continue
			nome = str(item.get("nome") or "").strip()
			feed = str(item.get("feed") or "").strip()
			endereco = str(item.get("endereco") or feed).strip()
			tipo = str(item.get("tipo") or "rss").strip().lower()
			if tipo not in ("rss", "wpjson", "sitemap", "pagina"):
				tipo = "rss"
			reserva_feed = str(item.get("reserva_feed") or "").strip()
			reserva_tipo = str(item.get("reserva_tipo") or "rss").strip().lower()
			if reserva_tipo not in ("rss", "wpjson", "sitemap"):
				reserva_tipo = "rss"
			if not nome or not feed:
				continue
			# Migração das versões até a 0.1.5: quem foi cadastrado pela
			# página inicial ou editoria passa a ler a página primeiro, e o
			# feed que mandava antes vira reserva. Quem colou o feed direto
			# (endereço igual ao feed ou com cara de feed) continua no feed.
			if (
				tipo != "pagina"
				and endereco
				and endereco != feed
				and not _parece_feed(endereco)
			):
				if not reserva_feed:
					reserva_feed, reserva_tipo = feed, tipo
				feed, tipo = endereco, "pagina"
			site = {"nome": nome, "endereco": endereco, "feed": feed, "tipo": tipo}
			if reserva_feed and reserva_feed != feed:
				site["reserva_feed"] = reserva_feed
				site["reserva_tipo"] = reserva_tipo
			sites.append(site)
	# Migracao da 0.1.9: o GE entra uma unica vez para quem ja tinha
	# sites cadastrados, sem duplicar e sem apagar cadastro nenhum.
	# O marcador fica em arquivo separado para a lista continuar no
	# formato antigo. Se a pessoa excluir o GE depois, ele nao volta.
	if not _migracao_feita():
		if not any(_eh_ge(site) for site in sites):
			sites.append(dict(SITES_PADRAO[-1]))
			try:
				salvar_sites(sites)
			except Exception:
				pass
		_marcar_migracao()
	return sites


def salvar_sites(sites):
	with open(_caminho_sites(), "w", encoding="utf-8") as arquivo:
		json.dump(sites, arquivo, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# Janela principal: sites, manchetes e matérias em abas
# ---------------------------------------------------------------------------

def _copiar_para_area(texto):
	if wx.TheClipboard.Open():
		try:
			wx.TheClipboard.SetData(wx.TextDataObject(texto))
			return True
		finally:
			wx.TheClipboard.Close()
	return False


def _nome_arquivo(titulo):
	nome = re.sub(r'[\\/:*?"<>|]+', " ", titulo or "noticia")
	nome = re.sub(r"\s+", " ", nome).strip(" .")
	return (nome[:80].strip() or "noticia") + ".txt"


class JanelaPrincipal(wx.Dialog):
	"""Modo principal do complemento.

	Lista única só com setas: primeiro os sites, Enter lista as
	manchetes, Enter na manchete abre a matéria em aba. Control+Tab
	alterna entre a lista e as matérias. Control+F4
	fecha uma aba por vez. Escape só volta um passo, sem fechar.
	"""

	def __init__(self, parent, plugin, ao_fechar):
		super().__init__(
			parent,
			title="KS NEWS ACCESSIBLE - Sites",
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX,
		)
		self.plugin = plugin
		self._ao_fechar = ao_fechar
		self.nivel = "sites"  # "sites" ou "manchetes"
		self.visao = "lista"  # "lista" ou "materia"
		self.site_lista = -1  # site cujas manchetes estão na lista
		self.abas = []  # dicts: titulo, controle, site, link
		self.atual = -1
		self._criar_controles()
		self.SetSize((820, 620))
		self.CentreOnScreen()
		# No Windows, o Escape numa janela de diálogo é desviado pelo
		# gerenciador de diálogos para o comando de cancelar antes de
		# chegar ao EVT_CHAR_HOOK: na lista ele fechava a janela
		# inteira de uma vez, e no texto da matéria ele era engolido
		# pelo campo de texto e não fazia nada. Por isso o Escape
		# padrão de cancelar fica desligado e as teclas de fechar e
		# voltar entram por tabela de aceleradores, que o Windows
		# entrega direto para esta janela, esteja o foco onde estiver.
		self.SetEscapeId(wx.ID_NONE)
		self._id_escape = wx.NewIdRef()
		self._id_ctrl_f4 = wx.NewIdRef()
		self.SetAcceleratorTable(wx.AcceleratorTable([
			wx.AcceleratorEntry(wx.ACCEL_NORMAL, wx.WXK_ESCAPE, self._id_escape),
			wx.AcceleratorEntry(wx.ACCEL_CTRL, wx.WXK_F4, self._id_ctrl_f4),
		]))
		self.Bind(wx.EVT_MENU, lambda evento: self._escape(), id=self._id_escape)
		self.Bind(
			wx.EVT_MENU, lambda evento: self.fechar_aba_ou_janela(),
			id=self._id_ctrl_f4)
		self.Bind(wx.EVT_CHAR_HOOK, self._ao_teclar)
		self.Bind(wx.EVT_CLOSE, self._ao_fechar_janela)

	def _criar_controles(self):
		principal = wx.BoxSizer(wx.VERTICAL)
		self.rotulo = wx.StaticText(self, label="Sites cadastrados")
		principal.Add(self.rotulo, 0, wx.ALL | wx.EXPAND, 8)
		self.lista = wx.ListBox(self, style=wx.LB_SINGLE)
		self.lista.SetName("Lista de sites")
		principal.Add(self.lista, 1, wx.ALL | wx.EXPAND, 8)
		self.painel_texto = wx.Panel(self)
		self.sizer_texto = wx.BoxSizer(wx.VERTICAL)
		self.painel_texto.SetSizer(self.sizer_texto)
		principal.Add(self.painel_texto, 1, wx.ALL | wx.EXPAND, 8)
		self.painel_texto.Hide()
		botoes = wx.BoxSizer(wx.HORIZONTAL)
		self.botao_cadastro = wx.Button(self, label="&Cadastrar sites")
		self.botao_copiar = wx.Button(self, label="Copiar &notícia")
		self.botao_salvar = wx.Button(self, label="&Salvar notícia")
		self.botao_anteriores = wx.Button(self, label="Notícias &anteriores")
		self.botao_ajuda = wx.Button(self, label="A&juda")
		self.botao_fechar = wx.Button(self, label="&Fechar")
		for botao in (
			self.botao_cadastro, self.botao_copiar, self.botao_salvar,
			self.botao_anteriores, self.botao_ajuda,
		):
			botoes.Add(botao, 0, wx.RIGHT, 8)
		botoes.Add(self.botao_fechar, 0)
		principal.Add(botoes, 0, wx.ALL, 8)
		self.SetSizer(principal)
		self.botao_cadastro.Bind(wx.EVT_BUTTON, lambda evento: self._cadastro())
		self.botao_copiar.Bind(wx.EVT_BUTTON, lambda evento: self.copiar_atual())
		self.botao_salvar.Bind(wx.EVT_BUTTON, lambda evento: self.salvar_atual())
		self.botao_anteriores.Bind(
			wx.EVT_BUTTON, lambda evento: self._anteriores())
		self.botao_ajuda.Bind(wx.EVT_BUTTON, lambda evento: self._ajuda())
		self.botao_fechar.Bind(wx.EVT_BUTTON, lambda evento: self.fechar())
		self.lista.Bind(wx.EVT_LISTBOX, self._selecionou)
		self.lista.Bind(wx.EVT_LISTBOX_DCLICK, lambda evento: self._enter_lista())

	# -- lista de sites e manchetes --------------------------------------

	def mostrar_sites(self, selecionar=None, focar=True, anunciar=False):
		self.nivel = "sites"
		self.site_lista = -1
		self.visao = "lista"
		self.painel_texto.Hide()
		self.lista.Show()
		self.rotulo.SetLabel("Sites cadastrados. Enter lista as manchetes.")
		self.lista.SetName("Lista de sites")
		self.SetTitle("KS NEWS ACCESSIBLE - Sites")
		self.lista.Clear()
		for site in self.plugin.sites:
			self.lista.Append(site["nome"])
		if not self.plugin.sites:
			self.lista.Append(
				"Nenhum site cadastrado. Use o botão Cadastrar sites.")
		if selecionar is None:
			selecionar = self.plugin.site_atual
		self.lista.SetSelection(
			max(0, min(selecionar, self.lista.GetCount() - 1)))
		self.Layout()
		if focar:
			self.lista.SetFocus()
		if anunciar:
			ui.message(
				"KS NEWS ACCESSIBLE. Sites cadastrados. "
				"Setas escolhem, Enter lista as manchetes.")

	def mostrar_manchetes(self, indice_site, itens, selecionar=None):
		self.nivel = "manchetes"
		self.site_lista = indice_site
		self.visao = "lista"
		self.painel_texto.Hide()
		self.lista.Show()
		site = self.plugin.sites[indice_site]
		self.rotulo.SetLabel(
			"Manchetes de %s. Enter abre a matéria." % site["nome"])
		self.lista.SetName("Manchetes de %s" % site["nome"])
		self.SetTitle("KS NEWS ACCESSIBLE - %s" % site["nome"])
		self.lista.Clear()
		for item in itens:
			self.lista.Append(item["titulo"])
		if not itens:
			self.lista.Append("Nenhuma manchete agora.")
		if selecionar is None:
			selecionar = self.plugin.manchete_atual
		self.lista.SetSelection(
			max(0, min(selecionar, self.lista.GetCount() - 1)))
		if itens:
			self.plugin.manchete_atual = self.lista.GetSelection()
			selecao = self.lista.GetSelection()
			if 0 <= selecao < len(itens):
				self.plugin._agendar_precarga(itens[selecao])
		self.Layout()
		self.lista.SetFocus()

	def atualizar_manchetes(self):
		"""Recarrega a lista de manchetes sem perder a seleção."""
		if self.nivel != "manchetes" or self.site_lista < 0:
			return
		if self.site_lista >= len(self.plugin.sites):
			self.mostrar_sites()
			return
		selecao = self.lista.GetSelection()
		itens = self.plugin._manchetes_atuais()
		self.mostrar_manchetes(self.site_lista, itens, selecionar=selecao)

	def _selecionou(self, evento):
		if self.nivel == "manchetes" and self.visao == "lista":
			selecao = self.lista.GetSelection()
			itens = self.plugin._manchetes_atuais()
			if 0 <= selecao < len(itens):
				self.plugin.manchete_atual = selecao
				self.SetTitle(
					"KS NEWS ACCESSIBLE - %s" % itens[selecao]["titulo"])
				self.plugin._agendar_precarga(itens[selecao])
		evento.Skip()

	def _enter_lista(self):
		selecao = self.lista.GetSelection()
		if selecao == wx.NOT_FOUND:
			return
		if self.nivel == "sites":
			if not self.plugin.sites:
				ui.message(
					"Nenhum site cadastrado. Use o botão Cadastrar sites.")
				return
			self.plugin.entrar_site_janela(selecao, self)
			return
		itens = self.plugin._manchetes_atuais()
		if not itens or selecao >= len(itens):
			ui.message("Nenhuma manchete para abrir agora.")
			return
		self.plugin.manchete_atual = selecao
		site = self.plugin.sites[self.site_lista]
		self.plugin._abrir_materia(site, itens[selecao])

	# -- matérias em abas --------------------------------------------------

	def adicionar_aba(self, titulo, texto, site_nome="", link=""):
		controle = wx.TextCtrl(
			self.painel_texto,
			value=texto,
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2,
		)
		controle.SetName("Texto da matéria")
		self.sizer_texto.Add(controle, 1, wx.EXPAND)
		self.abas.append({
			"titulo": titulo, "controle": controle,
			"site": site_nome, "link": link,
		})
		self._mostrar_aba(len(self.abas) - 1, anunciar=False)
		return self.abas[-1]

	def atualizar_aba(self, aba_ou_indice, titulo, texto):
		if isinstance(aba_ou_indice, dict):
			if aba_ou_indice not in self.abas:
				return
			aba = aba_ou_indice
			indice = self.abas.index(aba)
		else:
			indice = aba_ou_indice
			if indice < 0 or indice >= len(self.abas):
				return
			aba = self.abas[indice]
		aba["titulo"] = titulo
		aba["controle"].SetValue(texto)
		aba["controle"].SetName("Texto da matéria")
		if indice == self.atual and self.visao == "materia":
			self._atualizar_rotulo_materia()
			aba["controle"].SetInsertionPoint(0)

	def _atualizar_rotulo_materia(self):
		if 0 <= self.atual < len(self.abas):
			aba = self.abas[self.atual]
			self.rotulo.SetLabel(
				"Matéria %d de %d: %s"
				% (self.atual + 1, len(self.abas), aba["titulo"]))
			self.SetTitle("KS NEWS ACCESSIBLE - %s" % aba["titulo"])

	def _mostrar_aba(self, indice, anunciar=True):
		if not self.abas:
			return
		indice %= len(self.abas)
		self.atual = indice
		self.visao = "materia"
		self.lista.Hide()
		self.painel_texto.Show()
		for posicao, aba in enumerate(self.abas):
			aba["controle"].Show(posicao == indice)
		self.painel_texto.Layout()
		self.Layout()
		self._atualizar_rotulo_materia()
		controle = self.abas[indice]["controle"]
		controle.SetFocus()
		controle.SetInsertionPoint(0)
		if anunciar:
			ui.message(
				"Matéria %d de %d: %s"
				% (indice + 1, len(self.abas), self.abas[indice]["titulo"]))

	def mostrar_lista(self, anunciar=True):
		self.visao = "lista"
		self.painel_texto.Hide()
		self.lista.Show()
		if self.nivel == "manchetes" and 0 <= self.site_lista < len(
				self.plugin.sites):
			site = self.plugin.sites[self.site_lista]
			self.rotulo.SetLabel(
				"Manchetes de %s. Enter abre a matéria." % site["nome"])
			selecao = self.lista.GetSelection()
			itens = self.plugin._manchetes_atuais()
			if 0 <= selecao < len(itens):
				self.SetTitle(
					"KS NEWS ACCESSIBLE - %s" % itens[selecao]["titulo"])
			else:
				self.SetTitle("KS NEWS ACCESSIBLE - %s" % site["nome"])
		else:
			self.rotulo.SetLabel(
				"Sites cadastrados. Enter lista as manchetes.")
			self.SetTitle("KS NEWS ACCESSIBLE - Sites")
		self.Layout()
		self.lista.SetFocus()
		if anunciar:
			if self.nivel == "manchetes" and 0 <= self.site_lista < len(
					self.plugin.sites):
				ui.message(
					"Manchetes de %s."
					% self.plugin.sites[self.site_lista]["nome"])
			else:
				ui.message("Sites cadastrados.")

	def alternar_visao(self, passo=1):
		"""Control+Tab: lista, matéria 1, 2, 3... e volta para a lista.

		Control+Shift+Tab faz o caminho inverso. Saindo da lista, o
		Control+Tab entra sempre na primeira matéria aberta, para o
		ciclo passar por todas as abas, e não só pela última aberta.
		"""
		if not self.abas:
			ui.message("Nenhuma matéria aberta.")
			return
		if self.visao == "lista":
			destino = 0 if passo > 0 else len(self.abas) - 1
			self._mostrar_aba(destino)
			return
		novo = self.atual + passo
		if novo >= len(self.abas) or novo < 0:
			self.mostrar_lista()
			return
		self._mostrar_aba(novo)

	def fechar_aba_atual(self):
		if self.visao != "materia" or not self.abas:
			ui.message("Nenhuma matéria aberta para fechar.")
			return
		aba = self.abas.pop(self.atual)
		self.sizer_texto.Detach(aba["controle"])
		aba["controle"].Destroy()
		if not self.abas:
			self.atual = -1
			self.mostrar_lista(anunciar=False)
			ui.message("Aba fechada.")
			return
		indice = min(self.atual, len(self.abas) - 1)
		self._mostrar_aba(indice, anunciar=False)
		ui.message("Aba fechada.")

	def fechar_aba_ou_janela(self):
		"""Control+F4: fecha a aba da matéria em foco, uma por vez.

		Com muitas matérias abertas, cada aperto fecha uma aba,
		anunciando só "Aba fechada.", até acabarem. Com o foco na
		lista principal, sem matéria em foco, fecha a janela
		principal anunciando o fechamento. Os sites cadastrados
		ficam guardados; só as matérias abertas são apagadas.
		"""
		if self.visao == "materia" and self.abas:
			self.fechar_aba_atual()
			return
		self.fechar()
		ui.message("Janela fechada. Modo invisível.")

	# -- botões ------------------------------------------------------------

	def _texto_atual(self):
		"""Texto para copiar ou salvar, conforme onde a pessoa está.

		Devolve (titulo, texto) ou (None, aviso) se não há notícia.
		"""
		if self.visao == "materia" and 0 <= self.atual < len(self.abas):
			aba = self.abas[self.atual]
			controle = aba["controle"]
			inicio, fim = controle.GetSelection()
			if fim > inicio:
				return aba["titulo"], controle.GetStringSelection()
			return aba["titulo"], controle.GetValue()
		if self.nivel == "manchetes":
			itens = self.plugin._manchetes_atuais()
			selecao = self.lista.GetSelection()
			if 0 <= selecao < len(itens):
				item = itens[selecao]
				site = self.plugin.sites[self.site_lista]
				partes = [item["titulo"], "Site: %s" % site["nome"]]
				if item.get("data"):
					partes.append("Data: %s" % item["data"])
				if item.get("resumo"):
					partes.extend(["", item["resumo"]])
				partes.extend(["", "Link da matéria: %s" % item["link"]])
				return item["titulo"], "\n".join(partes)
			return None, "Nenhuma manchete selecionada para copiar."
		return None, (
			"Escolha um site com Enter e uma manchete para copiar a notícia.")

	def copiar_atual(self):
		titulo, texto = self._texto_atual()
		if titulo is None:
			ui.message(texto)
			return
		if _copiar_para_area(texto):
			ui.message("Notícia copiada: %s" % titulo)
		else:
			ui.message("Não consegui copiar a notícia agora.")

	def salvar_atual(self):
		titulo, texto = self._texto_atual()
		if titulo is None:
			ui.message(
				texto.replace("para copiar", "para salvar"))
			return
		pasta = os.path.join(os.path.expanduser("~"), "Downloads")
		try:
			os.makedirs(pasta, exist_ok=True)
			caminho = os.path.join(pasta, _nome_arquivo(titulo))
			base, extensao = os.path.splitext(caminho)
			numero = 2
			while os.path.exists(caminho):
				caminho = "%s (%d)%s" % (base, numero, extensao)
				numero += 1
			with open(caminho, "w", encoding="utf-8") as arquivo:
				arquivo.write(texto)
				if not texto.endswith("\n"):
					arquivo.write("\n")
		except Exception as erro:
			ui.message(
				"Não consegui salvar a notícia. Motivo: %s" % str(erro)[:120])
			return
		ui.message(
			"Notícia salva na pasta Downloads: %s"
			% os.path.basename(caminho))

	def _anteriores(self):
		if self.nivel != "manchetes" or self.site_lista < 0:
			ui.message(
				"Entre num site com Enter para carregar notícias anteriores.")
			return
		self.plugin.site_atual = self.site_lista
		self.plugin.carregar_anteriores(
			ao_pronto=lambda: self.atualizar_manchetes())

	def _cadastro(self):
		dialogo = JanelaCadastro(self, self.plugin)
		try:
			dialogo.ShowModal()
		finally:
			try:
				dialogo.Destroy()
			except Exception:
				pass
		# O cadastro pode ter mudado a lista de sites.
		if self.plugin.site_atual >= len(self.plugin.sites):
			self.plugin.site_atual = len(self.plugin.sites) - 1
		self.mostrar_sites(
			selecionar=max(0, self.plugin.site_atual), anunciar=False)

	def _ajuda(self):
		dialogo = JanelaAjuda(self)
		try:
			dialogo.ShowModal()
		finally:
			try:
				dialogo.Destroy()
			except Exception:
				pass
		if self.visao == "materia" and self.abas:
			self.abas[self.atual]["controle"].SetFocus()
		else:
			self.lista.SetFocus()

	# -- abrir, fechar, teclas ---------------------------------------------

	def focar_atual(self):
		if self.visao == "materia" and self.abas:
			self.abas[self.atual]["controle"].SetFocus()
		else:
			self.lista.SetFocus()

	def fechar(self):
		"""Fecha a janela de vez, apagando as matérias abertas."""
		self.abas = []
		self.atual = -1
		self.Destroy()
		if self._ao_fechar:
			self._ao_fechar()

	def _ao_fechar_janela(self, evento):
		self.fechar()

	def _escape(self):
		# Escape não fecha mais nada: só volta um passo. Da matéria
		# para as manchetes, das manchetes para os sites, e nos sites
		# só anuncia onde já está, sem fechar o programa por acidente.
		# Fechar aba é Control+F4; fechar a janela é
		# Control+F4 na lista, o botão Fechar, Alt+F4 ou
		# Control+Alt+Shift+I para o modo invisível.
		if self.visao == "materia":
			self.mostrar_lista()
			return
		if self.nivel == "manchetes":
			selecionar = self.site_lista
			self.mostrar_sites(selecionar=selecionar)
			ui.message("Sites cadastrados.")
			return
		ui.message(
			"Já está na lista de sites. "
			"Control mais F4 fecha a janela.")

	def _ao_teclar(self, evento):
		codigo = evento.GetKeyCode()
		if codigo == wx.WXK_ESCAPE:
			self._escape()
			return
		if codigo == wx.WXK_F1:
			self._ajuda()
			return
		if evento.ControlDown() and codigo == wx.WXK_TAB:
			self.alternar_visao(-1 if evento.ShiftDown() else 1)
			return
		if evento.ControlDown() and codigo == wx.WXK_F4:
			self.fechar_aba_ou_janela()
			return
		if evento.ControlDown() and codigo in (ord("C"), ord("c")):
			if self.visao == "materia" and self.abas:
				controle = self.abas[self.atual]["controle"]
				inicio, fim = controle.GetSelection()
				if fim <= inicio:
					self.copiar_atual()
					return
			elif self.visao == "lista":
				self.copiar_atual()
				return
			evento.Skip()
			return
		if codigo in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			if self.FindFocus() is self.lista:
				self._enter_lista()
				return
			evento.Skip()
			return
		evento.Skip()



# ---------------------------------------------------------------------------
# Janela de cadastro dos sites
# ---------------------------------------------------------------------------

class JanelaEditarSite(wx.Dialog):
	def __init__(self, parent, titulo, nome="", endereco=""):
		super().__init__(parent, title=titulo, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		principal = wx.BoxSizer(wx.VERTICAL)
		principal.Add(wx.StaticText(self, label="Nome do site:"), 0, wx.ALL, 8)
		self.campo_nome = wx.TextCtrl(self, value=nome)
		principal.Add(self.campo_nome, 0, wx.ALL | wx.EXPAND, 8)
		principal.Add(
			wx.StaticText(
				self,
				label="Endereço da página inicial ou de uma editoria do site. As manchetes vêm dessa página, na ordem dos destaques. Colar o feed RSS direto também funciona:",
			),
			0, wx.ALL | wx.EXPAND, 8,
		)
		self.campo_endereco = wx.TextCtrl(self, value=endereco)
		principal.Add(self.campo_endereco, 0, wx.ALL | wx.EXPAND, 8)
		botoes = wx.BoxSizer(wx.HORIZONTAL)
		self.botao_salvar = wx.Button(self, wx.ID_OK, label="&Salvar")
		self.botao_cancelar = wx.Button(self, wx.ID_CANCEL, label="&Cancelar")
		botoes.Add(self.botao_salvar, 0, wx.RIGHT, 8)
		botoes.Add(self.botao_cancelar, 0)
		principal.Add(botoes, 0, wx.ALL, 8)
		self.SetSizer(principal)
		self.SetSize((560, 320))
		self.CentreOnScreen()
		self.Bind(wx.EVT_CHAR_HOOK, self._ao_teclar)
		wx.CallAfter(self.campo_nome.SetFocus)

	def _ao_teclar(self, evento):
		if evento.GetKeyCode() == wx.WXK_ESCAPE:
			self.EndModal(wx.ID_CANCEL)
			return
		evento.Skip()


class JanelaCadastro(wx.Dialog):
	def __init__(self, parent, plugin):
		super().__init__(
			parent,
			title="KS NEWS ACCESSIBLE - Sites cadastrados",
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.plugin = plugin
		self._ocupado = False
		principal = wx.BoxSizer(wx.VERTICAL)
		principal.Add(
			wx.StaticText(self, label="Sites cadastrados. Delete exclui o site selecionado."),
			0, wx.ALL, 8,
		)
		self.lista = wx.ListBox(self, style=wx.LB_SINGLE)
		principal.Add(self.lista, 1, wx.ALL | wx.EXPAND, 8)
		botoes = wx.BoxSizer(wx.HORIZONTAL)
		self.botao_adicionar = wx.Button(self, label="&Adicionar site")
		self.botao_editar = wx.Button(self, label="&Editar site")
		self.botao_excluir = wx.Button(self, label="E&xcluir site")
		self.botao_teclas = wx.Button(self, label="&Teclas de atalho")
		self.botao_fechar = wx.Button(self, label="&Fechar")
		for botao in (self.botao_adicionar, self.botao_editar, self.botao_excluir, self.botao_teclas):
			botoes.Add(botao, 0, wx.RIGHT, 8)
		botoes.Add(self.botao_fechar, 0)
		principal.Add(botoes, 0, wx.ALL, 8)
		self.SetSizer(principal)
		self.SetSize((640, 480))
		self.CentreOnScreen()
		self.botao_adicionar.Bind(wx.EVT_BUTTON, lambda evento: self._adicionar())
		self.botao_editar.Bind(wx.EVT_BUTTON, lambda evento: self._editar())
		self.botao_excluir.Bind(wx.EVT_BUTTON, lambda evento: self._excluir())
		self.botao_teclas.Bind(wx.EVT_BUTTON, lambda evento: self._teclas())
		self.botao_fechar.Bind(wx.EVT_BUTTON, lambda evento: self._fechar())
		self.lista.Bind(wx.EVT_LISTBOX_DCLICK, lambda evento: self._editar())
		self.Bind(wx.EVT_CHAR_HOOK, self._ao_teclar)
		self.Bind(wx.EVT_CLOSE, lambda evento: self._fechar())
		self._recarregar_lista()
		wx.CallAfter(self._foco_inicial)

	def _foco_inicial(self):
		self.lista.SetFocus()
		ui.message(
			"KS NEWS ACCESSIBLE, sites cadastrados: %d. Use Adicionar site para cadastrar outro."
			% len(self.plugin.sites)
		)

	def _recarregar_lista(self, selecionar=0):
		self.lista.Clear()
		for site in self.plugin.sites:
			self.lista.Append("%s - %s" % (site["nome"], site["endereco"]))
		if self.plugin.sites:
			self.lista.SetSelection(max(0, min(selecionar, len(self.plugin.sites) - 1)))

	def _fechar(self):
		if self.IsModal():
			self.EndModal(wx.ID_CANCEL)
		else:
			self.Destroy()

	def _ao_teclar(self, evento):
		codigo = evento.GetKeyCode()
		if codigo == wx.WXK_ESCAPE:
			self._fechar()
			return
		if codigo == wx.WXK_DELETE and self.FindFocus() is self.lista:
			self._excluir()
			return
		evento.Skip()

	def _teclas(self):
		if self._ocupado:
			return
		dialogo = JanelaTeclas(self)
		dialogo.ShowModal()
		dialogo.Destroy()
		self.lista.SetFocus()

	def _adicionar(self):
		if self._ocupado:
			return
		dialogo = JanelaEditarSite(self, "Adicionar site")
		if dialogo.ShowModal() != wx.ID_OK:
			dialogo.Destroy()
			self.lista.SetFocus()
			return
		nome = dialogo.campo_nome.GetValue().strip()
		endereco = dialogo.campo_endereco.GetValue().strip()
		dialogo.Destroy()
		self._testar_e_salvar(nome, endereco, indice=None)

	def _editar(self):
		if self._ocupado:
			return
		indice = self.lista.GetSelection()
		if indice == wx.NOT_FOUND:
			ui.message("Nenhum site selecionado para editar.")
			return
		site = self.plugin.sites[indice]
		dialogo = JanelaEditarSite(
			self, "Editar site", nome=site["nome"], endereco=site["endereco"]
		)
		if dialogo.ShowModal() != wx.ID_OK:
			dialogo.Destroy()
			self.lista.SetFocus()
			return
		nome = dialogo.campo_nome.GetValue().strip()
		endereco = dialogo.campo_endereco.GetValue().strip()
		dialogo.Destroy()
		self._testar_e_salvar(nome, endereco, indice=indice)

	def _testar_e_salvar(self, nome, endereco, indice):
		if not nome:
			ui.message("Dê um nome ao site para salvar.")
			self.lista.SetFocus()
			return
		if not endereco:
			ui.message("Cole o endereço do site ou do feed para salvar.")
			self.lista.SetFocus()
			return
		self._ocupado = True
		ui.message("Lendo as manchetes da página de %s, pode demorar um pouco. Aguarde." % nome)

		def trabalho():
			try:
				campos, itens, descricao = descobrir_feed(endereco)
			except ErroBusca as erro:
				wx.CallAfter(self._falhou, str(erro))
				return
			except Exception as erro:
				wx.CallAfter(self._falhou, "Não consegui testar o site. Motivo: %s" % str(erro)[:140])
				return
			wx.CallAfter(self._salvar, nome, endereco, campos, itens, descricao, indice)

		threading.Thread(target=trabalho, daemon=True).start()

	def _falhou(self, mensagem):
		self._ocupado = False
		ui.message(mensagem + " O site não foi salvo.")
		self.lista.SetFocus()

	def _salvar(self, nome, endereco, campos, itens, descricao, indice):
		self._ocupado = False
		site = {"nome": nome, "endereco": endereco}
		site.update(campos)
		if indice is None:
			self.plugin.sites.append(site)
			indice = len(self.plugin.sites) - 1
		else:
			self.plugin.sites[indice] = site
		try:
			salvar_sites(self.plugin.sites)
		except Exception as erro:
			ui.message("Achei as manchetes, mas não consegui guardar o cadastro. Motivo: %s" % str(erro)[:120])
			return
		self.plugin.ao_mudar_sites(site["feed"], itens)
		self._recarregar_lista(selecionar=indice)
		self.lista.SetFocus()
		ui.message(
			"Site salvo: %s. %s: %d manchetes." % (nome, descricao, len(itens))
		)

	def _excluir(self):
		if self._ocupado:
			return
		indice = self.lista.GetSelection()
		if indice == wx.NOT_FOUND:
			ui.message("Nenhum site selecionado para excluir.")
			return
		site = self.plugin.sites[indice]
		resposta = wx.MessageBox(
			"Excluir o site %s do cadastro?" % site["nome"],
			"KS NEWS ACCESSIBLE",
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		)
		if resposta != wx.YES:
			self.lista.SetFocus()
			return
		del self.plugin.sites[indice]
		try:
			salvar_sites(self.plugin.sites)
		except Exception as erro:
			ui.message("Não consegui guardar a exclusão. Motivo: %s" % str(erro)[:120])
		self.plugin.ao_mudar_sites(None, None)
		self._recarregar_lista(selecionar=indice)
		self.lista.SetFocus()
		ui.message(
			"Site excluído: %s. Restam %d sites cadastrados."
			% (site["nome"], len(self.plugin.sites))
		)




# ---------------------------------------------------------------------------
# Teclas de atalho alteraveis, pelo mapa de gestos do usuario do NVDA
# ---------------------------------------------------------------------------

# script, nome amigavel, gestos padrao. Os padroes sao os mesmos dos
# decoradores @script da classe GlobalPlugin; nao mudar um sem o outro.
# Tecla padrao de abrir e fechar a janela principal, confirmada livre
# no NVDA do KS. Fica numa constante unica para trocar facil.
GESTO_JANELA = "kb:control+alt+shift+i"

FUNCOES_ATALHO = [
	("janela", "Abrir e fechar a janela principal", [GESTO_JANELA]),
	("proximo_site", "Próximo site cadastrado (modo invisível)", ["kb:control+shift+alt+rightArrow"]),
	("site_anterior", "Site cadastrado anterior (modo invisível)", ["kb:control+shift+alt+leftArrow"]),
	("proxima_manchete", "Próxima manchete (modo invisível)", ["kb:control+shift+alt+downArrow"]),
	("manchete_anterior", "Manchete anterior (modo invisível)", ["kb:control+shift+alt+upArrow"]),
	("abrir_manchete", "Abrir a manchete atual em texto limpo (modo invisível)", ["kb:control+shift+alt+enter"]),
	("anteriores", "Carregar notícias anteriores (modo invisível)", ["kb:control+shift+alt+q"]),
	("ajuda", "Abrir a ajuda com as teclas de atalho", ["kb:control+shift+alt+f1"]),
]

# Funcao das versoes ate a 0.1.9, so para o Restaurar padroes limpar
# tambem personalizacoes antigas dela e voltar ao mapa novo.
_SCRIPTS_ANTIGOS = {"cadastro"}

_NOMES_TECLAS = {
	"nvda": "Insert", "alt": "Alt", "control": "Control",
	"shift": "Shift", "windows": "Windows",
	"rightarrow": "seta direita", "leftarrow": "seta esquerda",
	"downarrow": "seta para baixo", "uparrow": "seta para cima",
	"enter": "Enter", "escape": "Escape", "space": "espaço",
	"tab": "Tab", "backspace": "Backspace", "delete": "Delete",
	"home": "Home", "end": "End", "pageup": "Page Up",
	"pagedown": "Page Down", "insert": "Insert",
}


def _gestos_usuario():
	"""Entradas do mapa do usuario para este complemento.

	Devolve dict script -> lista de gestos, e a lista de gestos
	desligados (entradas None, que apagam um padrao).
	"""
	adicionados = {}
	desligados = []
	try:
		exportado = inputCore.manager.userGestureMap.export()
	except Exception:
		return adicionados, desligados
	chave = "%s.GlobalPlugin" % __name__
	secao = exportado.get(chave) or {}
	for script, gestos in secao.items():
		if isinstance(gestos, str):
			gestos = [gestos]
		if script == "None":
			desligados = list(gestos or [])
		else:
			adicionados[script] = list(gestos or [])
	return adicionados, desligados


def _normalizar(gesto):
	try:
		return inputCore.normalizeGestureIdentifier(gesto)
	except Exception:
		return (gesto or "").lower()


def gestos_atuais(script, padroes):
	adicionados, desligados = _gestos_usuario()
	desligados_norm = {_normalizar(g) for g in desligados}
	atuais = [g for g in padroes if _normalizar(g) not in desligados_norm]
	for gesto in adicionados.get(script, []):
		if _normalizar(gesto) not in {_normalizar(g) for g in atuais}:
			atuais.append(gesto)
	return atuais


def _nome_gesto(gesto):
	texto = gesto or ""
	if ":" in texto:
		texto = texto.split(":", 1)[1]
	partes = []
	for parte in texto.split("+"):
		chave = parte.strip().lower()
		partes.append(_NOMES_TECLAS.get(chave, parte.strip().upper()
			if len(parte.strip()) == 1 else parte.strip()))
	return " mais ".join(partes)


def _remover_entrada(mapa, gesto, script):
	try:
		mapa.remove(gesto, __name__, "GlobalPlugin", script)
	except Exception:
		pass


def aplicar_novo_gesto(script, padroes, novo_gesto):
	"""Troca o atalho da funcao usando o mapa oficial do NVDA."""
	mapa = inputCore.manager.userGestureMap
	adicionados, desligados = _gestos_usuario()
	# Tira atalhos acrescentados antes para esta funcao.
	for gesto in adicionados.get(script, []):
		_remover_entrada(mapa, gesto, script)
	novo_norm = _normalizar(novo_gesto)
	for padrao in padroes:
		ja_desligado = any(
			_normalizar(g) == _normalizar(padrao) for g in desligados)
		if _normalizar(padrao) == novo_norm:
			# Voltou ao padrao: tira o desligamento dele.
			if ja_desligado:
				_remover_entrada(mapa, padrao, None)
		elif not ja_desligado:
			# Desliga o padrao para valer so o novo.
			mapa.add(padrao, __name__, "GlobalPlugin", None)
	if novo_norm not in {_normalizar(g) for g in padroes}:
		mapa.add(novo_gesto, __name__, "GlobalPlugin", script)
	mapa.save()


def restaurar_gestos_padrao():
	mapa = inputCore.manager.userGestureMap
	adicionados, desligados = _gestos_usuario()
	scripts = {funcao[0] for funcao in FUNCOES_ATALHO} | _SCRIPTS_ANTIGOS
	for script, gestos in adicionados.items():
		if script in scripts:
			for gesto in gestos:
				_remover_entrada(mapa, gesto, script)
	padroes = {g for funcao in FUNCOES_ATALHO for g in funcao[2]}
	for gesto in desligados:
		if _normalizar(gesto) in {_normalizar(g) for g in padroes}:
			_remover_entrada(mapa, gesto, None)
	mapa.save()


class JanelaTeclas(wx.Dialog):
	"""Alterar as teclas de atalho, uma funcao por vez, so pelo Tab."""

	def __init__(self, parent):
		super().__init__(
			parent,
			title="KS NEWS ACCESSIBLE - Teclas de atalho",
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self._capturando = None  # indice da funcao aguardando teclas
		principal = wx.BoxSizer(wx.VERTICAL)
		principal.Add(
			wx.StaticText(self, label=(
				"Funções e teclas atuais. Escolha uma função, aperte "
				"Alterar tecla e pressione a nova combinação. "
				"Escape cancela a captura e fecha esta janela.")),
			0, wx.ALL | wx.EXPAND, 8,
		)
		self.lista = wx.ListBox(self, style=wx.LB_SINGLE)
		principal.Add(self.lista, 1, wx.ALL | wx.EXPAND, 8)
		botoes = wx.BoxSizer(wx.HORIZONTAL)
		self.botao_alterar = wx.Button(self, label="&Alterar tecla")
		self.botao_restaurar = wx.Button(self, label="&Restaurar padrões")
		self.botao_fechar = wx.Button(self, label="&Fechar")
		for botao in (self.botao_alterar, self.botao_restaurar):
			botoes.Add(botao, 0, wx.RIGHT, 8)
		botoes.Add(self.botao_fechar, 0)
		principal.Add(botoes, 0, wx.ALL, 8)
		self.SetSizer(principal)
		self.SetSize((640, 480))
		self.CentreOnScreen()
		self.botao_alterar.Bind(wx.EVT_BUTTON, lambda evento: self._alterar())
		self.botao_restaurar.Bind(wx.EVT_BUTTON, lambda evento: self._restaurar())
		self.botao_fechar.Bind(wx.EVT_BUTTON, lambda evento: self._fechar())
		self.lista.Bind(wx.EVT_LISTBOX_DCLICK, lambda evento: self._alterar())
		self.Bind(wx.EVT_CHAR_HOOK, self._ao_teclar)
		self.Bind(wx.EVT_CLOSE, lambda evento: self._fechar())
		self._recarregar_lista()
		wx.CallAfter(self._foco_inicial)

	def _foco_inicial(self):
		self.lista.SetFocus()
		ui.message(
			"KS NEWS ACCESSIBLE, teclas de atalho. Escolha a função e "
			"aperte Alterar tecla. Escape fecha.")

	def _recarregar_lista(self, selecionar=0):
		self.lista.Clear()
		for script, nome, padroes in FUNCOES_ATALHO:
			atuais = gestos_atuais(script, padroes)
			texto = " ou ".join(_nome_gesto(g) for g in atuais) or "sem tecla"
			self.lista.Append("%s: %s" % (nome, texto))
		self.lista.SetSelection(
			max(0, min(selecionar, len(FUNCOES_ATALHO) - 1)))

	def _fechar(self):
		self._parar_captura()
		if self.IsModal():
			self.EndModal(wx.ID_CANCEL)
		else:
			self.Destroy()

	def _ao_teclar(self, evento):
		if evento.GetKeyCode() == wx.WXK_ESCAPE and self._capturando is None:
			self._fechar()
			return
		evento.Skip()

	def _alterar(self):
		indice = self.lista.GetSelection()
		if indice == wx.NOT_FOUND:
			ui.message("Nenhuma função selecionada.")
			return
		script, nome, padroes = FUNCOES_ATALHO[indice]
		if not hasattr(inputCore.manager, "_captureFunc"):
			ui.message(
				"Não consegui capturar teclas neste NVDA. Use o menu "
				"do NVDA, Preferências, Definir comandos, categoria "
				"KS NEWS ACCESSIBLE.")
			return
		self._capturando = indice
		inputCore.manager._captureFunc = self._capturou
		ui.message(
			"Pressione agora a nova combinação para %s. "
			"Escape cancela." % nome)

	def _parar_captura(self):
		if self._capturando is not None:
			self._capturando = None
			try:
				if inputCore.manager._captureFunc == self._capturou:
					inputCore.manager._captureFunc = None
			except Exception:
				pass

	def _capturou(self, gesto):
		# Chamado pelo NVDA a cada gesto; devolver False impede a
		# execucao normal enquanto capturamos.
		if getattr(gesto, "isModifier", False):
			return False
		identificadores = list(getattr(gesto, "normalizedIdentifiers", [])
			or getattr(gesto, "identifiers", []))
		teclado = [g for g in identificadores if g.startswith("kb:")]
		indice = self._capturando
		self._parar_captura()
		if indice is None:
			return False
		if not teclado:
			wx.CallAfter(ui.message,
				"Só aceito combinação de teclado. Nada foi alterado.")
			wx.CallAfter(self.lista.SetFocus)
			return False
		novo = teclado[0]
		if _normalizar(novo) == "kb:escape":
			wx.CallAfter(ui.message, "Captura cancelada. Nada foi alterado.")
			wx.CallAfter(self.lista.SetFocus)
			return False
		wx.CallAfter(self._aplicar, indice, novo)
		return False

	def _aplicar(self, indice, novo_gesto):
		script, nome, padroes = FUNCOES_ATALHO[indice]
		# Recusa combinacao ja usada por outra funcao do complemento.
		for outro_script, outro_nome, outros_padroes in FUNCOES_ATALHO:
			if outro_script == script:
				continue
			for gesto in gestos_atuais(outro_script, outros_padroes):
				if _normalizar(gesto) == _normalizar(novo_gesto):
					ui.message(
						"Essa combinação, %s, já é usada por %s. "
						"Nada foi alterado."
						% (_nome_gesto(novo_gesto), outro_nome))
					self.lista.SetFocus()
					return
		try:
			aplicar_novo_gesto(script, padroes, novo_gesto)
		except Exception as erro:
			ui.message(
				"Não consegui guardar a nova tecla. Motivo: %s"
				% str(erro)[:120])
			self.lista.SetFocus()
			return
		self._recarregar_lista(selecionar=indice)
		self.lista.SetFocus()
		ui.message(
			"Pronto: %s agora é %s."
			% (nome, _nome_gesto(novo_gesto)))

	def _restaurar(self):
		resposta = wx.MessageBox(
			"Restaurar todas as teclas de atalho do KS NEWS ACCESSIBLE "
			"para os padrões?",
			"KS NEWS ACCESSIBLE",
			wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
			self,
		)
		if resposta != wx.YES:
			self.lista.SetFocus()
			return
		try:
			restaurar_gestos_padrao()
		except Exception as erro:
			ui.message(
				"Não consegui restaurar os padrões. Motivo: %s"
				% str(erro)[:120])
			self.lista.SetFocus()
			return
		self._recarregar_lista()
		self.lista.SetFocus()
		ui.message("Teclas restauradas para os padrões do complemento.")


# ---------------------------------------------------------------------------
# Janela de ajuda com as teclas de atalho
# ---------------------------------------------------------------------------

TEXTO_AJUDA = """KS NEWS ACCESSIBLE, ajuda.

O complemento tem dois modos. O modo principal é a janela própria, com lista de sites e manchetes só com as setas. O modo invisível é a segunda opção, para passear pelas manchetes de qualquer janela do Windows, só pela voz. As teclas do modo invisível só funcionam com a janela principal fechada.

Abrir a janela principal:
Pelo menu do NVDA, em Ferramentas, na entrada KS NEWS ACCESSIBLE.
Ou de qualquer janela, com Control mais Alt mais Shift mais I, I de invisível. A mesma combinação fecha a janela e volta para o modo invisível.
Em muitos teclados, o AltGr do lado direito da barra de espaço funciona como Control mais Alt, então Shift mais AltGr mais I pode abrir e fechar a janela do mesmo jeito. O padrão gravado é Control mais Alt mais Shift mais I, I de invisível.

Na janela principal:
Setas para baixo e para cima passeiam pela lista.
Na lista de sites, Enter lista as manchetes do site escolhido.
Na lista de manchetes, Enter abre a matéria em texto limpo, numa aba.
Control mais Tab alterna entre a lista e as matérias abertas, passando de uma matéria para outra.
Control mais Shift mais Tab faz o caminho contrário.
Control mais F4 fecha a aba da matéria que está aberta, uma por vez, mesmo com muitas matérias abertas. Ele anuncia só: aba fechada. Com o foco na lista, sem matéria em foco, Control mais F4 fecha a janela principal, anunciando o fechamento, sem apagar os sites cadastrados.
Control mais C copia a notícia: na matéria, copia o texto, ou só a parte selecionada; na lista de manchetes, copia o título, o site e o link.
Escape não fecha nada: só volta um passo por vez, da matéria para as manchetes e das manchetes para os sites. Nos sites, ele só avisa que você já está na lista de sites, sem fechar o programa por acidente. Para fechar a janela, use Control mais F4 na lista, o botão Fechar, Alt mais F4 ou Control mais Alt mais Shift mais I para o modo invisível.
F1 abre esta ajuda.
Tab passeia pelos botões: Cadastrar sites, Copiar notícia, Salvar notícia, Notícias anteriores, Ajuda e Fechar.
Salvar notícia guarda o texto num arquivo na pasta Downloads, com o título da notícia como nome do arquivo.
Notícias anteriores carrega manchetes mais antigas do site aberto, acrescentando no fim da lista.
Ao entrar num site, ele verifica sozinho, em segundo plano, se saiu notícia nova: se saiu, coloca no topo e avisa, sem perder onde você estava. As manchetes são lidas direto, sem contagem de posição.
As manchetes vêm da página que você cadastrou, a inicial ou a editoria, na ordem dos destaques dela. O feed RSS do site só entra como reserva, se a página falhar ou render poucas manchetes, e para trazer notícias anteriores.

No modo invisível, com a janela principal fechada:
Control mais Shift mais Alt mais seta direita: próximo site cadastrado.
Control mais Shift mais Alt mais seta esquerda: site cadastrado anterior.
Control mais Shift mais Alt mais seta para baixo: próxima manchete do site atual.
Control mais Shift mais Alt mais seta para cima: manchete anterior.
Control mais Shift mais Alt mais Enter: abrir a manchete atual em texto limpo.
Control mais Shift mais Alt mais Q: carregar notícias anteriores, mais antigas, do site atual.
Control mais Shift mais Alt mais F1: abrir esta ajuda.
Control mais Alt mais Shift mais I, I de invisível: abrir a janela principal.
Com a janela principal aberta, essas combinações não navegam por trás: ele avisa que a janela está aberta e pede para usar as setas na lista.

Na janela de cadastro dos sites:
Adicionar site, Editar site e Excluir site cuidam do cadastro. Delete também exclui o site selecionado, com confirmação. Escape fecha o cadastro.
Alt mais A: adicionar site. Alt mais E: editar site. Alt mais X: excluir site. Alt mais T: teclas de atalho. Alt mais F: fechar o cadastro.

Trocar as teclas de atalho:
Na janela de cadastro de sites, o botão Teclas de atalho, ou Alt mais T, abre a lista das funções com a tecla atual de cada uma. Escolha a função, aperte Alterar tecla e pressione a nova combinação. Se a combinação já for de outra função do complemento, ele recusa e diz de quem é, sem alterar nada. Escape cancela a captura. O botão Restaurar padrões volta todas as teclas ao mapa desta versão. As teclas também podem ser alteradas no menu do NVDA, em Preferências, Definir comandos, categoria KS NEWS ACCESSIBLE.

Para fechar esta ajuda, aperte Escape."""


class JanelaAjuda(wx.Dialog):
	"""Lista simples das teclas de atalho. Não mexe em abas nem navegação."""

	def __init__(self, parent):
		super().__init__(
			parent,
			title="KS NEWS ACCESSIBLE - Teclas de atalho",
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		principal = wx.BoxSizer(wx.VERTICAL)
		self.texto = wx.TextCtrl(
			self,
			value=TEXTO_AJUDA,
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2,
		)
		self.texto.SetName("Teclas de atalho do KS NEWS ACCESSIBLE")
		principal.Add(self.texto, 1, wx.ALL | wx.EXPAND, 8)
		botao_fechar = wx.Button(self, label="&Fechar")
		principal.Add(botao_fechar, 0, wx.ALL, 8)
		self.SetSizer(principal)
		self.SetSize((640, 560))
		self.CentreOnScreen()
		botao_fechar.Bind(wx.EVT_BUTTON, lambda evento: self._fechar())
		self.Bind(wx.EVT_CHAR_HOOK, self._ao_teclar)
		self.Bind(wx.EVT_CLOSE, lambda evento: self._fechar())
		wx.CallAfter(self._foco_inicial)

	def _foco_inicial(self):
		self.texto.SetFocus()
		self.texto.SetInsertionPoint(0)
		ui.message("KS NEWS ACCESSIBLE, teclas de atalho. Escape fecha a ajuda.")

	def _fechar(self):
		if self.IsModal():
			self.EndModal(wx.ID_CANCEL)
		else:
			self.Destroy()

	def _ao_teclar(self, evento):
		if evento.GetKeyCode() == wx.WXK_ESCAPE:
			self._fechar()
			return
		evento.Skip()


# ---------------------------------------------------------------------------
# Navegação invisível
# ---------------------------------------------------------------------------

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = ADDON_CATEGORY

	def __init__(self):
		super().__init__()
		self.sites = carregar_sites()
		self.cache = {}  # url do feed -> lista de manchetes
		self.site_atual = -1
		self.manchete_atual = 0
		self._carregando = set()
		self._esperando_carga = {}  # feed -> lista de (ao_pronto, ao_falhar)
		self._janela_principal = None
		self._item_menu = None
		self._limite_visivel = {}  # feed -> quantas manchetes já apareceram
		self._pagina_antiga = {}  # feed -> próxima página antiga a tentar
		self._fim_antigas = set()  # feeds sem mais notícias anteriores
		self._posicoes = {}  # feed -> manchete onde a pessoa parou no site
		self._ultima_verificacao = {}  # feed -> hora da última checagem
		self._verificando = set()
		self._materias_cache = {}  # link -> (titulo, paragrafos, origem)
		self._precarregando = set()  # links em pré-carga
		self._timer_precarga = None
		self._falha_carga = {}  # feed -> (hora, mensagem)
		self._adicionar_menu()

	def _adicionar_menu(self):
		"""Entrada KS NEWS ACCESSIBLE no menu Ferramentas do NVDA."""
		try:
			menu = gui.mainFrame.sysTrayIcon.toolsMenu
			self._item_menu = menu.Append(
				wx.ID_ANY,
				"KS NEWS ACCESSIBLE",
				"Abrir a janela de notícias do KS NEWS ACCESSIBLE",
			)
			gui.mainFrame.sysTrayIcon.Bind(
				wx.EVT_MENU, self._menu_abrir, self._item_menu)
		except Exception:
			self._item_menu = None

	def _menu_abrir(self, evento):
		wx.CallAfter(self.abrir_janela_principal)

	def terminate(self):
		if self._item_menu is not None:
			try:
				menu = gui.mainFrame.sysTrayIcon.toolsMenu
				menu.Remove(self._item_menu)
				self._item_menu.Destroy()
			except Exception:
				pass
			self._item_menu = None
		if self._janela_principal is not None:
			try:
				self._janela_principal.Destroy()
			except Exception:
				pass
			self._janela_principal = None
		super().terminate()

	# -- janela principal --------------------------------------------------

	def janela_aberta(self):
		return (
			self._janela_principal is not None
			and self._janela_principal.IsShown()
		)

	def _garantir_janela(self):
		if self._janela_principal is None:
			self._janela_principal = JanelaPrincipal(
				gui.mainFrame, self, ao_fechar=self._janela_fechou)
			self._janela_principal.mostrar_sites(focar=False)
		return self._janela_principal

	def _janela_fechou(self):
		self._janela_principal = None

	def abrir_janela_principal(self):
		janela = self._garantir_janela()
		ja_aberta = janela.IsShown()
		janela.Show()
		janela.Raise()
		janela.focar_atual()
		if not ja_aberta:
			if janela.visao == "materia" and janela.abas:
				ui.message(
					"KS NEWS ACCESSIBLE. Matéria: %s"
					% janela.abas[janela.atual]["titulo"])
			elif janela.nivel == "manchetes" and 0 <= janela.site_lista < len(self.sites):
				ui.message(
					"KS NEWS ACCESSIBLE. Manchetes de %s."
					% self.sites[janela.site_lista]["nome"])
			else:
				ui.message(
					"KS NEWS ACCESSIBLE. Sites cadastrados. "
					"Setas escolhem, Enter lista as manchetes.")

	def fechar_janela_principal(self):
		"""Esconde a janela e volta ao modo invisível, guardando as abas."""
		if self.janela_aberta():
			self._janela_principal.Hide()
		ui.message("Modo invisível.")

	def alternar_janela(self):
		if self.janela_aberta():
			self.fechar_janela_principal()
		else:
			self.abrir_janela_principal()

	def _recusar_modo_janela(self):
		"""Teclas do modo invisível não navegam com a janela aberta."""
		if self.janela_aberta():
			ui.message("Janela aberta. Use as setas na lista.")
			return True
		return False

	def entrar_site_janela(self, indice, janela):
		"""Enter num site da janela principal: lista as manchetes dele."""
		if not (0 <= indice < len(self.sites)):
			return
		if 0 <= self.site_atual < len(self.sites):
			self._posicoes[self.sites[self.site_atual]["feed"]] = (
				self.manchete_atual)
		self.site_atual = indice
		site = self.sites[indice]
		url_feed = site["feed"]
		self.manchete_atual = self._posicoes.get(url_feed, 0)
		ja_tinha = url_feed in self.cache

		def ao_pronto(itens):
			if self._janela_principal is not janela or not janela.IsShown():
				return
			janela.mostrar_manchetes(indice, itens)
			if itens:
				posicao = max(0, min(self.manchete_atual, len(itens) - 1))
				ui.message(
					"%s: %s" % (site["nome"], itens[posicao]["titulo"]))
			else:
				ui.message("%s: nenhuma manchete agora." % site["nome"])
			if ja_tinha:
				self._verificar_novas(indice)

		def ao_falhar(mensagem):
			if self._janela_principal is not janela or not janela.IsShown():
				return
			janela.mostrar_manchetes(indice, [])
			ui.message("%s: %s" % (site["nome"], mensagem))

		self._carregar_site(indice, ao_pronto, ao_falhar)

	# -- estado -----------------------------------------------------------

	def ao_mudar_sites(self, url_feed, itens):
		"""Cadastro mudou: ajusta a posição e aproveita as manchetes já testadas."""
		if url_feed and itens:
			self.cache[url_feed] = itens
			self._limite_visivel[url_feed] = min(LOTE_MANCHETES, len(itens))
			self._ultima_verificacao[url_feed] = time.time()
		if self.site_atual >= len(self.sites):
			self.site_atual = len(self.sites) - 1
		self.manchete_atual = 0
		if self.janela_aberta():
			self._janela_principal.mostrar_sites(
				selecionar=max(0, self.site_atual), focar=False)

	def _manchetes_atuais(self):
		if 0 <= self.site_atual < len(self.sites):
			url_feed = self.sites[self.site_atual]["feed"]
			itens = self.cache.get(url_feed) or []
			limite = self._limite_visivel.get(url_feed, len(itens))
			return itens[:limite]
		return []

	def _sem_sites(self):
		ui.message(
			"Nenhum site cadastrado no KS NEWS ACCESSIBLE. "
			"Abra a janela pelo menu Ferramentas do NVDA e use o "
			"botão Cadastrar sites."
		)

	def _anunciar_site(self, itens, aviso=""):
		site = self.sites[self.site_atual]
		if itens:
			indice = max(0, min(self.manchete_atual, len(itens) - 1))
			self.manchete_atual = indice
			ui.message("%s%s: %s" % (aviso, site["nome"], itens[indice]["titulo"]))
		else:
			ui.message("%s%s: nenhuma manchete agora." % (aviso, site["nome"]))

	def _anunciar_manchete(self):
		itens = self._manchetes_atuais()
		if not itens:
			return
		self.manchete_atual = max(0, min(self.manchete_atual, len(itens) - 1))
		ui.message(itens[self.manchete_atual]["titulo"])
		self._agendar_precarga(itens[self.manchete_atual])

	def _agendar_precarga(self, item):
		"""Pré-carrega a matéria da manchete onde a pessoa parou.

		Espera a seleção assentar por um instante e busca em segundo
		plano, uma de cada vez, guardando no cache. Ao dar Enter, a
		matéria abre na hora. Não anuncia nada nem rouba foco.
		"""
		link = (item or {}).get("link") or ""
		if not link or link in self._materias_cache or link in self._precarregando:
			return
		if self._timer_precarga is not None:
			try:
				self._timer_precarga.Stop()
			except Exception:
				pass
		def disparar():
			self._timer_precarga = None
			if link in self._materias_cache or link in self._precarregando:
				return
			self._precarregando.add(link)
			def trabalho():
				try:
					resultado = buscar_texto_materia(
						link, resumo=item.get("resumo", ""))
					self._materias_cache[link] = resultado
				except Exception:
					pass
				finally:
					self._precarregando.discard(link)
			threading.Thread(target=trabalho, daemon=True).start()
		try:
			self._timer_precarga = wx.CallLater(1200, disparar)
		except Exception:
			self._timer_precarga = None

	def _carregar_site(self, indice, ao_pronto, ao_falhar=None):
		"""Busca as manchetes do site e chama ao_pronto(itens) na tela."""
		site = self.sites[indice]
		url_feed = site["feed"]
		if url_feed in self.cache:
			ao_pronto(self._visiveis(url_feed))
			return
		falha = self._falha_carga.get(url_feed)
		if falha and time.time() - falha[0] < 30:
			# Falhou agorinha: não martela o site de novo a cada Enter.
			if ao_falhar is not None:
				ao_falhar(falha[1])
			else:
				ui.message("%s: %s" % (site["nome"], falha[1]))
			return
		if url_feed in self._carregando:
			self._esperando_carga.setdefault(url_feed, []).append(
				(ao_pronto, ao_falhar))
			ui.message("Carregando as manchetes de %s. Aguarde." % site["nome"])
			return
		self._carregando.add(url_feed)
		ui.message("Carregando as manchetes de %s." % site["nome"])

		def trabalho():
			try:
				itens = buscar_manchetes_site(site)
			except ErroBusca as erro:
				wx.CallAfter(self._falhou_carga, url_feed, site["nome"], str(erro))
				return
			except Exception as erro:
				wx.CallAfter(
					self._falhou_carga, url_feed, site["nome"],
					"Não consegui buscar as manchetes. Motivo: %s" % str(erro)[:140],
				)
				return
			wx.CallAfter(self._carga_pronta, url_feed, itens, ao_pronto)

		threading.Thread(target=trabalho, daemon=True).start()

	def _carga_pronta(self, url_feed, itens, ao_pronto):
		self._carregando.discard(url_feed)
		self._falha_carga.pop(url_feed, None)
		self.cache[url_feed] = itens
		self._limite_visivel[url_feed] = min(LOTE_MANCHETES, len(itens))
		self._ultima_verificacao[url_feed] = time.time()
		ao_pronto(self._visiveis(url_feed))
		for esperando, _falhar in self._esperando_carga.pop(url_feed, []):
			esperando(self._visiveis(url_feed))

	def _visiveis(self, url_feed):
		itens = self.cache.get(url_feed) or []
		return itens[: self._limite_visivel.get(url_feed, len(itens))]

	def _falhou_carga(self, url_feed, nome_site, mensagem):
		self._carregando.discard(url_feed)
		self._falha_carga[url_feed] = (time.time(), mensagem)
		esperando = self._esperando_carga.pop(url_feed, [])
		avisou = False
		for _pronto, ao_falhar in esperando:
			if ao_falhar is not None:
				ao_falhar(mensagem)
				avisou = True
		if not avisou:
			ui.message("%s: %s" % (nome_site, mensagem))

	def _ir_para_site(self, indice, aviso=""):
		if 0 <= self.site_atual < len(self.sites):
			self._posicoes[self.sites[self.site_atual]["feed"]] = self.manchete_atual
		self.site_atual = indice
		url_feed = self.sites[indice]["feed"]
		self.manchete_atual = self._posicoes.get(url_feed, 0)
		ja_tinha = url_feed in self.cache

		def ao_pronto(itens):
			# Só anuncia se a pessoa ainda estiver neste site.
			if self.site_atual == indice:
				self._anunciar_site(itens, aviso=aviso)
			if ja_tinha:
				self._verificar_novas(indice)

		self._carregar_site(indice, ao_pronto)

	def _verificar_novas(self, indice):
		"""Checagem automática ao focar o site, com espera mínima.

		Busca em segundo plano, sem travar a navegação e sem anunciar erro.
		Notícia nova entra no topo e a manchete atual continua a mesma.
		"""
		site = self.sites[indice]
		url_feed = site["feed"]
		agora = time.time()
		if url_feed in self._verificando or url_feed in self._carregando:
			return
		if agora - self._ultima_verificacao.get(url_feed, 0) < ESPERA_VERIFICACAO:
			return
		self._ultima_verificacao[url_feed] = agora
		self._verificando.add(url_feed)

		def trabalho():
			try:
				itens = buscar_manchetes_site(site)
			except Exception:
				wx.CallAfter(self._verificando.discard, url_feed)
				return
			wx.CallAfter(self._novas_prontas, indice, url_feed, itens)

		threading.Thread(target=trabalho, daemon=True).start()

	def _novas_prontas(self, indice, url_feed, itens):
		self._verificando.discard(url_feed)
		antigas = self.cache.get(url_feed) or []
		conhecidos = {item["link"] for item in antigas}
		novas = [item for item in itens if item["link"] not in conhecidos]
		if not novas:
			return
		self.cache[url_feed] = novas + antigas
		self._limite_visivel[url_feed] = (
			self._limite_visivel.get(url_feed, len(antigas)) + len(novas)
		)
		if self.site_atual == indice:
			# A manchete onde a pessoa estava desce junto com as novas.
			self.manchete_atual += len(novas)
			self._posicoes[url_feed] = self.manchete_atual
			if self.janela_aberta():
				janela = self._janela_principal
				if janela.nivel == "manchetes" and janela.site_lista == indice:
					janela.atualizar_manchetes()
					janela.lista.SetSelection(self.manchete_atual)
			if len(novas) == 1:
				ui.message("Uma notícia nova em %s, no topo." % self.sites[indice]["nome"])
			else:
				ui.message(
					"%d notícias novas em %s, no topo."
					% (len(novas), self.sites[indice]["nome"])
				)

	# -- scripts ----------------------------------------------------------

	@script(
		description="KS NEWS ACCESSIBLE: próximo site cadastrado (modo invisível)",
		gesture="kb:control+shift+alt+rightArrow",
	)
	def script_proximo_site(self, gesture):
		if self._recusar_modo_janela():
			return
		if not self.sites:
			self._sem_sites()
			return
		if self.site_atual < 0:
			self._ir_para_site(0)
			return
		proximo = self.site_atual + 1
		voltou = proximo >= len(self.sites)
		if voltou:
			proximo = 0
		self._ir_para_site(proximo, aviso="Voltou ao primeiro site. " if voltou else "")

	@script(
		description="KS NEWS ACCESSIBLE: site cadastrado anterior (modo invisível)",
		gesture="kb:control+shift+alt+leftArrow",
	)
	def script_site_anterior(self, gesture):
		if self._recusar_modo_janela():
			return
		if not self.sites:
			self._sem_sites()
			return
		if self.site_atual < 0:
			self._ir_para_site(0)
			return
		anterior = self.site_atual - 1
		voltou = anterior < 0
		if voltou:
			anterior = len(self.sites) - 1
		self._ir_para_site(anterior, aviso="Voltou ao último site. " if voltou else "")

	@script(
		description="KS NEWS ACCESSIBLE: próxima manchete (modo invisível)",
		gesture="kb:control+shift+alt+downArrow",
	)
	def script_proxima_manchete(self, gesture):
		self._mover_manchete(1)

	@script(
		description="KS NEWS ACCESSIBLE: manchete anterior (modo invisível)",
		gesture="kb:control+shift+alt+upArrow",
	)
	def script_manchete_anterior(self, gesture):
		self._mover_manchete(-1)

	def _mover_manchete(self, passo):
		if self._recusar_modo_janela():
			return
		if not self.sites:
			self._sem_sites()
			return
		if self.site_atual < 0:
			self._ir_para_site(0)
			return
		itens = self._manchetes_atuais()
		if not itens:
			# Ainda não carregou, ou a carga falhou: tenta de novo.
			indice = self.site_atual

			def ao_pronto(carregadas):
				if self.site_atual == indice:
					self.manchete_atual = 0
					self._anunciar_manchete()

			self._carregar_site(indice, ao_pronto)
			return
		nova = self.manchete_atual + passo
		if nova >= len(itens):
			ui.message(
				"Última manchete de %s: %s. Control mais Shift mais Alt mais Q carrega notícias anteriores."
				% (self.sites[self.site_atual]["nome"], itens[-1]["titulo"])
			)
			self.manchete_atual = len(itens) - 1
			return
		if nova < 0:
			ui.message(
				"Primeira manchete de %s: %s"
				% (self.sites[self.site_atual]["nome"], itens[0]["titulo"])
			)
			self.manchete_atual = 0
			return
		self.manchete_atual = nova
		self._anunciar_manchete()

	@script(
		description="KS NEWS ACCESSIBLE: carregar notícias anteriores (modo invisível)",
		gesture="kb:control+shift+alt+q",
	)
	def script_anteriores(self, gesture):
		if self._recusar_modo_janela():
			return
		self.carregar_anteriores()

	def carregar_anteriores(self, ao_pronto=None):
		if not self.sites:
			self._sem_sites()
			return
		if self.site_atual < 0:
			self._ir_para_site(0)
			return
		site = self.sites[self.site_atual]
		url_feed = site["feed"]
		if url_feed not in self.cache:
			indice = self.site_atual

			def ao_pronto(itens):
				if self.site_atual == indice:
					self._anunciar_site(itens)

			self._carregar_site(indice, ao_pronto)
			return
		todas = self.cache[url_feed]
		limite = self._limite_visivel.get(url_feed, len(todas))
		if limite < len(todas):
			# Já há notícias mais antigas guardadas: revela o próximo lote.
			novo_limite = min(len(todas), limite + LOTE_MANCHETES)
			self._limite_visivel[url_feed] = novo_limite
			entraram = novo_limite - limite
			ui.message(
				"Entraram %d notícias anteriores de %s."
				% (entraram, site["nome"])
			)
			if ao_pronto is not None:
				ao_pronto()
			return
		if url_feed in self._fim_antigas:
			ui.message("Não há mais notícias anteriores em %s." % site["nome"])
			return
		if url_feed in self._carregando:
			ui.message("Já estou carregando notícias anteriores de %s. Aguarde." % site["nome"])
			return
		pagina = self._pagina_antiga.get(url_feed, 2)
		conhecidos = {item["link"] for item in todas}
		self._carregando.add(url_feed)
		ui.message("Carregando notícias anteriores de %s." % site["nome"])

		def trabalho():
			try:
				itens = buscar_manchetes_antigas_site(site, pagina, conhecidos)
			except Exception:
				itens = []
			wx.CallAfter(
				self._anteriores_prontas, url_feed, site["nome"], pagina,
				itens, ao_pronto)

		threading.Thread(target=trabalho, daemon=True).start()

	def _anteriores_prontas(self, url_feed, nome_site, pagina, itens,
			ao_pronto=None):
		self._carregando.discard(url_feed)
		if not itens:
			self._fim_antigas.add(url_feed)
			ui.message(
				"Não achei notícias anteriores em %s. Pode ser o fim da lista do site."
				% nome_site
			)
			return
		self._pagina_antiga[url_feed] = pagina + 1
		self.cache[url_feed] = (self.cache.get(url_feed) or []) + itens
		limite = self._limite_visivel.get(url_feed, 0)
		reveladas = min(LOTE_MANCHETES, len(itens))
		self._limite_visivel[url_feed] = limite + reveladas
		ui.message(
			"Entraram %d notícias anteriores de %s."
			% (reveladas, nome_site)
		)
		if ao_pronto is not None:
			ao_pronto()

	@script(
		description="KS NEWS ACCESSIBLE: abrir a manchete atual em texto limpo (modo invisível)",
		gesture="kb:control+shift+alt+enter",
	)
	def script_abrir_manchete(self, gesture):
		if self._recusar_modo_janela():
			return
		if not self.sites:
			self._sem_sites()
			return
		if self.site_atual < 0:
			self._ir_para_site(0)
			return
		itens = self._manchetes_atuais()
		if not itens:
			ui.message(
				"As manchetes de %s ainda não carregaram. "
				"Aperte Control mais Shift mais Alt mais seta para baixo para carregar."
				% self.sites[self.site_atual]["nome"]
			)
			return
		item = itens[max(0, min(self.manchete_atual, len(itens) - 1))]
		site = self.sites[self.site_atual]
		self._abrir_materia(site, item)

	def _abrir_materia(self, site, item):
		janela = self._garantir_janela()
		cabecalho = [item["titulo"], "Site: %s" % site["nome"]]
		if item.get("data"):
			cabecalho.append("Data: %s" % item["data"])
		texto_inicial = "\n".join(cabecalho) + "\n\nCarregando o texto da matéria..."
		indice_aba = janela.adicionar_aba(
			item["titulo"], texto_inicial,
			site_nome=site["nome"], link=item["link"])
		if not janela.IsShown():
			janela.Show()
		janela.Raise()
		janela.focar_atual()
		ui.message("Abrindo: %s" % item["titulo"])
		guardada = self._materias_cache.get(item["link"])
		if guardada is None and item["link"] in self._precarregando:
			# A pré-carga desta matéria já está buscando: espera ela
			# terminar em vez de baixar a mesma página outra vez.
			def esperar_precarga():
				limite = time.time() + PRAZO_MATERIA
				while (item["link"] in self._precarregando
						and time.time() < limite):
					time.sleep(0.1)
				pronta = self._materias_cache.get(item["link"])
				if pronta is not None:
					titulo_p, paragrafos_p, origem_p = pronta
					wx.CallAfter(
						self._materia_pronta, janela, indice_aba, site, item,
						titulo_p, paragrafos_p, origem_p)
				else:
					wx.CallAfter(
						self._abrir_materia_sem_cache, janela, indice_aba,
						site, item)
			threading.Thread(target=esperar_precarga, daemon=True).start()
			return
		if guardada is not None:
			titulo, paragrafos, origem = guardada
			wx.CallAfter(
				self._materia_pronta, janela, indice_aba, site, item,
				titulo, paragrafos, origem)
			return

		self._abrir_materia_sem_cache(janela, indice_aba, site, item)

	def _abrir_materia_sem_cache(self, janela, indice_aba, site, item):
		def trabalho():
			try:
				titulo, paragrafos, origem = buscar_texto_materia(
					item["link"], resumo=item.get("resumo", "")
				)
			except ErroBusca as erro:
				wx.CallAfter(self._materia_falhou, janela, indice_aba, site, item, str(erro))
				return
			except Exception as erro:
				wx.CallAfter(
					self._materia_falhou, janela, indice_aba, site, item,
					"Não consegui abrir a matéria. Motivo: %s" % str(erro)[:140],
				)
				return
			self._materias_cache[item["link"]] = (titulo, paragrafos, origem)
			wx.CallAfter(
				self._materia_pronta, janela, indice_aba, site, item, titulo, paragrafos, origem
			)

		threading.Thread(target=trabalho, daemon=True).start()

	def _materia_pronta(self, janela, indice_aba, site, item, titulo, paragrafos, origem="materia"):
		if self._janela_principal is not janela:
			return
		partes = [titulo or item["titulo"], "Site: %s" % site["nome"]]
		if item.get("data"):
			partes.append("Data: %s" % item["data"])
		partes.append("")
		partes.extend(paragrafos)
		janela.atualizar_aba(indice_aba, titulo or item["titulo"], "\n\n".join(partes))
		palavras = len(" ".join(paragrafos).split())
		if origem == "resumo":
			ui.message(
				"Não consegui o texto completo. Aba com o resumo: %s"
				% (titulo or item["titulo"])
			)
		else:
			ui.message(
				"Matéria pronta, %d parágrafos, cerca de %d palavras: %s"
				% (len(paragrafos), palavras, titulo or item["titulo"])
			)

	def _materia_falhou(self, janela, indice_aba, site, item, mensagem):
		if self._janela_principal is not janela:
			return
		partes = [item["titulo"], "Site: %s" % site["nome"]]
		if item.get("data"):
			partes.append("Data: %s" % item["data"])
		partes.append("")
		if item.get("resumo"):
			partes.append("Resumo do feed:")
			partes.append(item["resumo"])
			partes.append("")
		partes.append(mensagem)
		partes.append("Link da matéria: %s" % item["link"])
		janela.atualizar_aba(indice_aba, item["titulo"], "\n\n".join(partes))
		ui.message("Não consegui abrir o texto completo: %s" % item["titulo"])

	@script(
		description="KS NEWS ACCESSIBLE: abrir e fechar a janela principal",
		gesture=GESTO_JANELA,
	)
	def script_janela(self, gesture):
		self.alternar_janela()

	@script(
		description="KS NEWS ACCESSIBLE: abrir a ajuda com as teclas de atalho",
		gesture="kb:control+shift+alt+f1",
	)
	def script_ajuda(self, gesture):
		if self._recusar_modo_janela():
			return
		dialogo = JanelaAjuda(gui.mainFrame)
		gui.runScriptModalDialog(dialogo)
