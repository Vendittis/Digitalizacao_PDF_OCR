"""Conversor de contratos digitalizados: gera um Word editável e um PDF pesquisável."""

import math
import multiprocessing
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog

import tela
from tela import ACENTO, ACENTO_BORDA, BORDA, ACENTO_CLARO, BRANCO, FUNDO, SUAVE, TEXTO, Botao, Cartao, fonte, px


def pasta_do_programa() -> Path:
    """Pasta do .exe (empacotado) ou deste arquivo (em desenvolvimento)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def criar_conversor():
    # Importado aqui para a janela abrir rápido
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    modelos = pasta_do_programa() / "modelos"
    if not modelos.is_dir():
        raise FileNotFoundError(f"Pasta de modelos não encontrada: {modelos}")

    opcoes = PdfPipelineOptions(artifacts_path=modelos)
    opcoes.do_ocr = True
    opcoes.ocr_options = RapidOcrOptions(force_full_page_ocr=True)
    opcoes.generate_parsed_pages = True  # guarda as linhas do OCR para o PDF pesquisável

    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opcoes)}
    )


def caminho_livre(pdf: Path, sufixo: str, extensao: str, pasta: Path | None = None) -> Path:
    """Nunca sobrescreve um arquivo que já existe (pode ter revisões)."""
    pasta = pasta or pdf.parent
    destino = pasta / f"{pdf.stem}{sufixo}{extensao}"
    numero = 2
    while destino.exists():
        destino = pasta / f"{pdf.stem}{sufixo} ({numero}){extensao}"
        numero += 1
    return destino


def pasta_livre(base: Path, nome: str) -> Path:
    """Pasta nova dentro de `base`; se o nome já existe, acrescenta (2), (3)..."""
    destino, numero = base / nome, 2
    while destino.exists():
        destino = base / f"{nome} ({numero})"
        numero += 1
    return destino


def converter(conversor, pdf: Path, pasta: Path | None = None, word=True, pesquisavel=True) -> list[Path]:
    """Uma única leitura (OCR) gera os arquivos escolhidos. Devolve os caminhos criados."""
    from docling.datamodel.base_models import ConversionStatus

    from word import salvar_word  # importado aqui para a janela abrir rápido

    resultado = conversor.convert(pdf)
    if resultado.status != ConversionStatus.SUCCESS:
        raise RuntimeError("conversão incompleta, confira o PDF")

    criados = []
    if word:
        criados.append(caminho_livre(pdf, "", ".docx", pasta))
        salvar_word(resultado, pdf, criados[-1])
    if pesquisavel:
        criados.append(caminho_livre(pdf, " - pesquisavel", ".pdf", pasta))
        salvar_pdf_pesquisavel(resultado, pdf, criados[-1])
    return criados


def salvar_pdf_pesquisavel(resultado, pdf: Path, destino: Path) -> None:
    """Copia o PDF original e coloca o texto do OCR, invisível, por cima de cada linha.

    O visual fica idêntico (é o próprio scan); só ganha texto para buscar e copiar.
    """
    import pymupdf

    with pymupdf.open(pdf) as documento:
        for pagina in resultado.pages:
            indice = pagina.page_no - 1  # Docling conta páginas a partir de 1
            if pagina.size is None or not 0 <= indice < len(documento):
                continue
            folha = documento[indice]
            if folha.get_text().strip():
                continue  # página já tem texto (PDF digital): não duplica

            for celula in pagina.cells:
                texto = celula.text.strip()
                if not texto:
                    continue
                caixa = celula.rect.to_bounding_box().to_top_left_origin(pagina.size.height)
                largura, altura = caixa.r - caixa.l, caixa.b - caixa.t
                if largura <= 0 or altura <= 0:
                    continue

                tamanho = altura * 0.8
                largura_texto = pymupdf.get_text_length(texto, fontname="helv", fontsize=tamanho)
                if largura_texto <= 0:
                    continue
                inicio = pymupdf.Point(caixa.l, caixa.b - altura * 0.2)  # linha de base
                folha.insert_text(
                    inicio,
                    texto,
                    fontname="helv",
                    fontsize=tamanho,
                    render_mode=3,  # 3 = invisível
                    # estica/encolhe na horizontal para a seleção cobrir a linha
                    morph=(inicio, pymupdf.Matrix(largura / largura_texto, 1)),
                )

        documento.save(destino, garbage=3, deflate=True)




MAX_LINHAS = 6  # linhas visíveis na lista de arquivos


def tamanho_legivel(caminho: Path) -> str:
    try:
        n = caminho.stat().st_size
    except OSError:
        return ""
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB".replace(".", ",")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        tela.iniciar(self)
        self.title("Digitalização de documentos")
        self.configure(bg=FUNDO)
        self._icone = tela.icone("app", 64)
        self.iconphoto(True, self._icone)
        largura, altura = px(1000), min(px(760), self.winfo_screenheight() - px(90))
        self.geometry(f"{largura}x{altura}+{(self.winfo_screenwidth() - largura) // 2}+{px(30)}")
        self.minsize(px(900), px(640))

        self.mensagens = queue.Queue()
        self.itens: list[dict] = []  # cada um: {"pdf": Path, "estado": espera|rodando|ok|erro, "msg": str}
        self.rodando = False
        self.pasta_final: Path | None = None
        self.local: Path | None = None  # onde o usuário quer criar a pasta
        self.var_word = tk.BooleanVar(value=True)
        self.var_pdf = tk.BooleanVar(value=True)
        self.var_nome = tk.StringVar(value=f"Contratos convertidos {date.today():%d-%m-%Y}")
        self._giro, self._lbl_giro, self._inicio, self._feitos = 0, None, 0.0, 0
        self._pasta_atual: Path | None = None
        self._redesenho = None

        self._montar()
        self.update()
        self.update()
        necessario = self.winfo_reqheight()  # a janela abre do tamanho que o conteúdo pede
        self.geometry(f"{largura}x{min(max(altura, necessario), self.winfo_screenheight() - px(70))}")
        self.var_nome.trace_add("write", lambda *_: self._atualizar_destino())
        self._atualizar_tudo()

    # ------------------------------------------------------------ construção
    def _montar(self):
        margem = px(28)
        raiz = tk.Frame(self, bg=FUNDO)
        raiz.pack(fill="both", expand=True, padx=margem, pady=(px(16), px(16)))
        raiz.columnconfigure(0, weight=11, uniform="c")
        raiz.columnconfigure(1, weight=10, uniform="c")
        raiz.rowconfigure(1, weight=1)
        raiz.rowconfigure(2, weight=1)

        # Cabeçalho
        topo = tk.Frame(raiz, bg=FUNDO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=px(9), pady=(0, px(10)))
        tk.Label(topo, image=tela.icone("app", px(52)), bg=FUNDO).pack(side="left")
        textos = tk.Frame(topo, bg=FUNDO)
        textos.pack(side="left", padx=px(14))
        tk.Label(textos, text="Digitalização de documentos", font=fonte(19, "semi"), fg=TEXTO, bg=FUNDO).pack(anchor="w")
        tk.Label(textos, text="Transforme PDFs escaneados em Word editável e PDF pesquisável.",
                 font=fonte(10), fg=SUAVE, bg=FUNDO).pack(anchor="w")
        selo = Cartao(topo, fundo=FUNDO, cor=BRANCO, borda=BORDA, raio=16, pad=7, sombra=False, largura_auto=True)
        selo.pack(side="right")
        linha = tk.Frame(selo.interior, bg=BRANCO)
        linha.pack(padx=px(8))
        tk.Label(linha, image=tela.icone("offline", px(10)), bg=BRANCO).pack(side="left")
        tk.Label(linha, text="Funciona offline neste computador", font=fonte(9), fg=SUAVE, bg=BRANCO).pack(side="left", padx=(px(6), 0))

        # 1 · Arquivos
        self.cartao_arquivos = Cartao(raiz, pad=16, min_h=300, esticar=True)
        self.cartao_arquivos.grid(row=1, column=0, rowspan=2, sticky="nsew", padx=(0, px(10)))
        cab, self.acoes = self._cabecalho(self.cartao_arquivos.interior, 1, "Arquivos")
        self.btn_limpar = Botao(self.acoes, BRANCO, "Limpar", self._limpar, "fantasma_branco", altura=32, peso="normal", tam=9)
        self.corpo = tk.Frame(self.cartao_arquivos.interior, bg=BRANCO)
        self.corpo.pack(fill="both", expand=True, pady=(px(10), 0))
        self.cartao_arquivos.bind("<Configure>", lambda e: (Cartao._desenhar(self.cartao_arquivos), self._agendar_lista()))

        # 2 · Formato
        fmt = Cartao(raiz, pad=16)
        fmt.grid(row=1, column=1, sticky="nsew", padx=(px(10), 0), pady=(0, px(10)))
        self._cabecalho(fmt.interior, 2, "Formato de saída")
        self.opcao_word = self._opcao(fmt.interior, "word", "Word editável (.docx)",
                                      "Layout parecido com o original,\npronto para editar.", self.var_word)
        self.opcao_pdf = self._opcao(fmt.interior, "pdf", "PDF pesquisável (.pdf)",
                                     "O scan original, com texto invisível\npara buscar e copiar.", self.var_pdf)

        # 3 · Destino
        dest = Cartao(raiz, pad=16)
        dest.grid(row=2, column=1, sticky="nsew", padx=(px(10), 0))
        self._cabecalho(dest.interior, 3, "Destino")
        tk.Label(dest.interior, text="Onde criar a pasta", font=fonte(9), fg=SUAVE, bg=BRANCO).pack(anchor="w", pady=(px(8), px(4)))
        self.campo_local = Cartao(dest.interior, fundo=BRANCO, cor="#F7F8FC", borda=BORDA, raio=12, pad=10, sombra=False)
        self.campo_local.pack(fill="x")
        linha = tk.Frame(self.campo_local.interior, bg="#F7F8FC")
        linha.pack(fill="x")
        tk.Label(linha, image=tela.icone("pasta", px(22)), bg="#F7F8FC").pack(side="left")
        self.lbl_local = tk.Label(linha, text="", font=fonte(10), bg="#F7F8FC", anchor="w")
        self.lbl_local.pack(side="left", fill="x", expand=True, padx=px(10))
        tk.Label(linha, text="Escolher", font=fonte(9, "semi"), fg=ACENTO, bg="#F7F8FC").pack(side="right")
        self.campo_local.clicavel(self.escolher_local, lambda sobre: self.campo_local.estilo(cor="#EEF0FF" if sobre else "#F7F8FC", borda=ACENTO_BORDA if sobre else BORDA))
        tk.Label(dest.interior, text="Nome da nova pasta", font=fonte(9), fg=SUAVE, bg=BRANCO).pack(anchor="w", pady=(px(8), px(4)))
        self.campo_nome = Cartao(dest.interior, fundo=BRANCO, cor=BRANCO, borda="#D5DBE8", raio=12, pad=10, sombra=False)
        self.campo_nome.pack(fill="x")
        self.entrada = tk.Entry(self.campo_nome.interior, textvariable=self.var_nome, font=fonte(10), relief="flat",
                                bd=0, bg=BRANCO, fg=TEXTO, insertbackground=TEXTO, highlightthickness=0)
        self.entrada.pack(fill="x", ipady=px(3))
        self.entrada.bind("<FocusIn>", lambda _e: self.campo_nome.estilo(borda=ACENTO, bl=2))
        self.entrada.bind("<FocusOut>", lambda _e: self.campo_nome.estilo(borda="#D5DBE8", bl=1))
        self.lbl_previa = tk.Label(dest.interior, text="", font=fonte(9), fg=SUAVE, bg=BRANCO, anchor="w", justify="left")
        self.lbl_previa.pack(fill="x", pady=(px(6), 0))
        self._textos = ("", "")
        self.lbl_local.bind("<Configure>", self._cortar_rotulos)
        self.lbl_previa.bind("<Configure>", self._cortar_rotulos)

        # Aviso
        aviso = Cartao(raiz, cor=tela.ALERTA_FUNDO, borda=tela.ALERTA_BORDA, raio=14, pad=10, sombra=False)
        aviso.grid(row=3, column=0, columnspan=2, sticky="ew", padx=px(9), pady=(px(8), 0))
        linha = tk.Frame(aviso.interior, bg=tela.ALERTA_FUNDO)
        linha.pack(fill="x")
        tk.Label(linha, image=tela.icone("alerta", px(18)), bg=tela.ALERTA_FUNDO).pack(side="left")
        tk.Label(linha, text="Revise valores, datas e CNPJ no original: ", font=fonte(9, "semi"),
                 fg=tela.ALERTA_TEXTO, bg=tela.ALERTA_FUNDO).pack(side="left", padx=(px(8), 0))
        tk.Label(linha, text="o OCR pode errar dígitos.", font=fonte(9), fg=tela.ALERTA_TEXTO, bg=tela.ALERTA_FUNDO).pack(side="left")

        # Rodapé: status + barra + botões
        rodape = tk.Frame(raiz, bg=FUNDO)
        rodape.grid(row=4, column=0, columnspan=2, sticky="ew", padx=px(9), pady=(px(10), 0))
        texto_rodape = tk.Frame(rodape, bg=FUNDO)
        texto_rodape.pack(side="left", fill="x", expand=True)
        self.lbl_status = tk.Label(texto_rodape, text="", font=fonte(10, "semi"), fg=TEXTO, bg=FUNDO, anchor="w")
        self.lbl_status.pack(fill="x")
        self.lbl_detalhe = tk.Label(texto_rodape, text="", font=fonte(9), fg=SUAVE, bg=FUNDO, anchor="w")
        self.lbl_detalhe.pack(fill="x", pady=(px(1), 0))
        dir_ = tk.Frame(rodape, bg=FUNDO)
        dir_.pack(side="right", padx=(px(24), 0))
        self.btn_abrir = Botao(dir_, FUNDO, "Abrir pasta", self._abrir_pasta, "secundario", altura=48, minimo=130)
        self.btn_principal = Botao(dir_, FUNDO, "Converter", self._principal, "primario", altura=48, minimo=170, tam=11)
        self.btn_principal.pack(side="right")
        self.barra = tela.Barra(raiz, FUNDO)
        self.barra.grid(row=5, column=0, columnspan=2, sticky="ew", padx=px(9), pady=(px(10), 0))

    def _cabecalho(self, pai, n, titulo):
        linha = tk.Frame(pai, bg=BRANCO)
        linha.pack(fill="x")
        tk.Label(linha, image=tela.numero(n, px(26)), bg=BRANCO).pack(side="left")
        tk.Label(linha, text=titulo, font=fonte(12, "semi"), fg=TEXTO, bg=BRANCO).pack(side="left", padx=px(10))
        acoes = tk.Frame(linha, bg=BRANCO)
        acoes.pack(side="right")
        return linha, acoes

    def _opcao(self, pai, icone, titulo, descricao, var):
        cartao = Cartao(pai, fundo=BRANCO, cor=BRANCO, borda="#D5DBE8", raio=14, pad=12, sombra=False)
        cartao.pack(fill="x", pady=(px(8), 0) if icone == "word" else (px(8), 0))
        linha = tk.Frame(cartao.interior, bg=BRANCO)
        linha.pack(fill="x")
        tk.Label(linha, image=tela.icone(icone, px(40)), bg=BRANCO).pack(side="left")
        texto = tk.Frame(linha, bg=BRANCO)
        texto.pack(side="left", fill="x", expand=True, padx=px(12))
        tk.Label(texto, text=titulo, font=fonte(10, "semi"), fg=TEXTO, bg=BRANCO, anchor="w").pack(fill="x")
        tk.Label(texto, text=descricao, font=fonte(9), fg=SUAVE, bg=BRANCO, anchor="w", justify="left",
                 wraplength=px(250)).pack(fill="x")
        marca = tk.Label(linha, bg=BRANCO)
        marca.pack(side="right")

        def pintar(*_):
            on = var.get()
            marca.configure(image=tela.icone("marcado" if on else "desmarcado", px(22)))
            cartao.estilo(cor=ACENTO_CLARO if on else BRANCO, borda=ACENTO if on else "#D5DBE8", bl=2 if on else 1)
            self._atualizar_tudo()

        def destacar(sobre):
            if not var.get():
                cartao.estilo(borda=ACENTO_BORDA if sobre else "#D5DBE8", bl=2 if sobre else 1)

        cartao.clicavel(lambda: None if self.rodando else var.set(not var.get()), destacar)
        var.trace_add("write", pintar)
        cartao.after(10, pintar)
        return cartao

    # ------------------------------------------------------------ estado da tela
    def _atualizar_tudo(self):
        self._renderizar_lista()
        self._atualizar_destino()
        pronto = bool(self.itens) and (self.var_word.get() or self.var_pdf.get())
        if self.rodando:
            self.btn_principal.configurar("Convertendo…", ativo=False)
        elif self.pasta_final:
            self.btn_principal.configurar("Nova conversão", ativo=True)
        else:
            self.btn_principal.configurar("Converter", ativo=pronto)
        if not self.rodando and not self.pasta_final:
            if not self.itens:
                self._status("Pronto para começar", "Adicione os PDFs escaneados na coluna ao lado.")
            elif not (self.var_word.get() or self.var_pdf.get()):
                self._status("Escolha ao menos um formato", "Marque Word, PDF pesquisável ou os dois.")
            else:
                n = len(self.itens)
                formatos = " e ".join(x for x, v in (("Word", self.var_word), ("PDF pesquisável", self.var_pdf)) if v.get())
                self._status(f"{n} {'arquivo' if n == 1 else 'arquivos'} pronto{'' if n == 1 else 's'} para converter",
                             f"Saída: {formatos}.")
            self.barra.valor(0)
        for botao in (self.btn_abrir,):
            if self.pasta_final and not self.rodando:
                botao.pack(side="left", padx=(0, px(10)))
            else:
                botao.pack_forget()
        self.btn_principal.pack_forget()
        self.btn_principal.pack(side="right")

    def _status(self, titulo, detalhe="", cor=TEXTO):
        self.lbl_status.configure(text=titulo, fg=cor)
        self.lbl_detalhe.configure(text=detalhe)

    def _atualizar_destino(self):
        criada = self.pasta_final or (self._pasta_atual if self.rodando else None)
        if criada:
            self._textos = (str(self.local), f"Pasta criada: {criada}")
            self.lbl_local.configure(fg=TEXTO)
        elif self.local:
            nome = self._nome_pasta()
            self._textos = (str(self.local), f"Será criada: {pasta_livre(self.local, nome)}" if nome else "Digite um nome para a pasta.")
            self.lbl_local.configure(fg=TEXTO)
        else:
            self._textos = ("Escolher onde salvar…", "Será perguntado ao converter, se você não escolher antes.")
            self.lbl_local.configure(fg=SUAVE)
        self._cortar_rotulos()

    def _cortar_rotulos(self, _e=None):
        for rotulo, texto, f in ((self.lbl_local, self._textos[0], fonte(10)), (self.lbl_previa, self._textos[1], fonte(9))):
            rotulo.configure(text=tela.cortar_meio(texto, f, max(px(80), rotulo.winfo_width() - px(4))))

    def _nome_pasta(self) -> str:
        return re.sub(r'[<>:"/\\|?*]', "", self.var_nome.get()).strip().rstrip(".")

    # ------------------------------------------------------------ lista de arquivos
    def _agendar_lista(self):
        if self._redesenho:
            self.after_cancel(self._redesenho)
        self._redesenho = self.after(120, self._renderizar_lista)

    def _renderizar_lista(self):
        self._redesenho = None
        for w in self.corpo.winfo_children():
            w.destroy()
        self._lbl_giro = None
        ocioso = not self.rodando and not self.pasta_final
        self.btn_limpar.pack_forget()
        if self.itens and ocioso:
            self.btn_limpar.pack(side="right")

        if not self.itens:
            zona = Cartao(self.corpo, fundo=BRANCO, cor="#F7F8FF", borda=ACENTO_BORDA, bl=2, raio=16, pad=14,
                          sombra=False, esticar=True)
            zona.pack(fill="both", expand=True)
            centro = tk.Frame(zona.interior, bg="#F7F8FF")
            centro.place(relx=0.5, rely=0.5, anchor="center")
            tk.Label(centro, image=tela.icone("upload", px(64)), bg="#F7F8FF").pack()
            tk.Label(centro, text="Escolher PDFs", font=fonte(13, "semi"), fg=TEXTO, bg="#F7F8FF").pack(pady=(px(10), px(2)))
            tk.Label(centro, text="Selecione um ou vários contratos\nescaneados (.pdf)", font=fonte(10), fg=SUAVE,
                     bg="#F7F8FF", justify="center").pack()
            zona.clicavel(self.escolher, lambda sobre: zona.estilo(cor="#ECEFFF" if sobre else "#F7F8FF", borda=ACENTO if sobre else ACENTO_BORDA))
            return

        nota = tk.Frame(self.corpo, bg=BRANCO)
        nota.pack(side="bottom", fill="x", pady=(px(8), 0))
        tk.Label(nota, image=tela.icone("ok", px(16)), bg=BRANCO).pack(side="left", anchor="n", pady=px(2))
        tk.Label(nota, text="Seus PDFs originais não são alterados. Os resultados vão para a pasta nova, "
                 "sem sobrescrever nada.", font=fonte(9), fg=SUAVE, bg=BRANCO, justify="left",
                 wraplength=px(380)).pack(side="left", padx=px(8))
        n = len(self.itens)
        foco = next((i for i, it in enumerate(self.itens) if it["estado"] in ("espera", "rodando")), n - 1)
        inicio = max(0, min(foco - 1, n - MAX_LINHAS)) if n > MAX_LINHAS else 0
        largura_nome = max(px(120), self.cartao_arquivos.winfo_width() - px(250))
        for i in range(inicio, min(n, inicio + MAX_LINHAS)):
            self._linha(i, self.itens[i], largura_nome, ocioso)
        if ocioso and n < MAX_LINHAS:
            mais = Cartao(self.corpo, fundo=BRANCO, cor=BRANCO, borda=ACENTO_BORDA, raio=12, pad=11, sombra=False)
            mais.pack(fill="x", pady=(px(4), 0))
            tk.Label(mais.interior, text="+  Adicionar mais PDFs", font=fonte(10, "semi"), fg=ACENTO, bg=BRANCO).pack()
            mais.clicavel(self.escolher, lambda sobre: mais.estilo(cor=ACENTO_CLARO if sobre else BRANCO, borda=ACENTO if sobre else ACENTO_BORDA))
        if n > MAX_LINHAS:
            tk.Label(self.corpo, text=f"Mostrando {inicio + 1}–{min(n, inicio + MAX_LINHAS)} de {n} arquivos",
                     font=fonte(9), fg=SUAVE, bg=BRANCO).pack(pady=(px(8), 0))

    def _linha(self, i, item, largura_nome, ocioso):
        cor = {"erro": tela.VERMELHO_CLARO, "ok": "#F3FBF6"}.get(item["estado"], tela.CINZA_LINHA)
        cartao = Cartao(self.corpo, fundo=BRANCO, cor=cor, borda=cor, raio=12, pad=9, sombra=False)
        cartao.pack(fill="x", pady=(0, px(6)))
        linha = tk.Frame(cartao.interior, bg=cor)
        linha.pack(fill="x")
        estado = item["estado"]
        img = tela.giro(self._giro, px(20)) if estado == "rodando" else tela.icone(estado, px(20))
        icone = tk.Label(linha, image=img, bg=cor)
        icone.pack(side="left")
        if estado == "rodando":
            self._lbl_giro = icone
        pdf: Path = item["pdf"]
        if ocioso:
            x = tk.Label(linha, image=tela.icone("x", px(16)), bg=cor, cursor="hand2")
            x.pack(side="right")
            x.bind("<Button-1>", lambda _e, i=i: self._remover(i))
        tk.Label(linha, text=tamanho_legivel(pdf), font=fonte(9), fg=SUAVE, bg=cor).pack(side="right", padx=px(10))
        texto = tk.Frame(linha, bg=cor)
        texto.pack(side="left", fill="x", expand=True, padx=px(10))
        tk.Label(texto, text=tela.cortar_meio(pdf.name, fonte(10), largura_nome), font=fonte(10), fg=TEXTO, bg=cor, anchor="w").pack(fill="x")
        if item["msg"]:
            tk.Label(texto, text=item["msg"][:110], font=fonte(9), fg=tela.VERMELHO, bg=cor, anchor="w",
                     justify="left", wraplength=largura_nome).pack(fill="x")

    def _remover(self, i):
        del self.itens[i]
        self._atualizar_tudo()

    def _limpar(self):
        self.itens.clear()
        self._atualizar_tudo()

    # ------------------------------------------------------------ ações
    def escolher(self):
        if self.rodando:
            return
        arquivos = filedialog.askopenfilenames(title="Escolha os PDFs escaneados", filetypes=[("PDF", "*.pdf")])
        self.adicionar([Path(a) for a in arquivos])

    def adicionar(self, caminhos):
        if self.pasta_final:  # começou outra rodada
            self.itens.clear()
            self.pasta_final = None
        existentes = {it["pdf"] for it in self.itens}
        self.itens += [{"pdf": c, "estado": "espera", "msg": ""} for c in caminhos if c not in existentes]
        self._atualizar_tudo()

    def escolher_local(self) -> bool:
        if self.rodando:
            return False
        pasta = filedialog.askdirectory(title="Onde você quer criar a pasta com os arquivos?", mustexist=True)
        if not pasta:
            return False
        self.local = Path(pasta)
        self._atualizar_destino()
        return True

    def _abrir_pasta(self):
        if self.pasta_final and self.pasta_final.is_dir():
            os.startfile(self.pasta_final)

    def _principal(self):
        if self.pasta_final:  # "Nova conversão"
            self.itens.clear()
            self.pasta_final = None
            self.barra.valor(0)
            self._atualizar_tudo()
            return
        if not self.itens or not (self.var_word.get() or self.var_pdf.get()):
            return
        if not self._nome_pasta():
            self.entrada.focus_set()
            self._status("Dê um nome para a pasta", "O nome não pode ficar vazio.", tela.VERMELHO)
            return
        if not self.local and not self.escolher_local():
            return  # o usuário desistiu de escolher o local
        pasta = pasta_livre(self.local, self._nome_pasta())
        try:
            pasta.mkdir(parents=True)
        except OSError as erro:
            self._status("Não consegui criar a pasta", str(erro)[:120], tela.VERMELHO)
            return
        for it in self.itens:
            it["estado"], it["msg"] = "espera", ""
        self.rodando, self._feitos, self._inicio, self._t0 = True, 0, time.monotonic(), time.monotonic()
        self.pasta_final, self._gerados = None, 0
        self._pasta_atual = pasta
        threading.Thread(
            target=self.trabalhar,
            args=([it["pdf"] for it in self.itens], pasta, self.var_word.get(), self.var_pdf.get()),
            daemon=True,
        ).start()
        self._status("Carregando os modelos…", "Na primeira conversão isso leva alguns segundos.")
        self._atualizar_tudo()
        self.after(80, self._tick)

    # ------------------------------------------------------------ conversão (outra thread)
    def trabalhar(self, arquivos, pasta, word, pesquisavel):
        try:
            conversor = criar_conversor()
        except Exception as erro:
            for i in range(len(arquivos)):
                self.mensagens.put(("item", i, "erro", str(erro)))
            self.mensagens.put(("fim",))
            return
        for i, pdf in enumerate(arquivos):
            self.mensagens.put(("item", i, "rodando", ""))
            try:
                criados = converter(conversor, pdf, pasta, word, pesquisavel)
                self.mensagens.put(("item", i, "ok", len(criados)))
            except FileNotFoundError:
                self.mensagens.put(("item", i, "erro", "Arquivo não encontrado (foi movido ou apagado?)."))
            except Exception as erro:  # um arquivo ruim não para o lote
                self.mensagens.put(("item", i, "erro", str(erro)))
        self.mensagens.put(("fim",))

    # ------------------------------------------------------------ atualização da tela (thread principal)
    def _tick(self):
        mudou = False
        while not self.mensagens.empty():
            msg = self.mensagens.get()
            if msg[0] == "item":
                _, i, estado, extra = msg
                self.itens[i]["estado"] = estado
                if estado == "rodando":
                    self._inicio = time.monotonic()
                    self._status(f"Convertendo {i + 1} de {len(self.itens)}", self.itens[i]["pdf"].name)
                elif estado == "ok":
                    self._feitos += 1
                    self._gerados += extra
                else:
                    self.itens[i]["msg"] = extra
                    self._feitos += 1
                mudou = True
            else:
                self._terminar()
                return
        if mudou:
            self._renderizar_lista()
        self._giro = (self._giro + 1) % 12
        if self._lbl_giro is not None:
            self._lbl_giro.configure(image=tela.giro(self._giro, px(20)))
        # a barra anda por arquivo; dentro do arquivo atual ela avança devagar (estimativa visual)
        parcial = 0.9 * (1 - math.exp(-(time.monotonic() - self._inicio) / 25))
        self.barra.valor((self._feitos + parcial) / len(self.itens))
        self.after(80, self._tick)

    def _terminar(self):
        self.rodando = False
        self.pasta_final = self._pasta_atual
        erros = sum(1 for it in self.itens if it["estado"] == "erro")
        segundos = int(time.monotonic() - self._t0)
        tempo = f"{segundos // 60} min {segundos % 60} s" if segundos >= 60 else f"{segundos} s"
        if erros == len(self.itens):
            self._status("Nenhum arquivo foi convertido", "Veja o motivo em cada linha.", tela.VERMELHO)
            self.barra.valor(1, tela.VERMELHO)
        else:
            n = self._gerados
            detalhe = f"{n} {'arquivo salvo' if n == 1 else 'arquivos salvos'} na pasta “{self.pasta_final.name}” · {tempo}"
            if erros:
                detalhe += f" · {erros} com erro"
            self._status("Conversão concluída" if not erros else "Concluído com erros", detalhe,
                         tela.VERDE if not erros else "#B45309")
            self.barra.valor(1, tela.VERDE)
        self._atualizar_tudo()


if __name__ == "__main__":
    multiprocessing.freeze_support()  # necessário em .exe no Windows
    try:  # nitidez em telas com escala (125%, 150%)
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().mainloop()
