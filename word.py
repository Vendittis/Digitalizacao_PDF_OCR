"""Monta o Word usando as posições do OCR, para ficar parecido com o original.

Todas as medidas são em pontos (pt), com origem no canto superior esquerdo da página.
"""

import io
import math
import re
from dataclasses import dataclass
from statistics import median

import cv2
import numpy as np
import pymupdf
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

FOLGA = 6  # largura extra para o Word não quebrar linhas que cabiam no original


@dataclass
class Linha:
    texto: str
    x0: float
    y0: float
    x1: float
    y1: float
    negrito: bool = False
    tamanho: float = 11
    cabe: float = 99  # maior letra que não passa da largura original


def limpar(texto: str) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", texto).strip()


def tamanho_da_fonte(linha: Linha) -> float:
    """Tamanho em que o texto em Arial (mesmas medidas da Helvetica) ocupa a largura lida."""
    fonte = "hebo" if linha.negrito else "helv"
    por_ponto = pymupdf.get_text_length(linha.texto, fontname=fonte, fontsize=1)
    altura = linha.y1 - linha.y0
    estimado = (linha.x1 - linha.x0) / por_ponto if por_ponto else altura * 0.8
    return min(max(estimado, altura * 0.5, 6), altura, 36)


def definir_tamanhos(linhas: list[Linha]) -> None:
    """Calcula a fonte de cada linha e iguala as que são quase do tamanho do corpo do texto."""
    for linha in linhas:
        linha.tamanho = linha.cabe = tamanho_da_fonte(linha)
    if not linhas:
        return
    corpo = median(linha.tamanho for linha in linhas)
    for linha in linhas:
        if abs(linha.tamanho - corpo) <= corpo * 0.15:
            linha.tamanho = corpo
        linha.tamanho = round(linha.tamanho * 2) / 2  # o Word aceita meio ponto


def nao_e_texto_corrido(linha: Linha, altura_comum: float) -> bool:
    """Texto vertical, inclinado ou carimbo: melhor manter como imagem."""
    largura, altura = linha.x1 - linha.x0, linha.y1 - linha.y0
    return (altura > largura and len(linha.texto) > 2) or altura > altura_comum * 1.7


def colorida(folha, linha: Linha) -> bool:
    """Tinta colorida (caneta, carimbo), e não impressão preta."""
    foto = folha.get_pixmap(dpi=100, clip=pymupdf.Rect(linha.x0, linha.y0, linha.x1, linha.y1))
    cor = np.frombuffer(foto.samples, np.uint8).reshape(-1, foto.n).astype(int)
    tinta = cor[cor.mean(1) < 180]
    return bool(len(tinta)) and ((tinta.max(1) - tinta.min(1)) > 40).mean() > 0.15


def comprimir(paragrafos, sobra: float) -> None:
    """Se a página estourou, encolhe os espaços em branco na mesma proporção."""
    espacos = [p.paragraph_format.space_before for p in paragrafos]
    total = sum(e.pt for e in espacos if e)
    if sobra <= 0 or not total:
        return
    fator = max(1 - sobra / total, 0)
    for paragrafo, espaco in zip(paragrafos, espacos):
        if espaco:
            paragrafo.paragraph_format.space_before = Pt(espaco.pt * fator)


def agrupar_fileiras(linhas: list[Linha]) -> list[list[Linha]]:
    """Junta o que está na mesma altura (colunas, assinaturas lado a lado)."""
    fileiras: list[list[Linha]] = []
    for linha in sorted(linhas, key=lambda l: (l.y0 + l.y1) / 2):
        if fileiras:
            base = fileiras[-1][0]
            distancia = (linha.y0 + linha.y1) / 2 - (base.y0 + base.y1) / 2
            if distancia < (base.y1 - base.y0) * 0.5:
                fileiras[-1].append(linha)
                continue
        fileiras.append([linha])
    return [juntar_vizinhos(sorted(f, key=lambda l: l.x0)) for f in fileiras]


def juntar_vizinhos(fileira: list[Linha]) -> list[Linha]:
    juntas = [fileira[0]]
    for linha in fileira[1:]:
        a = juntas[-1]
        if linha.x0 - a.x1 < (a.y1 - a.y0) * 2.5:
            juntas[-1] = Linha(f"{a.texto} {linha.texto}", a.x0, min(a.y0, linha.y0), linha.x1,
                               max(a.y1, linha.y1), a.negrito, a.tamanho)
        else:
            juntas.append(linha)
    return juntas


