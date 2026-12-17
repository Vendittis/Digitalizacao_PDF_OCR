# Digitalização PDF OCR

Aplicativo para Windows que converte **PDFs escaneados** (como contratos) em:

| Saída | Arquivo | Para quê |
|---|---|---|
| Word editável | `nome.docx` | Editar o conteúdo, com layout parecido com o original |
| PDF pesquisável | `nome - pesquisavel.pdf` | Mesmo visual do scan, com busca (Ctrl+F) e cópia de texto |

Roda **só com CPU** e **offline**: os documentos não saem do computador.
Os arquivos são salvos numa pasta nova, escolhida por você, e nunca sobrescrevem um existente.

> **Este repositório é público.** Nunca envie documentos reais, trechos deles ou dados de pessoas e empresas.

## Situação

Em desenvolvimento. A conversão foi testada com poucos contratos reais; falta testar outros modelos e gerar o instalador.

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

1. **Arquivos**: clique em **Escolher PDFs** (pode selecionar vários).
2. **Formato de saída**: marque Word, PDF pesquisável ou os dois.
3. **Destino**: escolha onde criar a pasta e o nome dela. O programa cria uma pasta nova (nunca usa uma que já existe) e salva os arquivos lá.
4. Clique em **Converter** e acompanhe cada arquivo na lista. Ao terminar, use **Abrir pasta**.
5. **Revise valores, datas e CNPJ no original**: o OCR pode errar dígitos.

## Como o Word é montado

O programa lê a posição de cada linha do scan e reconstrói a página:

- margens, centralização, justificado, recuos e tamanho da letra;
- assinaturas lado a lado e texto do pé da folha no rodapé;
- tabelas editáveis, com o fundo cinza do cabeçalho;
- logotipos, assinaturas, carimbos e traços recortados do scan, na mesma posição.

## Testes

```powershell
python test_word.py
```

## Estrutura

```
app.py             programa (tela, OCR e PDF pesquisável)
word.py            monta o Word com o layout do original
test_word.py       teste do agrupamento de linhas
requirements.txt   dependências
CLAUDE.md          decisões e regras do projeto
modelos/           modelos de OCR (baixados, fora do Git)
amostras/          seus PDFs de teste (fora do Git)
```

## Gerar o `.exe`

```powershell
pyinstaller --onedir --windowed --collect-all docling --collect-all rapidocr --collect-all docx --collect-all pymupdf app.py
Copy-Item modelos dist\app\modelos -Recurse
```

## Limites conhecidos

- O Word é aproximado: usa sempre Arial, sem itálico nem sublinhado.
- O texto dentro de carimbos, logotipos e campos manuscritos é imagem, não dá para editar.
- Tabela que continua na página seguinte pode não sair como tabela.
- Páginas giradas podem desalinhar o resultado (não testado).

## Licença

Ainda não definida. O projeto usa o PyMuPDF, que é **AGPL** (ou licença comercial): vale confirmar antes de distribuir.
