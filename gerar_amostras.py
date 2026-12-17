"""Plataforma de teste: gera PDFs escaneados FICTÍCIOS (só imagem, sem texto) e mede o OCR.

    python gerar_amostras.py             # só gera, em amostras/sinteticas/
    python gerar_amostras.py --avaliar   # gera, roda o OCR e mostra a taxa de acerto

Tudo aqui é inventado (nomes, CNPJ, valores): pode ir para o Git. Os PDFs gerados não vão
(.gitignore ignora amostras/ e *.pdf).
"""

import random
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PASTA = Path(__file__).parent / "amostras" / "sinteticas"
LARGURA, ALTURA, DPI = 1240, 1754, 150  # A4 a 150 dpi
FONTES = Path("C:/Windows/Fonts")  # shortcut: só Windows (o app também é); em outro SO, trocar o caminho

CLAUSULAS = [
    "CONTRATO DE PRESTAÇÃO DE SERVIÇOS Nº 2026/041",
    "Contratante: Exemplo Comércio Ltda., CNPJ 12.345.678/0001-90.",
    "Contratada: Modelo Serviços S.A., CNPJ 98.765.432/0001-10.",
    "Cláusula 1ª. O objeto deste contrato é a manutenção mensal dos equipamentos.",
    "Cláusula 2ª. O valor mensal é de R$ 1.480,00, com vencimento em 17/12/2026.",
    "Cláusula 3ª. O atraso implica multa de 2% e juros de 1% ao mês.",
    "São Paulo, 17 de dezembro de 2026.",
]


def _fonte(tamanho: int, negrito: bool = False, arquivo: str = "") -> ImageFont.FreeTypeFont:
    arquivo = arquivo or ("arialbd.ttf" if negrito else "arial.ttf")
    return ImageFont.truetype(str(FONTES / arquivo), tamanho)


def _folha(fundo="white"):
    imagem = Image.new("RGB", (LARGURA, ALTURA), fundo)
    return imagem, ImageDraw.Draw(imagem)


def _texto(desenho, linhas, x=90, y=120, passo=60, tamanho=30):
    for i, linha in enumerate(linhas):
        desenho.text((x, y + i * passo), linha, fill="black", font=_fonte(tamanho, negrito=i == 0))


def limpo():
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS)
    return imagem, CLAUSULAS


def _girar(imagem, graus):
    return imagem.rotate(graus, resample=Image.BICUBIC, fillcolor="white")


def torto():
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS)
    return _girar(imagem, -2.0), CLAUSULAS


def ruidoso():
    """Fundo cinza, ruído, desfoque e JPEG forte (como scanner ruim)."""
    random.seed(1)  # mesma amostra a cada execução
    imagem, desenho = _folha((225, 225, 225))
    _texto(desenho, CLAUSULAS)
    ruido = Image.effect_noise((LARGURA, ALTURA), 40).convert("RGB")
    imagem = Image.blend(imagem, ruido, 0.12).filter(ImageFilter.GaussianBlur(1.1))
    imagem = _girar(imagem, 1.2)
    return imagem, CLAUSULAS


def tabela():
    imagem, desenho = _folha()
    titulo = "DEMONSTRATIVO DE PARCELAS"
    desenho.text((90, 100), titulo, fill="black", font=_fonte(34, True))
    linhas = [("Parcela", "Vencimento", "Valor"), ("1", "17/01/2027", "R$ 1.480,00"),
              ("2", "17/02/2027", "R$ 1.480,00"), ("3", "17/03/2027", "R$ 1.480,00")]
    colunas = [90, 400, 800, 1150]
    for i, linha in enumerate(linhas):
        topo = 200 + i * 70
        desenho.rectangle((colunas[0], topo, colunas[-1], topo + 70), outline="black", width=2)
        for j, celula in enumerate(linha):
            desenho.text((colunas[j] + 15, topo + 18), celula, fill="black", font=_fonte(28, i == 0))
            if j:
                desenho.line((colunas[j], topo, colunas[j], topo + 70), fill="black", width=2)
    esperado = [titulo] + [" ".join(linha) for linha in linhas]
    return imagem, esperado


def colunas_e_carimbo():
    """Assinaturas lado a lado e um carimbo vermelho sobre o texto."""
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS[:4])
    esperado = CLAUSULAS[:4] + ["Contratante", "Contratada"]
    desenho.text((90, 900), "Contratante", fill="black", font=_fonte(30))
    desenho.text((700, 900), "Contratada", fill="black", font=_fonte(30))
    desenho.line((90, 890, 500, 890), fill="black", width=2)
    desenho.line((700, 890, 1110, 890), fill="black", width=2)
    desenho.ellipse((820, 180, 1100, 330), outline=(190, 30, 30), width=6)  # carimbo sobre o texto
    desenho.text((850, 235), "RECEBIDO", fill=(190, 30, 30), font=_fonte(36, True))
    return imagem, esperado


def _sujar(imagem, fundo_ruido, desfoque, graus):
    """Ruído + desfoque + inclinação, como scanner ruim."""
    ruido = Image.effect_noise((LARGURA, ALTURA), 60).convert("RGB")
    imagem = Image.blend(imagem, ruido, fundo_ruido).filter(ImageFilter.GaussianBlur(desfoque))
    return _girar(imagem, graus)


