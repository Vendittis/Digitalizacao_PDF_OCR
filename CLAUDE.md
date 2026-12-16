# Digitalização PDF OCR

App desktop para Windows que converte **contratos digitalizados (PDF escaneado)** em:

1. **Word editável** (`contrato.docx`): conteúdo e estrutura, sem o visual original.
2. **PDF pesquisável** (`contrato - pesquisavel.pdf`): o scan original intacto, com uma camada de texto invisível para buscar e copiar.

Será distribuído como `.exe` para a equipe instalar nas próprias máquinas.

## Como responder

- **Responda sempre em português (PT-BR).**
- Explique cada mudança de forma direta, com o motivo e, quando fizer sentido, alternativas.
- Use passo a passo, listas e exemplos práticos. Pergunte antes de decisões que mudam o rumo do projeto.

## Restrições (não negociáveis)

- **Só CPU**: as máquinas da equipe não têm placa de vídeo. 16 GB de RAM.
- **Offline** depois de instalado: os modelos ficam na pasta `modelos/` ao lado do programa.
- **Repositório público** no GitHub: nada sensível ou pessoal em código, testes, exemplos ou commits.
- **Dados sensíveis**: contratos reais nunca entram no Git, em logs ou em serviços externos.
- **Nunca sobrescrever** arquivos de saída (podem ter revisões manuais). Use `caminho_livre()`.
- Windows, usuários sem Python instalado.

## Stack

| Parte | Escolha | Motivo |
|---|---|---|
| OCR e estrutura | Docling + RapidOCR (ONNX) | Roda bem em CPU, offline |
| Word | pypandoc (`pypandoc_binary`) | Markdown do Docling → `.docx` |
| PDF pesquisável | PyMuPDF | Texto invisível (`render_mode=3`) sobre o scan original |
| Tela | Tkinter | Já vem no Python, fácil de empacotar |
| Empacotamento | PyInstaller `--onedir` + Inno Setup | Abre mais rápido que `--onefile` |

**Descartados:** Granite-Docling (lento demais em CPU; só reconsiderar com medição real), Streamlit (servidor no navegador, difícil de empacotar), Word "fiel ao layout" (exige software pago como ABBYY).

## Arquitetura (`app.py`)

- `criar_conversor()`: configura o Docling com `force_full_page_ocr=True` e `generate_parsed_pages=True` (mantém as linhas do OCR para o PDF pesquisável).
- `converter()`: **um único OCR** por arquivo, que gera os dois arquivos.
- `salvar_word()`: Markdown → `.docx` via pypandoc.
- `salvar_pdf_pesquisavel()`: abre o PDF original com PyMuPDF e insere cada linha do OCR (`page.cells`) como texto invisível, esticado na horizontal (`morph`) para cobrir a linha. Pula páginas que já têm texto (PDF digital).
- `App` (Tkinter): a conversão roda em uma thread; a tela é atualizada só pela thread principal, via `queue`.

Detalhes técnicos importantes:
- No Docling, `Page.page_no` começa em **1**; no PyMuPDF, o índice da página começa em **0**.
- As caixas do OCR vêm com origem no canto inferior esquerdo; converta com `to_top_left_origin(altura_da_pagina)`.
- Fonte `helv` (Base14) cobre os acentos do português.
- `multiprocessing.freeze_support()` é obrigatório no `.exe` do Windows.

## Comandos

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
docling-tools models download layout tableformer rapidocr -o modelos
python app.py
```

Empacotar:

```bash
pyinstaller --onedir --windowed --collect-all docling --collect-all rapidocr --collect-all pypandoc --collect-all pymupdf app.py
```

Depois copie a pasta `modelos/` para dentro de `dist/app/`.

## Situação atual

- [x] Protótipo com Tkinter, Word e PDF pesquisável
- [x] Camada do PDF pesquisável testada com OCR simulado (visual idêntico, acentos e busca OK)
- [ ] **Testar com o OCR real do Docling** em 2 ou 3 contratos reais (texto, cláusulas, tabelas, tempo por contrato)
- [ ] Conferir no PDF pesquisável: Ctrl+F num CNPJ e alinhamento da seleção
- [ ] Empacotar e testar num PC **sem Python e sem internet**
- [ ] Alinhar com a TI: antivírus e `.exe` sem assinatura; licença **AGPL do PyMuPDF**
- [ ] Opcional: instalador Inno Setup, número de versão, páginas giradas (`/Rotate`) no PDF pesquisável

## Limites conhecidos

- O Word não reproduz fontes, margens, logotipo, assinaturas e carimbos (por isso existe o PDF pesquisável).
- PDFs com páginas giradas podem desalinhar a camada de texto (não testado).
- OCR pode errar dígitos: a tela avisa para revisar valores, datas e CNPJ no original.
