# Digitalização PDF OCR

App desktop para Windows que converte **contratos digitalizados (PDF escaneado)** em:

1. **Word editável** (`contrato.docx`): parecido com o original (posições e alinhamentos), ainda editável.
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
| Word | python-docx | Monta o `.docx` a partir das posições do OCR |
| PDF pesquisável | PyMuPDF | Texto invisível (`render_mode=3`) sobre o scan original |
| Tela | Tkinter + Pillow | Tkinter já vem no Python; o Pillow (já instalado pelo Docling) desenha cartões e ícones com bordas suaves, sem dependência nova |
| Empacotamento | PyInstaller `--onedir` + Inno Setup | Abre mais rápido que `--onefile` |

**Descartados:** Granite-Docling (lento demais em CPU; só reconsiderar com medição real), Streamlit (servidor no navegador, difícil de empacotar), Markdown → `.docx` via pypandoc (perdia o layout).

## Arquitetura (`app.py` e `word.py`)

- `criar_conversor()`: configura o Docling com `force_full_page_ocr=True` e `generate_parsed_pages=True` (mantém as linhas do OCR para o PDF pesquisável).
- `converter()`: **um único OCR** por arquivo, que gera os dois arquivos.
- `salvar_word()` (em `word.py`): monta o `.docx` a partir das posições do OCR (ver abaixo).
- `salvar_pdf_pesquisavel()`: abre o PDF original com PyMuPDF e insere cada linha do OCR (`page.cells`) como texto invisível, esticado na horizontal (`morph`) para cobrir a linha. Pula páginas que já têm texto (PDF digital).
- `App` (Tkinter): a conversão roda em uma thread; a tela é atualizada só pela thread principal, via `queue`. O usuário marca os formatos (Word e/ou PDF pesquisável), escolhe onde criar a pasta e o nome dela; `pasta_livre()` garante pasta nova. `converter()` recebe a pasta e os formatos e devolve os arquivos criados.
- `tela.py`: componentes visuais (cartão arredondado, botão, barra, ícones), todos desenhados com Pillow em alta resolução. Tamanhos passam por `px()` por causa da escala do Windows (o app declara DPI aware). Para conferir o visual sem expor contratos, use PDFs fictícios (`gerar_amostras.py`).

Como o `word.py` monta cada página (uma seção do Word por página):
- **Linhas** do OCR viram parágrafos; linhas que enchem a largura se juntam. Bloco recuado (preâmbulo) mantém as quebras originais.
- **Fonte**: Arial, com tamanho calculado pela largura lida.
- **Colunas** (assinaturas lado a lado): tabulações.
- **Tabelas**: estrutura do Docling; texto, vãos, centralização e fundo cinza vêm do scan.
- **Ficam como imagem** (flutuante, atrás do texto): o que está dentro das figuras do Docling, texto colorido, vertical ou muito alto (carimbos) e todo traço que não é texto.
- **Pé da folha** vai para o rodapé do Word; se a página estourar, os espaços em branco encolhem.

Os limiares (proporções e distâncias) foram ajustados com poucos contratos: ao mudar um, confira de novo o número de páginas e o visual.

Para conferir o visual em contrato real, cubra com tarjas **todo o texto e todas as imagens** antes de compartilhar qualquer captura (carimbos e manuscritos têm dados pessoais).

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
python test_word.py   # teste do agrupamento de linhas
python test_app.py    # teste das pastas de saída
python gerar_amostras.py --avaliar   # PDFs escaneados fictícios + taxa de acerto do OCR
```

Empacotar:

```bash
pyinstaller --onedir --windowed --name "Conversor OCR" --collect-all docling --collect-all rapidocr --collect-all docx --collect-all pymupdf --collect-all latex2mathml --collect-all docling_parse --collect-all docling_ibm_models --collect-all pypdfium2 --collect-all transformers --collect-all tokenizers --collect-all safetensors --collect-all huggingface_hub --collect-all torchvision --collect-all kernels app.py
```

Depois copie a pasta `modelos/` para dentro de `dist/Conversor OCR/`.

## Situação atual

- [x] Protótipo com Tkinter, Word e PDF pesquisável
- [x] Testado com o OCR real em 2 contratos (cerca de 3 a 5 s por página)
- [x] Word fiel ao layout, aprovado visualmente, com o mesmo número de páginas do original
- [x] Alinhamento da seleção no PDF pesquisável aprovado
- [ ] Testar o Word com contratos de outros modelos
- [ ] Conferir texto e dígitos (valores, datas, CNPJ) contra o original
- [ ] Testar a tela clicando em "Escolher PDFs" com vários arquivos
- [ ] Empacotar e testar num PC **sem Python e sem internet**
- [ ] Alinhar com a TI: antivírus e `.exe` sem assinatura; licença **AGPL do PyMuPDF**
- [ ] Opcional: instalador Inno Setup, número de versão, páginas giradas (`/Rotate`)

## Limites conhecidos

- O Word é aproximado: fonte sempre Arial, sem itálico nem sublinhado; negrito só em títulos e cabeçalho de tabela.
- Texto dentro de carimbos, logotipos e manuscritos é imagem (não editável).
- Tabela que continua na página seguinte pode não ser reconhecida como tabela.
- PDFs com páginas giradas podem desalinhar o Word e a camada de texto (não testado).
- OCR pode errar dígitos: a tela avisa para revisar valores, datas e CNPJ no original.
