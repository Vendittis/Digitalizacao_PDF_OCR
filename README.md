# Digitalização PDF OCR

Aplicativo para Windows que converte **PDFs escaneados** (como contratos) em:

| Saída | Arquivo | Para quê |
|---|---|---|
| Word editável | `nome.docx` | Editar o conteúdo (não copia o visual original) |
| PDF pesquisável | `nome - pesquisavel.pdf` | Mesmo visual do scan, com busca (Ctrl+F) e cópia de texto |

Roda **só com CPU** e **offline**: os documentos não saem do computador.
Os arquivos são salvos na pasta do PDF original e nunca sobrescrevem um existente.

> **Este repositório é público.** Nunca envie documentos reais, trechos deles ou dados de pessoas e empresas.

## Situação

Em desenvolvimento: ainda falta validar com documentos reais e gerar o instalador.

## Como rodar (desenvolvimento)

Requer Windows e Python. No PowerShell, dentro da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
docling-tools models download layout tableformer rapidocr -o modelos   # precisa de internet, só na primeira vez
python app.py
```

Se o PowerShell bloquear a ativação, rode uma vez:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Como usar

1. Clique em **Escolher PDFs** (pode selecionar vários).
2. Aguarde a barra terminar.
3. **Revise valores, datas e CNPJ no original**: o OCR pode errar dígitos.

## Estrutura

```
app.py             programa (tela, OCR, Word e PDF pesquisável)
requirements.txt   dependências
CLAUDE.md          decisões e regras do projeto
modelos/           modelos de OCR (baixados, fora do Git)
amostras/          seus PDFs de teste (fora do Git)
```

## Gerar o `.exe`

```powershell
pyinstaller --onedir --windowed --collect-all docling --collect-all rapidocr --collect-all pypandoc --collect-all pymupdf app.py
Copy-Item modelos dist\app\modelos -Recurse
```

## Limites conhecidos

- O Word não reproduz fontes, margens, logotipos, assinaturas nem carimbos.
- Páginas giradas podem desalinhar o texto do PDF pesquisável (não testado).

## Licença

Ainda não definida. O projeto usa o PyMuPDF, que é **AGPL** (ou licença comercial): vale confirmar antes de distribuir.