def agrupar_paragrafos(fileiras, esquerda: float, direita: float) -> list[list[list[Linha]]]:
    """Linhas que vão até a margem direita continuam no mesmo parágrafo (texto editável)."""
    largura = direita - esquerda
    paragrafos: list[list[list[Linha]]] = []
    for fileira in fileiras:
        if paragrafos:
            atual = paragrafos[-1]
            anterior, linha = atual[-1], fileira[0]
            # bloco recuado (preâmbulo): vale o alinhamento, mesmo que o OCR varie o tamanho
            if (
                len(anterior) == 1
                and len(fileira) == 1
                and anterior[0].x0 - esquerda > largura * 0.3
                and abs(linha.x0 - anterior[0].x0) < largura * 0.03
                and anterior[0].x1 > direita - largura * 0.08
                and linha.y0 - anterior[0].y1 < (linha.y1 - linha.y0) * 0.9
            ):
                atual.append(fileira)
                continue
            if (
                len(anterior) == 1
                and len(fileira) == 1
                and anterior[0].x1 > direita - largura * 0.08  # a anterior encheu a linha
                # encheu o próprio bloco (vale para preâmbulo recuado)
                and anterior[0].x1 - anterior[0].x0 > max(largura * 0.3, (direita - anterior[0].x0) * 0.8)
                and linha.y0 - anterior[0].y1 < (linha.y1 - linha.y0) * 0.9
                and linha.tamanho == anterior[0].tamanho
                and linha.negrito == anterior[0].negrito
                # mesmo alinhamento à esquerda (a 1ª linha pode ter recuo)
                and any(
                    abs(linha.x0 - x) < largura * 0.02
                    for x in ([atual[1][0].x0] if len(atual) > 1 else [esquerda, anterior[0].x0])
                )
            ):
                atual.append(fileira)
                continue
        paragrafos.append([fileira])
    return paragrafos


def escrever(paragrafo, texto: str, linha: Linha):
    trecho = paragrafo.add_run(texto)
    trecho.font.size = Pt(linha.tamanho)
    trecho.bold = linha.negrito


def espacar(paragrafo, antes: float, entrelinha: float):
    formato = paragrafo.paragraph_format
    formato.space_before = Pt(max(antes, 0))
    formato.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    formato.line_spacing = Pt(entrelinha)


def escrever_paragrafo(doc, grupo, esquerda: float, direita: float, cursor: float) -> float:
    """Escreve um parágrafo e devolve a altura em que ele termina."""
    primeira = grupo[0][0]
    linhas = [f[0] for f in grupo]
    if len(grupo) > 1:
        entrelinha = median(b.y0 - a.y0 for a, b in zip(linhas, linhas[1:]))
    else:
        entrelinha = max(primeira.tamanho * 1.15, primeira.y1 - primeira.y0)
    recuado = len(grupo) > 1 and linhas[1].x0 - esquerda > (direita - esquerda) * 0.3
    if len(grupo) > 1:
        cabem = [l.cabe for l in linhas]
        teto = math.floor((min(cabem) if recuado else median(cabem)) * 2) / 2
        for linha in linhas:
            linha.tamanho = min(linha.tamanho, teto)
    paragrafo = doc.add_paragraph()
    espacar(paragrafo, primeira.y0 - cursor, entrelinha)
    formato = paragrafo.paragraph_format
    largura = direita - esquerda

    if len(grupo) == 1 and len(grupo[0]) > 1:  # colunas: usa tabulações
        formato.left_indent = Pt(primeira.x0 - esquerda)
        for coluna in grupo[0][1:]:
            formato.tab_stops.add_tab_stop(Pt(coluna.x0 - esquerda))
        for i, coluna in enumerate(grupo[0]):
            escrever(paragrafo, ("\t" if i else "") + coluna.texto, coluna)
    else:
        folga_esq = primeira.x0 - esquerda
        folga_dir = direita - primeira.x1
        if len(grupo) > 1:
            base = linhas[1].x0
            formato.left_indent = Pt(base - esquerda)
            formato.first_line_indent = Pt(primeira.x0 - base)
            if all(direita - l.x1 < largura * 0.04 for l in linhas[:-1]):
                paragrafo.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif folga_esq > largura * 0.05 and abs(folga_esq - folga_dir) < largura * 0.05:
            paragrafo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif folga_dir < largura * 0.03 and folga_esq > largura * 0.4:
            paragrafo.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:
            formato.left_indent = Pt(folga_esq)
        for i, linha in enumerate(linhas):
            escrever(paragrafo, (("\n" if recuado else " ") if i else "") + linha.texto, linha)

    return max(cursor, primeira.y0) + entrelinha * len(grupo)