def fonte_pequena():
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS, passo=34, tamanho=17)
    return imagem, CLAUSULAS


def baixa_resolucao():
    """Mesmo texto, mas a imagem tem só ~80 dpi (fax / scanner antigo)."""
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS)
    return imagem.resize((LARGURA * 55 // 100, ALTURA * 55 // 100), Image.LANCZOS), CLAUSULAS


def muito_torto():
    imagem, desenho = _folha()
    _texto(desenho, CLAUSULAS)
    return _girar(imagem, 4.5), CLAUSULAS


def ruido_pesado():
    random.seed(2)
    imagem, desenho = _folha((200, 200, 200))
    _texto(desenho, CLAUSULAS)
    for _ in range(1500):  # pontinhos de sujeira
        x, y = random.randrange(LARGURA), random.randrange(ALTURA)
        desenho.ellipse((x, y, x + 3, y + 3), fill=(60, 60, 60))
    return _sujar(imagem, 0.3, 1.6, 2.5), CLAUSULAS


def manuscrito():
    """Letra de mão (fonte Ink Free) com cada letra levemente torta. É o cenário mais difícil."""
    random.seed(3)
    imagem, desenho = _folha()
    fonte = _fonte(40, arquivo="Inkfree.ttf")
    for i, linha in enumerate(CLAUSULAS[1:3] + CLAUSULAS[4:6]):
        x = 90
        for letra in linha:
            desenho.text((x, 150 + i * 90 + random.randint(-4, 4)), letra, fill=(20, 20, 90), font=fonte)
            x += desenho.textlength(letra, font=fonte)
    return imagem, CLAUSULAS[1:3] + CLAUSULAS[4:6]


CENARIOS = {"limpo": limpo, "torto": torto, "ruidoso": ruidoso, "tabela": tabela,
            "colunas_carimbo": colunas_e_carimbo, "fonte_pequena": fonte_pequena,
            "baixa_resolucao": baixa_resolucao, "muito_torto": muito_torto,
            "ruido_pesado": ruido_pesado, "manuscrito": manuscrito}
QUALIDADE_JPEG = {"ruidoso": 25, "ruido_pesado": 12}  # os demais: 95


def gerar() -> dict[Path, list[str]]:
    PASTA.mkdir(parents=True, exist_ok=True)
    gerados = {}
    for nome, cenario in CENARIOS.items():
        imagem, esperado = cenario()
        caminho = PASTA / f"{nome}.pdf"
        # o PDF guarda a imagem (JPEG), sem camada de texto
        dpi = DPI * imagem.width / LARGURA  # tamanho da folha continua A4
        imagem.save(caminho, "PDF", resolution=dpi, quality=QUALIDADE_JPEG.get(nome, 95))
        gerados[caminho] = esperado
    return gerados


def _normalizar(texto: str) -> str:
    return " ".join(texto.split()).lower()


def acerto(esperado: list[str], lido: str) -> float:
    return SequenceMatcher(None, _normalizar(" ".join(esperado)), _normalizar(lido)).ratio()


def numeros(linhas: list[str]) -> list[str]:
    """CNPJ, datas, valores, números de contrato: tudo que tem 2+ dígitos/pontuação colados."""
    return re.findall(r"\d[\d.,/-]*\d", " ".join(linhas))


def digitos_exatos(esperado: list[str], lido: str) -> tuple[list[str], list[str]]:
    """(acertados, errados): o número tem que aparecer idêntico no texto lido."""
    lido = lido.replace(" ", "")
    todos = numeros(esperado)
    return [n for n in todos if n in lido], [n for n in todos if n not in lido]


def avaliar(gerados: dict[Path, list[str]]) -> None:
    import pymupdf

    from app import caminho_livre, converter, criar_conversor

    conversor = criar_conversor()
    # shortcut: o app nunca sobrescreve, então reexecutar acumula "(2)", "(3)"; limpe a pasta de vez em quando
    for pdf, esperado in gerados.items():
        pesquisavel = caminho_livre(pdf, " - pesquisavel", ".pdf")  # ainda não existe: é o que será criado
        converter(conversor, pdf)
        with pymupdf.open(pesquisavel) as doc:
            lido = " ".join(pagina.get_text() for pagina in doc)
        certos, errados = digitos_exatos(esperado, lido)
        total = len(certos) + len(errados)
        print(f"{pdf.stem:16} texto: {acerto(esperado, lido):6.1%}   números exatos: {len(certos)}/{total}")
        if errados:
            print(f"{'':16} não achei: {', '.join(errados)}")


if __name__ == "__main__":
    # Autoteste da métrica (rápido, sem OCR)
    assert acerto(["Valor: R$ 1.480,00"], "valor:  r$ 1.480,00") == 1.0
    assert acerto(["Valor: R$ 1.480,00"], "xyz") < 0.2
    assert digitos_exatos(["CNPJ 12.345.678/0001-90 em 17/12/2026"], "cnpj 12.345.678/0001-90 em 17/12/2O26") == (
        ["12.345.678/0001-90"], ["17/12/2026"])
    gerados = gerar()
    print(f"{len(gerados)} PDFs gerados em {PASTA}")
    if "--avaliar" in sys.argv:
        avaliar(gerados)
