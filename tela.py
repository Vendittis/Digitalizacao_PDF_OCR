"""Componentes visuais do app (Tkinter + Pillow): cartões arredondados, botões, barra e ícones.

O Tkinter não suaviza bordas arredondadas, então tudo é desenhado com Pillow em
resolução maior e reduzido (anti-aliasing), e mostrado como imagem.
"""

import math
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageTk

# Paleta
FUNDO = "#F3F5FA"
BRANCO = "#FFFFFF"
BORDA = "#E1E6F0"
TEXTO = "#0F172A"
SUAVE = "#64748B"
ACENTO = "#4F46E5"
ACENTO_ESCURO = "#4338CA"
ACENTO_CLARO = "#EEF0FF"
ACENTO_BORDA = "#C7CCFA"
VERDE = "#16A34A"
VERDE_CLARO = "#E9F8EF"
VERMELHO = "#DC2626"
VERMELHO_CLARO = "#FDEDED"
ALERTA_FUNDO = "#FFF7E2"
ALERTA_BORDA = "#F2D58A"
ALERTA_TEXTO = "#7A5200"
CINZA_LINHA = "#F6F7FB"

ESCALA = 1.0  # 1.0 = 96 dpi; ajustado em iniciar()
SS = 4  # supersampling dos desenhos


def iniciar(raiz: tk.Tk) -> None:
    global ESCALA
    ESCALA = raiz.winfo_fpixels("1i") / 96


def px(n: float) -> int:
    return max(1, round(n * ESCALA))


_fontes: dict = {}


def fonte(tamanho=10, peso="normal") -> tkfont.Font:
    chave = (tamanho, peso)
    if chave not in _fontes:
        familia = "Segoe UI Semibold" if peso == "semi" else "Segoe UI"
        _fontes[chave] = tkfont.Font(family=familia, size=tamanho, weight="bold" if peso == "bold" else "normal")
    return _fontes[chave]


