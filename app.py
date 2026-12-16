"""Conversor de contratos digitalizados: gera um Word editável e um PDF pesquisável."""

import multiprocessing
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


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


def caminho_livre(pdf: Path, sufixo: str, extensao: str) -> Path:
    """Nunca sobrescreve um arquivo que já existe (pode ter revisões)."""
    destino = pdf.with_name(f"{pdf.stem}{sufixo}{extensao}")
    numero = 2
    while destino.exists():
        destino = pdf.with_name(f"{pdf.stem}{sufixo} ({numero}){extensao}")
        numero += 1
    return destino


def converter(conversor, pdf: Path) -> None:
    """Uma única leitura (OCR) gera os dois arquivos."""
    from docling.datamodel.base_models import ConversionStatus

    resultado = conversor.convert(pdf)
    if resultado.status != ConversionStatus.SUCCESS:
        raise RuntimeError("conversão incompleta, confira o PDF")

    salvar_word(resultado, caminho_livre(pdf, "", ".docx"))
    salvar_pdf_pesquisavel(resultado, pdf, caminho_livre(pdf, " - pesquisavel", ".pdf"))


def salvar_word(resultado, destino: Path) -> None:
    import pypandoc

    pypandoc.convert_text(
        resultado.document.export_to_markdown(),
        "docx",
        format="gfm",
        outputfile=str(destino),
    )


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


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Contratos: PDF para Word e PDF pesquisável")
        self.geometry("520x220")
        self.mensagens = queue.Queue()

        ttk.Label(self, text="O Word e o PDF pesquisável são salvos na pasta do original.").pack(pady=12)
        self.botao = ttk.Button(self, text="Escolher PDFs", command=self.escolher)
        self.botao.pack()
        self.barra = ttk.Progressbar(self, length=440, mode="determinate")
        self.barra.pack(pady=12)
        self.status = ttk.Label(self, text="Pronto.", wraplength=480)
        self.status.pack()
        ttk.Label(self, text="Revise valores, datas e CNPJ no original.").pack(pady=8)

    def escolher(self):
        arquivos = filedialog.askopenfilenames(filetypes=[("PDF", "*.pdf")])
        if not arquivos:
            return
        self.botao.config(state="disabled")
        self.barra.config(maximum=len(arquivos), value=0)
        # Conversão em outra thread para a janela não travar
        threading.Thread(
            target=self.trabalhar, args=([Path(a) for a in arquivos],), daemon=True
        ).start()
        self.after(200, self.atualizar)

    def trabalhar(self, arquivos):
        erros = []
        try:
            self.mensagens.put(("status", "Carregando os modelos..."))
            conversor = criar_conversor()
            for i, pdf in enumerate(arquivos, start=1):
                self.mensagens.put(("status", f"Convertendo {pdf.name}..."))
                try:
                    converter(conversor, pdf)
                except Exception as erro:  # um arquivo ruim não para o lote
                    erros.append(f"{pdf.name}: {erro}")
                self.mensagens.put(("progresso", i))
        except Exception as erro:
            erros.append(str(erro))
        self.mensagens.put(("fim", erros))

    def atualizar(self):
        """Só a thread principal pode mexer na tela."""
        while not self.mensagens.empty():
            tipo, valor = self.mensagens.get()
            if tipo == "status":
                self.status.config(text=valor)
            elif tipo == "progresso":
                self.barra.config(value=valor)
            else:
                self.botao.config(state="normal")
                if valor:
                    self.status.config(text="Terminou com erros.")
                    messagebox.showerror("Erros", "\n".join(valor))
                else:
                    self.status.config(text="Concluído.")
                return
        self.after(200, self.atualizar)


if __name__ == "__main__":
    multiprocessing.freeze_support()  # necessário em .exe no Windows
    App().mainloop()