def bordas_da_grade(celulas, quantas: int, inicio: float, fim: float, eixo: str) -> list[float]:
    """Onde começa cada coluna (eixo "col") ou linha (eixo "row"); se faltar, divide por igual."""
    inicios = [None] * quantas
    for celula in celulas:
        if celula.bbox is not None and getattr(celula, f"{eixo}_span") == 1:
            i = getattr(celula, f"start_{eixo}_offset_idx")
            valor = celula.bbox.l if eixo == "col" else celula.bbox.t
            inicios[i] = min(valor, inicios[i]) if inicios[i] is not None else valor
    bordas = [inicio, *inicios[1:], fim]
    if any(b is None for b in bordas) or bordas != sorted(set(bordas)):
        bordas = [inicio + (fim - inicio) * i / quantas for i in range(quantas + 1)]
    return bordas


def fonte_que_cabe(celulas, colunas: list[float], linhas: list[float], maximo: float) -> float:
    """Maior letra em que o texto das células não deixa a tabela mais alta que a original."""
    tamanho = maximo
    while tamanho > 6:
        alturas = [b - a for a, b in zip(linhas, linhas[1:])]
        for celula in celulas:
            if celula.row_span != 1:
                continue
            largura = colunas[celula.end_col_offset_idx] - colunas[celula.start_col_offset_idx] - 11
            texto = pymupdf.get_text_length(limpar(celula.text), fontname="helv", fontsize=tamanho)
            voltas = math.ceil(texto * 1.08 / max(largura, 1))  # 8%: quebra entre palavras
            i = celula.start_row_offset_idx
            alturas[i] = max(alturas[i], voltas * tamanho * 1.15)
        if sum(alturas) <= (linhas[-1] - linhas[0]) * 1.01:
            break
        tamanho -= 0.5
    return tamanho


def preencher_celula(celula, linhas: list[Linha], caixa: pymupdf.Rect) -> None:
    """Um parágrafo por item, com os vãos e a centralização vertical do original."""
    topo, base = caixa.y0, caixa.y1
    linhas = sorted(linhas, key=lambda l: l.y0)
    passos = [b.y0 - a.y0 for a, b in zip(linhas, linhas[1:]) if b.y0 - a.y1 < (a.y1 - a.y0) * 0.6]
    passo = median(passos or [linhas[0].tamanho * 1.2])
    itens = [[linhas[0]]]
    for linha in linhas[1:]:
        anterior = itens[-1][-1]
        if linha.y0 - anterior.y1 < (anterior.y1 - anterior.y0) * 0.6:
            itens[-1].append(linha)
        else:
            itens.append([linha])

    acima, abaixo = linhas[0].y0 - topo, base - linhas[-1].y1
    centrado = acima > (base - topo) * 0.15 and abs(acima - abaixo) < (base - topo) * 0.2
    if centrado:
        celula.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    fim = None
    for i, item in enumerate(itens):
        paragrafo = celula.paragraphs[0] if i == 0 else celula.add_paragraph()
        espacar(paragrafo, item[0].y0 - fim if fim is not None else 0, passo)
        sobra_esq = min(l.x0 for l in item) - caixa.x0
        sobra_dir = caixa.x1 - max(l.x1 for l in item)
        if sobra_esq > caixa.width * 0.15 and abs(sobra_esq - sobra_dir) < caixa.width * 0.15:
            paragrafo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        escrever(paragrafo, " ".join(l.texto for l in item), item[0])
        fim = item[-1].y1


def sombrear(celula, folha, caixa: pymupdf.Rect) -> None:
    """Repete o fundo cinza da célula, se houver."""
    foto = folha.get_pixmap(dpi=50, clip=caixa, colorspace=pymupdf.csGRAY)
    tom = int(np.median(np.frombuffer(foto.samples, np.uint8)))
    if 60 < tom < 225:
        fundo = OxmlElement("w:shd")
        fundo.set(qn("w:val"), "clear")
        fundo.set(qn("w:fill"), f"{tom:02X}" * 3)
        celula._tc.get_or_add_tcPr().append(fundo)