def _pil_fonte(tamanho: float, negrito=True) -> ImageFont.FreeTypeFont:
    for nome in ("segoeuib.ttf" if negrito else "segoeui.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(str(Path("C:/Windows/Fonts") / nome), max(1, round(tamanho)))
        except OSError:
            continue
    return ImageFont.load_default()


def cortar_meio(texto: str, fonte_: tkfont.Font, largura: int) -> str:
    """Corta com … no meio, mantendo o começo e o final (extensão do arquivo)."""
    if fonte_.measure(texto) <= largura:
        return texto
    fim = min(12, len(texto) // 3)
    cabeca = len(texto) - fim
    while cabeca > 1 and fonte_.measure(texto[:cabeca] + "…" + texto[-fim:]) > largura:
        cabeca -= 1
    return texto[:cabeca] + "…" + texto[-fim:]


# ---------------------------------------------------------------- desenhos
_cache: dict = {}


def _guardar(chave, fabrica):
    if chave not in _cache:
        if len(_cache) > 400:
            _cache.clear()
        _cache[chave] = fabrica()
    return _cache[chave]


def caixa(w: int, h: int, raio: int, cor: str, borda: str | None = None, bl: int = 1, margem: int = 0):
    """Retângulo arredondado com borda e sombra suave (a sombra ocupa a `margem`)."""

    raio = max(1, min(raio, (w - 2 * margem) // 2, (h - 2 * margem) // 2))

    def fabricar():
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if margem:
            mascara = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mascara).rounded_rectangle(
                (margem, margem + px(3), w - margem - 1, h - margem + px(2)), raio, fill=255
            )
            mascara = mascara.filter(ImageFilter.GaussianBlur(margem / 2.2)).point(lambda v: int(v * 0.17))
            sombra = Image.new("RGBA", (w, h), (30, 41, 80, 0))
            sombra.putalpha(mascara)
            img.alpha_composite(sombra)
        camada = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        ImageDraw.Draw(camada).rounded_rectangle(
            (margem * SS, margem * SS, (w - margem) * SS - 1, (h - margem) * SS - 1),
            raio * SS, fill=cor, outline=borda, width=bl * SS if borda else 0,
        )
        img.alpha_composite(camada.resize((w, h), Image.LANCZOS))
        return ImageTk.PhotoImage(img)

    return _guardar(("caixa", w, h, raio, cor, borda, bl, margem), fabricar)


def _lienzo(tam: int):
    img = Image.new("RGBA", (tam * SS, tam * SS), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _fim(img: Image.Image, tam: int):
    return ImageTk.PhotoImage(img.resize((tam, tam), Image.LANCZOS))


def _visto(d, t, x0=0.28, cor="white", largura=0.1):
    pts = [(x0 * t, 0.52 * t), (0.44 * t, 0.68 * t), (0.74 * t, 0.34 * t)]
    d.line(pts, fill=cor, width=int(largura * t), joint="curve")
    for x, y in (pts[0], pts[-1]):
        r = largura * t / 2
        d.ellipse((x - r, y - r, x + r, y + r), fill=cor)


def icone(nome: str, tam: int):
    """Ícones pequenos desenhados em código (nítidos em qualquer escala)."""

    def fabricar():
        t = tam * SS
        img, d = _lienzo(tam)
        if nome in ("app", "word", "pdf"):
            cores = {"app": ("#6366F1", "#4338CA"), "word": ("#3B82F6", "#1D4ED8"), "pdf": ("#F43F5E", "#BE123C")}
            topo, base = cores[nome]
            grad = Image.new("RGBA", (t, t))
            gd = ImageDraw.Draw(grad)
            c1, c2 = Image.new("RGB", (1, 1), topo).getpixel((0, 0)), Image.new("RGB", (1, 1), base).getpixel((0, 0))
            for y in range(t):
                f = y / t
                gd.line((0, y, t, y), fill=tuple(round(c1[i] + (c2[i] - c1[i]) * f) for i in range(3)) + (255,))
            mascara = Image.new("L", (t, t), 0)
            ImageDraw.Draw(mascara).rounded_rectangle((0, 0, t - 1, t - 1), t * 0.26, fill=255)
            img.paste(grad, (0, 0), mascara)
            if nome == "app":
                d.rounded_rectangle((t * .29, t * .2, t * .71, t * .8), t * .07, fill="white")
                for i, larg in enumerate((.3, .3, .2)):
                    y = t * (.34 + i * .13)
                    d.rounded_rectangle((t * .37, y, t * (.37 + larg), y + t * .05), t * .025, fill="#6366F1")
            else:
                texto = "W" if nome == "word" else "PDF"
                f = _pil_fonte(t * (0.5 if nome == "word" else 0.3))
                d.text((t / 2, t / 2 + t * 0.01), texto, font=f, fill="white", anchor="mm")
        elif nome == "upload":
            d.ellipse((0, 0, t - 1, t - 1), fill=ACENTO_CLARO)
            d.line((t / 2, t * .66, t / 2, t * .32), fill=ACENTO, width=int(t * .07))
            d.line((t * .36, t * .45, t / 2, t * .31, t * .64, t * .45), fill=ACENTO, width=int(t * .07), joint="curve")
            d.line((t * .33, t * .7, t * .67, t * .7), fill=ACENTO, width=int(t * .07))
            for x, y in ((t / 2, t * .31), (t * .36, t * .45), (t * .64, t * .45), (t * .33, t * .7), (t * .67, t * .7)):
                r = t * .035
                d.ellipse((x - r, y - r, x + r, y + r), fill=ACENTO)
        elif nome == "pasta":
            d.rounded_rectangle((t * .08, t * .22, t * .45, t * .45), t * .06, fill=ACENTO)
            d.rounded_rectangle((t * .08, t * .32, t * .92, t * .8), t * .1, fill="#818CF8")
            d.rounded_rectangle((t * .08, t * .4, t * .92, t * .8), t * .1, fill=ACENTO)
        elif nome == "ok":
            d.ellipse((0, 0, t - 1, t - 1), fill=VERDE)
            _visto(d, t)
        elif nome == "erro":
            d.ellipse((0, 0, t - 1, t - 1), fill=VERMELHO)
            for a, b in (((.34, .34), (.66, .66)), ((.66, .34), (.34, .66))):
                d.line((a[0] * t, a[1] * t, b[0] * t, b[1] * t), fill="white", width=int(t * .09))
        elif nome == "espera":
            d.ellipse((t * .1, t * .1, t * .9, t * .9), outline="#CBD3E1", width=int(t * .1))
        elif nome == "alerta":
            d.polygon([(t / 2, t * .08), (t * .95, t * .88), (t * .05, t * .88)], fill="#F59E0B")
            d.line((t / 2, t * .35, t / 2, t * .6), fill="white", width=int(t * .1))
            d.ellipse((t * .45, t * .69, t * .55, t * .79), fill="white")
        elif nome in ("marcado", "desmarcado"):
            if nome == "marcado":
                d.rounded_rectangle((0, 0, t - 1, t - 1), t * .3, fill=ACENTO)
                _visto(d, t, largura=0.12)
            else:
                d.rounded_rectangle((t * .04, t * .04, t * .96, t * .96), t * .28, fill="white", outline="#B6BECF", width=int(t * .07))
        elif nome == "x":
            for a, b in (((.3, .3), (.7, .7)), ((.7, .3), (.3, .7))):
                d.line((a[0] * t, a[1] * t, b[0] * t, b[1] * t), fill="#94A3B8", width=int(t * .1))
        elif nome == "offline":
            d.ellipse((t * .25, t * .25, t * .75, t * .75), fill=VERDE)
        return _fim(img, tam)

    return _guardar(("icone", nome, tam), fabricar)


def numero(n: int, tam: int):
    def fabricar():
        t = tam * SS
        img, d = _lienzo(tam)
        d.ellipse((0, 0, t - 1, t - 1), fill=ACENTO_CLARO)
        d.text((t / 2, t / 2), str(n), font=_pil_fonte(t * 0.5), fill=ACENTO, anchor="mm")
        return _fim(img, tam)

    return _guardar(("numero", n, tam), fabricar)


def giro(passo: int, tam: int = 20):
    """Quadros do indicador de 'convertendo'."""

    def fabricar():
        t = tam * SS
        img, d = _lienzo(tam)
        d.ellipse((t * .1, t * .1, t * .9, t * .9), outline="#DDE1F5", width=int(t * .12))
        ini = passo * 30
        d.arc((t * .1, t * .1, t * .9, t * .9), ini, ini + 100, fill=ACENTO, width=int(t * .12))
        return _fim(img, tam)

    return _guardar(("giro", passo, tam), fabricar)


# ---------------------------------------------------------------- widgets
def _pintar(widget: tk.Misc, antiga: str, nova: str) -> None:
    for filho in widget.winfo_children():
        if isinstance(filho, (tk.Frame, tk.Label)) and str(filho.cget("bg")).upper() == antiga.upper():
            filho.configure(bg=nova)
        _pintar(filho, antiga, nova)


class Cartao(tk.Canvas):
    """Painel arredondado. Coloque os widgets em `.interior`."""

    def __init__(self, pai, fundo=FUNDO, cor=BRANCO, borda=BORDA, bl=1, raio=18, pad=20,
                 sombra=True, min_h=0, esticar=False, largura_auto=False):
        super().__init__(pai, bg=fundo, highlightthickness=0, bd=0, height=px(min_h) if min_h else 1)
        self.cor, self.borda, self.bl = cor, borda, bl
        self.raio, self.margem = px(raio), px(9) if sombra else 0
        self.deslocamento = self.margem + px(pad)
        self.min_h, self.esticar, self.largura_auto = px(min_h), esticar, largura_auto
        self.interior = tk.Frame(self, bg=cor)
        self._item = self.create_window(0, 0, window=self.interior, anchor="nw")
        self.bind("<Configure>", lambda _e: self._desenhar())
        self.interior.bind("<Configure>", lambda _e: self._medir())

    def _medir(self):
        if self.largura_auto:
            self.configure(width=self.interior.winfo_reqwidth() + 2 * self.deslocamento)
        if not self.esticar:
            self.configure(height=max(self.interior.winfo_reqheight() + 2 * self.deslocamento, self.min_h))

    def _desenhar(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        self._img = caixa(w, h, self.raio, self.cor, self.borda, px(self.bl), self.margem)
        self.delete("fundo")
        self.create_image(0, 0, image=self._img, anchor="nw", tags="fundo")
        self.tag_lower("fundo")
        self.coords(self._item, self.deslocamento, self.deslocamento)
        extra = {"height": max(1, h - 2 * self.deslocamento)} if self.esticar else {}
        self.itemconfigure(self._item, width=max(1, w - 2 * self.deslocamento), **extra)

    def estilo(self, cor=None, borda=None, bl=None):
        antiga = self.cor
        self.cor = cor or self.cor
        self.borda = borda or self.borda
        self.bl = bl or self.bl
        if cor and cor != antiga:
            self.interior.configure(bg=cor)
            _pintar(self.interior, antiga, cor)
        self._desenhar()

    def clicavel(self, comando, hover=None):
        """Torna o cartão (e tudo dentro dele) clicável. `hover(True/False)` roda ao entrar/sair com o mouse."""
        self._sobre = False

        def mudar(valor):
            if hover and valor != self._sobre:
                self._sobre = valor
                hover(valor)

        def verificar():
            alvo = self.winfo_containing(*self.winfo_pointerxy())
            while alvo is not None and alvo is not self:
                alvo = alvo.master
            mudar(alvo is self)

        def ligar(w):
            w.bind("<Button-1>", lambda _e: comando(), add="+")
            w.bind("<Enter>", lambda _e: mudar(True), add="+")
            w.bind("<Leave>", lambda _e: self.after(40, verificar), add="+")
            try:
                w.configure(cursor="hand2")
            except tk.TclError:
                pass
            for filho in w.winfo_children():
                ligar(filho)

        ligar(self)


class Botao(tk.Canvas):
    ESTILOS = {  # fundo, hover, texto, borda
        "primario": (ACENTO, ACENTO_ESCURO, "white", None),
        "secundario": (BRANCO, "#F4F6FF", TEXTO, BORDA),
        "fantasma": (FUNDO, ACENTO_CLARO, ACENTO, None),
        "fantasma_branco": (BRANCO, ACENTO_CLARO, ACENTO, None),
    }

    def __init__(self, pai, fundo, texto, comando, estilo="primario", altura=44, largura=None, minimo=0, peso="semi", tam=10):
        self.estilo_nome, self.comando, self.ativo, self.sobre, self.apertado = estilo, comando, True, False, False
        self.texto, self.fonte_ = texto, fonte(tam, peso)
        self.h = px(altura)
        self.fixa = px(largura) if largura else None
        self.minimo = px(minimo)
        self.fundo = fundo
        super().__init__(pai, bg=fundo, highlightthickness=0, bd=0, height=self.h, width=self._largura())
        self.bind("<Configure>", lambda _e: self._desenhar())
        self.bind("<Enter>", lambda _e: self._estado(sobre=True))
        self.bind("<Leave>", lambda _e: self._estado(sobre=False, apertado=False))
        self.bind("<ButtonPress-1>", lambda _e: self._estado(apertado=True))
        self.bind("<ButtonRelease-1>", self._soltar)
        self.configure(cursor="hand2")

    def _largura(self):
        return self.fixa or max(self.minimo, self.fonte_.measure(self.texto) + 2 * px(22))

    def _estado(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._desenhar()

    def _soltar(self, e):
        dentro = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self._estado(apertado=False)
        if self.ativo and dentro:
            self.comando()

    def configurar(self, texto=None, ativo=None, estilo=None):
        if texto is not None:
            self.texto = texto
            self.configure(width=self._largura())
        if ativo is not None:
            self.ativo = ativo
            self.configure(cursor="hand2" if ativo else "arrow")
        if estilo:
            self.estilo_nome = estilo
        self._desenhar()

    def _desenhar(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10:
            return
        fundo, hover, cor_texto, borda = self.ESTILOS[self.estilo_nome]
        if not self.ativo:
            fundo, cor_texto = ("#CDD3E2", "white") if self.estilo_nome == "primario" else ("#EEF0F6", "#9AA3B5")
        elif self.apertado:
            fundo = hover
        elif self.sobre:
            fundo = hover
        self._img = caixa(w, h, h // 2, fundo, borda if self.ativo else None, px(1))
        self.delete("all")
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(w / 2, h / 2 + px(0.5), text=self.texto, font=self.fonte_, fill=cor_texto)


class Barra(tk.Canvas):
    def __init__(self, pai, fundo, altura=8):
        super().__init__(pai, bg=fundo, highlightthickness=0, bd=0, height=px(altura))
        self.fracao, self.cor = 0.0, ACENTO
        self.bind("<Configure>", lambda _e: self._desenhar())

    def valor(self, fracao: float, cor: str = ACENTO):
        self.fracao, self.cor = max(0.0, min(1.0, fracao)), cor
        self._desenhar()

    def _desenhar(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10:
            return
        self.delete("all")
        self._trilho = caixa(w, h, h // 2, "#E3E7F1")
        self.create_image(0, 0, image=self._trilho, anchor="nw")
        if self.fracao > 0:
            largura = max(h, round(w * self.fracao))
            self._preench = caixa(largura, h, h // 2, self.cor)
            self.create_image(0, 0, image=self._preench, anchor="nw")