def escrever_tabela(doc, tabela, caixa, esquerda: float, tamanho: float, linhas_ocr, folha) -> None:
    dados = tabela.data
    if not dados.num_rows or not dados.num_cols:
        return
    bordas = bordas_da_grade(dados.table_cells, dados.num_cols, caixa.l, caixa.r, "col")
    alturas = bordas_da_grade(dados.table_cells, dados.num_rows, caixa.t, caixa.b, "row")
    # a célula do Word tem margem interna: recua as bordas para o texto cair no mesmo lugar
    bordas = [bordas[0], *(b - 6 for b in bordas[1:-1]), bordas[-1]]
    tamanho = fonte_que_cabe(dados.table_cells, bordas, alturas, tamanho)

    grade = doc.add_table(rows=dados.num_rows, cols=dados.num_cols, style="Table Grid")
    grade.autofit = False
    recuo = OxmlElement("w:tblInd")
    recuo.set(qn("w:w"), str(int((caixa.l - esquerda) * 20)))  # vigésimos de ponto
    recuo.set(qn("w:type"), "dxa")
    grade._tbl.tblPr.append(recuo)
    for i, coluna in enumerate(grade.columns):
        coluna.width = Pt(bordas[i + 1] - bordas[i])
        for celula in coluna.cells:
            celula.width = coluna.width

    for i, linha in enumerate(grade.rows):
        linha.height = Pt(alturas[i + 1] - alturas[i])

    for celula in dados.table_cells:
        destino = grade.cell(celula.start_row_offset_idx, celula.start_col_offset_idx)
        if celula.row_span > 1 or celula.col_span > 1:
            destino = destino.merge(
                grade.cell(celula.end_row_offset_idx - 1, celula.end_col_offset_idx - 1)
            )
        x0, x1 = bordas[celula.start_col_offset_idx], bordas[celula.end_col_offset_idx]
        y0, y1 = alturas[celula.start_row_offset_idx], alturas[celula.end_row_offset_idx]
        conteudo = [
            l for l in linhas_ocr
            if x0 <= (l.x0 + l.x1) / 2 < x1 and y0 - 3 <= (l.y0 + l.y1) / 2 < y1 - 3
        ]
        if celula.column_header:
            sombrear(destino, folha, pymupdf.Rect(x0, y0, x1, y1))
        if conteudo:
            for linha in conteudo:
                linha.tamanho = min(linha.tamanho, tamanho)
                linha.negrito = celula.column_header
            preencher_celula(destino, conteudo, pymupdf.Rect(x0, y0, x1, y1))
        else:
            destino.text = limpar(celula.text)
            for trecho in destino.paragraphs[0].runs:
                trecho.font.size = Pt(tamanho)
                trecho.bold = celula.column_header


def achar_graficos(folha, caixas_de_texto):
    """Recorta o que não é texto nem tabela: logotipo, assinaturas, carimbos, traços."""
    escala = 150 / 72
    foto = folha.get_pixmap(dpi=150)
    rgb = np.frombuffer(foto.samples, np.uint8).reshape(foto.height, foto.width, foto.n).astype(int)
    cinza = rgb.mean(axis=2).astype(np.uint8)
    caneta = ((rgb.max(axis=2) - rgb.min(axis=2)) > 40) & (cinza < 200)
    original = cinza.copy()
    for x0, y0, x1, y1 in caixas_de_texto:  # apaga o que já vai como texto
        cinza[
            max(int((y0 - 2) * escala), 0) : int((y1 + 2) * escala),
            max(int((x0 - 2) * escala), 0) : int((x1 + 2) * escala),
        ] = 255
    cinza[caneta] = original[caneta]
    tinta = cv2.dilate((cinza < 200).astype(np.uint8), np.ones((9, 9), np.uint8))
    contornos, _ = cv2.findContours(tinta, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    graficos = []
    for contorno in contornos:
        x, y, w, h = cv2.boundingRect(contorno)
        pequeno = w < 30 * escala and h < 12 * escala  # sujeira do scan
        na_borda = x == 0 or y == 0 or x + w == foto.width or y + h == foto.height
        if pequeno or na_borda or w * h > foto.width * foto.height * 0.6:
            continue
        ok, png = cv2.imencode(".png", cinza_ou_cor(folha, cinza, x, y, w, h, escala))
        if ok:
            graficos.append((x / escala, y / escala, w / escala, h / escala, png.tobytes()))
    return graficos


def cinza_ou_cor(folha, limpa, x, y, w, h, escala):
    """Recorte colorido do scan, mantendo em branco o que foi apagado."""
    recorte = pymupdf.Rect(x, y, x + w, y + h) / escala
    foto = folha.get_pixmap(dpi=150, clip=recorte)
    cor = np.frombuffer(foto.samples, np.uint8).reshape(foto.height, foto.width, foto.n)
    cor = cv2.cvtColor(cor[:h, :w], cv2.COLOR_RGB2BGR)
    cor[limpa[y : y + cor.shape[0], x : x + cor.shape[1]] == 255] = 255
    return cor


def flutuar(paragrafo, png: bytes, x: float, y: float, w: float, h: float) -> None:
    """Imagem atrás do texto, presa na posição da página (não empurra nada)."""
    imagem = paragrafo.add_run().add_picture(io.BytesIO(png), width=Pt(w), height=Pt(h))
    inline = imagem._inline
    ancora = OxmlElement("wp:anchor")
    for nome, valor in [("behindDoc", "1"), ("simplePos", "0"), ("locked", "0"), ("layoutInCell", "1"),
                        ("allowOverlap", "1"), ("relativeHeight", "0"),
                        ("distT", "0"), ("distB", "0"), ("distL", "0"), ("distR", "0")]:
        ancora.set(nome, valor)
    simples = OxmlElement("wp:simplePos")
    simples.set("x", "0")
    simples.set("y", "0")
    ancora.append(simples)
    for eixo, valor in (("wp:positionH", x), ("wp:positionV", y)):
        posicao = OxmlElement(eixo)
        posicao.set("relativeFrom", "page")
        deslocamento = OxmlElement("wp:posOffset")
        deslocamento.text = str(int(Pt(valor)))
        posicao.append(deslocamento)
        ancora.append(posicao)
    ancora.append(inline.find(qn("wp:extent")))
    ancora.append(OxmlElement("wp:wrapNone"))
    for filho in list(inline):
        ancora.append(filho)
    inline.getparent().replace(inline, ancora)


def por_pagina(itens, numero: int, altura: float):
    """Itens do Docling (com suas caixas) que estão nesta página."""
    for item in itens:
        for origem in item.prov[:1]:
            if origem.page_no == numero:
                yield item, origem.bbox.to_top_left_origin(altura)


def dentro(linha: Linha, caixa) -> bool:
    x, y = (linha.x0 + linha.x1) / 2, (linha.y0 + linha.y1) / 2
    return caixa.l <= x <= caixa.r and caixa.t <= y <= caixa.b


def ler_pagina(resultado, pagina, folha):
    """Separa o conteúdo de uma página em linhas soltas, tabelas e caixas de texto."""
    altura, largura = pagina.size.height, pagina.size.width
    documento = resultado.document
    tabelas = list(por_pagina(documento.tables, pagina.page_no, altura))
    for tabela, _ in tabelas:  # caixas das células no mesmo sistema de coordenadas
        for celula in tabela.data.table_cells:
            if celula.bbox is not None:
                celula.bbox = celula.bbox.to_top_left_origin(altura)
    titulos = [
        caixa
        for item, caixa in por_pagina(documento.texts, pagina.page_no, altura)
        if item.label.value in ("title", "section_header")
    ]

    lidas = []
    for celula in pagina.cells:
        texto = limpar(celula.text)
        c = celula.rect.to_bounding_box().to_top_left_origin(altura)
        if not texto or c.r <= c.l or c.b <= c.t:
            continue
        lidas.append(Linha(texto, c.l, c.t, c.r, c.b))

    altura_comum = median([l.y1 - l.y0 for l in lidas] or [12])
    figuras = [
        caixa
        for _, caixa in por_pagina(documento.pictures, pagina.page_no, altura)
        # ignora a "figura" que é a própria página escaneada
        if (caixa.r - caixa.l) * (caixa.b - caixa.t) < largura * altura * 0.6
    ]
    linhas, textos, na_tabela = [], [], []
    for linha in lidas:
        if (
            nao_e_texto_corrido(linha, altura_comum)
            or any(dentro(linha, caixa) for caixa in figuras)
            or colorida(folha, linha)
        ):
            continue  # não apaga da imagem: entra como recorte do scan
        textos.append((linha.x0, linha.y0, linha.x1, linha.y1))
        if any(dentro(linha, caixa) for _, caixa in tabelas):
            na_tabela.append(linha)
            continue
        linha.negrito = any(dentro(linha, caixa) for caixa in titulos)
        linhas.append(linha)
    textos += [(c.l, c.t, c.r, c.b) for _, c in tabelas]
    return linhas, tabelas, textos, na_tabela


def salvar_word(resultado, pdf, destino) -> None:
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Arial"
    estilo.paragraph_format.space_after = Pt(0)

    with pymupdf.open(pdf) as original:
        paginas = [p for p in resultado.pages if p.size is not None]
        for n, pagina in enumerate(paginas):
            if n:
                secao = doc.add_section(WD_SECTION.NEW_PAGE)
                espacar(doc.paragraphs[-1], 0, 1)  # parágrafo da quebra: quase sem altura
            else:
                secao = doc.sections[0]
            folha = original[pagina.page_no - 1]
            linhas, tabelas, textos, na_tabela = ler_pagina(resultado, pagina, folha)
            definir_tamanhos(na_tabela)
            definir_tamanhos(linhas)

            caixas = [(l.x0, l.y0, l.x1) for l in linhas]
            caixas += [(c.l, c.t, c.r) for _, c in tabelas]
            largura_pg, altura_pg = pagina.size.width, pagina.size.height
            esquerda = min((c[0] for c in caixas), default=72)
            direita = max((c[2] for c in caixas), default=largura_pg - 72)
            topo = min((c[1] for c in caixas), default=72)
            secao.page_width, secao.page_height = Pt(largura_pg), Pt(altura_pg)
            secao.left_margin = Pt(esquerda)
            secao.right_margin = Pt(max(largura_pg - direita - FOLGA, 0))
            secao.top_margin = Pt(topo)
            # O que está no pé da folha vai para o rodapé do Word
            rodape = [l for l in linhas if l.y0 > altura_pg * 0.92]
            linhas = [l for l in linhas if l.y0 <= altura_pg * 0.92]
            inicio_rodape = min([l.y0 for l in rodape] or [altura_pg - 10])
            secao.header_distance = Pt(0)
            secao.footer_distance = Pt(max(altura_pg - max([l.y1 for l in rodape] or [altura_pg]) - 2, 0))
            secao.bottom_margin = Pt(max(altura_pg - inicio_rodape - 4, 0))
            secao.footer.is_linked_to_previous = False
            if rodape:
                vazio = secao.footer.paragraphs[0]._p
                cursor = inicio_rodape
                for grupo in agrupar_paragrafos(agrupar_fileiras(rodape), esquerda, direita):
                    cursor = escrever_paragrafo(secao.footer, grupo, esquerda, direita, cursor)
                vazio.getparent().remove(vazio)

            corpo = median([l.tamanho for l in linhas] or [10])
            blocos = [
                (g[0][0].y0, "texto", g)
                for g in agrupar_paragrafos(agrupar_fileiras(linhas), esquerda, direita)
            ]
            blocos += [(caixa.t, "tabela", (t, caixa)) for t, caixa in tabelas]

            primeiro = len(doc.paragraphs)
            cursor = topo
            for y, tipo, conteudo in sorted(blocos, key=lambda b: b[0]):
                if tipo == "texto":
                    cursor = escrever_paragrafo(doc, conteudo, esquerda, direita, cursor)
                    continue
                vao = doc.add_paragraph()  # parágrafo vazio só para descer até a tabela
                espacar(vao, 0, max(y - cursor, 1))
                tabela, caixa = conteudo
                escrever_tabela(doc, tabela, caixa, esquerda, corpo, na_tabela, folha)
                cursor = caixa.b

            comprimir(doc.paragraphs[primeiro:], cursor - inicio_rodape)

            graficos = achar_graficos(folha, textos)
            if graficos:
                ancoras = doc.paragraphs[primeiro:]
                ancora = ancoras[0] if ancoras else doc.add_paragraph()
                for x, y, w, h, png in graficos:
                    flutuar(ancora, png, x, y, w, h)

    doc.save(destino)
